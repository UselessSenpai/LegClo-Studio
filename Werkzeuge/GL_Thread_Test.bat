@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Check of the OpenGL drawing thread (scene 1, then scene 2), report Berichte\GL_Thread_Test.txt
set UV_HTTP_TIMEOUT=20
del /q "Berichte\GL_Thread_Test.txt" 2>nul
python -m uv run --offline --python 3.12 --with numpy --with opencv-python-headless --with PySide6-Essentials --with PySide6-Addons --with moderngl --with glcontext python "programme\gl_thread_test.py" own
python -m uv run --offline --python 3.12 --with numpy --with opencv-python-headless --with PySide6-Essentials --with PySide6-Addons --with moderngl --with glcontext python "programme\gl_thread_test.py" shared
