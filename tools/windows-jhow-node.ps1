#Requires -RunAsAdministrator
<#
  JHOW Node — Windows
  Prepara o notebook para o JHOW executar ações nele:
    - Tailscale (rede privada, sem abrir porta no roteador)
    - OpenSSH Server (shell e arquivos)
    - Playwright MCP em HTTP/SSE, só na interface do Tailscale (navegador visual)
  Rode em um PowerShell como Administrador:
    powershell -ExecutionPolicy Bypass -File .\windows-jhow-node.ps1 -SshPublicKey "ssh-ed25519 AAAA..."
#>
param(
  [string]$SshPublicKey = "",
  [string]$Port = "8931",
  [string]$Browser = "chromium"
)

$ErrorActionPreference = "Stop"
if (-not $Port) { $Port = "8931" }
$Port = [int]$Port
function Step($m) { Write-Host "`n== $m ==" -ForegroundColor Cyan }
function Find-Tailscale {
  $cmd = Get-Command tailscale.exe -ErrorAction SilentlyContinue
  if ($cmd) { return $cmd.Source }
  $p = "C:\Program Files\Tailscale\tailscale.exe"
  if (Test-Path $p) { return $p }
  return $null
}

Step "Tailscale"
$ts = Find-Tailscale
if (-not $ts) {
  winget install --id Tailscale.Tailscale -e --accept-source-agreements --accept-package-agreements
  $ts = Find-Tailscale
  if (-not $ts) { throw "Tailscale não encontrado. Instale em https://tailscale.com/download/windows e rode de novo." }
}
& $ts status *> $null
if ($LASTEXITCODE -ne 0) {
  Write-Host "Abrindo o login do Tailscale. Entre com a MESMA conta do Mac e volte." -ForegroundColor Yellow
  & $ts up
}
$ip = (& $ts ip -4 2>$null | Select-Object -First 1)
if (-not $ip) { throw "Tailscale sem IP. Conclua o login e rode de novo." }
$ip = $ip.Trim()
Write-Host "IP Tailscale: $ip" -ForegroundColor Green

Step "OpenSSH Server"
$cap = Get-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
if ($cap.State -ne "Installed") {
  Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0 | Out-Null
}
Set-Service sshd -StartupType Automatic
Start-Service sshd
New-NetFirewallRule -Name "Jhow-OpenSSH-Tailnet" -DisplayName "Jhow OpenSSH (Tailnet)" `
  -Direction Inbound -Protocol TCP -LocalPort 22 -RemoteAddress "100.64.0.0/10" -Action Allow -ErrorAction SilentlyContinue | Out-Null
if (-not (Test-Path "HKLM:\SOFTWARE\OpenSSH")) { New-Item -Path "HKLM:\SOFTWARE\OpenSSH" -Force | Out-Null }
New-ItemProperty -Path "HKLM:\SOFTWARE\OpenSSH" -Name DefaultShell `
  -Value "C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe" -PropertyType String -Force | Out-Null

if ($SshPublicKey.Trim()) {
  Step "Chave SSH"
  $key = $SshPublicKey.Trim()
  $adminKeys = "$env:ProgramData\ssh\administrators_authorized_keys"
  $userKeys = "$env:USERPROFILE\.ssh\authorized_keys"
  New-Item -ItemType Directory -Path (Split-Path $userKeys) -Force | Out-Null
  Add-Content -Path $adminKeys -Value $key -Encoding ascii
  Add-Content -Path $userKeys -Value $key -Encoding ascii
  icacls $adminKeys /inheritance:r /grant "*S-1-5-32-544:F" /grant "*S-1-5-18:F" | Out-Null
  icacls $userKeys /inheritance:r /grant "$env:USERNAME:F" /grant "*S-1-5-18:F" | Out-Null
  Write-Host "Chave instalada em $adminKeys e $userKeys" -ForegroundColor Green
} else {
  Write-Host "Sem -SshPublicKey: o SSH só aceitará senha. Rode de novo com a chave pública do Mac." -ForegroundColor Yellow
}

