@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Auswahlmenue-Test (Watch-Weg ohne Fenster). Bericht: Berichte\Wahl_Test.txt
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\wahl_test.py" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" --szenen sc_main5_4,sc_main41_1,sc_main93_1,sc_event5_1_1 %*

