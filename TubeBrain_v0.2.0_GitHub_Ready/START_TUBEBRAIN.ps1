$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

Write-Host ""
Write-Host "============================================================" -ForegroundColor DarkCyan
Write-Host " TubeBrain - EEL2 AI nervous-system laboratory" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor DarkCyan

function New-Venv {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        & py -3 -m venv .venv
        return
    }
    if (Get-Command python -ErrorAction SilentlyContinue) {
        & python -m venv .venv
        return
    }
    throw "Python 3.10 or newer was not found. Install Python from python.org and check 'Add Python to PATH'."
}

function Test-LocalPortAvailable([int]$Port) {
    $listener = $null
    try {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
        $listener.Start()
        return $true
    }
    catch {
        return $false
    }
    finally {
        if ($null -ne $listener) {
            try { $listener.Stop() } catch {}
        }
    }
}

$VenvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Host "Creating the local Python environment..." -ForegroundColor Yellow
    New-Venv
}

if (-not (Test-Path $VenvPython)) {
    throw "The virtual environment could not be created."
}

$VersionOkay = & $VenvPython -c "import sys; print('yes' if sys.version_info >= (3, 10) else 'no')"
if ($VersionOkay.Trim() -ne "yes") {
    throw "TubeBrain requires Python 3.10 or newer."
}

$RequirementHash = (Get-FileHash -Algorithm SHA256 requirements.txt).Hash
$Marker = Join-Path $PSScriptRoot ".venv\.tubebrain_requirements_hash"
$InstalledHash = if (Test-Path $Marker) { (Get-Content $Marker -Raw).Trim() } else { "" }

if ($RequirementHash -ne $InstalledHash) {
    Write-Host "Installing or updating TubeBrain dependencies..." -ForegroundColor Yellow
    $env:PIP_DISABLE_PIP_VERSION_CHECK = "1"
    & $VenvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw "Python pip could not be updated. Check the internet connection." }
    & $VenvPython -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "TubeBrain dependencies could not be installed. Check the internet connection and Python installation." }
    Set-Content -LiteralPath $Marker -Value $RequirementHash -NoNewline
}

$SelectedPort = 8766
while (-not (Test-LocalPortAvailable $SelectedPort)) {
    $SelectedPort++
    if ($SelectedPort -gt 8786) {
        throw "No available local port was found between 8766 and 8786. Close another local server and try again."
    }
}
$env:TUBEBRAIN_PORT = "$SelectedPort"

Write-Host "Starting TubeBrain at http://127.0.0.1:$SelectedPort" -ForegroundColor Green
if ($SelectedPort -ne 8766) {
    Write-Host "Port 8766 was already in use, so TubeBrain selected port $SelectedPort." -ForegroundColor Yellow
}
Write-Host "Close this window or press Ctrl+C to stop it." -ForegroundColor DarkGray
Write-Host ""
& $VenvPython app.py
if ($LASTEXITCODE -ne 0) {
    throw "TubeBrain stopped with exit code $LASTEXITCODE. Run CHECK_TUBEBRAIN.ps1 for diagnostics."
}
