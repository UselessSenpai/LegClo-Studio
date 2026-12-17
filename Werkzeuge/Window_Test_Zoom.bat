@echo off
chcp 65001 >nul
cd /d "%~dp0.."
rem Window test: zoom-edge scenes, whole scene. Report: Berichte\Window_Test.txt
for %%i in ("%~dp0..\..") do set ROOT=%%~fi
set UV_HTTP_TIMEOUT=20
python -m uv run --offline --python 3.12 --with UnityPy --with pillow --with numpy --with opencv-python-headless --with PySide6-Essentials --with moderngl --with glcontext --with cryptography python "programme\window_test.py" --resource "%ROOT%\com.dmm.johren.ntk.legeclo\files\resource" --scenes cs_amaterasu_link_01,cs_anastasia_gakuen_01,cs_apollon_2nd_01,cs_apollon_christmas_01,cs_cath_01,cs_cu_chulainn_01,cs_gabriel_halloween_02,cs_konohanasakuyahime_01,cs_okita_souji_01 --seconds 400 --size 640x360 %*

