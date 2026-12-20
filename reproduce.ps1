$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (!(Test-Path ".venv\Scripts\python.exe")) {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        py -3.11 -m venv .venv
    } else {
        python -c "import sys; assert sys.version_info[:2]==(3,11), 'Python 3.11 required'"
        if ($LASTEXITCODE -ne 0) { throw "Python 3.11 required" }
        python -m venv .venv
    }
    if ($LASTEXITCODE -ne 0) { throw "Python 3.11 virtual environment creation failed" }
}
& ".venv\Scripts\python.exe" -c "import sys; assert sys.version_info[:2]==(3,11), 'Use Python 3.11'"
if ($LASTEXITCODE -ne 0) { throw "Existing virtual environment uses a different Python version" }
& ".venv\Scripts\python.exe" -m pip install -r requirements.txt -c requirements-lock.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed" }
& ".venv\Scripts\python.exe" -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw "Model tests failed" }
& ".venv\Scripts\python.exe" -X utf8 run.py @args
if ($LASTEXITCODE -ne 0) { throw "Simulation failed" }
Write-Host "Done. See results/summary.json (or your --output directory)."
