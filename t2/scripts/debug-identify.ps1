$jar = Join-Path $env:TEMP 'dsh-debug-cookies.txt'
$headers = Join-Path $env:TEMP 'dsh-debug-headers.txt'
Remove-Item -Force -ErrorAction SilentlyContinue $jar, $headers
curl.exe -sS -D $headers -o NUL -c $jar -b $jar 'http://127.0.0.1:4190/auth/admin/login?return_to=%2Foverview'
$authorizeUrl = (Get-Content $headers | Where-Object { $_ -match '^Location:' } | Select-Object -First 1) -replace '^Location:\s*', ''
Write-Host "authorize=$authorizeUrl"
curl.exe -sS -D $headers -o NUL -c $jar -b $jar $authorizeUrl
$flowPath = (Get-Content $headers | Where-Object { $_ -match '^Location:' } | Select-Object -First 1) -replace '^Location:\s*', ''
Write-Host "flow=$flowPath"
curl.exe -sS -o NUL -c $jar -b $jar "http://auth.localhost:8088$flowPath"
$flowQuery = if ($flowPath -match '\?(.*)$') { $Matches[1] } else { '' }
$encoded = [uri]::EscapeDataString($flowQuery)
$executor = "http://auth.localhost:8088/api/v3/flows/executor/default-authentication-flow/?query=$encoded"
curl.exe -sS -c $jar -b $jar -o "$env:TEMP\flow-init.json" $executor
Write-Host '--- initial ---'
Get-Content "$env:TEMP\flow-init.json"
$user = if ($env:DSH_ADMIN_USER) { $env:DSH_ADMIN_USER } else { 'ai-hub-platform-admin' }
$pass = if ($env:DSH_ADMIN_PASSWORD) { $env:DSH_ADMIN_PASSWORD } else { 'local-only-uat-user-password' }
Write-Host "user=$user"
$body = "{`"component`":`"ak-stage-identification`",`"uid_field`":`"$user`",`"password`":`"$pass`"}"
curl.exe -sS -c $jar -b $jar -o "$env:TEMP\flow-id.json" -H 'Content-Type: application/json' -d $body $executor
Write-Host '--- identified ---'
Get-Content "$env:TEMP\flow-id.json"
