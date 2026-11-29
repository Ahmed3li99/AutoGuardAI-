"""Asynchronous OBD logs: one reading per line, each signal on its own clock.

Built for the FAU Florida logs (datasets/catalog.json, id fau_obd, develop_check only; T5 handoff in
docs/DATA_CATALOG_AR.md). A line is {"@ts": ISO time, "@t": "obd.<signal>", "value": x, "unit": u}.
Each file is read on its own and never joined to another (no time link between files is assumed).
The 1 Hz grid is the app's own `resample_1hz` and the context is the app's own `context_per_second`,
so the check measures what the analysis would see. For every second it also keeps the time of the
reading the grid took for speed and RPM, because the grid hides how old a carried value is.
Only *_obd.jsonl lines are read; GPS files are never opened by this module.
"""
from __future__ import annotations

import json
import math
from datetime import datetime

import numpy as np
import pandas as pd

from core.analytics.context import STATIONARY_RUNNING, context_intervals, context_per_second
from core.preprocessing.resample import resample_1hz
from core.schema import TIME_COL

# source tag -> (field, the unit the source must state). A reading in another unit is dropped and counted.
SIGNALS = {
    "obd.rpm": ("rpm", "revolutions_per_minute"),
    "obd.speed": ("speed_kmh", "kph"),
    "obd.fuel_level": ("fuel_level_pct", "percent"),
    "obd.accelerator_pos_d": ("accelerator_d_pct", "percent"),
    "obd.throttle_pos": ("throttle_pct", "percent"),
    "obd.engine_load": ("engine_load_pct", "percent"),
    "obd.ambiant_air_temp": ("ambient_air_temp_c", "degC"),   # the source's spelling
}
COUNTED_ONLY = ("obd.accelerator_pos_e",)   # counted, not analysed: pedal D is the one used
FFILL_LIMIT_S = 3              # the app's default in resample_1hz
PEDAL_PRESSED_PTS = 5.0        # pedal D above its resting level by at least this many points = pressed
LAUNCH_WINDOW_S = 3            # a stationary second followed by speed > 0 within this many seconds
MIN_VALID_S = (30, 60)         # interval lengths counted as usable periods
SPARSE_GAP_S = 60.0            # an RPM gap this long: the logger was polling other tags


def read_readings(lines) -> tuple[pd.DataFrame, dict]:
    """Parse JSONL lines into readings (t, field, value), sorted by time (stable). Returns the frame and
    counts of what was dropped or odd: bad lines, wrong units, unknown tags, time steps that are not
    positive in file order, and readings of the counted-only tags."""
    rows, stats = [], {"lines": 0, "bad_lines": 0, "unit_mismatch": 0, "unknown_tags": 0,
                       "nonpositive_steps": 0, "counted_only": dict.fromkeys(COUNTED_ONLY, 0)}
    last_t = None
    for line in lines:
        if isinstance(line, bytes):
            line = line.decode("utf-8", "replace")
        if not line.strip():
            continue
        stats["lines"] += 1
        try:
            r = json.loads(line)
            t = datetime.fromisoformat(r["@ts"]).timestamp()
            tag = r.get("@t")
        except (ValueError, KeyError, TypeError):
            stats["bad_lines"] += 1
            continue
        if last_t is not None and t <= last_t:
            stats["nonpositive_steps"] += 1
        last_t = t
        if tag in stats["counted_only"]:
            stats["counted_only"][tag] += 1
            continue
        if tag not in SIGNALS:
            stats["unknown_tags"] += 1
            continue
        field, unit = SIGNALS[tag]
        if r.get("unit") != unit:
            stats["unit_mismatch"] += 1
            continue
        try:
            value = float(r["value"])
        except (KeyError, TypeError, ValueError):
            stats["bad_lines"] += 1
            continue
        if math.isfinite(value):
            rows.append((t, field, value))
    frame = pd.DataFrame(rows, columns=["t", "field", "value"])
    return frame.sort_values("t", kind="stable", ignore_index=True), stats


def wide_frame(readings: pd.DataFrame) -> pd.DataFrame:
    """One row per reading, t_s from the file's first reading, one column per field (NaN elsewhere):
    the shape a converted file would have when imported."""
    fields = sorted({f for f, _ in SIGNALS.values()})
    if readings.empty:
        return pd.DataFrame(columns=[TIME_COL, *fields])
    t0 = float(readings["t"].iloc[0])
    out = pd.DataFrame({TIME_COL: readings["t"].to_numpy() - t0})
    for f in fields:
        out[f] = np.where(readings["field"].to_numpy() == f, readings["value"].to_numpy(), np.nan)
    return out


def source_times(times: np.ndarray, seconds: np.ndarray, ffill_limit_s: int = FFILL_LIMIT_S) -> np.ndarray:
    """For each grid second k, the time of the reading resample_1hz put there: the last reading before
    k + 1, kept only while its own second is at most ffill_limit_s seconds back. NaN where none."""
    times = np.sort(np.asarray(times, dtype=float))
    seconds = np.asarray(seconds, dtype=float)
    if times.size == 0:
        return np.full(seconds.shape, np.nan)
    idx = np.searchsorted(times, seconds + 1.0, side="left") - 1
    src = np.where(idx >= 0, times[np.clip(idx, 0, None)], np.nan)
    return np.where(np.floor(src) >= seconds - ffill_limit_s, src, np.nan)


