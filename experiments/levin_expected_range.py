"""Expected-range RPM on LEVIN cars no model has seen (owner decision 2026-12-02: use the 30-car data).

The T12 candidates are loaded exactly as trained on 28 November (data/processed/expected_range_qr_*.pkl, VED
train split); the T11 baseline is refitted on the same VED train trips. Nothing here is tuned on LEVIN.
Columns read: timeStamp, tripID, rpm, speed (OBD km/h). GPS, accelerometer and the battery column are not read.
Licence: LEVIN data CC BY-NC-SA per the publisher (non-commercial, graduation project).

    .venv/Scripts/python.exe experiments/levin_expected_range.py
Output: data/processed/levin_expected_range.json
"""
from __future__ import annotations

import hashlib
import io
import json
import pickle
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from common import PROCESSED
from measure_context_baseline import SPLIT, _clean, frames_by_car

from evaluation.context_baseline import ContextQuantileBaseline
from evaluation.expected_range_metrics import car_stats, sample_size, second_table, summarise

ROOT = Path(__file__).resolve().parents[1]
LEVIN = ROOT / "data/raw/levin_opendata/Open_OBD_Data.zip"
VARIANTS = ("speed_only", "trip_history")


def levin_frames() -> dict[str, list[pd.DataFrame]]:
    """Per device, one frame per trip: t_s from the trip's first timestamp, rpm, speed_kmh; time-sorted, one
    row per second. Missing values stay missing."""
    out: dict[str, list[pd.DataFrame]] = {}
    with zipfile.ZipFile(LEVIN) as z:
        for name in sorted(z.namelist()):
            if not name.endswith(".csv"):
                continue
            with z.open(name) as f:
                df = pd.read_csv(io.TextIOWrapper(f, encoding="utf-8"), usecols=["timeStamp", "tripID", "rpm", "speed"])
            df["timeStamp"] = pd.to_datetime(df["timeStamp"], errors="coerce")
            df = df.dropna(subset=["timeStamp"])
            for _, trip in df.groupby("tripID"):
                trip = trip.sort_values("timeStamp").drop_duplicates("timeStamp")
                t = (trip["timeStamp"] - trip["timeStamp"].iloc[0]).dt.total_seconds().to_numpy()
                frame = pd.DataFrame({"t_s": t, "rpm": pd.to_numeric(trip["rpm"], errors="coerce").to_numpy(),
                                      "speed_kmh": pd.to_numeric(trip["speed"], errors="coerce").to_numpy()})
                if len(frame) >= 60:
                    out.setdefault(f"levin_{name[:-4]}", []).append(frame)
    return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    cars = levin_frames()
    split = json.loads(SPLIT.read_text(encoding="utf-8"))
    train = [f for fs in frames_by_car(split["kept_trips"]["train"]).values() for f in fs]
    systems = {"baseline": ContextQuantileBaseline.fit(train)}
    for v in VARIANTS:
        with (PROCESSED / f"expected_range_qr_{v}.pkl").open("rb") as f:
            systems[v] = pickle.load(f)
    stats = {name: {car: car_stats([second_table(fr, m.predict(fr)) for fr in frames])
                    for car, frames in cars.items()} for name, m in systems.items()}
    summary = {name: summarise(s) for name, s in stats.items()}
    report = {
        "set": "LEVIN (YunSolutions levin-openData v1.1), cars unseen by every model",
        "archive_sha256": hashlib.sha256(LEVIN.read_bytes()).hexdigest(),
        "cars_with_trips": len(cars), "trips": sum(len(v) for v in cars.values()),
        "trained_on": "VED train split (multicar_split.json); candidates loaded from 28 Nov pickles, not refitted",
        "sample_size": sample_size(stats["baseline"]),
        "summary": summary,
        "false_alarms_per_hour": {n: {c: summary[n][c]["false_alarms_per_hour"] for c in ("all", "stationary", "moving")}
                                  for n in systems},
        "status": "held-out test on unseen cars under the draft protocol expected-range-rpm-v1; the owner chose "
                  "LEVIN as the graduation final test (2026-12-02). Not an approval: research models stay out of "
                  "the verdict until the acceptance record says otherwise.",
    }
    out = PROCESSED / "levin_expected_range.json"
    out.write_text(json.dumps(_clean(report), ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(_clean({k: report[k] for k in ("cars_with_trips", "trips", "sample_size",
                                                     "false_alarms_per_hour")}), indent=1))


if __name__ == "__main__":
    main()
