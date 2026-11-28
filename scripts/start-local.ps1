param([switch]$Demo,[int]$Port=8000)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Repo ".venv/Scripts/python.exe"
if (!(Test-Path -LiteralPath $Python)) { throw "Run scripts/setup.ps1 before launching PayGuard AI." }
if ($Demo) { $env:PAYGUARD_DEMO = "1" }
Push-Location -LiteralPath (Join-Path $Repo "frontend")
try {
    & npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw "Frontend build failed." }
} finally { Pop-Location }
Push-Location -LiteralPath (Join-Path $Repo "backend")
try { & $Python -m uvicorn app.main:app --host 127.0.0.1 --port $Port --no-access-log } finally { Pop-Location }
