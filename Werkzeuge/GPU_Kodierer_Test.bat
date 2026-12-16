@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem NUR MESSEN: Grafikkarte, Hardware-Kodierer (NVENC/AMF/QSV) gegen libx264. Bericht: Berichte\GPU_Kodierer_Test.txt
python "programme\gpu_kodierer_test.py"
pause
