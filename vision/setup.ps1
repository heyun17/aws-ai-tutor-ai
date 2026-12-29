$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$Venv = Join-Path $Root ".venv"

if (-not (Test-Path "$Venv\Scripts\python.exe")) {
    py -3.12 -m venv $Venv
    if ($LASTEXITCODE -ne 0) { throw "venv creation failed" }
}

$Python = Join-Path $Venv "Scripts\python.exe"

& $Python -m pip install torch==2.16.0+cpu torchvision==0.29.2+cpu --index-url https://download.pytorch.org/whl/cpu
if ($LASTEXITCODE -ne 0) { throw "PyTorch installation failed" }

& $Python -m pip install -r "$Root\requirements-lock.txt"
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed" }

& $Python -m pip check
if ($LASTEXITCODE -ne 0) { throw "Dependency check failed" }

Write-Host "Vision environment ready."
