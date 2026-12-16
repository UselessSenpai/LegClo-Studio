@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Window test: short real video windows of given scenes. Report: Berichte\Window_Test.txt
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\window_test.py" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" --scenes cs_odin_valentine_01,cs_odin_valentine_02,cs_odin_valentine_03,cs_elizabeth_bathory_valentine_01 --seconds 40 %*

