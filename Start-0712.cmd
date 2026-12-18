@echo off
setlocal
cd /d "%~dp0"
title World of Warships 0.7.12 - Offline
echo Starting 0.7.12 offline port and local battles.
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-0712.ps1" 2> "%~dp0server\state\game-start.log"
if errorlevel 1 (
 if /i "%~1"=="--hidden" exit /b 1
 type "%~dp0server\state\game-start.log"
 pause
 exit /b 1
)
