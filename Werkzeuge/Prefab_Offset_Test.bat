@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Prefab offset test, then window build of the zoom-edge scene with a fog prefab. Reports: Berichte\Prefab_Offset_Test.txt, Berichte\Window_Test.txt
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\prefab_offset_test.py" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource"

python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\window_test.py" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" --scenes cs_gabriel_halloween_02 --t0 108 --seconds 10 --size 640x360
