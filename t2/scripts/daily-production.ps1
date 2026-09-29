# 供 Windows 任务计划程序调用：ingest → pipeline → parity 导出
# 用法: powershell -NoProfile -ExecutionPolicy Bypass -File t2\scripts\daily-production.ps1
$ErrorActionPreference = 'Stop'
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$T2Root = Split-Path -Parent $ScriptDir
Set-Location $T2Root

if (-not $env:T2_SOURCE) { $env:T2_SOURCE = 'production' }
if (-not $env:T2_MOCK) { $env:T2_MOCK = '0' }

Write-Host "[daily-production] T2_SOURCE=$env:T2_SOURCE T2_MOCK=$env:T2_MOCK"

npm run ingest-sources
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

npm run pipeline
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

npm run export-parity-report
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[daily-production] done. See output/parity/$(Get-Date -Format 'yyyy-MM-dd')"
