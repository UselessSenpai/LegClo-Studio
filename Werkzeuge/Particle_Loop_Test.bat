@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Particle loop test (concentration lines). Report: Berichte\Particle_Loop_Test.txt
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\particle_loop_test.py" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" %*

