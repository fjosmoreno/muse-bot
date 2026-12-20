param(
  [string]$Code = "",
  [string]$Server = "https://jhowbot.com.br",
  [string]$Name = $env:COMPUTERNAME,
  [string]$AllowedRoots = "",
  [switch]$NoShell
)

$ErrorActionPreference = "Stop"
if (-not $Code) { throw "Informe o código de pareamento com -Code (veja a página /agent do Jhow)." }
$Server = $Server.TrimEnd("/")
$Dir = Join-Path $env:APPDATA "JhowBridge"
$Agent = Join-Path $Dir "agent.js"
New-Item -ItemType Directory -Path $Dir -Force | Out-Null

function Get-NodeMajor([string]$exe) {
  try { return [int](& $exe -p "process.versions.node.split('.')[0]") } catch { return 0 }
}

function Find-Node {
  $cmd = Get-Command node.exe -ErrorAction SilentlyContinue
  if ($cmd -and (Get-NodeMajor $cmd.Source) -ge 22) { return $cmd.Source }
  if (Get-Command winget.exe -ErrorAction SilentlyContinue) {
    Write-Host "Instalando Node.js LTS via winget…"
    & winget install --id OpenJS.NodeJS.LTS -e --accept-source-agreements --accept-package-agreements | Out-Null
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
    $cmd = Get-Command node.exe -ErrorAction SilentlyContinue
    if ($cmd -and (Get-NodeMajor $cmd.Source) -ge 22) { return $cmd.Source }
  }
  Write-Host "Baixando Node.js LTS…"
  $arch = if ($env:PROCESSOR_ARCHITECTURE -eq "ARM64") { "arm64" } else { "x64" }
  try {
    $index = Invoke-RestMethod -Uri "https://nodejs.org/dist/index.json" -UseBasicParsing
    $entry = $index | Where-Object { $_.lts -and ($_.files -contains "win-$arch-zip") } | Select-Object -First 1
    if (-not $entry) { $entry = $index | Where-Object { $_.lts } | Select-Object -First 1 }
    if (-not $entry) { throw "índice do Node.js sem versão LTS" }
    $version = $entry.version
    $zip = Join-Path $env:TEMP "node-$version-win-$arch.zip"
    Invoke-WebRequest -UseBasicParsing -Uri "https://nodejs.org/dist/$version/node-$version-win-$arch.zip" -OutFile $zip
    $unzip = Join-Path $Dir "node"
    if (Test-Path $unzip) { Remove-Item $unzip -Recurse -Force }
    Expand-Archive -Path $zip -DestinationPath $unzip -Force
    $nodeExe = Get-ChildItem $unzip -Recurse -Filter node.exe | Select-Object -First 1
    if (-not $nodeExe) { throw "node.exe não encontrado no zip" }
    return $nodeExe.FullName
  } catch {
    throw "Não consegui instalar o Node.js. Instale o Node.js 22 LTS e rode de novo: $($_.Exception.Message)"
  }
}

$node = Find-Node
if ((Get-NodeMajor $node) -lt 22) { throw "Node.js 22 ou superior é necessário." }

Write-Host "Baixando o Jhow Desktop Bridge…"
Invoke-WebRequest -UseBasicParsing -Uri "$Server/agent/bridge.js" -OutFile $Agent

$pairArgs = @($Agent, "--server", $Server, "--pair", $Code, "--pair-only", "--name", $Name)
if ($AllowedRoots) { $pairArgs += @("--allowed-roots", $AllowedRoots) }
if ($NoShell) { $pairArgs += "--no-shell" }
Write-Host "Pareando com o Jhow…"
& $node @pairArgs
if ($LASTEXITCODE -ne 0) { throw "o pareamento falhou (código $LASTEXITCODE)" }

$start = Join-Path $Dir "start-bridge.ps1"
$startBody = @"
`$ErrorActionPreference = "Continue"
& "$node" "$Agent" *>> "$Dir\bridge.log"
"@
Set-Content -Path $start -Value $startBody -Encoding UTF8

# Startup folder: works for a normal user and does not require elevation.
$startup = [Environment]::GetFolderPath("Startup")
$cmd = Join-Path $startup "JhowBridge.cmd"
$cmdBody = "@echo off`r`nstart `"`" powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$start`"`r`n"
Set-Content -Path $cmd -Value $cmdBody -Encoding ASCII
Start-Process powershell.exe -WindowStyle Hidden -ArgumentList @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$start`"")

Write-Host ""
Write-Host "Pronto. O Jhow agora pode acessar esta máquina pela ferramenta desktop."
Write-Host "Log: $Dir\bridge.log"
