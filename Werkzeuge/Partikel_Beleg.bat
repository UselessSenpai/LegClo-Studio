@echo off
chcp 65001 >nul
cd /d "%~dp0.."
if not exist Berichte mkdir Berichte
set PYTHONIOENCODING=utf-8
echo Liest die Werte der Konzentrationslinien (Partikel-Prefabs) aus dem Spielordner. Nur Lesen.
echo.
python -m uv run --offline --python 3.12 --with UnityPy python -u "programme\partikel_beleg.py" %*
if errorlevel 1 python -m uv run --python 3.12 --with UnityPy python -u "programme\partikel_beleg.py" %*
echo.
echo Fertig. Bericht: Berichte\Partikel_Beleg.txt
pause
