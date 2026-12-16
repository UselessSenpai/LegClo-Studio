@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Gleichheit bisheriger Weg gegen schnellen Weg auf 7 weiteren Szenen (je 20 s). Bericht: Szene_Voll_Test\engine_gleich_test.txt
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set UV_HTTP_TIMEOUT=20
set PATH=%~dp0..\programme\tools\vgmstream;%PATH%
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\story\engine_gleich_test.py" --root "%ROOT%" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" --vergleich alt --bis 20 --szenen cs_aera_01,cs_saji_01,cs_ryofu_yukata_01,cs_rusalka_wedding_01,sc_main10_1,cs_charlotte_corday_01,cs_cu_chulainn_01 %*

