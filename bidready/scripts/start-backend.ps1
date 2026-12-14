$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $projectRoot "backend\.venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw "Backend virtual environment not found. Run .\scripts\setup.ps1 first."
}

Push-Location (Join-Path $projectRoot "backend")
try {
    & $pythonPath -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
    if ($LASTEXITCODE -ne 0) { throw "Backend server exited with code $LASTEXITCODE." }
}
finally {
    Pop-Location
}
