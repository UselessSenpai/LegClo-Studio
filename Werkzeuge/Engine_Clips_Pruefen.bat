@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Alle Clips: rechnet jede baubare Szene komplett (klein) zu einem temporaeren Video, prueft es, loescht es wieder und sammelt alle Fehler in Szene_Voll_Test\engine_fehler.txt (fortsetzbar)
rem Beispiele:  Engine_Clips_Pruefen.bat   |   Engine_Clips_Pruefen.bat --zeit 120   |   Engine_Clips_Pruefen.bat --filter hs_   |   Engine_Clips_Pruefen.bat --neu
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\story\engine_clip_pruefung.py" --root "%ROOT%" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" %*
pause
