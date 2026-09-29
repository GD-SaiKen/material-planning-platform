$users = @(
  @{ u='ai-hub-platform-admin'; p='local-only-uat-user-password' },
  @{ u='platform-admin@ai-hub.local'; p='local-only-uat-user-password' },
  @{ u='ai-hub-demo-user'; p='local-only-demo-user-password' }
)
foreach ($cred in $users) {
  $env:DSH_ADMIN_USER = $cred.u
  $env:DSH_ADMIN_PASSWORD = $cred.p
  Write-Host "=== trying $($cred.u) ==="
  powershell -NoProfile -ExecutionPolicy Bypass -File "$PSScriptRoot\debug-identify.ps1" | Select-Object -Last 3
}
