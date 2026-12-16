@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python wurde nicht gefunden. Bitte Python installieren und neu starten.
  pause
  exit /b 1
)
echo [1/3] Aufraeumen...
python "programme\aufraeumen.py"
echo [2/3] Pruefe uv...
python -m uv --version >nul 2>nul
if errorlevel 1 python -m pip install --user uv
echo [3/3] Starte Studio (erster Start kann dauern; offline aus Cache) ...
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\studio_qt.py"
if errorlevel 1 (
  echo Offline-Start fehlgeschlagen, versuche online ...
  python -m uv run --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\studio_qt.py"
)
if errorlevel 1 (
  echo.
  echo Fehler beim Start - Meldung oben lesen.
  pause
)
