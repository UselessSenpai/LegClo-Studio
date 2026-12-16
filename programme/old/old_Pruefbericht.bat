@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m uv run --offline --python 3.12 --with UnityPy --with numpy --with opencv-python-headless python "programme\pruefbericht.py" %*
if errorlevel 1 python -m uv run --python 3.12 --with UnityPy --with numpy --with opencv-python-headless python "programme\pruefbericht.py" %*
echo.
echo Ergebnis steht in Pruefbericht.txt
pause
