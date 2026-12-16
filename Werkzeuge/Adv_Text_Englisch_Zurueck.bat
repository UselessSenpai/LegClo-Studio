@echo off
chcp 65001 >nul
cd /d "%~dp0.."
if not exist Berichte mkdir Berichte
set PYTHONIOENCODING=utf-8
python -m uv run --offline --python 3.12 --with UnityPy --with numpy python -u "programme\adv_text_englisch.py" %*
if errorlevel 1 python -m uv run --python 3.12 --with UnityPy --with numpy python -u "programme\adv_text_englisch.py" %*
echo.
echo --- Export aktualisieren ---
python -m uv run --offline --python 3.12 --with UnityPy --with numpy python -u "programme\adv_text_export.py"
if errorlevel 1 python -m uv run --python 3.12 --with UnityPy --with numpy python -u "programme\adv_text_export.py"
echo.
echo Fertig. Berichte: Berichte\Adv_Text_Englisch_Bericht.txt und Berichte\Adv_Text_Export_Bericht.txt
pause
