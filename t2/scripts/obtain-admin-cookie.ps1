$ErrorActionPreference = 'Stop'
$jar = Join-Path $env:TEMP "dsh-admin-cookie-$([guid]::NewGuid().ToString('n')).txt"
$headers = Join-Path $env:TEMP "dsh-admin-headers-$([guid]::NewGuid().ToString('n')).txt"
$bodyFile = Join-Path $env:TEMP "dsh-admin-identify-$([guid]::NewGuid().ToString('n')).json"
$user = if ($env:DSH_ADMIN_USER) { $env:DSH_ADMIN_USER } else { 'ai-hub-platform-admin' }
$pass = if ($env:DSH_ADMIN_PASSWORD) { $env:DSH_ADMIN_PASSWORD } else { 'local-only-uat-user-password' }

function Get-LocationFromHeaders([string]$path) {
  $line = Get-Content $path | Where-Object { $_ -match '^Location:\s*' } | Select-Object -First 1
  if (-not $line) { return $null }
  return ($line -replace '^Location:\s*', '').Trim()
}

try {
  # redirect_uri is localhost:4190; login host must match or oidc_tx cookie won't be sent on callback.
  curl.exe -sS -D $headers -o NUL -c $jar -b $jar `
    'http://localhost:4190/auth/admin/login?return_to=%2Foverview'
  $authorizeUrl = Get-LocationFromHeaders $headers
  if (-not $authorizeUrl) { throw 'missing authorize redirect' }

  curl.exe -sS -D $headers -o NUL -c $jar -b $jar $authorizeUrl
  $flowPath = Get-LocationFromHeaders $headers
  if (-not $flowPath) { throw 'missing flow redirect' }

  curl.exe -sS -o NUL -c $jar -b $jar "http://auth.localhost:8088$flowPath"

  $flowQuery = if ($flowPath -match '\?(.*)$') { $Matches[1] } else { '' }
  $encoded = [uri]::EscapeDataString($flowQuery)
  $executor = "http://auth.localhost:8088/api/v3/flows/executor/default-authentication-flow/?query=$encoded"

  $initial = Join-Path $env:TEMP "flow-initial-$([guid]::NewGuid().ToString('n')).json"
  curl.exe -sS -c $jar -b $jar -o $initial $executor
  if (-not (Select-String -Path $initial -Pattern 'ak-stage-identification' -Quiet)) {
    throw "unexpected flow initial: $(Get-Content $initial -Raw | Select-Object -First 1)"
  }

  @{
    component = 'ak-stage-identification'
    uid_field = $user
    password = $pass
  } | ConvertTo-Json -Compress | Out-File -FilePath $bodyFile -Encoding ascii -NoNewline

  $identified = Join-Path $env:TEMP "flow-identified-$([guid]::NewGuid().ToString('n')).json"
  curl.exe -sS --location -c $jar -b $jar -o $identified `
    -H 'Content-Type: application/json' `
    --data-binary "@$bodyFile" `
    $executor

  $oauthPath = (Get-Content $identified -Raw | ConvertFrom-Json).to
  if (-not $oauthPath) { throw "identification did not return redirect path: $(Get-Content $identified -Raw)" }

  curl.exe -sS -D $headers -o NUL -c $jar -b $jar "http://auth.localhost:8088$oauthPath"
  $callbackUrl = Get-LocationFromHeaders $headers
  if (-not $callbackUrl) { throw 'missing callback redirect' }

  curl.exe -sS -L -o NUL -c $jar -b $jar $callbackUrl

  $sessionLine = Get-Content $jar | Where-Object { $_ -notmatch '^#' -and $_ -match 'dsh_work_admin_session' } | Select-Object -First 1
  if (-not $sessionLine) { throw 'dsh_work_admin_session not found in cookie jar' }
  $parts = $sessionLine -split '\s+'
  $sessionValue = $parts[-1]
  Write-Output $sessionValue
}
finally {
  Remove-Item -Force -ErrorAction SilentlyContinue $jar, $headers, $bodyFile
}
