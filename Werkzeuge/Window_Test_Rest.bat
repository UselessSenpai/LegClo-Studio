@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Window test: remaining blocker scenes (shake+zoom, zoom+movie, usm, full richard/saji), whole scene. Report: Berichte\Window_Test.txt
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\window_test.py" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" --scenes cs_richard_i_mizugi_01 --t0 233 --seconds 3 --size 640x360 %*