Step "Node.js e Playwright MCP"
$nodeDir = "C:\Program Files\nodejs"
if (-not (Get-Command node.exe -ErrorAction SilentlyContinue)) {
  if (Get-Command winget.exe -ErrorAction SilentlyContinue) {
    winget install --id OpenJS.NodeJS.LTS -e --accept-source-agreements --accept-package-agreements
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
  }
  if (-not (Get-Command node.exe -ErrorAction SilentlyContinue)) {
    Write-Host "winget indisponível; baixando Node.js LTS direto..." -ForegroundColor Yellow
    $index = Invoke-RestMethod -Uri "https://nodejs.org/dist/index.json" -UseBasicParsing
    $ver = ($index | Where-Object { $_.lts } | Select-Object -First 1).version
    if (-not $ver) { $ver = "v22.14.0" }
    $zip = Join-Path $env:TEMP "node-$ver-win-x64.zip"
    Invoke-WebRequest -Uri "https://nodejs.org/dist/$ver/node-$ver-win-x64.zip" -OutFile $zip -UseBasicParsing
    $tmp = Join-Path $env:TEMP "node-$ver"
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    Expand-Archive -Path $zip -DestinationPath $tmp -Force
    if (-not (Test-Path $nodeDir)) { New-Item -ItemType Directory -Path $nodeDir -Force | Out-Null }
    Copy-Item -Path (Join-Path $tmp "node-$ver-win-x64\*") -Destination $nodeDir -Recurse -Force
    $machPath = [Environment]::GetEnvironmentVariable("Path", "Machine")
    if ($machPath -notlike "*$nodeDir*") { [Environment]::SetEnvironmentVariable("Path", "$machPath;$nodeDir", "Machine") }
    $env:Path = "$env:Path;$nodeDir"
  }
}
$npmCmd = Join-Path $nodeDir "npm.cmd"
if (-not (Test-Path $npmCmd)) {
  $nodeExe = (Get-Command node.exe -ErrorAction SilentlyContinue).Source
  if ($nodeExe) { $npmCmd = Join-Path (Split-Path $nodeExe) "npm.cmd" }
}
if (-not (Test-Path $npmCmd)) { throw "Node.js/npm não encontrado." }
& $npmCmd install -g @playwright/mcp | Out-Null
& npx -y playwright@latest install chromium | Out-Null

Step "Serviço do navegador"
$dir = "C:\jhow"
New-Item -ItemType Directory -Path $dir -Force | Out-Null
$chromium = Get-ChildItem "$env:LOCALAPPDATA\ms-playwright\chromium-*\chrome-win*\chrome.exe" -ErrorAction SilentlyContinue |
  Sort-Object LastWriteTime | Select-Object -Last 1
