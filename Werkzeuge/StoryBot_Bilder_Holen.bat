@echo off
chcp 65001 >nul
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
echo Holt die StoryBot-Diagnosebilder aus BlueStacks automatisch (alle 30 s, nur neue). Fenster offen lassen, Strg+C beendet.
echo Ziel: ..\StoryBot_Diag\StoryBot   (einmalig nachsehen: StoryBot_Bilder_Holen.bat --einmal)
echo.
python -u "programme\storybot_bilder.py" %*
pause
