@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Self-test of the new Watch window (pages, standing model, voice, one playback each), report Berichte\Watch_UI_Test.txt
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with PySide6-Addons --with moderngl --with glcontext --with cryptography python "programme\watch_ui_test.py"