if ($chromium) { Set-Content -Path "$dir\chromium.txt" -Value $chromium.FullName -Encoding UTF8 }
$runner = @"
`$ErrorActionPreference = "Stop"
`$ts = (Get-Command tailscale.exe -ErrorAction SilentlyContinue).Source
if (-not `$ts) { `$ts = "C:\Program Files\Tailscale\tailscale.exe" }
`$ip = `$null
for (`$i = 0; `$i -lt 60; `$i++) {
  `$ip = (& `$ts ip -4 2>`$null | Select-Object -First 1)
  if (`$ip) { break }
  Start-Sleep -Seconds 5
}
if (-not `$ip) { Write-Host "Tailscale sem IP; faça login e reinicie a tarefa."; exit 1 }
`$ip = `$ip.Trim()
`$env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User")
Set-Location `$env:USERPROFILE
`$chrome = Get-Content "$dir\chromium.txt" -ErrorAction SilentlyContinue
if (`$chrome) {
  & npx -y @playwright/mcp@latest --host `$ip --port $Port --allowed-hosts "*" --browser chromium --executable-path "`$chrome" --user-data-dir "C:\jhow\browser-profile" *> "C:\jhow\browser.log"
} else {
  & npx -y @playwright/mcp@latest --host `$ip --port $Port --allowed-hosts "*" --browser $Browser --user-data-dir "C:\jhow\browser-profile" *> "C:\jhow\browser.log"
}
"@
Set-Content -Path "$dir\start-browser.ps1" -Value $runner -Encoding UTF8

$action = New-ScheduledTaskAction -Execute "powershell.exe" `
  -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$dir\start-browser.ps1`""
$trigger = New-ScheduledTaskTrigger -AtLogOn
Stop-ScheduledTask -TaskName "JhowBrowser" -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name='node.exe'" | Where-Object { $_.CommandLine -like "*playwright*" -and $_.CommandLine -like "*$Port*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Get-CimInstance Win32_Process | Where-Object { ($_.Name -eq 'msedge.exe' -or $_.Name -eq 'chrome.exe') -and $_.CommandLine -like "*$dir\browser-profile*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2
Register-ScheduledTask -TaskName "JhowBrowser" -Action $action -Trigger $trigger -RunLevel Highest -Force | Out-Null
Start-ScheduledTask -TaskName "JhowBrowser"

$loginScript = @'
$ErrorActionPreference = "Stop"
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$profile = Join-Path $dir "browser-profile"
`$chrome = Get-Content "$dir\chromium.txt" -ErrorAction SilentlyContinue
if (`$chrome) { $browser = $chrome; $proc = "chrome.exe" } else {
  $browser = @("$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe", "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
  $proc = "msedge.exe"
}
if (-not $browser) { exit 1 }
Stop-ScheduledTask -TaskName JhowBrowser -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name='$proc'" | Where-Object { $_.CommandLine -like "*$profile*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2
Start-Process $browser -ArgumentList @("--user-data-dir=$profile", "--no-first-run", "--new-window", "https://accounts.google.com/")
while (Get-CimInstance Win32_Process -Filter "Name='$proc'" | Where-Object { $_.CommandLine -like "*$profile*" }) { Start-Sleep -Seconds 2 }
Get-ChildItem $profile -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -like "Singleton*" -or $_.Name -eq "lockfile" } | Remove-Item -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 2
Start-ScheduledTask -TaskName JhowBrowser
'@
Set-Content -Path "$dir\login-browser.ps1" -Value $loginScript -Encoding UTF8
$loginAction = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$dir\login-browser.ps1`""
$sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$loginPrincipal = New-ScheduledTaskPrincipal -UserId $sid -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName "JhowLogin" -Action $loginAction -Principal $loginPrincipal -Force | Out-Null

New-NetFirewallRule -Name "Jhow-MCP-Tailnet" -DisplayName "Jhow MCP (Tailnet)" `
  -Direction Inbound -Protocol TCP -LocalPort $Port -RemoteAddress "100.64.0.0/10" -Action Allow -ErrorAction SilentlyContinue | Out-Null

Start-Sleep -Seconds 6
try {
  $null = Invoke-WebRequest "http://$ip`:$Port/sse" -Headers @{ Accept = "text/event-stream" } -TimeoutSec 8
  Write-Host "MCP do navegador respondendo em http://$ip`:$Port/sse" -ForegroundColor Green
} catch {
  Write-Host "MCP ainda não respondeu. Veja o Agendador de Tarefas > JhowBrowser." -ForegroundColor Yellow
}

$user = $env:USERNAME
Write-Host "`n================ RESUMO ================" -ForegroundColor Green
Write-Host "Tailscale IP : $ip"
Write-Host "SSH          : ssh $user@$ip"
Write-Host "MCP (brain)  : http://$ip`:$Port/sse"
Write-Host "========================================" -ForegroundColor Green
