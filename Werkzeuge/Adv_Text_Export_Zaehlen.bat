@echo off
chcp 65001 >nul
cd /d "%~dp0.."
if not exist Berichte mkdir Berichte
set PYTHONIOENCODING=utf-8
python -m uv run --offline --python 3.12 --with UnityPy --with numpy python -u "programme\adv_text_export.py" --zaehlen %*
if errorlevel 1 python -m uv run --python 3.12 --with UnityPy --with numpy python -u "programme\adv_text_export.py" --zaehlen %*
echo.
echo Fertig. Bericht: Berichte\Adv_Text_Export_Bericht.txt
pause
