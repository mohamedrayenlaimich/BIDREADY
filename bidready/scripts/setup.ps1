$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot

Push-Location $projectRoot
try {
    if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
        throw "Node.js is required. Install Node.js 20.19+ or 22.12+ and retry."
    }
    if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
        throw "Python 3.11+ is required and must be available as 'python'."
    }

    Push-Location (Join-Path $projectRoot "frontend")
    try {
        & $env:ComSpec /c "npm.cmd install"
        if ($LASTEXITCODE -ne 0) { throw "Frontend dependency installation failed (exit $LASTEXITCODE)." }
    }
    finally {
        Pop-Location
    }

    $venvPath = Join-Path $projectRoot "backend\.venv"
    if (-not (Test-Path -LiteralPath $venvPath)) {
        python -m venv $venvPath
        if ($LASTEXITCODE -ne 0) { throw "Python virtual environment creation failed (exit $LASTEXITCODE)." }
    }

    $pythonPath = Join-Path $venvPath "Scripts\python.exe"
    & $pythonPath -m pip install -r (Join-Path $projectRoot "backend\requirements.txt")
    if ($LASTEXITCODE -ne 0) { throw "Backend dependency installation failed (exit $LASTEXITCODE)." }

    Write-Host "BidReady dependencies are installed."
}
finally {
    Pop-Location
}
