"""A SIMULATED ELM327 adapter for demonstrations and tests.

It mimics the parts of the python-OBD API that OBDDataSource uses and answers
queries from a REAL recorded carOBD trip, one row per second of wall time
(optionally faster). Sessions recorded through it are labelled SYNTHETIC with
a 'simulated adapter' note - they are never presented as live car data.

A SimScenario (T10) adds what the recorded trip cannot show: stored and pending codes, the MIL,
a failing scan request and a dropped link. Without a scenario the answers are the earlier ones."""
from __future__ import annotations

import time
from dataclasses import dataclass
from types import SimpleNamespace

import pandas as pd

from core.data_sources.obd_optional import COUNTER_PIDS, READ_ONLY_PIDS
from core.paths import SAMPLE_DIR

SIM_TRIP = SAMPLE_DIR / "toyota_carobd_long10.csv"


@dataclass(frozen=True)
class SimScenario:
    stored_codes: tuple[tuple[str, str], ...] = ()      # Mode 03 answer
    pending_codes: tuple[tuple[str, str], ...] = ()     # Mode 07 answer
    mil: bool | None = None                             # None: STATUS (Mode 01 PID 01) not supported
    failing: frozenset[str] = frozenset()               # command names whose request raises
    drop_after_s: float | None = None                   # the link drops once, this long after connecting
    reconnect: bool = True                              # whether the next connection attempt succeeds
    counters: tuple[tuple[str, float | None], ...] = () # T8b: supported counters; None = supported, no reply


class _Status:
    def __init__(self, mil: bool):
        self.MIL = mil


class _Q:
    def __init__(self, v: float, unit: str):
        self.v, self.unit = v, unit

    def to(self, unit: str):
        return SimpleNamespace(magnitude=self.v)   # trip values are already in canonical units


class _Resp:
    def __init__(self, value):
        self.value = value

    def is_null(self):
        return self.value is None


class _Conn:
    def __init__(self, df: pd.DataFrame, speedup: float, clock, scenario: SimScenario | None = None,
                 link: dict | None = None):
        self.df, self.speedup, self.clock = df, speedup, clock
        self.scenario, self.link = scenario, link if link is not None else {}
        self.t0 = clock()
        self.open = not self.link.get("dropped") or (scenario is not None and scenario.reconnect)
        self.drop_at = (self.t0 + scenario.drop_after_s
                        if scenario is not None and scenario.drop_after_s is not None and not self.link.get("dropped")
                        else None)

    def is_connected(self):
        if self.open and self.drop_at is not None and self.clock() > self.drop_at:
            self.open, self.link["dropped"] = False, True          # drops once per simulated adapter
        return self.open

    def status(self):
        return "Car Connected (SIMULATED)" if self.open else "No car connection (SIMULATED drop)"

    def port_name(self):
        return "SIMULATED"

    def protocol_name(self):
        return "Simulated ISO 15765-4 (CAN 11/500)"

    def supports(self, cmd):
        if cmd.name == "VIN":
            return False
        if cmd.name in COUNTER_PIDS:
            return self.scenario is not None and cmd.name in dict(self.scenario.counters)
        if self.scenario is not None and cmd.name in ("GET_CURRENT_DTC", "STATUS"):
            return cmd.name == "GET_CURRENT_DTC" or self.scenario.mil is not None
        field = READ_ONLY_PIDS.get(cmd.name, (None,))[0]
        return cmd.name == "GET_DTC" or (field in self.df.columns and self.df[field].notna().any())

    def _row(self):
        i = int((self.clock() - self.t0) * self.speedup) % len(self.df)
        return self.df.iloc[i]

    def query(self, cmd, force=False):
        sc = self.scenario
        if sc is not None and cmd.name in sc.failing:
            raise TimeoutError(f"{cmd.name}: no reply (SIMULATED failure)")
        if cmd.name in COUNTER_PIDS:
            v = dict(sc.counters).get(cmd.name) if sc is not None else None
            return _Resp(None if v is None else _Q(float(v), "kilometer"))
        if cmd.name == "GET_DTC":                 # the recorded trip itself carries no trouble codes
            return _Resp(list(sc.stored_codes) if sc is not None else [])
        if cmd.name == "GET_CURRENT_DTC":
            return _Resp(list(sc.pending_codes))
        if cmd.name == "STATUS":
            return _Resp(_Status(sc.mil))
        field = READ_ONLY_PIDS[cmd.name][0]
        v = self._row().get(field)
        return _Resp(None if v is None or v != v else _Q(float(v), READ_ONLY_PIDS[cmd.name][1]))

    def close(self):
        self.open = False


def simulated_obd_module(speedup: float = 1.0, clock=time.time,
                         scenario: SimScenario | None = None) -> SimpleNamespace:
    from core.data_sources.files import RecordedFileSource
    from core.preprocessing.resample import resample_1hz
    s = RecordedFileSource(SIM_TRIP).read_session()
    df, _ = resample_1hz(s.data, s.signals)
    names = list(READ_ONLY_PIDS) + ["GET_DTC", "VIN"] + (["GET_CURRENT_DTC", "STATUS", *COUNTER_PIDS]
                                                          if scenario else [])
    commands = SimpleNamespace(**{n: SimpleNamespace(name=n) for n in names})
    link: dict = {}                               # shared by reconnects of this adapter
    return SimpleNamespace(OBD=lambda port=None, fast=False: _Conn(df, speedup, clock, scenario, link),
                           commands=commands, scan_serial=lambda: ["SIMULATED"])
