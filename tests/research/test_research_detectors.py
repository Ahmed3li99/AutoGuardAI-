"""Research-only detectors (moved out of the product on 2026-11-27, docs/decisions/0001-remove-iforest-moment-AR.md).

Skipped when the research dependencies (requirements-research.txt) are not installed.
"""
import json
import shutil

import numpy as np
import pytest

pytest.importorskip("torch", reason="research dependencies not installed (requirements-research.txt)")

from core.data_sources.files import RecordedFileSource  # noqa: E402
from core.data_sources.synthetic_demo import SyntheticDemoDataSource  # noqa: E402
from core.paths import MODELS_DIR  # noqa: E402
from core.preprocessing.resample import resample_1hz  # noqa: E402
from research.isolation_forest_baseline import IFModel  # noqa: E402
from research.moment_inference import MODEL_DIR, MomentScorer, MomentUnavailable  # noqa: E402


def test_iforest_artifact_loads_and_scores(toyota_sample):
    m = IFModel.load(MODELS_DIR / "iforest")
    assert m.threshold is not None and m.meta["calibrated_on_dataset"] == "toyota_carobd"
    s = RecordedFileSource(toyota_sample).read_session()
    df, _ = resample_1hz(s.data, s.signals)
    sc, contrib = m.score(df)
    assert sc.shape == (len(df),) and np.isfinite(sc).mean() > 0.9
    assert list(contrib.columns) == m.signals


def test_iforest_refuses_tampered_artifact(tmp_path):
    shutil.copytree(MODELS_DIR / "iforest", tmp_path / "if")
    with open(tmp_path / "if" / "iforest.joblib", "ab") as f:
        f.write(b"tamper")
    with pytest.raises(ValueError, match="hash"):
        IFModel.load(tmp_path / "if")


def test_moment_missing_weights_is_graceful(tmp_path):
    with pytest.raises(MomentUnavailable):
        MomentScorer.load(tmp_path)


@pytest.mark.skipif(not (MODEL_DIR / "moment_meta.json").exists(), reason="MOMENT weights not provisioned")
def test_moment_loads_offline_and_scores_cpu():
    import os
    assert os.environ.get("HF_HUB_OFFLINE") == "1"
    m = MomentScorer.load(MODEL_DIR, "cpu")
    df = SyntheticDemoDataSource("generated_normal_drive", duration_s=700).read_session().data
    sc, contrib, info = m.score(df)
    assert sc.shape == (700,) and np.isfinite(sc).all() and info["windows"] == 2
    short = df.iloc[:100]                                 # shorter than 512 -> padded + masked
    sc2, _, _ = m.score(short)
    assert sc2.shape == (100,) and np.isfinite(sc2).all()


@pytest.mark.skipif(not (MODEL_DIR / "PROVENANCE.json").exists(), reason="MOMENT weights not provisioned")
def test_moment_weights_match_pinned_hash():
    from core.data_sources.files import sha256_file
    prov = json.loads((MODEL_DIR / "PROVENANCE.json").read_text())
    assert sha256_file(MODEL_DIR / "model.safetensors") == prov["files"]["model.safetensors"]["sha256"]
    assert not (MODEL_DIR / "pytorch_model.bin").exists()
