@echo off
chcp 65001 >nul
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
echo Sucht den BlueStacks-Ordner (Registry) und zeigt nur Root-/ADB-Zeilen der bluestacks.conf. Nur Lesen.
python -u "programme\bluestacks_pfad.py" %*
pause
