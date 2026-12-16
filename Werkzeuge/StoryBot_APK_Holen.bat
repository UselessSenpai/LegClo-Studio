@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Holt die auf BlueStacks INSTALLIERTE StoryBot-APK (Version steht im Dateinamen) nach ..\StoryBot-APK
set SERIAL=127.0.0.1:6610
set ADB=
where adb >nul 2>nul && set ADB=adb
if "%ADB%"=="" for /r "%~dp0..\..\Export-Tool" %%f in (adb.exe) do if exist "%%f" if "%ADB%"=="" set ADB=%%f
if "%ADB%"=="" (
  echo adb.exe nicht gefunden.
  pause
  exit /b 1
)
"%ADB%" connect %SERIAL%
set ZIEL=%~dp0..\..\StoryBot-APK
if not exist "%ZIEL%" mkdir "%ZIEL%"
echo Installierte StoryBot-Pakete:
"%ADB%" -s %SERIAL% shell pm list packages de.legeclo
echo Version:
"%ADB%" -s %SERIAL% shell dumpsys package de.legeclo.storybot.patched | findstr /i "versionName versionCode"
for /f "tokens=2 delims=:" %%p in ('"%ADB%" -s %SERIAL% shell pm path de.legeclo.storybot.patched') do set APKPFAD=%%p
echo APK auf dem Geraet: %APKPFAD%
"%ADB%" -s %SERIAL% pull %APKPFAD% "%ZIEL%\StoryBot_installiert.apk"
echo.
echo Fertig: %ZIEL%\StoryBot_installiert.apk
pause
