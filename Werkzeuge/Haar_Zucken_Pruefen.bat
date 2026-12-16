@echo off
chcp 65001 >nul
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
rem Benutzung: Video auf diese Datei ziehen. Optional davor: set VON=0 und set BIS=40 (Sekunden), Standard 0 bis 40.
rem Misst nur Zahlen (gegenlaeufige Pixel, doppelte Bilder, Ort im Bild). Bericht: <Video>_Zucken.txt neben dem Video.
if "%~1"=="" (
  echo Bitte ein Video auf diese Datei ziehen.
  pause
  exit /b 1
)
if "%VON%"=="" set VON=0
if "%BIS%"=="" set BIS=40
python -m uv run --offline --python 3.12 --with numpy --with opencv-python-headless python -u "programme\haar_zucken.py" "%~1" --von %VON% --bis %BIS%
if errorlevel 1 python -m uv run --python 3.12 --with numpy --with opencv-python-headless python -u "programme\haar_zucken.py" "%~1" --von %VON% --bis %BIS%
echo.
pause
