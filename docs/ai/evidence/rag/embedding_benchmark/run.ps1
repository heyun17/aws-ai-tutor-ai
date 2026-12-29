$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path '.venv\Scripts\python.exe')) { python -m venv .venv; if ($LASTEXITCODE -ne 0) { throw 'venv failed' } }
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'install failed' }
if (-not $env:BENCHMARK_DATABASE_URL) { throw 'Set BENCHMARK_DATABASE_URL to the local test database URL before running.' }
& .\.venv\Scripts\python.exe benchmark.py
if ($LASTEXITCODE -ne 0) { throw 'benchmark failed' }
