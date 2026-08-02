$ErrorActionPreference = "Continue"
Set-Location -LiteralPath $PSScriptRoot

Write-Host "TubeBrain local readiness check" -ForegroundColor Cyan
Write-Host "Folder: $PSScriptRoot"

$PythonCommand = $null
if (Get-Command py -ErrorAction SilentlyContinue) { $PythonCommand = "py -3" }
elseif (Get-Command python -ErrorAction SilentlyContinue) { $PythonCommand = "python" }

if ($null -eq $PythonCommand) {
    Write-Host "[FAIL] Python was not found in PATH." -ForegroundColor Red
} else {
    Write-Host "[PASS] Python launcher found: $PythonCommand" -ForegroundColor Green
}

$VenvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (Test-Path $VenvPython) {
    $Version = & $VenvPython --version 2>&1
    Write-Host "[PASS] Local virtual environment: $Version" -ForegroundColor Green
    & $VenvPython -c "import flask, requests, waitress; print('[PASS] Required Python packages import correctly.')"
    if ($LASTEXITCODE -ne 0) { Write-Host "[FAIL] One or more required packages are missing." -ForegroundColor Red }
} else {
    Write-Host "[INFO] .venv does not exist yet. START_TUBEBRAIN.cmd will create it." -ForegroundColor Yellow
}

try {
    $Dns = [System.Net.Dns]::GetHostAddresses("openrouter.ai")
    Write-Host "[PASS] openrouter.ai DNS resolved." -ForegroundColor Green
} catch {
    Write-Host "[FAIL] openrouter.ai could not be resolved. Check DNS/internet access." -ForegroundColor Red
}

try {
    $Result = Test-NetConnection openrouter.ai -Port 443 -WarningAction SilentlyContinue
    if ($Result.TcpTestSucceeded) {
        Write-Host "[PASS] HTTPS connection to openrouter.ai:443 succeeded." -ForegroundColor Green
    } else {
        Write-Host "[FAIL] HTTPS connection to openrouter.ai:443 failed." -ForegroundColor Red
    }
} catch {
    Write-Host "[INFO] Test-NetConnection was unavailable; DNS check completed." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Important: an HTTP 401 from OpenRouter means the provider rejected the API key." -ForegroundColor Yellow
Write-Host "Create a current OpenRouter API key and paste only the key beginning with sk-or-."
