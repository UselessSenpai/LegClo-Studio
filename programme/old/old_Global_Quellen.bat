@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
python -m uv run --offline --python 3.12 --with UnityPy --with numpy python -u "programme\global_quellen.py" %*
if errorlevel 1 python -m uv run --python 3.12 --with UnityPy --with numpy python -u "programme\global_quellen.py" %*
echo.
echo Fertig. Bericht: Global_Quellen_Bericht.txt (und Global_Quellen.csv)
pause
