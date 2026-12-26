@echo off
rem Brings LegeClo to the newest version from GitHub. Game files, exports, settings and own translations are not touched. Result: Logs\Update_log.txt
setlocal
set "U=%TEMP%\LegeClo_Update_%RANDOM%%RANDOM%.ps1"
copy /y "%~dp0programs\update.ps1" "%U%" >nul
if errorlevel 1 ( echo The file programs\update.ps1 is missing. & pause & exit /b 1 )
start "LegeClo Update" /d "%TEMP%" powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%U%" -Root "%~dp0."
exit
