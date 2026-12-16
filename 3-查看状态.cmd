@echo off
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0MaiBot\switch.ps1" status
pause
