$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$frontendPath = Join-Path $projectRoot "frontend"

if (-not (Test-Path -LiteralPath (Join-Path $frontendPath "node_modules"))) {
    throw "Frontend dependencies not found. Run .\scripts\setup.ps1 first."
}

Push-Location $frontendPath
try {
    & $env:ComSpec /c "npm.cmd run dev -- --host 127.0.0.1"
    if ($LASTEXITCODE -ne 0) { throw "Frontend server exited with code $LASTEXITCODE." }
}
finally {
    Pop-Location
}
