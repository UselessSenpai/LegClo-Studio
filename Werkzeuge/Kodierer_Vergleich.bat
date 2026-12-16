@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Kodierer-Vergleich: libx264 gegen erkannten Hardware-Kodierer (NVENC), Zeit + Bildaehnlichkeit. Bericht: Szene_Voll_Test\kodierer_vergleich.txt
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set UV_HTTP_TIMEOUT=20
set PATH=%~dp0..\programme\tools\vgmstream;%PATH%
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\story\kodierer_vergleich.py" --root "%ROOT%" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" %*
pause
