$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot '..\embedding_benchmark\.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'Existing benchmark venv not found' }
if (-not $env:BENCHMARK_DATABASE_URL) { throw 'Set BENCHMARK_DATABASE_URL to the local test database URL before running.' }
& $python compare.py
if ($LASTEXITCODE -ne 0) { throw 'Chunk benchmark failed' }
