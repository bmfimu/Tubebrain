@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0START_TUBEBRAIN.ps1"
if errorlevel 1 (
  echo.
  echo TubeBrain stopped with an error.
  pause
)
