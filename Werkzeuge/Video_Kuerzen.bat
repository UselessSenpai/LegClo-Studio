@echo off
chcp 65001 >nul
rem Video_Kuerzen.bat: schneidet alles hinter ENDE ab, ohne Neu-Kodierung. Original bleibt unberuehrt.
rem Benutzung: Videodatei(en) auf diese Datei ziehen. Ergebnis: Name_kurz neben dem Original.
set "ENDE=1:40"
set "FF="
for %%I in ("%~dp0..\..") do set "ELTERN=%%~fI"
if exist "%ELTERN%\Export-Tool\tools\ffmpeg\ffmpeg-master-latest-win64-gpl\bin\ffmpeg.exe" set "FF=%ELTERN%\Export-Tool\tools\ffmpeg\ffmpeg-master-latest-win64-gpl\bin\ffmpeg.exe"
if defined FF goto gefunden
if exist "D:\Download\LegeClo Project\Export-Tool\tools\ffmpeg\ffmpeg-master-latest-win64-gpl\bin\ffmpeg.exe" set "FF=D:\Download\LegeClo Project\Export-Tool\tools\ffmpeg\ffmpeg-master-latest-win64-gpl\bin\ffmpeg.exe"
if defined FF goto gefunden
where ffmpeg >nul 2>nul
if not errorlevel 1 set "FF=ffmpeg"
if defined FF goto gefunden
echo ffmpeg wurde nicht gefunden. Gesucht wurde:
echo   %ELTERN%\Export-Tool\tools\ffmpeg\ffmpeg-master-latest-win64-gpl\bin\ffmpeg.exe
echo   D:\Download\LegeClo Project\Export-Tool\tools\ffmpeg\ffmpeg-master-latest-win64-gpl\bin\ffmpeg.exe
echo   ffmpeg im Systempfad
goto ende
:gefunden
echo ffmpeg: %FF%
if "%~1"=="" goto keine
:schleife
if "%~1"=="" goto ende
call :kuerzen "%~1"
shift
goto schleife
:kuerzen
echo.
echo Kuerze "%~1" auf %ENDE%
"%FF%" -y -v error -i "%~1" -t %ENDE% -map 0 -c copy "%~dpn1_kurz%~x1"
if errorlevel 1 echo FEHLER, siehe Meldung oben.
if not errorlevel 1 echo Fertig: "%~dpn1_kurz%~x1"
exit /b 0
:keine
echo Bitte Videodatei(en) auf diese Datei ziehen.
:ende
echo.
pause
