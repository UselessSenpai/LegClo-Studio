@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem GPU-Weg gegen CPU-Weg vergleichen (Abweichung, Tempo) (nur Lesen, erzeugt kein Video; Bericht in Szene_Voll_Test)
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set SZ=%1
if "%SZ%"=="" set /p SZ=Szene (z. B. cs_sugawara_no_michizane_03): 
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\story\engine_gl_test.py" %SZ% --root "%ROOT%" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" --zeiten 2,8,12,20
pause
