@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Prueft die Figuren-Posen einer Szene Bild fuer Bild auf Zucken (nur Lesen, kein Video; Bericht in Szene_Voll_Test)
rem Optional vorher: set BIS=40  (Sekunden, Standard 20)   set VON=0
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set SZ=%1
if "%SZ%"=="" set /p SZ=Szene (z. B. hs_sugawara_no_michizane_mo_0304): 
if "%VON%"=="" set VON=0
if "%BIS%"=="" set BIS=20
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\story\engine_figur_pruefen.py" %SZ% --root "%ROOT%" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" --von %VON% --bis %BIS%
pause
