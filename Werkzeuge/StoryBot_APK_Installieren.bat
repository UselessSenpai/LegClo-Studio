@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Installiert die neueste StoryBot-APK aus ..\..\StoryBot-APK auf BlueStacks (per adb, ueberschreibt die alte Version)
set SERIAL=127.0.0.1:6610
set ADB=
where adb >nul 2>nul && set ADB=adb
if "%ADB%"=="" for /r "%~dp0..\..\Export-Tool" %%f in (adb.exe) do if exist "%%f" if "%ADB%"=="" set ADB=%%f
if "%ADB%"=="" (
  echo adb.exe nicht gefunden.
  pause
  exit /b 1
)
set QUELLE=%~dp0..\..\StoryBot-APK
set APK=
for /f "delims=" %%a in ('dir /b /o-n "%QUELLE%\LegeClo-StoryBot-*.apk"') do (
  set "APK=%QUELLE%\%%a"
  goto weiter
)
:weiter
if "%APK%"=="" (
  echo Keine LegeClo-StoryBot-*.apk in %QUELLE% gefunden.
  pause
  exit /b 1
)
echo APK: %APK%
"%ADB%" connect %SERIAL%
"%ADB%" -s %SERIAL% install -r -d "%APK%"
if errorlevel 1 goto fehler
goto ende
:fehler
echo.
echo Installation fehlgeschlagen. Falls die alte StoryBot-Version (anderer Schluessel) drauf ist,
echo muss sie einmal deinstalliert werden (App-Einstellungen gehen dabei verloren).
choice /c JN /m "Alte StoryBot-App jetzt deinstallieren und neu installieren"
if errorlevel 2 goto ende
"%ADB%" -s %SERIAL% uninstall de.legeclo.storybot.patched
"%ADB%" -s %SERIAL% install "%APK%"
:ende
echo.
echo Installiert ist jetzt:
"%ADB%" -s %SERIAL% shell dumpsys package de.legeclo.storybot.patched | findstr /i "versionName"
pause
