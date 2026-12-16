@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Studio-Weg gegen Watch-Weg (beide frisch aus resource), Bild fuer Bild. Bericht: Berichte\Studio_Weg_Test.txt
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\studio_weg_test.py" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" %*

