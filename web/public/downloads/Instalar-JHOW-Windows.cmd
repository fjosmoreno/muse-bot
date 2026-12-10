@echo off
setlocal
net session >nul 2>&1
if %errorlevel% neq 0 (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
echo Instalando o no do JHOW. Esta janela pode ficar aberta por alguns minutos...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0windows-jhow-node.ps1"
echo.
pause
