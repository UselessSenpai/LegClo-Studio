@echo off
chcp 65001 >nul
cd /d "%~dp0.."
if not exist Berichte mkdir Berichte
set PYTHONIOENCODING=utf-8
set INST=D:\Download\MuMuPlayerGlobal-15.0-1\MuMuPlayerGlobal-15.0-1
set LOKAL=D:\Download\LegeClo Project\com.dmm.johren.ntk.legeclo\files\resource
set ZIEL=D:\Download\MuMu_Extrakt
echo MuMu-Datenplatte (data.vdi) nur LESEN. Kopiert wird nur nach: %ZIEL%
echo Ohne Parameter: kopiert alles, was im lokalen resource-Ordner fehlt oder eine andere Groesse hat.
echo Mit Parametern (z.B. --liste oder --info) laeuft nur das Angegebene.
echo.
if "%~1"=="" (
  python -u "programme\mumu_extract.py" "%INST%" --ziel "%ZIEL%" --nur-neue "%LOKAL%"
) else (
  python -u "programme\mumu_extract.py" "%INST%" %*
)
echo.
echo Fertig. Liste: Berichte\MuMu_Liste.csv  -  Kopierte Dateien: %ZIEL%
pause
