@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Diagnose Watch/Render: was fehlt den Szenen im Arbeitsordner "Watch Test\_Arbeit" und wo liegt es laut fileInfo (Bericht: Watch Test\_Arbeit\watch_diagnose.txt). Erzeugt kein Video.
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set UV_HTTP_TIMEOUT=20
set PATH=%~dp0..\programme\tools\vgmstream;%PATH%
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\story\watch_diagnose.py" --arbeit "%~dp0..\Watch Test\_Arbeit" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" %*
pause
