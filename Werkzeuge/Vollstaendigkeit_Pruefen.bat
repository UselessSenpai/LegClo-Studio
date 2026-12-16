@echo off
chcp 65001 >nul
cd /d "%~dp0.."
if not exist Berichte mkdir Berichte
python -m uv run --offline --python 3.12 --with UnityPy --with numpy --with opencv-python-headless python "programme\vollstaendig_pruefen.py"
if errorlevel 1 python -m uv run --python 3.12 --with UnityPy --with numpy --with opencv-python-headless python "programme\vollstaendig_pruefen.py"
echo.
echo Ergebnis steht in Berichte\Vollstaendig.txt
pause
