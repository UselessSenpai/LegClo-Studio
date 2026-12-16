@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
python -m uv run --offline --python 3.12 --with UnityPy --with numpy --with opencv-python-headless --with cryptography python -u "programme\story\sperren_liste.py" "%~dp0..\Export" "%~dp0Sperren.txt"
if errorlevel 1 python -m uv run --python 3.12 --with UnityPy --with numpy --with opencv-python-headless --with cryptography python -u "programme\story\sperren_liste.py" "%~dp0..\Export" "%~dp0Sperren.txt"
echo.
echo Fertig. Ergebnis in Sperren.txt
pause
