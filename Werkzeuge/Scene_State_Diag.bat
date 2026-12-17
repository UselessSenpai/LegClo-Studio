@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Scene state diagnosis (blocker cases). Report: Berichte\Scene_State_Diag.txt
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\scene_state_diag.py" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" --items cs_richard_i_mizugi_01@226-236 %*

