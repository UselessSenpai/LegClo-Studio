@echo off
chcp 65001 >nul
set P=D:\Download\LegeClo Project
set A=%P%\Legeclo Resources-20261123T180342Z-1-001\resource\scenario
set B=%P%\com.dmm.johren.ntk.legeclo\files\resource\scenario
set O=%P%\LegeClo-Studio\Szenen_Vergleich.txt
echo Drive-Ordner: > "%O%"
dir /b "%A%" | find /c /v "" >> "%O%"
echo Handy-Dump: >> "%O%"
dir /b "%B%" | find /c /v "" >> "%O%"
echo ---- nur im Drive-Ordner: >> "%O%"
dir /b "%A%" > "%TEMP%\a.txt"
dir /b "%B%" > "%TEMP%\b.txt"
findstr /v /i /x /g:"%TEMP%\b.txt" "%TEMP%\a.txt" >> "%O%"
echo ---- nur im Handy-Dump: >> "%O%"
findstr /v /i /x /g:"%TEMP%\a.txt" "%TEMP%\b.txt" >> "%O%"
echo ---- Dateien mit anderer Groesse: >> "%O%"
for %%F in ("%A%\*") do if exist "%B%\%%~nxF" for %%G in ("%B%\%%~nxF") do if not "%%~zF"=="%%~zG" echo %%~nxF %%~zF %%~zG >> "%O%"
echo Fertig: %O%
pause
