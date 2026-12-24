@echo off
chcp 65001 >nul
cd /d "%~dp0.."
call "programme\bootstrap.cmd"
if errorlevel 1 ( pause & exit /b 1 )
"%UV%" run --offline --python 3.12 %LC_PKGS% python -c "import PySide6.QtMultimedia, UnityPy, moderngl, cv2" >nul 2>&1
if errorlevel 1 (
  echo Loading the Python packages once (needs internet^) ...
  "%UV%" run --python 3.12 %LC_PKGS% python -c "print('Python packages ready')"
  if errorlevel 1 ( echo Python packages could not be loaded - check the internet connection and start again. & pause & exit /b 1 )
)
echo Starting LegeClo Studio ...
"%UV%" run --offline --python 3.12 %LC_PKGS% python "programme\studio_qt.py"
if errorlevel 1 (
  echo.
  echo LegeClo Studio stopped with an error - see the message above and the Log page / Reports.
  pause
)
