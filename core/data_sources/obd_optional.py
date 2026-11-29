"""OPTIONAL, READ-ONLY OBD-II source (python-OBD + ELM327-type adapter).

STATUS: NOT TESTED ON A REAL VEHICLE. Only mocked unit tests exist
(tests/test_obd_optional.py). Disabled unless the feature flag is on
(env AUTOGUARD_ENABLE_OBD=1 or Settings > Hardware). Requires the optional
dependency in requirements-obd-optional.txt.

Safety scope: telemetry polling uses only the Mode 01 PIDs in ``READ_ONLY_PIDS``.
Explicit reads also use Mode 01 STATUS, Mode 03 GET_DTC, Mode 07 GET_CURRENT_DTC and Mode 09 VIN.
The class has no code path for clearing DTCs, actuator tests, ECU programming
or raw CAN transmission.
"""
from __future__ import annotations

import datetime as dt
import os
import time
from copy import deepcopy
from types import ModuleType
from typing import Callable

import pandas as pd

from core.coverage import live_coverage
from core.data_sources.base import DataSourceError, Reading, SourceCapabilities, VehicleDataSource
from core.schema import TIME_COL, DataOrigin, NormalizedSession, SessionMetadata, TimeBasis

# python-OBD command name -> (canonical field, pint unit string for .to())
READ_ONLY_PIDS: dict[str, tuple[str, str]] = {
    "RPM": ("rpm", "rpm"),
    "SPEED": ("speed_kmh", "kph"),
    "COOLANT_TEMP": ("coolant_temp_c", "degC"),
    "ENGINE_LOAD": ("engine_load_pct", "percent"),
    "THROTTLE_POS": ("throttle_pct", "percent"),
    "INTAKE_TEMP": ("intake_air_temp_c", "degC"),
    "INTAKE_PRESSURE": ("manifold_pressure_kpa", "kilopascal"),
    "MAF": ("mass_air_flow_g_per_s", "gps"),
    "FUEL_LEVEL": ("fuel_level_pct", "percent"),
    "CONTROL_MODULE_VOLTAGE": ("control_module_voltage", "volt"),
    "BAROMETRIC_PRESSURE": ("baro_pressure_kpa", "kilopascal"),
    "AMBIANT_AIR_TEMP": ("ambient_air_temp_c", "degC"),  # python-OBD spelling
}

# T8b: distance counters, read once at connection. python-OBD command name -> counter key. Each keeps its
# own meaning: only the odometer is the car's total distance, the other two are engine-module counters.
COUNTER_PIDS: dict[str, str] = {
    "ODOMETER": "odometer_km",                                      # Mode 01 PID A6 (SAE J1979), 0.1 km/bit
    "DISTANCE_SINCE_DTC_CLEAR": "distance_since_codes_cleared_km",  # Mode 01 PID 31
    "DISTANCE_W_MIL": "distance_with_mil_on_km",                    # Mode 01 PID 21
}
# Not Mode 01 PIDs: they differ by maker and need that maker's reference (like manufacturer codes, T14).
NOT_STANDARD_READINGS = ("engine_oil_level", "engine_oil_life")


# Mode 01 request, data bytes and km per bit of each counter (SAE J1979). Sent as commands WITHOUT a fixed size:
# python-OBD pads a short reply of a sized command with zeros, so a cut answer read as a real 0 km (REV-031).
COUNTER_REQUESTS: dict[str, tuple[bytes, int, float]] = {
    "ODOMETER": (b"01A6", 4, 0.1),
    "DISTANCE_SINCE_DTC_CLEAR": (b"0131", 2, 1.0),
    "DISTANCE_W_MIL": (b"0121", 2, 1.0),
}


def distance_decoder(n_bytes: int, km_per_bit: float):
    """Decoder for a counter of ``n_bytes`` after the mode and PID bytes. A shorter reply decodes to None:
    unknown, never padded to zero."""
    def decode(messages):
        from obd import Unit
        data = bytes(messages[0].data)
        if len(data) < 2 + n_bytes:
            return None
        return int.from_bytes(data[2:2 + n_bytes], "big") * km_per_bit * Unit.km
    return decode


decode_odometer = distance_decoder(4, 0.1)     # PID A6: python-OBD 0.7.3 has no command for it


