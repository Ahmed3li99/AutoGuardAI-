# Research-only detectors (Isolation Forest, MOMENT). Not needed to run or package the app.
# Run setup.ps1 first. Usage:  powershell -ExecutionPolicy Bypass -File setup-research.ps1 [-Cpu]
param([switch]$Cpu)
$ErrorActionPreference = "Stop"
$py = ".\.venv\Scripts\python.exe"
if ($Cpu) {
    & $py -m pip install torch==2.14.1 --index-url https://download.pytorch.org/whl/cpu
} else {
    & $py -m pip install torch==2.14.1 --index-url https://download.pytorch.org/whl/cu126
}
& $py -m pip install -r requirements-research.txt
& $py -m pip install --no-deps momentfm==0.1.4

# Pinned third-party model weights (MIT license) -> models/moment-1-small
& $py tools\download_moment.py --revision 411e288267f82cce86296dbe4d6c8bc533cc162f
& $py -m pytest -q tests/research
