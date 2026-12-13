# Opens the local IncorpoData (the version on this machine, not production).
#
#   .\abrir_local.ps1            start database, API and site, then open the browser
#   .\abrir_local.ps1 -Aprovar   list the accounts and approve one by its number
#   .\abrir_local.ps1 -NovaSenha 3  set a new password for account #3 (typed twice, hidden)
#   .\abrir_local.ps1 -Parar     stop everything (frees about 1 GB of RAM)
#
# Reads DATABASE_URL and DEEPSEEK_API_KEY from .env (the API does not read .env by itself) and
# points the database at the local copy of prod (incorpodata_prod). Secrets are never printed.
param([switch]$Aprovar, [switch]$Parar, [int]$NovaSenha = 0)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

function Get-EnvValue([string]$nome) {
    $linha = Select-String -Path .env -Pattern "^$nome=" | Select-Object -First 1
    if (-not $linha) { return $null }
    return $linha.Line.Split('=', 2)[1].Trim().Trim('"')
}

if ($Parar) {
    Get-NetTCPConnection -LocalPort 8000, 5173 -State Listen -ErrorAction SilentlyContinue |
        ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
    docker stop incorpodata-postgis | Out-Null
    Write-Host 'Parado: API, site e banco local.'
    return
}

$url = (Get-EnvValue 'DATABASE_URL') -replace '/terraiq$', '/incorpodata_prod'
if (-not $url) { throw 'DATABASE_URL não está no .env' }
if ($url -notmatch 'localhost|127\.0\.0\.1') { throw 'DATABASE_URL não aponta para o banco local; não vou abrir contra a produção.' }
$env:DATABASE_URL = $url

if ($NovaSenha -gt 0) {
    python -m src.ingest.contas --nova-senha $NovaSenha
    return
}

if ($Aprovar) {
    python -m src.ingest.contas --listar
    $id = Read-Host 'Número da conta a aprovar (Enter para pular)'
    if ($id) { python -m src.ingest.contas --aprovar $id }
    return
}

Write-Host '1/3 Banco local (docker)...'
docker start incorpodata-postgis | Out-Null
for ($i = 0; $i -lt 30; $i++) {
    if ((docker inspect -f '{{.State.Health.Status}}' incorpodata-postgis) -eq 'healthy') { break }
    Start-Sleep -Seconds 1
}

$emUso = Get-NetTCPConnection -LocalPort 8000, 5173 -State Listen -ErrorAction SilentlyContinue
if ($emUso) { Write-Host 'API ou site já estavam rodando; reaproveitando.' }

if (-not (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue)) {
    Write-Host '2/3 API (porta 8000)...'
    $chave = Get-EnvValue 'DEEPSEEK_API_KEY'
    $api = "`$env:DATABASE_URL='$url'; `$env:DEEPSEEK_API_KEY='$chave'; `$env:EXIGE_CONTA='1'; " +
           "Set-Location '$PSScriptRoot'; python -m uvicorn src.api.main:app --port 8000"
    Start-Process powershell -ArgumentList '-NoExit', '-Command', $api -WindowStyle Minimized
}

if (-not (Get-NetTCPConnection -LocalPort 5173 -State Listen -ErrorAction SilentlyContinue)) {
    Write-Host '3/3 Site (porta 5173)...'
    Start-Process powershell -ArgumentList '-NoExit', '-Command',
        "Set-Location '$PSScriptRoot\frontend'; npm run dev -- --port 5173 --strictPort" -WindowStyle Minimized
}

for ($i = 0; $i -lt 60; $i++) {
    $ok = (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) -and
          (Get-NetTCPConnection -LocalPort 5173 -State Listen -ErrorAction SilentlyContinue)
    if ($ok) { break }
    Start-Sleep -Seconds 1
}
Start-Process 'http://localhost:5173'
Write-Host ''
Write-Host 'Pronto: http://localhost:5173'
Write-Host 'Primeira vez? Em "Criar conta", cadastre a incorporadora e rode:  .\abrir_local.ps1 -Aprovar'
Write-Host 'Para desligar tudo depois:  .\abrir_local.ps1 -Parar'
