"""Read-only live OBD-II session for the AutoGuard MCP server (development aid, not part of the app).

It wraps ``core.data_sources.obd_optional.OBDDataSource`` so it inherits the same safety scope:
Mode 01 PIDs in ``READ_ONLY_PIDS``, Mode 01 STATUS, Mode 03/07 DTC reads and Mode 09 VIN.
There is no code path for clearing codes, actuator tests, programming or raw CAN.

Privacy (AGENTS.md rule 9): the full VIN and the recorded rows stay on this PC. Tool results carry
only the VIN's first three characters (manufacturer code), live values of one snapshot, and
summaries of a recording. Recordings are written under ``user_data_dir()/live_recordings``.

This module has no MCP dependency so it can be tested with the simulated adapter.
"""
from __future__ import annotations

import datetime as dt
import json
import time
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

from core.data_sources.base import DataSourceError
from core.data_sources.files import OBD_RECORDER, sha256_file
from core.data_sources.obd_optional import READ_ONLY_PIDS, OBDDataSource, load_obd_module
from core.paths import user_data_dir
from core.schema import DataOrigin

MAX_RECORD_S = 600          # longer trips belong in the app (Home -> Connect to the car)
MIN_INTERVAL_S = 0.5
UNITS = {field: unit for field, unit in READ_ONLY_PIDS.values()}


def mask_vin(vin: str | None) -> dict:
    """Never return the full VIN. The first three characters identify the manufacturer only."""
    if not vin:
        return {"present": False}
    vin = vin.strip()
    return {"present": True, "length": len(vin), "manufacturer_code": vin[:3]}


