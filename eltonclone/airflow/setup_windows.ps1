# Run once in PowerShell **as Administrator**. Installs WSL with Ubuntu 24.04 (Airflow runs on Linux only)
# and turns on WSL "mirrored" networking so Airflow inside WSL reaches the ONE API at localhost:8000.
$cfg = Join-Path $env:USERPROFILE ".wslconfig"
if (Test-Path $cfg) {
    if (-not (Select-String -Path $cfg -Pattern "networkingMode" -Quiet)) {
        Add-Content -Path $cfg -Value "`n[wsl2]`nnetworkingMode=mirrored" -Encoding utf8
    }
} else {
    Set-Content -Path $cfg -Value "[wsl2]`nnetworkingMode=mirrored" -Encoding utf8
}
wsl --install -d Ubuntu-24.04
Write-Host "If Windows asks to restart, restart, then open 'Ubuntu' from the Start menu once to create the Linux user."
