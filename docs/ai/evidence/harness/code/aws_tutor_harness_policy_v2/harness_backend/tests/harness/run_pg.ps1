$ErrorActionPreference = 'Stop'
$venv = Join-Path $env:LOCALAPPDATA 'aws-tutor\harness-pg'
$python = Join-Path $venv 'Scripts\python.exe'
$name = 'harness-' + [guid]::NewGuid().ToString('N')
$password = [guid]::NewGuid().ToString('N')
$oldDB = $env:DATABASE_URL
$oldApp = $env:APP_ENV
$created = $false
try {
    if (!(Test-Path $python)) {
        py -3.12 -m venv $venv
        if ($LASTEXITCODE) { throw 'venv failed' }
    }
    & $python -m pip install 'SQLAlchemy>=2,<3' 'psycopg[binary]>=3.2,<4'
    if ($LASTEXITCODE) { throw 'package installation failed' }
    docker run --rm -d --name $name -p 127.0.0.1::5432 -e POSTGRES_DB=harness_test -e "POSTGRES_PASSWORD=$password" postgres:16-alpine
    if ($LASTEXITCODE) { throw 'PostgreSQL startup failed' }
    $created = $true
    $port = (docker port $name 5432/tcp).Split(':')[-1]
    for ($i=0; $i -lt 60; $i++) {
        docker exec $name pg_isready -h 127.0.0.1 -U postgres -d harness_test -q
        if ($LASTEXITCODE -eq 0) { break }
        Start-Sleep -Seconds 1
    }
    if ($i -eq 60) { throw 'PostgreSQL readiness timeout' }
    $env:APP_ENV = 'local'
    $env:DATABASE_URL = "postgresql+psycopg://postgres:${password}@127.0.0.1:${port}/harness_test"
    & $python -m unittest discover -s $PSScriptRoot -v
    if ($LASTEXITCODE) { throw 'unit test failed' }
    & $python "$PSScriptRoot\check_pg.py"
    if ($LASTEXITCODE) { throw 'PostgreSQL regression failed' }
} finally {
    $env:DATABASE_URL = $oldDB
    $env:APP_ENV = $oldApp
    if ($created) { docker rm -f $name | Out-Null }
}
