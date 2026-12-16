@echo off
chcp 65001 >nul
cd /d "%~dp0.."
if not exist Berichte mkdir Berichte
set PYTHONIOENCODING=utf-8
set EXP=%CD%\..\Export
set RES=%CD%\..\com.dmm.johren.ntk.legeclo\files\resource
echo === Schritt 1: Pruefung gegen die fileInfo (es wird nichts veraendert) ===
python -u "programme\export_duplikate.py" "%EXP%" "%RES%" "%CD%\Berichte\Duplikate_Bericht.txt"
if errorlevel 1 python -m uv run --python 3.12 python -u "programme\export_duplikate.py" "%EXP%" "%RES%" "%CD%\Berichte\Duplikate_Bericht.txt"
echo.
echo Bericht: Berichte\Duplikate_Bericht.txt
echo Aufraeumen: falsch abgelegte Dateien werden an den richtigen Ort verschoben, byte-gleiche falsche Kopien geloescht, leere Ordner entfernt.
set /p J="Jetzt aufraeumen? j/n: "
if /i not "%J%"=="j" goto ende
set G=
echo.
echo Reste, die die fileInfo nicht sicher zuordnet (Abschnitt D2 im Bericht), koennen nach bester Naehe einsortiert werden (nur verschieben, Protokoll: Verschiebe_Protokoll.txt).
set /p K="Reste auch grob einsortieren? j/n: "
if /i "%K%"=="j" set G=--grob
python -u "programme\export_duplikate.py" "%EXP%" "%RES%" "%CD%\Berichte\Duplikate_Bericht.txt" --anwenden %G%
:ende
pause
