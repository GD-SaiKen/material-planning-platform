$jar = Join-Path $env:TEMP 'dsh-m1-cookies.txt'
$headers = Join-Path $env:TEMP 'dsh-m1-headers.txt'
Remove-Item -Force -ErrorAction SilentlyContinue $jar, $headers
curl.exe -sS -D $headers -o NUL -c $jar -b $jar 'http://127.0.0.1:4190/auth/admin/login?return_to=%2Foverview'
$authorizeUrl = (Get-Content $headers | Where-Object { $_ -match '^Location:' } | Select-Object -First 1) -replace '^Location:\s*', ''
curl.exe -sS -D $headers -o NUL -c $jar -b $jar $authorizeUrl
$flowPath = (Get-Content $headers | Where-Object { $_ -match '^Location:' } | Select-Object -First 1) -replace '^Location:\s*', ''
curl.exe -sS -o NUL -c $jar -b $jar "http://auth.localhost:8088$flowPath"
$flowQuery = if ($flowPath -match '\?(.*)$') { $Matches[1] } else { '' }
$encoded = [uri]::EscapeDataString($flowQuery)
$executor = "http://auth.localhost:8088/api/v3/flows/executor/default-authentication-flow/?query=$encoded"
curl.exe -sS -c $jar -b $jar -o "$env:TEMP\flow-init.json" $executor
$bodyFile = Join-Path $PSScriptRoot 'debug-identify-body.json'
curl.exe -sS --location -c $jar -b $jar -o "$env:TEMP\flow-id.json" `
  -H 'Content-Type: application/json' `
  --data-binary "@$bodyFile" `
  $executor
Get-Content "$env:TEMP\flow-id.json"
