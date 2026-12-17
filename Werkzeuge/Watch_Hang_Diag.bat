@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Diagnosis of the Watch hang: same preparation as Watch, report Berichte\Watch_Hang_Diag.txt
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with PySide6-Addons --with moderngl --with glcontext --with cryptography python "programme\watch_hang_diag.py" cs_agnes_boulanger_02 sc_main1_1
