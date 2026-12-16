@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m uv run --offline --python 3.12 --with UnityPy --with numpy python "programme\skel_scale.py"
if errorlevel 1 python -m uv run --python 3.12 --with UnityPy --with numpy python "programme\skel_scale.py"
echo.
echo Ergebnis steht in Skel_Scale.txt
