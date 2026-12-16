@echo off
chcp 65001 >nul
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
echo Prueft per fileInfo, ob alle Kampf-/Effektdateien im resource-Ordner vorhanden sind. Nur Lesen.
python -u "programme\kampfeffekte_pruefen.py" %*
pause
