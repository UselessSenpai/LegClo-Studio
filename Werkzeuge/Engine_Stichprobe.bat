@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Stichproben: rechnet aus zufaelligen Szenen kurze Fenster wirklich zu Video, prueft sie und loescht alles wieder. Bericht (eine kleine Datei): Szene_Voll_Test\engine_stichprobe.txt
rem Beispiele:  Engine_Stichprobe.bat   |   Engine_Stichprobe.bat --anzahl 20   |   Engine_Stichprobe.bat --filter hs_ --seed 5
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\story\engine_stichprobe.py" --root "%ROOT%" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" %*
pause
