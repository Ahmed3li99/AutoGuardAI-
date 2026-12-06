"""OPTIONAL, READ-ONLY OBD-II source (python-OBD + ELM327-type adapter).

STATUS: field-tested on ONE car only: Kia Sportage 2021, ISO 15765-4 CAN 11/500, ELM327 USB (CH340),
2026-12-01, local session 20 (idle, engine warm, car stationary). Other cars, protocols and adapters are
covered by mocked tests only (tests/test_obd_optional.py). Disabled unless the feature flag is on
(env AUTOGUARD_ENABLE_OBD=1 or Settings > Hardware). Requires the optional
dependency in requirements-obd-optional.txt.

Safety scope: telemetry polling uses only the Mode 01 PIDs in ``READ_ONLY_PIDS``.
Explicit reads also use Mode 01 STATUS, Mode 03, Mode 07, Mode 0A and Mode 09 VIN.
The class has no code path for clearing DTCs, actuator tests, ECU programming
or raw CAN transmission.
"""
from __future__ import annotations

import datetime as dt
import os
import threading
import time
from contextlib import nullcontext
from copy import deepcopy
from types import ModuleType
from typing import Callable

import pandas as pd

from core.analytics.context import RUNNING_RPM
from core.coverage import counter_coverage, live_coverage
from core.data_sources.base import DataSourceError, Reading, SourceCapabilities, VehicleDataSource
from core.data_sources.serial_connection import SerialConnectionError, discover_serial_ports, serial_port_lease
from core.schema import LIVE_SNAPSHOT_NOTE, TIME_COL, DataOrigin, NormalizedSession, SessionMetadata, TimeBasis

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
    # Mode 01 PIDs 06 and 07 (SAE J1979), bank 1: the guided fuel-mixture test (core/guided_tests.py) reads them.
    "SHORT_FUEL_TRIM_1": ("short_fuel_trim_pct", "percent"),
    "LONG_FUEL_TRIM_1": ("long_fuel_trim_pct", "percent"),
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


MAX_DISTINCT_SAMPLES = 5


def _first_reply_hex(response) -> str | None:
    """The data bytes of the first message of a reply as hex, or None when the reply holds none."""
    messages = getattr(response, "messages", None)
    if not isinstance(messages, (list, tuple)) or not messages:
        return None
    data = getattr(messages[0], "data", None)
    return bytes(data).hex().upper() if isinstance(data, (bytes, bytearray)) else None


def _stuck_at_zero(df: pd.DataFrame, field: str) -> bool:
    """True when every value of ``field`` read while the engine ran is exactly 0, over at least a minute of such rows.
    Rows with the engine off are left out, not counted against it: the guided battery test switches the engine off
    on purpose (REV-081, session 22). Only used for the fuel level, where 0 % is the sender's empty end: the reading
    is kept, and flagged."""
    if field not in df or "rpm" not in df:
        return False
    both = df[[field, "rpm"]].dropna()
    running = both[both["rpm"] >= RUNNING_RPM]
    return len(running) >= 60 and bool((running[field] == 0).all())


def _reply_state(r) -> str:
    """'no_reply' when nothing answered, 'incomplete' when an answer was too short to decode, else 'ok'."""
    if r is None or not (getattr(r, "messages", None) or r.value is not None):
        return "no_reply"
    return "incomplete" if r.value is None else "ok"


