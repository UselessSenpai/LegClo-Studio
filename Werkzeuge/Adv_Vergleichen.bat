@echo off
chcp 65001 >nul
cd /d "%~dp0.."
if not exist Berichte mkdir Berichte
set PYTHONIOENCODING=utf-8
python -m uv --version >nul 2>nul
if errorlevel 1 python -m pip install --user uv
echo === Vergleich: resource\adv (com.dmm...) gegen adv der Import-Quelle - es wird NICHTS veraendert ===
python -m uv run --python 3.12 --with UnityPy --with pillow python -u "programme\adv_neu.py" --tief
echo.
echo Fertig. Die Listen stehen in Berichte\Adv_Vergleich.txt
pause
