$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$VenvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "Run START_TUBEBRAIN.ps1 once before running the tests." -ForegroundColor Yellow
    exit 1
}

& $VenvPython -m pip install -r requirements-dev.txt
& $VenvPython -m pytest -q
