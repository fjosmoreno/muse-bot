# Abre o navegador do JHOW (perfil próprio) para o usuário fazer login uma vez.
# Feche a janela quando terminar; o MCP volta sozinho.
$ErrorActionPreference = "Stop"
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$profile = Join-Path $dir "browser-profile"
$chrome = Get-Content (Join-Path $dir "chromium.txt") -ErrorAction SilentlyContinue
if ($chrome) {
  $browser = $chrome
  $proc = "chrome.exe"
} else {
  $browser = @(
    "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
    "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
  ) | Where-Object { Test-Path $_ } | Select-Object -First 1
  $proc = "msedge.exe"
}
if (-not $browser) { Write-Host "Navegador nao encontrado."; exit 1 }

Stop-ScheduledTask -TaskName JhowBrowser -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name='$proc'" |
  Where-Object { $_.CommandLine -like "*$profile*" } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2

Start-Process $browser -ArgumentList @("--user-data-dir=$profile", "--no-first-run", "--new-window", "https://accounts.google.com/")
while (Get-CimInstance Win32_Process -Filter "Name='$proc'" |
  Where-Object { $_.CommandLine -like "*$profile*" }) {
  Start-Sleep -Seconds 2
}
Get-ChildItem $profile -Force -ErrorAction SilentlyContinue |
  Where-Object { $_.Name -like "Singleton*" -or $_.Name -eq "lockfile" } |
  Remove-Item -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 2
Start-ScheduledTask -TaskName JhowBrowser
