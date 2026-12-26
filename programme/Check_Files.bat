@echo off
rem Checks the game files in the background and writes Logs\File_check.txt. The window closes by itself.
chcp 65001 >nul
cd /d "%~dp0.."
call "programme\bootstrap.cmd"
if errorlevel 1 ( pause & exit /b 1 )
start "LegeClo file check" /min /belownormal cmd /c ""%UV%" run --offline --python 3.12 %LC_PKGS% python "programme\check_files.py""
