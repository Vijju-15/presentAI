# Launches the FastAPI backend using the `presentai` conda env.
# Usage: from PowerShell in this folder:  .\run_backend.ps1

$env:PYTHONUNBUFFERED = "1"
$envPython = "C:\Users\PAVAN RAJ KAMAL\.conda\envs\presentai\python.exe"

if (-not (Test-Path $envPython)) {
    Write-Host "ERROR: conda env 'presentai' not found at $envPython" -ForegroundColor Red
    Write-Host "Create it with: conda create -n presentai python=3.11 -y; then pip install -r requirements.txt" -ForegroundColor Yellow
    exit 1
}

Write-Host "Starting PresentAI backend on http://localhost:8000 ..." -ForegroundColor Cyan
& $envPython -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
