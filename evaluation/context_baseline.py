"""Context-conditioned quantile baseline for the expected RPM range (protocol expected-range-rpm-v1 §3, T11).

Spec and the choices the protocol leaves open: tasks/T11-baseline-spec-AR.md. A cell is a speed bin
times the sign of the speed change over the last 3 s. Its range is the 0.025-0.975 quantiles of RPM
over eligible training seconds (§4). The range is computed from speed now and 3 s earlier only: RPM,
the value being predicted, is never an input.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.schema import CANONICAL_FIELDS, TIME_COL

BASELINE_VERSION = "context-quantile-rpm-v1"
SPEED_EDGES = tuple(range(10, 121, 10))        # bin 0: speed 0; bins 1..12: (0,10] .. (110,120]; bin 13: > 120
N_BINS = len(SPEED_EDGES) + 2
DIRECTIONS = ("+", "-", "0")
LAG_S = 3
QUANTILES = (0.025, 0.975)
MIN_CELL_S = 600


def speed_bin(speed) -> np.ndarray:
    """Speed bin per value; -1 where the speed is missing or outside the valid range."""
    s = np.asarray(speed, dtype=float)
    spec = CANONICAL_FIELDS["speed_kmh"]
    out = np.searchsorted(SPEED_EDGES, s, side="left") + 1
    out = np.where(s <= 0, 0, out)
    bad = ~np.isfinite(s) | (s < spec.valid_min) | (s > spec.valid_max)
    return np.where(bad, -1, out).astype(int)


def _context(b: int) -> str:
    return "stationary" if b == 0 else "moving"


def cell_keys(df: pd.DataFrame, deadband_kmh: float = 0.0) -> pd.DataFrame:
    """Columns bin (int, -1 = none) and direction ('+', '-', '0', or None without a 3 s history)."""
    t = pd.to_numeric(df[TIME_COL], errors="coerce").to_numpy(dtype=float)
    speed = pd.to_numeric(df["speed_kmh"], errors="coerce").to_numpy(dtype=float) \
        if "speed_kmh" in df else np.full(len(df), np.nan)
    bins = speed_bin(speed)
    valid_speed = np.where(bins >= 0, speed, np.nan)
    by_time = pd.Series(valid_speed, index=t)
    by_time = by_time[~by_time.index.duplicated(keep="first")]
    earlier = by_time.reindex(t - LAG_S).to_numpy(dtype=float)
    delta = valid_speed - earlier
    direction = np.where(delta > deadband_kmh, "+", np.where(delta < -deadband_kmh, "-", "0")).astype(object)
    direction[~np.isfinite(delta)] = None
    bins = np.where(np.isfinite(delta), bins, -1)
    return pd.DataFrame({"bin": pd.Series(bins, index=df.index),
                         "direction": pd.Series(direction, index=df.index, dtype=object)})


def _key(b: int, d: str) -> str:
    return f"{b}|{d}"


class ContextQuantileBaseline:
    def __init__(self, table: dict[str, dict], meta: dict | None = None):
        self.table = table
        self.meta = meta or {}

    @property
    def version(self) -> str:
        return BASELINE_VERSION

    @classmethod
    def fit(cls, frames, deadband_kmh: float = 0.0, min_cell_s: int = MIN_CELL_S) -> ContextQuantileBaseline:
        from evaluation.criteria import eligible_seconds
        values: dict[tuple[int, str], list[np.ndarray]] = {}
        for frame in frames:
            keys = cell_keys(frame, deadband_kmh)
            use = eligible_seconds(frame).to_numpy(dtype=bool) & (keys["bin"].to_numpy() >= 0)
            rpm = pd.to_numeric(frame["rpm"], errors="coerce").to_numpy(dtype=float)
            part = pd.DataFrame({"b": keys["bin"].to_numpy()[use], "d": keys["direction"].to_numpy()[use],
                                 "rpm": rpm[use]})
            for (b, d), g in part.groupby(["b", "d"], sort=False):
                values.setdefault((int(b), d), []).append(g["rpm"].to_numpy())
        pooled = {k: np.concatenate(v) for k, v in values.items()}
        count = {k: len(v) for k, v in pooled.items()}

        table = {}
        for b in range(N_BINS):
            same_context = [x for x in range(N_BINS) if _context(x) == _context(b)]
            for d in DIRECTIONS:
                bins, dirs = cls._pool(b, d, same_context, count, min_cell_s)
                if bins is None:
                    continue                                   # not enough data: abstain in this cell
                v = np.concatenate([pooled[(x, y)] for x in bins for y in dirs if (x, y) in pooled])
                lo, hi = np.quantile(v, QUANTILES)
                table[_key(b, d)] = {"lo": float(lo), "hi": float(hi), "n": int(len(v)),
                                     "own_n": int(count.get((b, d), 0)), "pooled_bins": bins,
                                     "pooled_directions": dirs}
        meta = {"version": BASELINE_VERSION, "quantiles": list(QUANTILES), "lag_s": LAG_S,
                "deadband_kmh": deadband_kmh, "min_cell_s": min_cell_s, "speed_edges": list(SPEED_EDGES),
                "n_frames": len(frames), "n_seconds": int(sum(count.values()))}
        return cls(table, meta)

    @staticmethod
    def _pool(b, d, same_context, count, min_cell_s):
        """Grow the speed window around bin b, both sides at once, inside one context; then all directions."""
        for dirs in ([d], list(DIRECTIONS)):
            for radius in range(N_BINS):
                bins = [x for x in same_context if abs(x - b) <= radius]
                if sum(count.get((x, y), 0) for x in bins for y in dirs) >= min_cell_s:
                    return bins, dirs
                if len(bins) == len(same_context):
                    break
        return None, None

    def predict(self, df: pd.DataFrame, deadband_kmh: float | None = None) -> pd.DataFrame:
        """Columns lo and hi per second; NaN where the baseline abstains."""
        keys = cell_keys(df, self.meta.get("deadband_kmh", 0.0) if deadband_kmh is None else deadband_kmh)
        key = keys["bin"].astype(str) + "|" + keys["direction"].astype(str)     # '-1|…' and '…|None' never match
        lo = key.map({k: c["lo"] for k, c in self.table.items()}).astype(float)
        hi = key.map({k: c["hi"] for k, c in self.table.items()}).astype(float)
        return pd.DataFrame({"lo": lo.to_numpy(), "hi": hi.to_numpy()}, index=df.index)

    def to_dict(self) -> dict:
        return {"meta": self.meta, "table": self.table}

    @classmethod
    def from_dict(cls, data: dict) -> ContextQuantileBaseline:
        return cls(data["table"], data.get("meta"))