class LiveObdService:
    def __init__(self, obd_module: ModuleType | None = None, *, clock: Callable[[], float] = time.time,
                 sleep: Callable[[float], None] = time.sleep, out_dir: Path | None = None):
        self._module = obd_module
        self._clock = clock
        self._sleep = sleep
        self._out_dir = out_dir
        self._source: OBDDataSource | None = None
        self._identity: dict = {}

    # ---- helpers -------------------------------------------------------
    def _new_source(self, port: str | None, simulated: bool) -> OBDDataSource:
        if simulated:
            from core.data_sources.obd_simulator import simulated_obd_module
            module = simulated_obd_module(clock=self._clock)
        else:
            module = self._module if self._module is not None else load_obd_module()
        return OBDDataSource(port, enabled=True, obd_module=module, clock=self._clock, simulated=simulated)

    def _require(self) -> OBDDataSource:
        if self._source is None or not self._source.is_connected:
            raise DataSourceError("Not connected. Call obd_connect first.")
        return self._source

    def _recordings_dir(self) -> Path:
        d = self._out_dir or (user_data_dir() / "live_recordings")
        d.mkdir(parents=True, exist_ok=True)
        return d

    # ---- tools ---------------------------------------------------------
    def status(self) -> dict:
        module = self._module if self._module is not None else load_obd_module()
        info = {
            "python_obd_installed": module is not None,
            "connected": bool(self._source and self._source.is_connected),
            "simulated": bool(self._source and self._source.simulated),
            "serial_ports_with_adapter": [],
            "notes": ["Wi-Fi ELM327 adapters are not supported (serial path only).",
                      "Close the app's live screen first: only one program can hold the COM port."],
        }
        if module is not None:
            try:
                info["serial_ports_with_adapter"] = [str(p) for p in module.scan_serial()]
            except Exception as e:  # noqa: BLE001 - serial enumeration errors vary by driver
                info["scan_error"] = f"{type(e).__name__}: {e}"
        return info

    def connect(self, port: str | None = None, simulated: bool = False) -> dict:
        self.disconnect()
        source = self._new_source(port, simulated)
        source.open()                     # raises DataSourceError with an actionable message
        self._source = source
        self._identity = source.identify()
        return {
            "connected": True,
            "simulated": simulated,
            "port": self._identity.get("port"),
            "protocol": self._identity.get("protocol"),
            "vin": mask_vin(self._identity.get("vin")),
            "supported_signals": source.supported_signals(),
            "unsupported_pids": list(source.unsupported),
            "errors": list(source.errors),
        }

    def snapshot(self) -> dict:
        source = self._require()
        reading = source.poll_once()
        source.recorded.clear()           # a snapshot is not part of any recording
        return {
            "values": {k: {"value": round(v, 3), "unit": UNITS.get(k)} for k, v in reading.values.items()},
            "missing_this_poll": [s for s in source.supported_signals() if s not in reading.values],
            "origin": "simulated" if source.simulated else "live_obd",
            "errors": source.errors[-5:],
        }

    def read_dtcs(self) -> dict:
        source = self._require()
        source.read_dtcs()
        return dict(source.diagnostic_scan or {})

    def record(self, seconds: float, interval_s: float = 1.0, label: str = "") -> dict:
        source = self._require()
        seconds = float(seconds)
        if not 1 <= seconds <= MAX_RECORD_S:
            raise DataSourceError(f"seconds must be between 1 and {MAX_RECORD_S}; use the app for longer trips.")
        interval_s = max(float(interval_s), MIN_INTERVAL_S)
        source.recorded.clear()
        source.read_dtcs()                # rule 4: keep the scan with the session
        started = self._clock()
        while self._clock() - started < seconds:
            t0 = self._clock()
            try:
                source.poll_once()
            except DataSourceError as e:
                source.errors.append(f"poll: {e}")
                break
            self._sleep(max(0.0, interval_s - (self._clock() - t0)))
        session = source.read_session()
        stamp = dt.datetime.fromtimestamp(started).astimezone().strftime("%Y%m%d-%H%M%S")
        safe = "".join(c for c in label if c.isalnum() or c in "-_")[:40]
        base = self._recordings_dir() / f"obd-{stamp}{'-' + safe if safe else ''}"
        csv_path, meta_path = base.with_suffix(".csv"), base.with_suffix(".json")
        table = session.data
        if source.simulated:          # the CSV alone must still say it is not a real car (REV-010)
            table = table.assign(data_origin=DataOrigin.SYNTHETIC.value)
        table.to_csv(csv_path, index=False)
        meta = session.meta.to_dict()
        meta.update({"recorded_by": OBD_RECORDER, "label": label, "identity": self._identity,
                     "interval_s": interval_s, "errors": list(source.errors),
                     # The app links this sidecar to the CSV only when the fingerprint matches (REV-010).
                     "recording": {"csv_file": csv_path.name, "csv_sha256": sha256_file(csv_path)}})
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        data = session.data
        coverage = {c: round(float(data[c].notna().mean()), 3) for c in data.columns if c != "t_s"}
        source.recorded.clear()
        scan = meta.get("diagnostic_scan") or {}
        return {
            "csv": str(csv_path),
            "metadata": str(meta_path),
            "rows": len(data),
            "duration_s": round(float(data["t_s"].iloc[-1] - data["t_s"].iloc[0]), 1) if len(data) > 1 else 0.0,
            "signal_coverage": coverage,
            "dtc_scan": {"status": scan.get("status"), "codes": scan.get("codes", []),
                         "pending": scan.get("pending"), "mil": scan.get("mil"),
                         "scanned_at": scan.get("scanned_at"), "source": scan.get("source")},
            "origin": meta["origin"],
            "errors": list(source.errors)[-5:],
            "next_step": ("Open the CSV in the app (Home -> open a file) to analyse it. Keep the JSON next to "
                          "it with the same name: the app restores the code scan and MIL only from a matching "
                          "JSON."),
        }

    def disconnect(self) -> dict:
        was = self._source is not None
        if self._source is not None:
            self._source.close()
        self._source = None
        self._identity = {}
        return {"disconnected": was}