def _decode_pid_map(messages):
    """The A1-C0 support map over every module that answered: a PID is supported when any complete map has
    its bit, so the verdict does not depend on which module answers first (REV-033). None when no map holds
    its four data bytes (REV-032)."""
    from obd.decoders import pid
    maps = [pid([m]) for m in messages if len(m.data) >= 6]
    if not maps:
        return None
    # A cut map from another module could have confirmed a PID: kept so a denial is not taken as proof.
    return {"bits": [any(bits[i] for bits in maps) for i in range(32)],
            "cut": any(len(m.data) < 6 for m in messages)}


def _per_module(decoder):
    """Decode each answering module's message on its own: [(ecu, value or None)]."""
    def decode(messages):
        return [(m.ecu, decoder([m])) for m in messages]
    return decode


def _reply_state(r) -> str:
    """'no_reply' when nothing answered, 'incomplete' when an answer was too short to decode, else 'ok'."""
    if r is None or not (getattr(r, "messages", None) or r.value is not None):
        return "no_reply"
    return "incomplete" if r.value is None else "ok"


FEATURE_FLAG_ENV = "AUTOGUARD_ENABLE_OBD"


def obd_feature_enabled(settings_flag: bool = False) -> bool:
    return settings_flag or os.environ.get(FEATURE_FLAG_ENV) == "1"


def load_obd_module() -> ModuleType | None:
    try:
        import obd  # type: ignore
        return obd
    except ImportError:
        return None


