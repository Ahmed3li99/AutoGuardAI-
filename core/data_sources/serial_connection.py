"""Discovery and in-process ownership for the shared diagnostic serial port."""
from __future__ import annotations

import os
import re
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Lock
from typing import Literal


class SerialConnectionError(RuntimeError):
    pass


_PORT_LOCK = Lock()
_LEASED_PORTS: set[str] = set()


def _port_key(port: str) -> str:
    port = port.strip()
    com = re.fullmatch(r"(?:\\\\\.\\)?COM([1-9]\d*)", port, re.IGNORECASE)
    if com:
        return f"COM{com[1]}"
    return os.path.normcase(os.path.realpath(port))


@dataclass(frozen=True)
class SerialPortCandidate:
    port: str
    description: str
    transport: Literal["usb", "bluetooth", "unknown"]


def serial_port_candidates() -> tuple[SerialPortCandidate, ...]:
    """List OS-visible serial ports and their OS-reported metadata without opening them."""
    try:
        from serial.tools.list_ports import comports
        ports = sorted(comports())
    except (ImportError, OSError) as exc:
        raise SerialConnectionError(f"Serial port discovery failed: {exc}") from exc
    candidates = {}
    for item in ports:
        if not item.device:
            continue
        port = _port_key(item.device)
        description = item.description or port
        hardware_id = item.hwid or ""
        metadata = f"{description} {hardware_id}".casefold()
        if "bluetooth" in metadata or "bthenum" in metadata or "bthmodem" in metadata:
            transport = "bluetooth"
        elif item.vid is not None or "usb" in metadata:
            transport = "usb"
        else:
            transport = "unknown"
        candidates.setdefault(port, SerialPortCandidate(port, description, transport))
    return tuple(sorted(candidates.values(), key=lambda candidate: candidate.transport == "unknown"))


def discover_serial_ports() -> tuple[str, ...]:
    return tuple(candidate.port for candidate in serial_port_candidates())


@contextmanager
def serial_port_lease(port: str):
    """Hold the physical port until its connection has closed."""
    if not port or not port.strip():
        raise SerialConnectionError("A concrete serial port is required")
    key = _port_key(port)
    with _PORT_LOCK:
        if key in _LEASED_PORTS:
            raise SerialConnectionError(f"Serial port {key} is already in use by another diagnostic operation")
        _LEASED_PORTS.add(key)
    try:
        yield key
    finally:
        with _PORT_LOCK:
            _LEASED_PORTS.remove(key)