FEATURE_FLAG_ENV = "AUTOGUARD_ENABLE_OBD"
CONNECTION_TIMEOUT_S = 30.0
ADAPTER_TIMEOUT_S = 0.4
DTC_MODES = {"GET_DTC": 0x03, "GET_CURRENT_DTC": 0x07, "GET_PERMANENT_DTC": 0x0A}
DTC_KINDS = {"stored": "GET_DTC", "pending": "GET_CURRENT_DTC", "permanent": "GET_PERMANENT_DTC"}
CAN_PROTOCOL_IDS = {"6", "7", "8", "9"}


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
                 max_retries: int = 2, simulated: bool = False, connection_timeout_s: float = CONNECTION_TIMEOUT_S):
        self.port = port
        self.connected_port: str | None = None
        self.simulated = simulated
        self.enabled = obd_feature_enabled() if enabled is None else enabled
        self._obd = obd_module if obd_module is not None else load_obd_module()
        self._clock = clock
        self._max_retries = max(0, max_retries)
        if connection_timeout_s <= 0:
            raise ValueError("Connection timeout must be positive")
        self._connection_timeout = connection_timeout_s
        self._native_obd = getattr(self._obd, "__name__", None) == "obd"
        self._cancel = threading.Event()
        self._conn = None
        self._lease = None
        self._start_wall: float | None = None
        self._commands: dict[str, object] = {}
        self.unsupported: list[str] = []
        self.recorded: list[Reading] = []
        self.errors: list[str] = []
        self.diagnostic_scan: dict | None = None
        self.pid_counts: dict[str, dict[str, int]] = {}   # T8: requested/answered/empty/failed per PID
        # First, last and up to MAX_DISTINCT_SAMPLES distinct raw replies per PID, so a value that looks wrong
        # (session 20: fuel 0.0 % in every reply) can be checked against what the car actually sent.
        self.pid_samples: dict[str, dict] = {}
        self._record_lock = threading.Lock()              # the poll thread appends while the GUI starts a recording
        self.vin_status = "not_run"
        self.vehicle_counters: dict | None = None

    # ---- availability -------------------------------------------------
    def availability(self) -> tuple[bool, str]:
        if not self.enabled:
            return False, "Disabled (feature flag off). Live OBD-II is a future, adapter-required feature."
        if self._obd is None:
            return False, "python-OBD not installed (pip install -r requirements-obd-optional.txt)."
        return True, "Available (field-tested on one car only)."

    def list_ports(self) -> list[str]:
        ok, msg = self.availability()
        if not ok:
            raise DataSourceError(msg)
        try:
            if self._native_obd:
                return list(discover_serial_ports())
            scan = getattr(self._obd, "scan_serial", None)
            return list(scan()) if scan is not None else []
        except (SerialConnectionError, OSError) as exc:
            raise DataSourceError(str(exc)) from exc

    # ---- connection ---------------------------------------------------
    @property
    def is_connected(self) -> bool:
        return self._conn is not None and bool(self._conn.is_connected())

    def open(self) -> None:
        ok, msg = self.availability()
        if not ok:
            raise DataSourceError(msg)
        if self.is_connected:
            return
        self.close()
        preferred = self.connected_port or self.port
        candidates = [preferred] if preferred else self.list_ports()
        if not candidates and not self._native_obd:
            candidates = [None]  # third-party mocks may model an adapter without a serial port
        if not candidates:
            self.errors.append("No serial ports detected")
            raise DataSourceError("No serial ports detected. Connect or pair the adapter and try again.")

        deadline = time.monotonic() + self._connection_timeout
        failures = []
        for attempt in range(self._max_retries + 1):
            for position, candidate in enumerate(candidates):
                remaining = deadline - time.monotonic()
                if self._cancel.is_set() or remaining <= 0:
                    break
                # Leave each candidate in this pass time to make its own handshake.
                budget = remaining / (len(candidates) - position)
                try:
                    conn, lease, port = self._connect_candidate(candidate, budget)
                    self._conn, self._lease = conn, lease
                    self._discover()
                    self.connected_port = port
                    break
                except Exception as exc:  # driver and adapter errors vary across platforms
                    self.close()
                    failure = f"{candidate or 'adapter'} (attempt {attempt + 1}): {type(exc).__name__}: {exc}"
                    failures.append(failure)
                    self.errors.append(failure)
            if self._conn is not None or self._cancel.is_set() or time.monotonic() >= deadline:
                break
        if self._cancel.is_set():
            self.close()
            raise DataSourceError("OBD-II connection cancelled")
        if self._conn is None:
            raise DataSourceError(f"Could not connect to OBD-II adapter: {'; '.join(failures) or 'connection timed out'}")
        if self._start_wall is None:
            # Start the session clock ONCE. A reconnect keeps it, so time never runs
            # backwards; the outage simply shows up as a gap in the recording.
            self._start_wall = self._clock()
        else:
            self.errors.append(f"Reconnected at t={self._clock() - self._start_wall:.1f} s (gap in recording).")

    def request_stop(self) -> None:
        self._cancel.set()

    def _connect_candidate(self, candidate: str | None, timeout: float):
        """Keep ownership with an outstanding initializer until its connection can be closed."""
        ready = threading.Event()
        handoff = threading.Lock()
        abandoned = False
        result = None
        error = None

        def connect() -> None:
            nonlocal result, error
            lease = serial_port_lease(candidate) if candidate and not self.simulated else nullcontext(candidate)
            conn = None
            port = None
            leased = False
            try:
                port = lease.__enter__()
                leased = True
                if self._native_obd:
                    # Retain the partially initialized instance if command discovery raises.
                    conn = self._obd.OBD.__new__(self._obd.OBD)
                    conn.__init__(port, fast=False, timeout=ADAPTER_TIMEOUT_S)
                else:
                    conn = self._obd.OBD(port, fast=False)
                if not conn.is_connected():
                    raise DataSourceError(f"adapter status: {conn.status()}")
                if self._native_obd:
                    verification = self._obd.OBDCommand("VERIFY_PIDS", "Verify vehicle response", b"0100", 0,
                                                        list, self._obd.ECU.ALL, True)
                    reply = conn.query(verification, force=True)
                    if not any(len(m.data) >= 6 and m.data[:2] == b"\x41\x00" for m in reply.messages):
                        raise DataSourceError("Adapter responded but no valid vehicle PID map was received")
                with handoff:
                    if not abandoned:
                        result = conn, lease, port
                        conn = None
                        leased = False
                        return
            except Exception as exc:
                error = exc
            finally:
                if leased:
                    self._release_connection(conn, lease)
                ready.set()

        threading.Thread(target=connect, daemon=True, name="obd-serial-connect").start()
        deadline = time.monotonic() + timeout
        while not ready.is_set() and not self._cancel.is_set():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            ready.wait(min(0.05, remaining))
        with handoff:
            abandoned = True
            if result is not None:
                return result
            if ready.is_set() and error is not None:
                raise error
        if self._cancel.is_set():
            raise DataSourceError("OBD-II connection cancelled")
        raise DataSourceError("adapter handshake timed out")

    def _release_connection(self, conn, lease) -> None:
        try:
            if conn is not None:
                conn.close()
        except Exception as exc:
            self.errors.append(f"Serial close failed: {type(exc).__name__}: {exc}")
        finally:
            if lease is not None:
                lease.__exit__(None, None, None)

    def close(self) -> None:
        conn, lease = self._conn, self._lease
        self._conn, self._lease = None, None
        self._release_connection(conn, lease)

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
        info = {"port": self.connected_port, "protocol": None, "vin": None}
        if not self.is_connected:
            return info
        for key, fn in (("port", "port_name"), ("protocol", "protocol_name")):
            try:
                info[key] = getattr(self._conn, fn)() or info[key]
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
        """Read stored, pending and permanent DTCs plus the MIL into a session snapshot.

        Never clears codes. Descriptions come from python-obd's generic table; a code it does not
        define keeps an empty description. A module is named only when one ECU answered.
        """
        scanned_at = dt.datetime.fromtimestamp(self._clock(), dt.timezone.utc).isoformat()
        # Every kind is asked or named: an adapter library without a permanent-code command records that kind as
        # "unsupported", so the export and the report never drop it silently.
        kinds = dict(DTC_KINDS)
        requests = {kind: {"status": "not_run", "replies": [], "request": f"{DTC_MODES[name]:02X}"}
                    for kind, name in kinds.items()}
        requests["mil"] = {"status": "not_run", "replies": [], "request": "0101"}
        results = {kind: [] for kind in kinds}
        details = []
        mil = None
        if self.is_connected:
            for kind, name in kinds.items():
                if self._cancel.is_set():
                    break
                results[kind], observations = self._query_dtcs(name, requests[kind])
                details.extend({**observation, "kind": kind} for observation in observations)
            if not self._cancel.is_set():
                mil = self._read_mil(requests["mil"])
        self.diagnostic_scan = {
            "status": requests["stored"]["status"],
            "codes": [code for code, _ in results["stored"]],
            "pending": {"status": requests["pending"]["status"], "codes": [code for code, _ in results["pending"]]},
            "details": details,
            "mil": mil,
            "requests": requests,
            "scanned_at": scanned_at,
            "source": self._source_name(),
            "definitions": "generic python-obd table; manufacturer codes need a matching reference",
        }
        if self._native_obd or hasattr(self._obd.commands, "STATUS"):
            self.diagnostic_scan["mil_status"] = requests["mil"]["status"]
        if "permanent" in requests:
            self.diagnostic_scan["permanent"] = {"status": requests["permanent"]["status"],
                                                "codes": [code for code, _ in results["permanent"]]}
        return results["stored"]

    def _source_name(self) -> str:
        return "simulated-obd-adapter" if self.simulated else f"obd:{self.connected_port or self.port or 'auto'}"

    @staticmethod
    def _record_replies(request: dict, response) -> None:
        for message in getattr(response, "messages", None) or []:
            data = getattr(message, "data", None)
            request["replies"].append({"tx_id": getattr(message, "tx_id", None),
                                       "data_hex": bytes(data).hex().upper() if data is not None else None,
                                       "frames": [frame.raw for frame in getattr(message, "frames", [])]})

    def _query_dtcs(self, name: str, request: dict) -> tuple[list[tuple[str, str]], list[dict]]:
        try:
            if self._native_obd:
                mode = DTC_MODES[name]
                command = self._obd.OBDCommand(name, name, f"{mode:02X}".encode(), 0,
                                                list, self._obd.ECU.ALL, False)
                response = self._conn.query(command, force=True)
                self._record_replies(request, response)
                return self._decode_dtc_replies(response, mode, request)
            command = getattr(self._obd.commands, name, None)
            if command is None or not self._conn.supports(command):
                request["status"] = "unsupported"
                return [], []
            response = self._conn.query(command)
            self._record_replies(request, response)
            if response is None or response.is_null() or response.value is None:
                request.update(status="failed", error="No decodable reply")
                return [], []
            codes = [(str(code), str(description or "")) for code, description in response.value]
            request["status"] = "ok"
            return codes, self._dtc_details(codes, self._responding_module(response))
        except Exception as exc:
            self.errors.append(f"{name}: {exc}")
            request.update(status="failed", error=f"{type(exc).__name__}: {exc}")
            return [], []

    @staticmethod
    def _dtc_details(codes, module, tx_id=None) -> list[dict]:
        return [{"code": code, "description": text, "definition": "generic" if text else "none",
                 "module": module, "tx_id": tx_id} for code, text in codes]

    def _decode_dtc_replies(self, response, mode: int, request: dict):
        from obd.decoders import parse_dtc

        messages = getattr(response, "messages", None) or []
        if not messages:
            request.update(status="failed", error="No parsed reply")
            return [], []
        can = self._conn.protocol_id() in CAN_PROTOCOL_IDS
        codes, details, failures = [], [], []
        valid = 0
        for message in messages:
            data = bytes(message.data)
            if data[:2] == bytes((0x7F, mode)):
                status = "unsupported" if len(data) >= 3 and data[2] in (0x11, 0x12) else "failed"
                failures.append((status, f"Negative reply: {data.hex().upper()}"))
                continue
            # The legacy parser inserts a synthetic count byte for stored codes only.
            offset = 2 if can or mode == 0x03 else 1
            if len(data) < offset or data[0] != mode + 0x40:
                failures.append(("corrupt", "Unexpected response service or incomplete reply"))
                continue
            payload = data[offset:]
            if can:
                expected = data[1] * 2
                if len(payload) < expected or any(payload[expected:]):
                    failures.append(("corrupt", "DTC count does not match reply length"))
                    continue
                payload = payload[:expected]
            if len(payload) % 2:
                failures.append(("corrupt", "Incomplete DTC pair"))
                continue
            parsed = [item for i in range(0, len(payload), 2) if (item := parse_dtc(payload[i:i + 2])) is not None]
            valid += 1
            codes.extend(parsed)
            details.extend(self._dtc_details(parsed, self._module_name(message.ecu), message.tx_id))
        if failures:
            statuses = {status for status, _ in failures}
            status = "partial" if valid else next(s for s in ("corrupt", "failed", "unsupported") if s in statuses)
            request.update(status=status, error="; ".join(error for _, error in failures))
        else:
            request["status"] = "ok"
        return codes, details

    def read_counters(self) -> dict:
        """Read each distance counter once (T8b). Every entry keeps its status; a counter the car does not
        report, a failed request and a missing reply all stay unknown (value None), never 0."""
        read_at = dt.datetime.fromtimestamp(self._clock(), dt.timezone.utc).isoformat()
        source = self._source_name()
        out = {}
        for name, key in COUNTER_PIDS.items():
            entry = {"status": "not_run", "value": None, "unit": "km", "module": None, "read_at": None,
                     "source": source}
            if self.is_connected and not self._cancel.is_set():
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
        return self._module_name(ecus.pop())

    def _read_mil(self, request: dict) -> bool | None:
        cmd = getattr(self._obd.commands, "STATUS", None)
        try:
            if cmd is None or not self._conn.supports(cmd):
                request["status"] = "unsupported"
                return None
            if self._native_obd:
                # The registered command pads short replies, which can manufacture an unlit MIL.
                command = self._obd.OBDCommand("STATUS_RAW", "MIL and readiness", b"0101", 0,
                                                list, self._obd.ECU.ALL, True)
                response = self._conn.query(command, force=True)
                self._record_replies(request, response)
                replies = getattr(response, "messages", None) or []
                states = {bool(m.data[2] & 0x80) for m in replies
                          if len(m.data) >= 6 and m.data[:2] == b"\x41\x01"}
                if len(states) == 1 and all(len(m.data) >= 6 and m.data[:2] == b"\x41\x01" for m in replies):
                    request["status"] = "ok"
                    return states.pop()
                request.update(status="corrupt" if replies else "failed",
                               error="No consistent complete MIL reply" if replies else "No parsed reply")
                return None
            response = self._conn.query(cmd)
            self._record_replies(request, response)
            if response is not None and not response.is_null():
                mil = getattr(response.value, "MIL", None)
                if isinstance(mil, bool):
                    request["status"] = "ok"
                    return mil
            request.update(status="failed", error="No decodable MIL reply")
        except Exception as e:
            self.errors.append(f"STATUS: {e}")
            request.update(status="failed", error=f"{type(e).__name__}: {e}")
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
        outcomes: dict[str, str] = {}               # PID -> answered / empty / failed for this cycle
        raws: dict[str, str] = {}
        commands = list(self._commands.items())     # every supported PID, every cycle (T9)
        for name, cmd in commands:
            if self._cancel.is_set():
                break
            field, unit = READ_ONLY_PIDS[name]
            try:
                resp = self._conn.query(cmd)
            except Exception as e:
                outcomes[name] = "failed"
                self.errors.append(f"{name}: {type(e).__name__}: {e}")
                continue
            raw = _first_reply_hex(resp)
            if raw is not None:
                raws[name] = raw
            if resp is None or resp.is_null() or resp.value is None:
                outcomes[name] = "empty"
                continue
            v = resp.value
            try:
                values[field] = float(v.to(unit).magnitude) if hasattr(v, "to") else float(v)
                outcomes[name] = "answered"
            except Exception as e:
                outcomes[name] = "failed"
                self.errors.append(f"{name}: unit conversion failed: {e}")
        reading = Reading(self._clock() - (self._start_wall if self._start_wall is not None else self._clock()), values,
                          DataOrigin.LIVE_OBD, unsupported=list(self.unsupported))
        with self._record_lock:      # counts, samples and rows change together, so a recording holds all three
            for name, outcome in outcomes.items():
                counts = self.pid_counts.setdefault(name, {"requested": 0, "answered": 0, "empty": 0, "failed": 0})
                counts["requested"] += 1
                counts[outcome] += 1
            for name, raw in raws.items():
                sample = self.pid_samples.setdefault(name, {"first": raw, "last": raw, "distinct": []})
                sample["last"] = raw
                if raw not in sample["distinct"] and len(sample["distinct"]) < MAX_DISTINCT_SAMPLES:
                    sample["distinct"].append(raw)
            self.recorded.append(reading)
        return reading

    def begin_recording(self) -> None:
        """Start the saved part of a session. Rows, request counts and raw samples restart together, so the
        coverage saved with a recording never counts the minutes the car was only being watched (session 20:
        667 requests counted for 451 saved rows)."""
        with self._record_lock:
            self.recorded.clear()
            self.pid_counts = {}
            self.pid_samples = {}

    # ---- VehicleDataSource ------------------------------------------
    def read_session(self) -> NormalizedSession:
        return self._session_from(*self._snapshot())

    def _snapshot(self) -> tuple[list[Reading], dict, dict]:
        """Rows, request counts and raw samples copied together under the recording lock (REV-049): a save while
        the reader thread polls never pairs rows from one moment with counts from another."""
        with self._record_lock:
            return list(self.recorded), deepcopy(self.pid_counts), deepcopy(self.pid_samples)

    def live_snapshot(self) -> NormalizedSession:
        """What the open connection has read so far, as a session that is never saved: the mechanic can be asked
        while the car is still connected. The readings are copied under the recording lock, so the connection
        and any recording go on untouched."""
        session = self._session_from(*self._snapshot())
        session.meta.notes.append(LIVE_SNAPSHOT_NOTE)
        return session

    def _session_from(self, readings: list[Reading], pid_counts: dict, pid_samples: dict) -> NormalizedSession:
        rows = [{TIME_COL: r.t_s, **r.values} for r in readings]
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
            origin, basis, name = DataOrigin.LIVE_OBD, TimeBasis.ABSOLUTE, self._source_name()
            # The session itself came from a real car: say so, and keep the reader's limits in the coverage record.
            notes = ["Live OBD-II recording from a real vehicle (ELM327-type adapter, generic OBD-II reads only)."]
        coverage = live_coverage({n: f for n, (f, _) in READ_ONLY_PIDS.items()}, list(self._commands),
                                 pid_counts, self.vin_status)
        coverage["raw_samples"] = {READ_ONLY_PIDS[n][0]: s for n, s in pid_samples.items()}
        coverage["counters"] = counter_coverage(
            self.vehicle_counters, {key: f"PID {COUNTER_REQUESTS[name][0].decode()[2:]}" for name, key in COUNTER_PIDS.items()})
        if _stuck_at_zero(df, "fuel_level_pct"):
            # Kept as read, never replaced: the flag tells the reader this 0 % may be the car's way of not reporting.
            coverage["signals"]["fuel_level_pct"]["flag"] = "stuck_at_zero_while_running"
            notes.append("Fuel level read 0 % in every reply while the engine ran. Unless the tank was empty, this car "
                         "does not report fuel level correctly over generic OBD-II; see raw_samples in the coverage.")
        meta = SessionMetadata(
            source_name=name, origin=origin, time_basis=basis, start_timestamp=start, mapping_id="python-obd",
            diagnostic_scan=deepcopy(self.diagnostic_scan),
            vehicle_counters=deepcopy(self.vehicle_counters),
            coverage=coverage,
            notes=notes + ([f"Unsupported PIDs: {', '.join(self.unsupported)}"] if self.unsupported else []))
        return NormalizedSession(df, meta)

    def capabilities(self) -> SourceCapabilities:
        return SourceCapabilities(DataOrigin.LIVE_OBD, TimeBasis.ABSOLUTE,
                                  tuple(self.supported_signals()), is_live=True,
                                  supports_seek=False, hardware_tested=False)