class OBDDataSource(VehicleDataSource):
    name = "Live OBD-II (experimental)"

    def __init__(self, port: str | None = None, *, enabled: bool | None = None,
                 obd_module: ModuleType | None = None, clock: Callable[[], float] = time.time,
                 max_retries: int = 2, simulated: bool = False):
        self.port = port          # None = let python-OBD auto-detect the adapter's serial port
        self.simulated = simulated
        self.enabled = obd_feature_enabled() if enabled is None else enabled
        self._obd = obd_module if obd_module is not None else load_obd_module()
        self._clock = clock
        self._max_retries = max_retries
        self._conn = None
        self._start_wall: float | None = None
        self._commands: dict[str, object] = {}
        self.unsupported: list[str] = []
        self.recorded: list[Reading] = []
        self.errors: list[str] = []
        self.diagnostic_scan: dict | None = None
        self.pid_counts: dict[str, dict[str, int]] = {}   # T8: requested/answered/empty/failed per PID
        self.vin_status = "not_run"
        self.vehicle_counters: dict | None = None

    # ---- availability -------------------------------------------------
    def availability(self) -> tuple[bool, str]:
        if not self.enabled:
            return False, "Disabled (feature flag off). Live OBD-II is a future, adapter-required feature."
        if self._obd is None:
            return False, "python-OBD not installed (pip install -r requirements-obd-optional.txt)."
        return True, "Available (NOT TESTED ON A REAL VEHICLE)."

    def list_ports(self) -> list[str]:
        ok, msg = self.availability()
        if not ok:
            raise DataSourceError(msg)
        return list(self._obd.scan_serial())

    # ---- connection ---------------------------------------------------
    @property
    def is_connected(self) -> bool:
        return self._conn is not None and bool(self._conn.is_connected())

    def open(self) -> None:
        ok, msg = self.availability()
        if not ok:
            raise DataSourceError(msg)
        last = "unknown error"
        for _ in range(self._max_retries + 1):
            try:
                conn = self._obd.OBD(self.port, fast=False)
            except Exception as e:  # serial errors vary by platform
                last = f"{type(e).__name__}: {e}"
                continue
            if conn.is_connected():
                self._conn = conn
                break
            last = f"adapter status: {conn.status()}"
            conn.close()
        if self._conn is None:
            self.errors.append(last)
            raise DataSourceError(f"Could not connect to OBD-II adapter on {self.port or 'auto'}: {last}")
        self._discover()
        if self._start_wall is None:
            # Start the session clock ONCE. A reconnect keeps it, so time never runs
            # backwards; the outage simply shows up as a gap in the recording.
            self._start_wall = self._clock()
        else:
            self.errors.append(f"Reconnected at t={self._clock() - self._start_wall:.1f} s (gap in recording).")

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            finally:
                self._conn = None

    def _discover(self) -> None:
        self._commands.clear()
        self.unsupported = []
        for name in READ_ONLY_PIDS:
            cmd = getattr(self._obd.commands, name, None)
            if cmd is not None and self._conn.supports(cmd):
                self._commands[name] = cmd
            else:
                self.unsupported.append(name)

    def supported_signals(self) -> list[str]:
        return [READ_ONLY_PIDS[n][0] for n in self._commands]

    def identify(self) -> dict:
        """Read-only identification: port, protocol and VIN (Mode 09, if the car reports it)."""
        info = {"port": None, "protocol": None, "vin": None}
        if not self.is_connected:
            return info
        for key, fn in (("port", "port_name"), ("protocol", "protocol_name")):
            try:
                info[key] = getattr(self._conn, fn)()
            except Exception:
                pass
        vin_cmd = getattr(self._obd.commands, "VIN", None)
        self.vin_status = "unsupported"
        if vin_cmd is not None:
            try:
                if self._conn.supports(vin_cmd):
                    self.vin_status = "not_reported"
                    r = self._conn.query(vin_cmd)
                    if r is not None and not r.is_null():
                        v = r.value
                        info["vin"] = v.decode(errors="ignore") if isinstance(v, (bytes, bytearray)) else str(v)
                        self.vin_status = "read"
            except Exception as e:
                self.errors.append(f"VIN: {e}")
                self.vin_status = "failed"
        return info

    def read_dtcs(self) -> list[tuple[str, str]]:
        """Read stored (Mode 03) and pending (Mode 07) DTCs plus the MIL into a session snapshot.

        Never clears codes. Descriptions come from python-obd's generic table; a code it does not
        define keeps an empty description. A module is named only when one ECU answered.
        """
        scanned_at = dt.datetime.fromtimestamp(self._clock(), dt.timezone.utc).isoformat()
        if not self.is_connected:
            stored, pending, mil = ("not_run", [], []), ("not_run", [], []), None
        else:
            stored, pending = self._query_dtcs("GET_DTC"), self._query_dtcs("GET_CURRENT_DTC")
            mil = self._read_mil()
        details = [{**d, "kind": kind} for kind, (_, _, ds) in (("stored", stored), ("pending", pending))
                   for d in ds]
        self.diagnostic_scan = {
            "status": stored[0],
            "codes": [code for code, _ in stored[1]],
            "pending": {"status": pending[0], "codes": [code for code, _ in pending[1]]},
            "details": details,
            "mil": mil,
            "scanned_at": scanned_at,
            "source": "simulated-obd-adapter" if self.simulated else f"obd:{self.port or 'auto'}",
            "definitions": "generic python-obd table; manufacturer codes need a matching reference",
        }
        return stored[1]

    def _query_dtcs(self, name: str) -> tuple[str, list[tuple[str, str]], list[dict]]:
        """(status, [(code, description)], details) for one DTC request."""
        cmd = getattr(self._obd.commands, name, None)
        try:
            if cmd is None or not self._conn.supports(cmd):
                return "unsupported", [], []
            response = self._conn.query(cmd)
        except Exception as e:
            self.errors.append(f"{name}: {e}")
            return "failed", [], []
        if response is None or response.is_null() or response.value is None:
            return "failed", [], []
        codes = [(str(code), str(description or "")) for code, description in response.value]
        module = self._responding_module(response)
        details = [{"code": code, "description": text, "definition": "generic" if text else "none",
                    "module": module} for code, text in codes]
        return "ok", codes, details

    def read_counters(self) -> dict:
        """Read each distance counter once (T8b). Every entry keeps its status; a counter the car does not
        report, a failed request and a missing reply all stay unknown (value None), never 0."""
        read_at = dt.datetime.fromtimestamp(self._clock(), dt.timezone.utc).isoformat()
        source = "simulated-obd-adapter" if self.simulated else f"obd:{self.port or 'auto'}"
        out = {}
        for name, key in COUNTER_PIDS.items():
            entry = {"status": "not_run", "value": None, "unit": "km", "module": None, "read_at": None,
                     "source": source}
            if self.is_connected:
                entry.update(self._read_counter(name), read_at=read_at)
            out[key] = entry
        for key in NOT_STANDARD_READINGS:
            out[key] = {"status": "not_standard", "value": None, "unit": None, "module": None, "read_at": None,
                        "source": source}
        self.vehicle_counters = out
        return out

    def _read_counter(self, name: str) -> dict:
        real = hasattr(self._obd, "OBDCommand")         # python-OBD itself, not the simulated adapter
        cmd = getattr(self._obd.commands, name, None)
        try:
            if real:
                support = self._odometer_support() if name == "ODOMETER" else (
                    "supported" if cmd is not None and self._conn.supports(cmd) else "unsupported")
                if support != "supported":
                    return {"status": support}
                request, n_bytes, km_per_bit = COUNTER_REQUESTS[name]
                cmd = self._obd.OBDCommand(name, name, request, 0,
                                           _per_module(distance_decoder(n_bytes, km_per_bit)), self._obd.ECU.ALL, True)
                r = self._conn.query(cmd, force=True)   # this exact-size form is not in python-OBD's table
                if _reply_state(r) != "ok":
                    return {"status": _reply_state(r)}
                return self._module_readings(r.value)
            else:
                if cmd is None or not self._conn.supports(cmd):
                    return {"status": "unsupported"}
                r = self._conn.query(cmd)
        except Exception as e:  # serial/driver errors are platform specific
            self.errors.append(f"{name}: {type(e).__name__}: {e}")
            return {"status": "failed"}
        state = _reply_state(r)
        if state != "ok":
            return {"status": state}
        v = r.value
        km = float(v.to("kilometer").magnitude) if hasattr(v, "to") else float(v)
        return {"status": "ok", "value": km, "module": self._responding_module(r)}

    def _module_readings(self, per_module) -> dict:
        """One counter from every module that answered (REV-033). Equal values are one reading, named after
        its module when only one answered; different values are all kept, each with its module, and none is
        chosen."""
        complete = [(self._module_name(ecu), float(v.to("kilometer").magnitude)) for ecu, v in per_module
                    if v is not None]
        cut = sorted(str(self._module_name(ecu)) for ecu, v in per_module if v is None)
        if not complete:
            return {"status": "incomplete"}
        if cut:                                          # a module whose answer was cut is named, not dropped
            return {**self._module_readings([(e, v) for e, v in per_module if v is not None]),
                    "incomplete_modules": cut}
        if len({round(km, 3) for _, km in complete}) > 1:
            return {"status": "conflicting", "value": None,
                    "readings": [{"module": m, "value": km} for m, km in sorted(complete, key=lambda x: str(x[0]))]}
        if len(complete) == 1:
            return {"status": "ok", "value": complete[0][1], "module": complete[0][0]}
        return {"status": "ok", "value": complete[0][1], "module": None,
                "modules": sorted(str(m) for m, _ in complete)}

    def _module_name(self, ecu) -> str | None:
        flags = getattr(self._obd, "ECU", None)
        if flags is not None and ecu == getattr(flags, "ENGINE", object()):
            return "engine"
        if flags is not None and ecu == getattr(flags, "TRANSMISSION", object()):
            return "transmission"
        return None

    def _odometer_support(self) -> str:
        """What the car's support map for PIDs A1-C0 (request 01A0) proves about A6, its sixth bit. Silence or
        a short map proves nothing, so neither becomes 'unsupported' (REV-032). A failed request raises."""
        bitmap = self._obd.OBDCommand("PIDS_A1_C0", "Supported PIDs [A1-C0]", b"01A0", 0, _decode_pid_map,
                                      self._obd.ECU.ALL, True)
        r = self._conn.query(bitmap, force=True)
        state = _reply_state(r)
        if state != "ok":
            return state
        if r.value["bits"][5]:
            return "supported"                           # a complete map confirms it
        return "incomplete" if r.value["cut"] else "unsupported"   # a cut map could have confirmed it

    def _responding_module(self, response) -> str | None:
        """Name the answering ECU only when exactly one responded (python-obd header mapping)."""
        ecus = {getattr(m, "ecu", None) for m in (getattr(response, "messages", None) or [])}
        if len(ecus) != 1:
            return None
        flags = getattr(self._obd, "ECU", None)
        ecu = ecus.pop()
        if flags is not None and ecu == getattr(flags, "ENGINE", object()):
            return "engine"
        if flags is not None and ecu == getattr(flags, "TRANSMISSION", object()):
            return "transmission"
        return None

    def _read_mil(self) -> bool | None:
        cmd = getattr(self._obd.commands, "STATUS", None)
        try:
            if cmd is not None and self._conn.supports(cmd):
                response = self._conn.query(cmd)
                if response is not None and not response.is_null():
                    mil = getattr(response.value, "MIL", None)
                    if isinstance(mil, bool):
                        return mil
        except Exception as e:
            self.errors.append(f"STATUS: {e}")
        return None

    # ---- polling ------------------------------------------------------
    def poll_once(self) -> Reading:
        if not self.is_connected:
            try:
                self.close()
                self.open()
            except DataSourceError as e:
                raise DataSourceError(f"Connection lost and reconnect failed: {e}") from e
        values: dict[str, float] = {}
        commands = list(self._commands.items())     # every supported PID, every cycle (T9)
        for name, cmd in commands:
            field, unit = READ_ONLY_PIDS[name]
            counts = self.pid_counts.setdefault(name, {"requested": 0, "answered": 0, "empty": 0, "failed": 0})
            counts["requested"] += 1
            try:
                resp = self._conn.query(cmd)
            except Exception as e:
                counts["failed"] += 1
                self.errors.append(f"{name}: {type(e).__name__}: {e}")
                continue
            if resp is None or resp.is_null() or resp.value is None:
                counts["empty"] += 1
                continue
            v = resp.value
            try:
                values[field] = float(v.to(unit).magnitude) if hasattr(v, "to") else float(v)
                counts["answered"] += 1
            except Exception as e:
                counts["failed"] += 1
                self.errors.append(f"{name}: unit conversion failed: {e}")
        reading = Reading(self._clock() - (self._start_wall if self._start_wall is not None else self._clock()), values,
                          DataOrigin.LIVE_OBD, unsupported=list(self.unsupported))
        self.recorded.append(reading)
        return reading

    # ---- VehicleDataSource ------------------------------------------
    def read_session(self) -> NormalizedSession:
        rows = [{TIME_COL: r.t_s, **r.values} for r in self.recorded]
        df = pd.DataFrame(rows, columns=[TIME_COL, *[f for f, _ in READ_ONLY_PIDS.values()]]
                          ).dropna(axis=1, how="all")
        if TIME_COL not in df:
            df[TIME_COL] = pd.Series(dtype=float)
        start = (dt.datetime.fromtimestamp(self._start_wall).isoformat()
                 if self._start_wall else None)
        if self.simulated:
            origin, basis, name = DataOrigin.SYNTHETIC, TimeBasis.SYNTHETIC_CLOCK, "simulated-obd-adapter"
            notes = ["SIMULATED ADAPTER: a recorded carOBD trip replayed through the live OBD code path. "
                     "No real car or adapter was involved."]
            start = None
        else:
            origin, basis, name = DataOrigin.LIVE_OBD, TimeBasis.ABSOLUTE, f"obd:{self.port or 'auto'}"
            notes = ["Live OBD-II recording - connector NOT TESTED ON A REAL VEHICLE."]
        meta = SessionMetadata(
            source_name=name, origin=origin, time_basis=basis, start_timestamp=start, mapping_id="python-obd",
            diagnostic_scan=deepcopy(self.diagnostic_scan),
            vehicle_counters=deepcopy(self.vehicle_counters),
            coverage=live_coverage({n: f for n, (f, _) in READ_ONLY_PIDS.items()}, list(self._commands),
                                   self.pid_counts, self.vin_status),
            notes=notes + ([f"Unsupported PIDs: {', '.join(self.unsupported)}"] if self.unsupported else []))
        return NormalizedSession(df, meta)

    def capabilities(self) -> SourceCapabilities:
        return SourceCapabilities(DataOrigin.LIVE_OBD, TimeBasis.ABSOLUTE,
                                  tuple(self.supported_signals()), is_live=True,
                                  supports_seek=False, hardware_tested=False)
