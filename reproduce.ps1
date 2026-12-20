$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (!(Test-Path ".venv\Scripts\python.exe")) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "venv creation failed" }
}
& ".venv\Scripts\python.exe" -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "dependency installation failed" }
& ".venv\Scripts\python.exe" -X utf8 run.py
if ($LASTEXITCODE -ne 0) { throw "simulation failed" }
Write-Host "Done. See results/summary.json and charts."
