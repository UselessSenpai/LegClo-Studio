@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Buehnenversatz-Test (Schuetteln + Zoom-Rand): alter gegen neuen Renderer, erzeugt kein Video. Bericht: Szene_Voll_Test\versatz_test.txt, Bilder: Szene_Voll_Test\versatz_test\
rem Nicht gleichzeitig mit Engine_Clips_Pruefen laufen lassen.
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\story\engine_versatz_test.py" --root "%ROOT%" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" %*
pause
