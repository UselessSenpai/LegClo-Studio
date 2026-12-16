@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem NUR LESEN: freier Platz und LegeClo-Reste im Temp-Ordner. Bericht: Berichte\Temp_Speicher.txt
python "programme\temp_speicher.py"
pause
