@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Blocker-Inventur: alle Szenen auf Abbruch-Stellen (Zusammenspiel/Beleg) absuchen - nur Lesen, kein Video. Bericht: Szene_Voll_Test\engine_blocker_scan.txt
rem Beispiele:  Engine_Blocker_Pruefen.bat   |   Engine_Blocker_Pruefen.bat --filter hs_   |   Engine_Blocker_Pruefen.bat --ordner Skripte_JP --max 100
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\story\engine_blocker_scan.py" --root "%ROOT%" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" %*
pause
