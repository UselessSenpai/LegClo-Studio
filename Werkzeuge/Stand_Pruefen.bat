@echo off
chcp 65001 >nul
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
rem NUR LESEN: (1) Resource-Abgleich als Trockenlauf (Bericht in Berichte\Abgleich_aktuell), (2) EN-Pruefung der lokal nicht-englischen Skripte auf Handy + BlueStacks (Berichte\EN_Pruefung_Bericht.txt)
if not exist "Berichte\Abgleich_aktuell" mkdir "Berichte\Abgleich_aktuell"
python -m uv run --offline --python 3.12 --with UnityPy --with numpy python -u "programme\en_geraete_pruefen.py"
python -m uv run --offline --python 3.12 --with UnityPy --with numpy python -u "programme\resource_abgleich.py" --ausgabe "Berichte\Abgleich_aktuell"
echo.
echo Fertig. Berichte: Berichte\Abgleich_aktuell und Berichte\EN_Pruefung_Bericht.txt
pause
