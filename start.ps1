$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
function CheckExit { if ($LASTEXITCODE -ne 0) { throw "Command failed with exit code $LASTEXITCODE" } }
if (!(Test-Path .env)) { Copy-Item .env.example .env }
if (!(Test-Path .venv\Scripts\python.exe)) { py -3.11 -m venv .venv; CheckExit }
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $python -m pip install -r requirements.txt; CheckExit
npm --prefix frontend install --no-audit --no-fund; CheckExit
npm --prefix frontend run build; CheckExit
Write-Host 'Open http://127.0.0.1:8000. Edit .env to configure Groq; restart after editing.'
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
