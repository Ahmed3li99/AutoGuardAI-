# AutoGuard AI - development setup (needs internet ONCE; the app itself runs offline).
# Usage (PowerShell, from the project folder):  powershell -ExecutionPolicy Bypass -File setup.ps1
#   Add -WithObdMcp to also install the read-only OBD MCP server's dependency (dev aid, not packaged).
# The old research detectors and their PyTorch setup were deleted (docs/decisions/0004-delete-old-models-AR.md).
param([switch]$WithObdMcp)
$ErrorActionPreference = "Stop"

py -3.11 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install --upgrade pip
& $py -m pip install -r requirements-dev.txt

# REV-009: the OBD MCP server needs `mcp`, which requirements-dev.txt does not carry. Without this
# step tests/test_obd_mcp.py skips its discovery test and the server fails to start under Claude Code.
if ($WithObdMcp) {
    & $py -m pip install -r requirements-mcp.txt
} else {
    Write-Host "Skipped requirements-mcp.txt (the OBD MCP server). Re-run with -WithObdMcp, or see docs/tools/OBD_MCP_AR.md."
}

# Raw datasets are NOT required to run the app (bundled samples + trained artifacts suffice).
# To reproduce the audit / training / evaluation, see docs/DATASET_AUDIT.md "Reproduce".
& $py -m pytest -q
