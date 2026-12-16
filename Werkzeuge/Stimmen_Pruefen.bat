@echo off
chcp 65001 >nul
cd /d "%~dp0.."
if not exist Berichte mkdir Berichte
set PYTHONIOENCODING=utf-8
echo Prueft die Charakter-Stimmen (chb, chc, chs): ACB lokal vorhanden, WAV-Export vollstaendig. Nur Lesen.
echo.
python -m uv run --offline --python 3.12 --with UnityPy python -u "programme\stimmen_pruefen.py" %*
if errorlevel 1 python -m uv run --python 3.12 --with UnityPy python -u "programme\stimmen_pruefen.py" %*
echo.
echo Fertig. Bericht: Berichte\Stimmen_Pruefung.txt
pause
