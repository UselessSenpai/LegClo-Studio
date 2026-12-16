@echo off
chcp 65001 >nul
cd /d "%~dp0.."
if not exist Berichte mkdir Berichte
set PYTHONIOENCODING=utf-8
python -m uv --version >nul 2>nul
if errorlevel 1 python -m pip install --user uv
set RUN=python -m uv run --python 3.12 --with UnityPy --with pillow python -u
echo === Schritt 1: Vergleich adv (Import-Quelle gegen resource) - es wird nichts veraendert ===
%RUN% "programme\adv_neu.py"
echo.
echo Bericht: Berichte\Adv_Vergleich.txt
echo.
echo Wenn du weitermachst (Studio dabei geschlossen lassen):
echo   2. Backup + Loeschen: alter resource\adv und alter Export-adv werden nach Sicherung_adv_... verschoben
echo   3. resource\adv wird durch den adv-Ordner der Import-Quelle ersetzt
echo   4. Pruefung   5. alles aus resource\adv neu nach Export umwandeln   6. Export alt gegen neu vergleichen
set /p J="Jetzt ersetzen und neu umwandeln? j/n: "
if /i "%J%"=="j" (
  %RUN% "programme\adv_neu.py" --anwenden
)
pause
