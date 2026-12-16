@echo off
chcp 65001 >nul
cd /d "%~dp0.."
if not exist Berichte mkdir Berichte
set RES=D:\Download\LegeClo Project\com.dmm.johren.ntk.legeclo\files\resource
python -m uv run --offline --python 3.12 --with UnityPy --with numpy --with opencv-python-headless python "programme\story\effekt_scan.py" --root "%CD%\.." --resource "%RES%"
if errorlevel 1 python -m uv run --python 3.12 --with UnityPy --with numpy --with opencv-python-headless python "programme\story\effekt_scan.py" --root "%CD%\.." --resource "%RES%"
echo.
echo Ergebnis steht in Export\effekte_bericht.txt
pause
