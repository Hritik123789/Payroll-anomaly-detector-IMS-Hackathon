param(
    [switch]$Compose,
    [switch]$Demo
)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Repo
function Invoke-Checked {
    param([string]$Program, [Parameter(ValueFromRemainingArguments=$true)][string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed with exit code $LASTEXITCODE" }
}
if (!(Test-Path -LiteralPath ".env")) {
    $Secret = [Guid]::NewGuid().ToString("N") + [Guid]::NewGuid().ToString("N")
    $DatabasePassword = [Guid]::NewGuid().ToString("N") + [Guid]::NewGuid().ToString("N")
    $DemoFlag = if ($Demo) { "1" } else { "0" }
    $EnvBody = "PAYGUARD_SECRET=$Secret`nPOSTGRES_PASSWORD=$DatabasePassword`nPAYGUARD_DEMO=$DemoFlag`n"
    [IO.File]::WriteAllText((Join-Path $Repo ".env"), $EnvBody)
}
if ($Demo) { $env:PAYGUARD_DEMO = "1" }
if ($Compose) {
    Invoke-Checked docker compose up -d --build
    if ($Demo) { Invoke-Checked docker compose exec -T backend python -m app.seed }
    Write-Host "Compose workspace available at http://127.0.0.1:8080"
    exit
}
if (!(Test-Path -LiteralPath ".venv/Scripts/python.exe")) { Invoke-Checked python -m venv ".venv" }
$Python = Join-Path $Repo ".venv/Scripts/python.exe"
Invoke-Checked $Python -m pip install -r "backend/requirements-dev.txt"
Push-Location -LiteralPath (Join-Path $Repo "backend")
try {
    Invoke-Checked $Python -m alembic upgrade head
    if ($Demo) { Invoke-Checked $Python -m app.seed --generate }
} finally { Pop-Location }
Push-Location -LiteralPath (Join-Path $Repo "frontend")
try { Invoke-Checked npm.cmd ci } finally { Pop-Location }
Write-Host "Setup complete. Run scripts/start-local.ps1 to launch the API and workspace."
