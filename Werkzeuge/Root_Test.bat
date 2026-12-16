@echo off
chcp 65001 >nul
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
echo Prueft nur, ob adb im BlueStacks Root hat. Aendert nichts.
python -u "programme\root_test.py" %*
pause
