@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Prueft ALLE Szenen auf Abbrueche (Zusammenspiel/Beleg fehlt), ohne zu rendern. Bericht: Szene_Voll_Test\engine_blocker_scan.txt und .json (je Szene baubar ja/nein + Grund)
rem Optional: Blocker_Pruefen.bat hs_    (nur Szenen mit diesem Namensteil)    set GENAU=1 = jedes Bild pruefen (langsamer)
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set FLT=%1
set EXTRA=
if "%GENAU%"=="1" set EXTRA=--genau
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\story\engine_blocker_scan.py" --root "%ROOT%" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" --filter "%FLT%" %EXTRA%
pause
