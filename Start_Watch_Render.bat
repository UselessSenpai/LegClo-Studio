@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem LegeClo Watch/Render: schlanke Fassung des Studios (Szene waehlen, Render-Einstellungen, Quellpfad, Ausgabe, Haken 'Clips speichern').
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with PySide6-Addons --with moderngl --with glcontext --with cryptography python "programme\watch_qt.py"
if errorlevel 1 (
  echo Offline-Start fehlgeschlagen, versuche online ...
  python -m uv run --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with PySide6-Addons --with moderngl --with glcontext --with cryptography python "programme\watch_qt.py"
  if errorlevel 1 pause
)
