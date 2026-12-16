@echo off
chcp 65001 >nul
cd /d "%~dp0.."
if not exist Berichte mkdir Berichte
set PYTHONIOENCODING=utf-8
rem Benutzung: Video auf diese Datei ziehen. Bericht und CSV liegen danach neben dem Video.
if "%~1"=="" (
  echo Bitte ein Video auf diese Datei ziehen.
  pause
  exit /b 1
)
python -m uv run --offline --python 3.12 --with numpy --with opencv-python-headless python -u "programme\ruckel_pruefen.py" %*
if errorlevel 1 python -m uv run --python 3.12 --with numpy --with opencv-python-headless python -u "programme\ruckel_pruefen.py" %*
echo.
pause
