@echo off
rem LegeClo first start, step 1: uv (Python manager) and Python - all inside Tools\ of the install folder, nothing installed in Windows.
rem Called by Start_Watch_Render.bat and Legacy\Start_Studio.bat. Sets UV and the uv folders; asks before downloading.
for %%I in ("%~dp0..") do set "LC_HOME=%%~fI"
set "LC_TOOLS=%LC_HOME%\Tools"
set "UV_CACHE_DIR=%LC_TOOLS%\uv-cache"
set "UV_PYTHON_INSTALL_DIR=%LC_TOOLS%\python"
set "UV_PYTHON_PREFERENCE=only-managed"
set "UV_PYTHON_BIN_DIR=%LC_TOOLS%\python\bin"
set "UV_TOOL_BIN_DIR=%LC_TOOLS%\uv\bin"
set "UV_LINK_MODE=copy"
set "UV_HTTP_TIMEOUT=60"
rem UnityPy stays at 1.25: 1.26.2 (29 Dec 2026) crashes while reading ordinary scripts of the game.
set "LC_PKGS=--with UnityPy~=1.25.0 --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with PySide6-Addons --with moderngl --with glcontext --with cryptography"
set "UV="
for /r "%LC_TOOLS%\uv" %%F in (uv.exe) do if exist "%%F" set "UV=%%F"
if defined UV exit /b 0
echo.
echo  LegeClo - first start
echo  ---------------------
echo  LegeClo needs Python and some Python packages. They are downloaded once into
echo     %LC_TOOLS%
echo  (uv from github.com/astral-sh/uv, Python 3.12 and packages, together about 600 MB).
echo  Nothing is installed in Windows.
echo.
set "LC_ANSW="
if defined LC_YES set "LC_ANSW=Y"
if not defined LC_YES set /p "LC_ANSW=Download now? [Y/N] "
if /i not "%LC_ANSW%"=="Y" if /i not "%LC_ANSW%"=="J" (
  echo Cancelled - LegeClo cannot start without Python.
  exit /b 1
)
if not exist "%LC_TOOLS%" mkdir "%LC_TOOLS%"
echo Downloading uv ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip' -OutFile '%LC_TOOLS%\uv.zip'; Expand-Archive -Force '%LC_TOOLS%\uv.zip' '%LC_TOOLS%\uv'; Remove-Item '%LC_TOOLS%\uv.zip'"
for /r "%LC_TOOLS%\uv" %%F in (uv.exe) do if exist "%%F" set "UV=%%F"
if not defined UV (
  echo uv could not be downloaded - check the internet connection and start again.
  exit /b 1
)
echo Downloading Python 3.12 ...
"%UV%" python install 3.12
if errorlevel 1 (
  echo Python could not be downloaded - check the internet connection and start again.
  exit /b 1
)
exit /b 0
