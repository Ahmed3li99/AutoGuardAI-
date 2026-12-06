"""Long coding writes through an ELM327: a request over 7 UDS bytes goes out as ISO 15765-2 frames built by
hand (auto-formatting off), still only inside a write permit, and the adapter is put back as it was.

The fake adapter below keeps an ELM327's two switches (CAF, R) and hands complete messages to the UDS
simulator, so a value changes only when every frame arrived in order.
"""
from __future__ import annotations

import time
from contextlib import contextmanager

import pytest

from app.personal.uds_client import (
    Elm327Transport,
    LiveWritePermit,
    SimulatedEcuState,
    SimulatedUdsTransport,
    UdsTransportError,
)

PORT = "COM7"
DID = 0x0101
OLD = bytes(16)
NEW = bytes(range(1, 17))                       # 16 data bytes: 2E 01 01 + 16 = 19 bytes, three frames
WRITE = bytes([0x2E, DID >> 8, DID & 0xFF]) + NEW


class LongElm:
    """An ELM327 that also takes raw frames when auto-formatting is off."""

    def __init__(self, *, caf0_ok=True, control=(0x30, 0x00, 0x00), stall_after=None):
        self.sim = SimulatedUdsTransport([SimulatedEcuState(
            module_id="IBU", tx_id="7A0", rx_id="7A8", dids={DID: OLD, 0xF190: b"TESTCAR0000000001"})])
        self.sim.open()
        self.caf0_ok, self.control, self.stall_after = caf0_ok, control, stall_after
        self.caf, self.answers = True, True
        self.log: list[str] = []
        self.frames: list[bytes] = []
        self._buf = b""
        self._tx, self._rx = "7E0", "7E8"
        self._msg: bytearray | None = None

    def __call__(self, port, **kw):              # serial_factory
        return self

    def value(self) -> bytes:
        return self.sim.ecus[("7A0", "7A8")].dids[DID]

    def reset_input_buffer(self):
        self._buf = b""

    def _answer(self, lines):
        self._buf = ("\r\n".join(lines) + "\r\n>").encode("ascii")

    def _line(self, data: bytes) -> str:
        return f"{self._rx} " + " ".join(f"{b:02X}" for b in data.ljust(8, b"\xaa"))

    def write(self, data: bytes) -> int:
        cmd = data.decode("ascii").strip().upper()
        self.log.append(cmd)
        if cmd.startswith("AT"):
            if cmd == "ATCAF0" and not self.caf0_ok:
                self._answer(["?"])
                return len(data)
            self.caf = {"ATCAF0": False, "ATCAF1": True}.get(cmd, self.caf)
            self.answers = {"ATR0": False, "ATR1": True}.get(cmd, self.answers)
            if cmd.startswith("ATSH "):
                self._tx = cmd.split()[1]
            if cmd.startswith("ATCRA "):
                self._rx = cmd.split()[1]
            self._answer(["ELM327 v1.5"] if cmd in ("ATZ", "ATI") else ["OK"])
            return len(data)
        raw = bytes.fromhex(cmd)
        self.sim.set_target(self._tx, self._rx)
        if self.caf:                               # a formatted single-frame request
            if len(raw) > 7:                       # an ELM327 formats one frame: 7 bytes at most
                self._answer(["?"])
                return len(data)
            self._answer(self.sim._encode_elm_lines(self._rx, self.sim.transceive(raw)))
            return len(data)
        assert len(raw) == 8, "a raw frame is always padded to 8 bytes"
        self.frames.append(raw)
        lines: list[str] = []
        kind = raw[0] >> 4
        if kind == 1:
            self._total = ((raw[0] & 0x0F) << 8) | raw[1]
            self._msg, self._seq, self._in_block = bytearray(raw[2:]), 1, 0
            lines = [self._line(bytes(self.control))] if self.control else []
        elif kind == 2 and self._msg is not None:
            assert raw[0] & 0x0F == self._seq % 16, "consecutive frames in order"
            if self.stall_after is not None and self._seq > self.stall_after:
                self._msg = None                   # the module dropped the message
            else:
                self._msg.extend(raw[1:])
                self._seq += 1
                self._in_block += 1
                if len(self._msg) >= self._total:
                    resp = self.sim.transceive(bytes(self._msg[:self._total]))
                    self._msg = None
                    lines = [self._line(bytes([len(resp)]) + resp)]
                elif self.control[1] and self._in_block == self.control[1]:
                    self._in_block = 0
                    lines = [self._line(bytes(self.control))]
                    if not self.answers:           # the tester did not wait for this control: message dropped
                        self._msg = None
        self._answer(lines if self.answers else [])
        return len(data)

    def read(self, n=256):
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def close(self):
        pass


@contextmanager
def _line(elm: LongElm, permit: bool = True):
    line = Elm327Transport(PORT, serial_factory=elm)
    line.open()
    try:
        yield from _ready(line, permit)
    finally:
        line.close()


def _ready(line: Elm327Transport, permit: bool):
    line.set_target("7A0", "7A8")
    if permit:
        line.write_permit = LiveWritePermit(port=PORT, tx_id="7A0", rx_id="7A8",
                                            frames=frozenset({bytes.fromhex("1003"), WRITE}),
                                            expires_at=time.monotonic() + 30)
        line.transceive(bytes.fromhex("1003"))
    yield line


def test_a_long_write_goes_out_in_frames_and_the_adapter_is_restored():
    elm = LongElm()
    with _line(elm) as line:
        assert line.transceive(WRITE) == bytes([0x6E, 0x01, 0x01])
        assert elm.value() == NEW
        first, *rest = elm.frames
        assert first[:2] == bytes([0x10, len(WRITE)]) and [f[0] for f in rest] == [0x21, 0x22]
        at = [c for c in elm.log[elm.log.index("ATCAF0"):] if c.startswith("AT")]
        assert at == ["ATCAF0", "ATR0", "ATR1", "ATCAF1"] and elm.caf and elm.answers
        with pytest.raises(UdsTransportError):         # once per permit, as for a short write
            line.transceive(WRITE)


def test_a_long_write_follows_the_modules_block_size():
    elm = LongElm(control=(0x30, 0x01, 0x05))      # a control frame after every frame, 5 ms apart
    with _line(elm) as line:
        assert line.transceive(WRITE)[0] == 0x6E and elm.value() == NEW


@pytest.mark.parametrize("make, words", [
    (lambda: LongElm(caf0_ok=False), "ATCAF0"),                 # a clone that cannot send raw frames
    (lambda: LongElm(control=None), "ما ردتش"),                 # no flow control: nothing executed
    (lambda: LongElm(control=(0x32, 0x00, 0x00)), "overflow"),  # the module refuses the length
    (lambda: LongElm(control=(0x31, 0x00, 0x00)), "استنى"),     # it keeps saying wait
])
def test_a_long_write_that_cannot_complete_changes_nothing_and_restores_the_adapter(make, words):
    elm = make()
    with _line(elm) as line:
        with pytest.raises(UdsTransportError, match=words):
            line.transceive(WRITE)
        assert elm.value() == OLD and elm.caf and elm.answers


def test_a_long_write_is_refused_outside_a_permit_before_any_frame():
    elm = LongElm()
    with _line(elm, permit=False) as line:
        with pytest.raises(UdsTransportError):
            line.transceive(WRITE)
        assert elm.frames == [] and "ATCAF0" not in elm.log and elm.value() == OLD
