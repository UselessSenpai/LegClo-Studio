@echo off
chcp 65001 >nul
cd /d "%~dp0.."
if not exist Berichte mkdir Berichte
set PYTHONIOENCODING=utf-8
echo Suche in den Bundle-Daten (resource). Ohne Angabe wird nach richard_i1 gesucht.
echo Anderer Name: Daten_Suche.bat hs_lancelot
echo.
python -m uv run --offline --python 3.12 --with UnityPy python -u "programme\daten_suche.py" %*
if errorlevel 1 python -m uv run --python 3.12 --with UnityPy python -u "programme\daten_suche.py" %*
echo.
echo Fertig. Bericht: Berichte\Daten_Suche.txt
pause
