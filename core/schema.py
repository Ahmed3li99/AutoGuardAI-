"""Canonical vehicle telemetry schema.

Every data source (recorded file, synthetic demo, future OBD adapter) is
normalized into a pandas DataFrame whose columns are a subset of
``CANONICAL_FIELDS`` plus the time column ``t_s``. Missing signals are
*absent columns* (or NaN), never zeros.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any

import pandas as pd


class DataOrigin(str, Enum):
    RECORDED = "recorded"          # real measurement from a recorded file
    SYNTHETIC = "synthetic"        # generated demo data - never a real car
    LIVE_OBD = "live_obd"          # future: read from a physical adapter

    @property
    def label(self) -> str:
        return {
            DataOrigin.RECORDED: "Recorded Replay",
            DataOrigin.SYNTHETIC: "Synthetic Demo",
            DataOrigin.LIVE_OBD: "Live OBD-II",
        }[self]


class TimeBasis(str, Enum):
    ABSOLUTE = "absolute"                    # true wall-clock timestamps in the source
    RELATIVE_RECORDED = "relative_recorded"  # recorded elapsed time (e.g. engine run time)
    SYNTHETIC_CLOCK = "synthetic_clock"      # NO time in source: fixed playback interval

    @property
    def label(self) -> str:
        return {
            TimeBasis.ABSOLUTE: "Recorded timestamps",
            TimeBasis.RELATIVE_RECORDED: "Recorded relative time",
            TimeBasis.SYNTHETIC_CLOCK: "Synthetic playback clock (no time in source)",
        }[self]


@dataclass(frozen=True)
class FieldSpec:
    name: str
    unit: str
    description: str
    # Physically possible range for a standard OBD-II PID / sensor. Values
    # outside are flagged as invalid by validation (not silently clipped).
    valid_min: float | None = None
    valid_max: float | None = None
    numeric: bool = True


# Ranges follow the encodable range of the corresponding SAE J1979 Mode 01 PID
# where one exists (e.g. ECT: A-40 => -40..215 C) so that only impossible
# values are flagged; plausibility warnings live in the rules baseline.
CANONICAL_FIELDS: dict[str, FieldSpec] = {f.name: f for f in [
    FieldSpec("rpm", "rpm", "Engine speed", 0, 16383.75),
    FieldSpec("speed_kmh", "km/h", "Vehicle speed", 0, 255),
    FieldSpec("coolant_temp_c", "°C", "Engine coolant temperature", -40, 215),
    FieldSpec("engine_load_pct", "%", "Calculated engine load", 0, 100),
    FieldSpec("intake_air_temp_c", "°C", "Intake air temperature", -40, 215),
    FieldSpec("ambient_air_temp_c", "°C", "Ambient air temperature", -40, 215),
    FieldSpec("control_module_voltage", "V", "Control module voltage (PID 0x42) - what the ECU sees; "
              "not a direct battery measurement", 0, 65.535),
    FieldSpec("scan_tool_voltage", "V", "Supply voltage measured by the scan tool at its OBD input "
              "(e.g. ELM327 ATRV) - not PID 0x42, not a battery-terminal measurement", 0, 65.535),
    FieldSpec("throttle_pct", "%", "Throttle position", 0, 100),
    FieldSpec("manifold_pressure_kpa", "kPa", "Intake manifold absolute pressure", 0, 255),
    FieldSpec("baro_pressure_kpa", "kPa", "Barometric pressure", 0, 255),
    FieldSpec("mass_air_flow_g_per_s", "g/s", "Mass air flow", 0, 655.35),
    FieldSpec("fuel_level_pct", "%", "Fuel tank level input", 0, 100),
    FieldSpec("fuel_rail_pressure_kpa", "kPa", "Fuel rail pressure", 0, 655350),
    FieldSpec("timing_advance_deg", "°", "Timing advance", -64, 63.5),
    FieldSpec("short_fuel_trim_pct", "%", "Short term fuel trim bank 1", -100, 99.2),
    FieldSpec("long_fuel_trim_pct", "%", "Long term fuel trim bank 1", -100, 99.2),
    FieldSpec("catalyst_temp_c", "°C", "Catalyst temperature B1S1", -40, 6513.5),
    FieldSpec("latitude", "deg", "Latitude", -90, 90),
    FieldSpec("longitude", "deg", "Longitude", -180, 180),
    FieldSpec("dtc_codes", "", "Diagnostic trouble codes (as reported)", numeric=False),
]}

NUMERIC_FIELDS = [k for k, v in CANONICAL_FIELDS.items() if v.numeric]

# Canonical names that were renamed. The single owner of the translation (docs/decisions/0003-...):
# every reader of stored or exported data passes old names through ``canonical_name``.
LEGACY_FIELD_NAMES = {"battery_voltage": "control_module_voltage"}

# Source headers whose voltage is measured by the scan tool, not read from PID 0x42 (REV-008).
# Sessions saved before the fix stored them as control_module_voltage; readers move them back.
SCAN_TOOL_VOLTAGE_HEADERS = {"Input voltage read by the scan tool (V)"}
LEGACY_VOLTAGE_NOTE = ("Voltage column 'battery_voltage' from a file exported before 2026-11-27: read as "
                       "control-module voltage (PID 0x42), but the file does not record where it was measured.")


# Analyses computed with the corrected voltage attribution carry this mark in their config. A saved
# analysis without it, on a session whose import mis-filed a scan-tool voltage, is held back (REV-008).
SIGNAL_ATTRIBUTION = "voltage-attribution-v2"
STALE_VOLTAGE_REASON = ("This saved analysis was computed before 2026-11-27, when the scan-tool voltage of this "
                        "file was read as control-module voltage. Its voltage results are held back; "
                        "re-analyse the trip to update them (REV-008).")


def legacy_scan_tool_sources(column_map: dict) -> list[str]:
    """Source headers of a scan-tool voltage that an older import stored as control_module_voltage,
    or as battery_voltage before T6 (raw stored metadata keeps the name of its schema version)."""
    return [src for src, dst in (column_map or {}).items()
            if canonical_name(dst) == "control_module_voltage" and src.strip() in SCAN_TOOL_VOLTAGE_HEADERS]


def reattribute_scan_tool_voltage(df, meta) -> bool:
    """Move a scan-tool voltage that an older import stored as control_module_voltage back to
    scan_tool_voltage, using the session's recorded source header. Returns True when it moved."""
    sources = legacy_scan_tool_sources(meta.column_map)
    if not sources or "control_module_voltage" not in df or "scan_tool_voltage" in df:
        return False
    df.columns = ["scan_tool_voltage" if c == "control_module_voltage" else c for c in df.columns]   # same frame
    for src in sources:
        meta.column_map[src] = "scan_tool_voltage"
    if "control_module_voltage" in meta.unit_conversions:
        meta.unit_conversions["scan_tool_voltage"] = meta.unit_conversions.pop("control_module_voltage")
    meta.notes.append("Voltage from the scan tool input was stored as control-module voltage by an older "
                      "import; it is shown as scan-tool voltage and not used as PID 0x42 (REV-008). "
                      "Analyses saved before this correction may have used it.")
    return True


