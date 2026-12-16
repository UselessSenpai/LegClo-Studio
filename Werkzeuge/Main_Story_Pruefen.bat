@echo off
chcp 65001 >nul
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
rem NUR LESEN: Hauptstory (sc_main) auf BlueStacks/Handy - Sprache und Ladedatum je Kapitel. Bericht: Berichte\Main_Story_Bericht.txt
python -m uv run --offline --python 3.12 --with UnityPy --with numpy python -u "programme\main_story_pruefen.py"
echo.
echo Fertig. Bericht: Berichte\Main_Story_Bericht.txt
pause
