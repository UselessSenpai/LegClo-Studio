@echo off
chcp 65001 >nul
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
echo Sucht im BlueStacks, wo das Spiel seine Stammdaten (Voice-Texte u. a.) ablegt. Nur Lesen.
python -u "programme\master_suche.py" %*
pause
