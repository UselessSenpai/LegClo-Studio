@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Zoom edge diagnosis. Report: Berichte\Zoom_Edge_Diag.txt
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\zoom_edge_diag.py" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" --scenes cs_cu_chulainn_01,cs_gabriel_halloween_02,cs_konohanasakuyahime_01,cs_okita_souji_01 %*

