"""BGE-M3 on onnxruntime (the EXE has no PyTorch): pooling and normalisation, which route is taken, and the real
ONNX copy when it is on this machine."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from ai import onnx_encoder
from ai.onnx_encoder import MAX_LENGTH, ONNX_FILES, OnnxEncoder, load_encoder, onnx_ready

ROOT = Path(__file__).resolve().parents[1]
ENCODER = ROOT / "models" / "embeddings" / "bge-m3"
CHECK = ROOT / "models" / "complaint_system_m3" / "onnx_check.json"


def _fake(hidden, inputs=("input_ids", "attention_mask")):
    """An OnnxEncoder with a stand-in tokenizer and session; the session hands out rows of ``hidden`` in order."""
    enc = OnnxEncoder.__new__(OnnxEncoder)
    enc.inputs, calls, at = set(inputs), [], [0]
    enc.tokenizer = SimpleNamespace(encode_batch=lambda texts: [SimpleNamespace(ids=[0, 7, 2], attention_mask=[1, 1, 1])
                                                                for _ in texts])

    def run(_names, feed):
        calls.append(feed)
        n = feed["input_ids"].shape[0]
        at[0] += n
        return [hidden[at[0] - n:at[0]]]
    enc.session = SimpleNamespace(run=run)
    return enc, calls


def test_the_cls_token_is_pooled_normalised_and_batched():
    hidden = np.full((3, 3, 4), 9.0, dtype=np.float32)          # other tokens must not leak into the vector
    hidden[:, 0, :] = [[3, 4, 0, 0], [0, 0, 5, 0], [1, 1, 1, 1]]
    enc, calls = _fake(hidden)
    out = enc.encode(["a", "b", "c"], batch_size=2)
    assert out.shape == (3, 4) and out.dtype == np.float32
    np.testing.assert_allclose(out, [[0.6, 0.8, 0, 0], [0, 0, 1, 0], [0.5, 0.5, 0.5, 0.5]], atol=1e-6)
    assert [c["input_ids"].shape[0] for c in calls] == [2, 1] and "token_type_ids" not in calls[0]


def test_a_single_string_raw_vectors_and_token_types():
    hidden = np.zeros((1, 3, 2), dtype=np.float32)
    hidden[0, 0] = [3, 4]
    enc, calls = _fake(hidden, inputs=("input_ids", "attention_mask", "token_type_ids"))
    np.testing.assert_allclose(enc.encode("one", normalize_embeddings=False), [[3, 4]])
    assert calls[0]["token_type_ids"].tolist() == [[0, 0, 0]]
    assert enc.encode([]).shape == (0, 1024)


def _onnx_files(root: Path):
    for name in ONNX_FILES:
        (root / "onnx" / name).parent.mkdir(parents=True, exist_ok=True)
        (root / "onnx" / name).write_bytes(b"x")


def _fake_sentence_transformers(monkeypatch):
    module = SimpleNamespace(SentenceTransformer=lambda path, device=None: SimpleNamespace(path=path, device=device))
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)


def test_auto_takes_the_onnx_copy_when_present_and_pytorch_otherwise(tmp_path, monkeypatch):
    monkeypatch.setattr(onnx_encoder, "OnnxEncoder", lambda folder: ("onnx encoder", folder))
    _fake_sentence_transformers(monkeypatch)
    enc, route = load_encoder(tmp_path, device="cpu")
    assert route == "torch" and enc.max_seq_length == MAX_LENGTH == 512     # as the case index was built
    _onnx_files(tmp_path)
    assert onnx_ready(tmp_path)
    assert load_encoder(tmp_path) == (("onnx encoder", tmp_path / "onnx"), "onnx")
    assert load_encoder(tmp_path, device="cuda")[1] == "torch"              # a GPU asked for by name
    assert load_encoder(tmp_path, backend="torch")[1] == "torch"


def test_forcing_onnx_without_its_files_or_runtime_fails_plainly(tmp_path, monkeypatch):
    with pytest.raises(FileNotFoundError):
        load_encoder(tmp_path, backend="onnx")
    with pytest.raises(ValueError):
        load_encoder(tmp_path, backend="gpu")
    _onnx_files(tmp_path)

    def no_runtime(folder):
        raise ImportError("No module named 'onnxruntime'", name="onnxruntime")
    monkeypatch.setattr(onnx_encoder, "OnnxEncoder", no_runtime)
    with pytest.raises(ImportError):
        load_encoder(tmp_path, backend="onnx")
    _fake_sentence_transformers(monkeypatch)
    assert load_encoder(tmp_path)[1] == "torch"                             # auto still answers from source


@pytest.mark.skipif(not onnx_ready(ENCODER), reason="BGE-M3 ONNX copy not on this machine")
def test_the_real_onnx_copy_is_the_checked_revision():
    check = json.loads(CHECK.read_text(encoding="utf-8"))
    manifest = json.loads((ENCODER / "MANIFEST.json").read_text(encoding="utf-8"))
    assert check["passes"] and check["revision"] == manifest["revision"] == "5617a9f61b028005a4858fdac845db406aefb181"
    vec = OnnxEncoder(ENCODER / "onnx").encode(["الفرامل بتصفّر", "the brakes squeal"])
    assert vec.shape == (2, 1024) and float(vec[0] @ vec[1]) > 0.5           # same meaning across languages
