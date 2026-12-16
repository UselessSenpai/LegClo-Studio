@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Nur LESEN: holt einige Skripte vom Handy (Kabel) und vom Emulator (IP) nach ..\Diag_Skripte
set EMU=127.0.0.1:6610
set ADB=
where adb >nul 2>nul && set ADB=adb
if "%ADB%"=="" for /r "%~dp0..\..\Export-Tool" %%f in (adb.exe) do if exist "%%f" if "%ADB%"=="" set ADB=%%f
if "%ADB%"=="" (
  echo adb.exe nicht gefunden.
  pause
  exit /b 1
)
"%ADB%" connect %EMU% >nul
set QUELLE=/sdcard/Android/data/com.dmm.johren.ntk.legeclo/files/resource/adv/scenario
set ZIEL=%~dp0..\Diag_Skripte
if not exist "%ZIEL%\Emulator" mkdir "%ZIEL%\Emulator"
if not exist "%ZIEL%\Handy" mkdir "%ZIEL%\Handy"
set KABEL=
for /f "skip=1 tokens=1,2" %%a in ('"%ADB%" devices') do if "%%b"=="device" if not "%%a"=="%EMU%" if "%KABEL%"=="" set KABEL=%%a
echo Emulator: %EMU%   Handy (Kabel): %KABEL%
for %%n in (sc_main251_1 sc_main252_1 sc_main256_3 sc_main176_1 sc_main191_1 sc_event99_2_1 sc_event99_4_1 sc_main20_7 sc_main20_8) do (
  "%ADB%" -s %EMU% pull "%QUELLE%/%%n.evsc.bytes" "%ZIEL%\Emulator\%%n.evsc.bytes"
  if not "%KABEL%"=="" "%ADB%" -s %KABEL% pull "%QUELLE%/%%n.evsc.bytes" "%ZIEL%\Handy\%%n.evsc.bytes"
)
echo.
echo Fertig: %ZIEL%
pause
