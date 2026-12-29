$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot '..\embedding_benchmark\.venv\Scripts\python.exe'
$proxy = Join-Path $PSScriptRoot '..\embedding_benchmark\.venv\Scripts\litellm.exe'
if (!(Test-Path $proxy)) { throw 'LiteLLM executable not found' }
if (!$env:OPENAI_API_KEY) { $env:OPENAI_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'OpenAI API Key' -AsSecureString)).Password }
$env:AWS_REGION = 'ap-northeast-2'
$env:AWS_DEFAULT_REGION = 'ap-northeast-2'
$env:LITELLM_MASTER_KEY = 'sk-' + [guid]::NewGuid().ToString('N')
$env:PYTHONUTF8 = '1'
if (Get-NetTCPConnection -LocalPort 4000 -State Listen -ErrorAction SilentlyContinue) { throw 'Port 4000 is already in use' }
$p = Start-Process -FilePath $proxy -ArgumentList '--config config.yaml --host 127.0.0.1 --port 4000' -WorkingDirectory $PSScriptRoot -PassThru -NoNewWindow -RedirectStandardOutput gateway.stdout.log -RedirectStandardError gateway.stderr.log
try {
  & $python benchmark.py
  if ($LASTEXITCODE -ne 0) { throw 'Benchmark incomplete. See results.jsonl and gateway logs.' }
} finally { if (!$p.HasExited) { Stop-Process -Id $p.Id } }
