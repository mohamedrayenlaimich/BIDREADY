$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $projectRoot "backend\.venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw "Backend virtual environment not found. Run .\scripts\setup.ps1 first."
}

Push-Location (Join-Path $projectRoot "backend")
try {
    & $pythonPath -m pytest
    if ($LASTEXITCODE -ne 0) { throw "Backend tests failed (exit $LASTEXITCODE)." }
}
finally {
    Pop-Location
}

Push-Location (Join-Path $projectRoot "frontend")
try {
    & $env:ComSpec /c "npm.cmd test"
    if ($LASTEXITCODE -ne 0) { throw "Frontend tests failed (exit $LASTEXITCODE)." }

    & $env:ComSpec /c "npm.cmd run build"
    if ($LASTEXITCODE -ne 0) { throw "Frontend production build failed (exit $LASTEXITCODE)." }
}
finally {
    Pop-Location
}
