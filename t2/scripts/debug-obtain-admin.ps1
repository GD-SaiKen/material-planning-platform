$ErrorActionPreference = 'Stop'
$jar = Join-Path $env:TEMP 'dsh-debug-cookies.txt'
$headers = Join-Path $env:TEMP 'dsh-debug-headers.txt'
Remove-Item -Force -ErrorAction SilentlyContinue $jar, $headers
$bodyFile = Join-Path $PSScriptRoot 'debug-identify-body.json'

curl.exe -sS -D $headers -o NUL -c $jar -b $jar 'http://127.0.0.1:4190/auth/admin/login?return_to=%2Foverview'
$authorizeUrl = (Get-Content $headers | Where-Object { $_ -match '^Location:' } | Select-Object -First 1) -replace '^Location:\s*', ''
Write-Host "authorize: $authorizeUrl"

curl.exe -sS -D $headers -o NUL -c $jar -b $jar $authorizeUrl
$flowPath = (Get-Content $headers | Where-Object { $_ -match '^Location:' } | Select-Object -First 1) -replace '^Location:\s*', ''
Write-Host "flowPath: $flowPath"

$flowUrl = if ($flowPath -match '^https?://') { $flowPath } else { "http://auth.localhost:8088$flowPath" }
curl.exe -sS -o NUL -c $jar -b $jar $flowUrl

$flowQuery = if ($flowPath -match '\?(.*)$') { $Matches[1] } else { '' }
$encoded = [uri]::EscapeDataString($flowQuery)
$executor = "http://auth.localhost:8088/api/v3/flows/executor/default-authentication-flow/?query=$encoded"

curl.exe -sS --location -c $jar -b $jar -o "$env:TEMP\flow-id.json" -H 'Content-Type: application/json' --data-binary "@$bodyFile" $executor
$idJson = Get-Content "$env:TEMP\flow-id.json" -Raw
Write-Host "identify: $idJson"
$oauthPath = ($idJson | ConvertFrom-Json).to

curl.exe -sS -D $headers -o NUL -c $jar -b $jar "http://auth.localhost:8088$oauthPath"
$callbackUrl = (Get-Content $headers | Where-Object { $_ -match '^Location:' } | Select-Object -First 1) -replace '^Location:\s*', ''
Write-Host "callback: $callbackUrl"

curl.exe -sS -D $headers -L -o "$env:TEMP\callback-body.txt" -c $jar -b $jar $callbackUrl
Write-Host "callback status body:" (Get-Content "$env:TEMP\callback-body.txt" -Raw).Substring(0, [Math]::Min(200, (Get-Content "$env:TEMP\callback-body.txt" -Raw).Length))
Write-Host "jar:"
Get-Content $jar
