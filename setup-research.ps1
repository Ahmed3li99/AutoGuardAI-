# Research-only detectors (Isolation Forest, MOMENT). Not needed to run or package the app.
# Run setup.ps1 first. Usage:  powershell -ExecutionPolicy Bypass -File setup-research.ps1 [-Cpu] [-Python <path>]
# Every step must succeed: the first failing command stops the script with its exit code (REV-007).
[CmdletBinding()]   # unknown parameters are an error instead of being ignored
param(
    [switch]$Cpu,
    [string]$Python = ".\.venv\Scripts\python.exe"
)
$ErrorActionPreference = "Stop"

function Invoke-Step([string]$Name, [string[]]$Arguments) {
    & $Python @Arguments
    $code = $LASTEXITCODE
    if ($code -ne 0) {
        [Console]::Error.WriteLine("setup-research: step '$Name' failed with exit code $code; later steps were not run.")
        exit $code
    }
}

$index = if ($Cpu) { "https://download.pytorch.org/whl/cpu" } else { "https://download.pytorch.org/whl/cu126" }
Invoke-Step "install torch" @("-m", "pip", "install", "torch==2.14.1", "--index-url", $index)
Invoke-Step "install research requirements" @("-m", "pip", "install", "-r", "requirements-research.txt")
Invoke-Step "install momentfm" @("-m", "pip", "install", "--no-deps", "momentfm==0.1.4")
# Pinned third-party model weights (MIT license) -> models/moment-1-small
Invoke-Step "download MOMENT weights" @("tools\download_moment.py", "--revision", "411e288267f82cce86296dbe4d6c8bc533cc162f")
Invoke-Step "research tests" @("-m", "pytest", "-q", "tests/research")
exit 0
