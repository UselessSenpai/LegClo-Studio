@echo off
chcp 65001 >nul
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
rem NUR LESEN: Spiel-Daten ausserhalb von resource auf Handy + BlueStacks auflisten (Stammdaten/Cache), kleine Dateien nach Daten\Geraet_Daten kopieren. Bericht: Berichte\Geraet_Daten_Liste.txt
python -m uv run --offline --python 3.12 --with UnityPy --with numpy python -u "programme\geraet_daten_liste.py"
echo.
echo Fertig. Bericht: Berichte\Geraet_Daten_Liste.txt
pause
