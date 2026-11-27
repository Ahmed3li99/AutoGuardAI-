"""AutoGuard read-only OBD-II MCP server (stdio). Development aid for Claude Code; not shipped in the app.

Run from the project root:  .venv/Scripts/python.exe tools/obd_mcp/server.py
Registered for Claude Code in .mcp.json. Requires requirements-mcp.txt (mcp 2.x, MCPServer API).
Every tool is read-only towards the car; see tools/obd_mcp/service.py for the safety and privacy scope.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from core.data_sources.base import DataSourceError
from tools.obd_mcp.service import LiveObdService

server = MCPServer(
    "autoguard-obd",
    instructions=("Read-only access to the car through an ELM327 adapter. Never claims a real-car test from "
                  "simulated data. The full VIN and recorded rows stay on the PC."),
)
service = LiveObdService()
READ = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False)


def _safe(fn, *args, **kwargs) -> dict:
    try:
        return fn(*args, **kwargs)
    except DataSourceError as e:
        return {"ok": False, "error": str(e)}


@server.tool(annotations=READ)
def obd_status() -> dict:
    """Is python-OBD installed, which serial ports look like an adapter, and is a session connected."""
    return _safe(service.status)


@server.tool(annotations=READ)
def obd_connect(port: str | None = None, simulated: bool = False) -> dict:
    """Connect to the adapter (port like 'COM3', or empty to auto-detect). simulated=True uses the
    replayed sample trip and is never evidence about a real car. Returns protocol, masked VIN and
    supported signals."""
    return _safe(service.connect, port, simulated)


@server.tool(annotations=READ)
def obd_snapshot() -> dict:
    """Read every supported signal once (with units) to compare with the dashboard."""
    return _safe(service.snapshot)


@server.tool(annotations=READ)
def obd_read_dtcs() -> dict:
    """Read stored (Mode 03) and pending (Mode 07) trouble codes and the MIL. Never clears them."""
    return _safe(service.read_dtcs)


@server.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False))
def obd_record(seconds: float, interval_s: float = 1.0, label: str = "") -> dict:
    """Record up to 600 s to a local CSV + JSON (with the DTC scan). Returns paths and coverage only;
    the rows stay on the PC. Writes files locally but only reads from the car."""
    return _safe(service.record, seconds, interval_s, label)


@server.tool(annotations=READ)
def obd_disconnect() -> dict:
    """Release the COM port so the app can use the adapter."""
    return _safe(service.disconnect)


if __name__ == "__main__":
    server.run("stdio")
