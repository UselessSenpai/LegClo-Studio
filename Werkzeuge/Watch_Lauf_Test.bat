@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Watch-Lauf ohne Oberflaeche (genau wie Watch: leerer temporaerer Arbeitsordner, --live). Bericht: Berichte\Watch_Lauf_Test.txt
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\watch_lauf_test.py" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" %*
pause
