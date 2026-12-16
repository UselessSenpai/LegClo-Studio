@echo off
chcp 65001 >nul
cd /d "%~dp0.."
if not exist Berichte mkdir Berichte
set PYTHONIOENCODING=utf-8
echo Holt Schritt 6 nach (Export alt gegen neu vergleichen) und entfernt eine uebrig gebliebene Sperre sync_busy.flag.
echo Es wird nichts umgewandelt oder verschoben. Vorher bitte alle Studio-/Umwandlungsfenster schliessen.
python -m uv run --python 3.12 --with UnityPy --with pillow python -u "programme\adv_neu.py" --pruefen
echo.
echo Bericht: Berichte\Adv_Export_Vergleich.txt
pause