def canonical_name(name: str) -> str:
    """Current canonical name for a field or a derived key such as '<field>__expected'."""
    for old, new in LEGACY_FIELD_NAMES.items():
        if name == old or name.startswith(old + "__"):
            return new + name[len(old):]
    return name

# Signals shown first on the dashboard (only if present in the data).
PRIMARY_SIGNALS = ["rpm", "speed_kmh", "coolant_temp_c", "engine_load_pct",
                   "throttle_pct", "control_module_voltage", "intake_air_temp_c",
                   "manifold_pressure_kpa"]

TIME_COL = "t_s"   # seconds; meaning defined by SessionMetadata.time_basis

# Marks a session built from an open OBD connection while it is still reading (never saved as such): the
# mechanic is told these are live readings so far, not a past recording (owner's request, 4 Dec 2026).
LIVE_SNAPSHOT_NOTE = "Live snapshot of an open connection: the readings so far, not saved."


@dataclass
class SessionMetadata:
    source_name: str                  # file name or "synthetic:<scenario>"
    origin: DataOrigin
    time_basis: TimeBasis
    dataset_id: str | None = None     # e.g. "toyota_carobd" if recognized
    mapping_id: str | None = None
    source_sha256: str | None = None
    # Provenance identifiers ONLY if genuinely present in the source.
    vehicle_id: str | None = None
    trip_id: str | None = None
    start_timestamp: str | None = None  # ISO8601, only for ABSOLUTE basis
    playback_interval_s: float | None = None  # only for SYNTHETIC_CLOCK
    column_map: dict[str, str] = field(default_factory=dict)   # source -> canonical
    unit_conversions: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    # Only for synthetic demo data: the faults this program injected (ground truth of the demo).
    injected_events: list[dict] = field(default_factory=list)
    # Optional for historical sessions. A stored snapshot is evidence from its scan time.
    diagnostic_scan: dict | None = None
    # Per-reading coverage record (T8, core/coverage.py). None for sessions saved before T8.
    coverage: dict | None = None
    # T8b: distance counters and non-standard readings read once at a live connection, each with its status,
    # value, unit, answering module and time. None for file sessions and sessions saved before T8b.
    vehicle_counters: dict | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["origin"] = self.origin.value
        d["time_basis"] = self.time_basis.value
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "SessionMetadata":
        d = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}   # tolerate older/newer rows
        d["origin"] = DataOrigin(d["origin"])
        d["time_basis"] = TimeBasis(d["time_basis"])
        if d.get("column_map"):
            d["column_map"] = {src: canonical_name(dst) for src, dst in d["column_map"].items()}
        if d.get("unit_conversions"):
            d["unit_conversions"] = {canonical_name(k): v for k, v in d["unit_conversions"].items()}
        return cls(**d)


@dataclass
class NormalizedSession:
    """Normalized telemetry plus provenance. ``data`` is sorted by ``t_s``."""
    data: pd.DataFrame
    meta: SessionMetadata

    @property
    def signals(self) -> list[str]:
        return [c for c in self.data.columns
                if c in CANONICAL_FIELDS and c != "dtc_codes"
                and self.data[c].notna().any()]

    @property
    def duration_s(self) -> float:
        if self.data.empty:
            return 0.0
        return float(self.data[TIME_COL].iloc[-1] - self.data[TIME_COL].iloc[0])
