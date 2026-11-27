# AutoGuard AI - development setup (needs internet ONCE; the app itself runs offline).
# Usage (PowerShell, from the project folder):  powershell -ExecutionPolicy Bypass -File setup.ps1
# Research detectors (Isolation Forest, MOMENT, PyTorch) are separate: setup-research.ps1.
$ErrorActionPreference = "Stop"

py -3.11 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install --upgrade pip
& $py -m pip install -r requirements-dev.txt

# Raw datasets are NOT required to run the app (bundled samples + trained artifacts suffice).
# To reproduce the audit / training / evaluation, see docs/DATASET_AUDIT.md "Reproduce".
& $py -m pytest -q
