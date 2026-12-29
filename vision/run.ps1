param(
    [Parameter(Mandatory=$true)]
    [ValidateSet("compare", "quant", "perf")]
    [string]$Mode
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    throw "Run setup.ps1 first."
}

$Scripts = @{
    compare = "compare.py"
    quant = "quant_compare.py"
    perf = "perf_compare.py"
}

& $Python "$Root\scripts\$($Scripts[$Mode])"
if ($LASTEXITCODE -ne 0) { throw "Benchmark failed" }
