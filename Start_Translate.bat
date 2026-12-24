@echo off
chcp 65001 >nul
cd /d "%~dp0"
call "programme\bootstrap.cmd"
if errorlevel 1 ( pause & exit /b 1 )
"%UV%" run --offline --python 3.12 %LC_PKGS% python -c "import PySide6.QtMultimedia, UnityPy, moderngl, cv2" >nul 2>&1
if errorlevel 1 (
  echo Loading the Python packages once (needs internet^) ...
  "%UV%" run --python 3.12 %LC_PKGS% python -c "print('Python packages ready')"
  if errorlevel 1 ( echo Python packages could not be loaded - check the internet connection and start again. & pause & exit /b 1 )
)
rem Janome chooses the readings above the kanji (furigana). Without it Translate starts too and takes the readings from its dictionary.
set "LC_JP=--with janome"
"%UV%" run --offline --python 3.12 %LC_PKGS% %LC_JP% python -c "import janome" >nul 2>&1
if errorlevel 1 (
  echo Loading the Japanese reading helper once, about 20 MB (needs internet^) ...
  "%UV%" run --python 3.12 %LC_PKGS% %LC_JP% python -c "import janome"
  if errorlevel 1 ( set "LC_JP=" & echo Not loaded - the furigana come from the dictionary only. )
)
echo Starting LegeClo Translate ...
"%UV%" run --offline --python 3.12 %LC_PKGS% %LC_JP% python "programme\translate_qt.py"
if errorlevel 1 (
  echo.
  echo LegeClo Translate stopped with an error - see the message above and Logs\Translate_log.txt.
  pause
)
