# Starts NovaForge with the project's own Python environment (backend\.venv).
# Usage (PowerShell, from the project folder):  .\start.ps1
$ErrorActionPreference = 'Stop'
$backend = Join-Path $PSScriptRoot 'backend'
$venv = Join-Path $backend '.venv'
$py = Join-Path $venv 'Scripts\python.exe'
if (-not (Test-Path $py)) {
    Write-Host 'Creating backend\.venv (Python 3.11+ required)...'
    py -3.13 -m venv $venv
    if (-not (Test-Path $py)) { py -3 -m venv $venv }
    & $py -m pip install --upgrade pip
    & $py -m pip install -r (Join-Path $backend 'requirements.txt')
}
Set-Location $backend
$env:PYTHONIOENCODING = 'utf-8'
& $py app.py
