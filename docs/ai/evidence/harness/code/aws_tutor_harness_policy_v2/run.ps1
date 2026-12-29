param([switch]$CheckPostgres)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$env:PYTHONUTF8='1'
$venv=Join-Path $env:LOCALAPPDATA 'aws-tutor\langgraph-harness-v1'
$python=Join-Path $venv 'Scripts\python.exe'
if (!(Test-Path $python)) {
    py -3.12 -m venv $venv
    if ($LASTEXITCODE) {throw 'Python venv creation failed'}
}
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE) {throw 'Dependencies failed'}
foreach ($test in @('test_graph.py','test_stages.py','test_workflow.py')) {
    & $python $test
    if ($LASTEXITCODE) {throw "$test failed"}
}
& $python -m unittest discover -s harness_backend/tests/harness -p test_policy.py -v
if ($LASTEXITCODE) {throw 'Harness policy check failed'}
if ($CheckPostgres) {
    if (!$env:LANGGRAPH_TEST_DSN) {throw 'Set LANGGRAPH_TEST_DSN for a disposable UTF8 test database, not production'}
    & $python test_postgres.py
    if ($LASTEXITCODE) {throw 'PostgreSQL checkpoint check failed'}
    & $python test_essay_procedure.py
    if ($LASTEXITCODE) {throw 'Essay procedure check failed'}
    & $python test_grade_correction.py
    if ($LASTEXITCODE) {throw 'Grade correction procedure check failed'}
    & $python test_usage_procedure.py
    if ($LASTEXITCODE) {throw 'Usage reservation procedure check failed'}
}
