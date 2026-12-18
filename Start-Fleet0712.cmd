@echo off
setlocal
cd /d "%~dp0"
title World of Warships 0.7.12 - Offline Fleet
echo Starting 0.7.12 offline port and fleet battles.
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-0712.ps1" -Fleet 2> "%~dp0server\state\fleet-game-start.log"
if errorlevel 1 (
 type "%~dp0server\state\fleet-game-start.log"
 pause
 exit /b 1
)
