"""First expected-range RPM candidate: gradient-boosted quantile regression (T12).

Spec: tasks/T12-candidate-spec-AR.md. Two models give the 0.025 and 0.975 quantiles of RPM for each
second from inputs at or before that second. Variant 'speed_only' never reads RPM. Variant
'trip_history' adds two references from RPM of the same trip, delayed by HISTORY_DELAY_S so that a
deviation shorter than that delay cannot pull the range towards itself. Research only: not used by
the app or the verdict.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_pinball_loss

from core.schema import CANONICAL_FIELDS, TIME_COL

VARIANTS = ("speed_only", "trip_history")
QUANTILES = (0.025, 0.975)
HISTORY_DELAY_S = 60.0
RATIO_MIN_KMH = 15.0
STRIDE = 3
SEED = 20261128
PARAMS = {"learning_rate": 0.1, "max_leaf_nodes": 31, "min_samples_leaf": 200, "l2_regularization": 1.0}


def _valid(values: np.ndarray, field: str) -> np.ndarray:
    spec = CANONICAL_FIELDS[field]
    with np.errstate(invalid="ignore"):
        ok = np.isfinite(values) & (values >= spec.valid_min) & (values <= spec.valid_max)
    return np.where(ok, values, np.nan)


def _column(df: pd.DataFrame, name: str) -> np.ndarray:
    if name not in df:
        return np.full(len(df), np.nan)
    return pd.to_numeric(df[name], errors="coerce").to_numpy(dtype=float)


def candidate_features(df: pd.DataFrame, variant: str) -> pd.DataFrame:
    """Inputs for each second, computed from that second and earlier ones only."""
    if variant not in VARIANTS:
        raise ValueError(f"Unknown variant {variant!r}")
    t = _column(df, TIME_COL)
    if len(t) > 1 and not np.all(np.diff(t) > 0):
        raise ValueError("t_s must be strictly increasing")
    speed = _valid(_column(df, "speed_kmh"), "speed_kmh")
    by_time = pd.Series(speed, index=t)
    f = pd.DataFrame(index=df.index)
    f["speed"] = speed
    for k in (1, 3, 10):
        lag = by_time.reindex(t - k).to_numpy(dtype=float)
        f[f"speed_lag{k}"] = lag
        f[f"speed_d{k}"] = speed - lag
    f["speed_mean10"] = pd.Series(speed, index=df.index).rolling(10, min_periods=1).mean()
    f["stationary"] = np.where(np.isfinite(speed), (speed <= 0).astype(float), np.nan)
    last_moving = pd.Series(np.where(speed > 0, t, np.nan), index=df.index).ffill().to_numpy()
    t0 = t[0] if len(t) else 0.0
    since = t - np.where(np.isfinite(last_moving), last_moving, t0)
    f["stopped_for_s"] = np.where(speed <= 0, np.minimum(since, 600.0), 0.0)
    f.loc[~np.isfinite(speed), "stopped_for_s"] = np.nan
    f["run_time_s"] = np.minimum(t - t0, 3600.0)
    if variant == "trip_history":
        rpm = _valid(_column(df, "rpm"), "rpm")
        idle = (speed <= 0) & (rpm >= 300)
        moving = (speed >= RATIO_MIN_KMH) & np.isfinite(rpm)
        last = np.searchsorted(t, t - HISTORY_DELAY_S, side="right") - 1     # last second <= now - delay
        for name, use, value in (("idle_rpm_ref", idle, rpm),
                                 ("rpm_per_kmh_ref", moving, rpm / np.where(moving, speed, 1.0))):
            total, count = np.cumsum(np.where(use, value, 0.0)), np.cumsum(use)
            ok = last >= 0
            c = np.where(ok, count[np.maximum(last, 0)], 0)
            s = np.where(ok, total[np.maximum(last, 0)], 0.0)
            f[name] = np.where(c > 0, s / np.maximum(c, 1), np.nan)
    return f


def _rows(frames, variant: str, stride: int):
    from evaluation.criteria import eligible_seconds
    xs, ys = [], []
    for frame in frames:
        feats = candidate_features(frame, variant)
        rpm = _column(frame, "rpm")
        use = np.flatnonzero(eligible_seconds(frame).to_numpy(dtype=bool) & np.isfinite(feats["speed"].to_numpy()))
        use = use[::stride]
        xs.append(feats.to_numpy(dtype=float)[use])
        ys.append(rpm[use])
    return np.concatenate(xs), np.concatenate(ys)


def _model(q: float, n_iter: int) -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(loss="quantile", quantile=q, max_iter=n_iter, early_stopping=False,
                                         random_state=SEED, **PARAMS)


class QuantileCandidate:
    def __init__(self, variant: str):
        if variant not in VARIANTS:
            raise ValueError(f"Unknown variant {variant!r}")
        self.variant = variant
        self.models: dict[float, HistGradientBoostingRegressor] = {}
        self.meta: dict = {}

    @property
    def version(self) -> str:
        return f"expected-range-rpm-qr-{self.variant}-v1"

    @staticmethod
    def select_iterations(variant: str, fit_frames, val_frames, max_iter: int = 400,
                          stride: int = STRIDE) -> dict[float, int]:
        """Number of trees per quantile with the lowest pinball loss on validation cars."""
        x, y = _rows(fit_frames, variant, stride)
        xv, yv = _rows(val_frames, variant, stride)
        out = {}
        for q in QUANTILES:
            m = _model(q, max_iter).fit(x, y)
            losses = [mean_pinball_loss(yv, p, alpha=q) for p in m.staged_predict(xv)]
            out[q] = int(np.argmin(losses)) + 1
        return out

    def fit(self, frames, n_iter: dict[float, int], stride: int = STRIDE) -> QuantileCandidate:
        x, y = _rows(frames, self.variant, stride)
        self.models = {q: _model(q, int(n_iter[q])).fit(x, y) for q in QUANTILES}
        self.meta = {"version": self.version, "variant": self.variant, "quantiles": list(QUANTILES),
                     "n_iter": {str(q): int(n_iter[q]) for q in QUANTILES}, "stride": stride,
                     "history_delay_s": HISTORY_DELAY_S if self.variant == "trip_history" else None,
                     "params": PARAMS, "seed": SEED, "n_rows": int(len(y))}
        return self

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        """Columns lo and hi; NaN (abstain) where the current speed is missing or invalid."""
        feats = candidate_features(df, self.variant)
        lo = np.full(len(df), np.nan)
        hi = np.full(len(df), np.nan)
        ok = np.isfinite(feats["speed"].to_numpy())
        if ok.any():
            x = feats.to_numpy(dtype=float)[ok]
            a, b = self.models[QUANTILES[0]].predict(x), self.models[QUANTILES[1]].predict(x)
            lo[ok], hi[ok] = np.minimum(a, b), np.maximum(a, b)
        return pd.DataFrame({"lo": lo, "hi": hi}, index=df.index)