def _gaps(times: np.ndarray, longer_than: float) -> dict:
    d = np.diff(np.sort(times)) if len(times) > 1 else np.array([])
    big = d[d > longer_than]
    return {"count": int(big.size), "total_s": float(big.sum()), "median_interval_s":
            float(np.median(d)) if d.size else None}


def check_file(lines) -> dict:
    """Every measure of one file. The file is resampled on its own."""
    readings, stats = read_readings(lines)
    out = {"stats": stats, "readings": {f: int((readings["field"] == f).sum()) for f, _ in SIGNALS.values()}}
    if readings.empty:
        return out | {"usable": False}
    out["start"], out["end"] = float(readings["t"].iloc[0]), float(readings["t"].iloc[-1])   # epoch s
    out["span_s"] = out["end"] - out["start"]
    wide = wide_frame(readings)
    t0 = float(readings["t"].iloc[0])
    times = {f: readings.loc[readings["field"] == f, "t"].to_numpy() - t0 for f, _ in SIGNALS.values()}
    out["gaps"] = {f: _gaps(times[f], 5.0) for f in ("rpm", "speed_kmh", "fuel_level_pct")}
    out["sparse_rpm"] = _gaps(times["rpm"], SPARSE_GAP_S)   # the logger's once-a-minute mode
    if not len(times["rpm"]) or not len(times["speed_kmh"]):
        return out | {"usable": False}
    grid, _info = resample_1hz(wide, [c for c in wide.columns if c != TIME_COL])
    k = grid[TIME_COL].to_numpy()
    ctx = context_per_second(grid)
    out["usable"] = True
    out["seconds"] = len(grid)
    out["context_seconds"] = {str(c): int(n) for c, n in ctx["context"].value_counts().items()}
    out["unknown_reasons"] = {str(r): int(n) for r, n in ctx.loc[ctx["context"] == "unknown", "reason"]
                              .value_counts().items()}

    # speed and RPM taken in the same second, and how far apart in time their readings are
    t_speed, t_rpm = source_times(times["speed_kmh"], k), source_times(times["rpm"], k)
    both = ~np.isnan(t_speed) & ~np.isnan(t_rpm)
    skew = np.abs(t_speed - t_rpm)[both]
    out["sync"] = {"seconds_with_both": int(both.sum()), "skew_s": [float(x) for x in skew]}

    # stationary seconds with the pedal pressed
    pedal = grid["accelerator_d_pct"].to_numpy()
    rest = float(np.nanpercentile(pedal, 5)) if np.isfinite(pedal).any() else np.nan
    pressed = (pedal - rest) >= PEDAL_PRESSED_PTS
    c = ctx["context"].to_numpy()
    speed = grid["speed_kmh"].to_numpy()
    moving_soon = np.zeros(len(grid), dtype=bool)
    for s in range(1, LAUNCH_WINDOW_S + 1):
        moving_soon[:-s] |= np.nan_to_num(speed[s:], nan=0.0) > 0
    stale_speed = both & ((t_rpm - t_speed) > 1.0)          # RPM read more than 1 s after the speed used
    stationary = np.isin(c, STATIONARY_RUNNING)
    out["pedal"] = {"resting_pct": None if np.isnan(rest) else rest,
                    "seconds_with_pedal": int(np.isfinite(pedal).sum())}
    for name in STATIONARY_RUNNING:
        here = c == name
        out["pedal"][name] = {"seconds": int(here.sum()), "pressed": int((here & pressed).sum()),
                              "pressed_then_moving": int((here & pressed & moving_soon).sum()),
                              "pressed_speed_stale": int((here & pressed & stale_speed).sum()),
                              "released": int((here & ~pressed & np.isfinite(pedal)).sum())}
    out["pedal"]["stationary_before_moving"] = int((stationary & np.r_[c[1:] == "moving", False]).sum())
    out["pedal"]["stationary_before_moving_speed_stale"] = int(
        (stationary & np.r_[c[1:] == "moving", False] & stale_speed).sum())

    # fuel level: how often it is read and how much of the grid it covers after the app's fill
    fuel = grid["fuel_level_pct"].to_numpy()
    f_vals = readings.loc[readings["field"] == "fuel_level_pct", "value"].to_numpy()
    out["fuel"] = {"readings": int(f_vals.size), "seconds_covered": int(np.isfinite(fuel).sum()),
                   "min": float(f_vals.min()) if f_vals.size else None,
                   "max": float(f_vals.max()) if f_vals.size else None,
                   "largest_step": float(np.abs(np.diff(f_vals)).max()) if f_vals.size > 1 else None}

    # usable periods: consecutive seconds with one known context
    ivs = [iv for iv in context_intervals(grid) if iv["context"] != "unknown"]
    out["intervals"] = {str(m): {"count": sum(iv["n_seconds"] >= m for iv in ivs),
                                 "seconds": sum(iv["n_seconds"] for iv in ivs if iv["n_seconds"] >= m)}
                        for m in MIN_VALID_S}
    out["intervals_by_context"] = {
        name: {str(m): sum(iv["n_seconds"] >= m for iv in ivs if iv["context"] == name) for m in MIN_VALID_S}
        for name in ("engine_off", *STATIONARY_RUNNING, "moving")}
    return out
