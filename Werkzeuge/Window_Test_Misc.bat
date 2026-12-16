@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Window test: figure 999 + single error scenes. Report: Berichte\Window_Test.txt
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\window_test.py" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" --scenes cs_arthur_01,cs_arthur_christmas_01,cs_baphomet_01,cs_baphomet_02,cs_benkei_2nd_01,cs_richard_i_mizugi_01,cs_saji_valentine_02 --seconds 6 %*

