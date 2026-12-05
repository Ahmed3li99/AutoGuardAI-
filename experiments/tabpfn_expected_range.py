"""TabPFN v2 as an expected-range RPM candidate (MSG-004 from Codex, owner's go-ahead 5 Dec 2026).

Run with the separate environment, never the app's:
    C:/Users/AhmedAli/envs/tabpfn/Scripts/python.exe experiments/tabpfn_expected_range.py cost
    C:/Users/AhmedAli/envs/tabpfn/Scripts/python.exe experiments/tabpfn_expected_range.py quality

Rules kept from MSG-004 and the protocol:
- weights: TabPFN v2 regressor only (Prior Labs License v1.1, Apache-2.0 with attribution); later versions
  are non-commercial. The checkpoint's size and sha256 are recorded.
- context rows come from training cars only; inputs are the 'speed_only' features (no RPM of the tested car).
- measured on the calibration (development) cars, against T11 and candidate A on the same seconds.
  The final test split is never loaded.
- cost first: time per recording minute and extra memory, against the production limits (5 ms/min, 300 MB).
"""
from __future__ import annotations

import hashlib
import os
import json
import pickle
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "experiments")]

import numpy as np  # noqa: E402
from common import PROCESSED  # noqa: E402
from measure_context_baseline import SPLIT, _clean, frames_by_car, measure  # noqa: E402

from evaluation.context_baseline import ContextQuantileBaseline  # noqa: E402
from evaluation.expected_range_metrics import summarise  # noqa: E402
from evaluation.quantile_candidate import QUANTILES, _rows, candidate_features  # noqa: E402

CONTEXT_ROWS = int(os.environ.get("TABPFN_CONTEXT", "10000"))   # rows of training context (TabPFN v2 handles up to 10k)
SEED = 20261205
LIMITS = {"ms_per_minute": 5.0, "extra_ram_mb": 300.0, "weights_mb": 50.0}
OUT = PROCESSED / "tabpfn_expected_range_dev.json"


def _rss_mb() -> float:
    import psutil
    return psutil.Process().memory_info().rss / 2**20


def _weights() -> dict:
    """The v2 regressor checkpoint TabPFN downloaded, with size and sha256 (os.walk skips unreadable folders)."""
    roots = [Path.home() / ".cache", Path(os.environ.get("LOCALAPPDATA", "")), Path(os.environ.get("APPDATA", ""))]
    out = []
    for root in roots:
        if not str(root) or not root.exists():
            continue
        for folder, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if "claude" not in d.lower() and "packages" not in d.lower()]
            for name in files:
                if name.startswith("tabpfn-v2") and name.endswith(".ckpt") and "regressor" in name:
                    path = Path(folder) / name
                    out.append({"file": str(path), "bytes": path.stat().st_size,
                                "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    return {"checkpoints": out}


class TabPFNRange:
    def __init__(self, reg):
        self.reg = reg

    def predict(self, df):
        import pandas as pd
        feats = candidate_features(df, "speed_only")
        lo, hi = np.full(len(df), np.nan), np.full(len(df), np.nan)
        ok = np.isfinite(feats["speed"].to_numpy())
        if ok.any():
            a, b = self.reg.predict(feats.to_numpy(dtype=float)[ok], output_type="quantiles",
                                    quantiles=list(QUANTILES))
            lo[ok], hi[ok] = np.minimum(a, b), np.maximum(a, b)
        return pd.DataFrame({"lo": lo, "hi": hi}, index=df.index)


def _fit(train):
    from tabpfn import TabPFNRegressor
    from tabpfn.constants import ModelVersion
    x, y = _rows([f for fs in train.values() for f in fs], "speed_only", 1)
    ok = np.isfinite(y)
    x, y = x[ok], y[ok]
    pick = np.random.default_rng(SEED).choice(len(y), size=min(CONTEXT_ROWS, len(y)), replace=False)
    reg = TabPFNRegressor.create_default_for_version(ModelVersion.V2, device="cpu", fit_mode="fit_with_cache",
                                                     random_state=SEED)
    reg.fit(x[pick], y[pick])
    return TabPFNRange(reg), {"context_rows": int(len(pick)), "train_rows_available": int(len(y))}


def main(stage: str) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    split = json.loads(SPLIT.read_text(encoding="utf-8"))
    train = frames_by_car(split["kept_trips"]["train"])
    calib = frames_by_car(split["kept_trips"]["calibration"])
    assert not set(train) & set(calib), "a car is in both train and calibration"

    rss0 = _rss_mb()
    t0 = time.perf_counter()
    model, ctx = _fit(train)
    fit_s = time.perf_counter() - t0
    minute = calib[next(iter(calib))][0].iloc[:60]
    model.predict(minute)                                   # warm-up
    t0 = time.perf_counter()
    for _ in range(5):
        model.predict(minute)
    ms_min = (time.perf_counter() - t0) / 5 * 1000
    cost = {"fit_s": fit_s, "predict_ms_per_recording_minute": ms_min, "extra_ram_mb": _rss_mb() - rss0,
            **ctx, **_weights()}
    w = cost["checkpoints"][0]["bytes"] / 2**20 if cost["checkpoints"] else float("nan")
    cost["passes"] = {"time": ms_min <= LIMITS["ms_per_minute"], "ram": cost["extra_ram_mb"] <= LIMITS["extra_ram_mb"],
                      "weights": w <= LIMITS["weights_mb"]}
    report = {"experiment": "TabPFN v2 expected-range candidate, development cars only (MSG-004)",
              "split_sha256": hashlib.sha256(SPLIT.read_bytes()).hexdigest(), "limits": LIMITS, "cost": cost,
              "final_test": "not loaded"}
    print("cost:", json.dumps(_clean(cost), ensure_ascii=False))

    if stage == "quality":
        t11 = ContextQuantileBaseline.fit([f for fs in train.values() for f in fs])
        with open(PROCESSED / "expected_range_qr_speed_only.pkl", "rb") as fh:
            cand_a = pickle.load(fh)
        rows = {}
        for name, m in (("T11", t11), ("A_speed_only", cand_a), ("TabPFN_v2", model)):
            t0 = time.perf_counter()
            s = summarise(measure(m, calib))
            rows[name] = {c: {k: s[c][k] for k in ("M1", "M2", "M3", "abstention", "false_alarms_per_hour")}
                          for c in s}
            print(name, round(time.perf_counter() - t0, 1), "s", json.dumps(_clean(rows[name])))
        report["calibration_cars"] = rows
        report["note"] = ("untuned ranges on calibration cars for all three; the frozen T12 offsets were tuned on "
                          "these cars, so this is a development comparison, not an acceptance measurement")
    OUT.write_text(json.dumps(_clean(report), indent=1), encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "cost")
