@echo off
chcp 65001 >nul
cd /d "%~dp0.."
if not exist Berichte mkdir Berichte
set PYTHONIOENCODING=utf-8
echo === adv nachbessern: fehlgeschlagene Dateien aus dem Bericht erneut umwandeln (neue Dateien, keine alten) ===
python -m uv run --python 3.12 --with UnityPy --with pillow python -u "programme\adv_nachbessern.py"
pause
