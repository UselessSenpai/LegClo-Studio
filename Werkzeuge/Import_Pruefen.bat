@echo off
chcp 65001 >nul
cd /d "%~dp0.."
if not exist Berichte mkdir Berichte
rem Prueft, was aus der zusaetzlichen Quelle noch nach resource gehoert (aendert nichts). Bericht: Berichte\import_pruefung.txt
python -m uv run --python 3.12 --with UnityPy --with pillow --with numpy python -c "import json,subprocess,sys;c=json.load(open('config.json',encoding='utf-8'));subprocess.run([sys.executable,'programme/import_source.py','--src',c['extra_source'],'--local',c['resource'],'--out',c['export'],'--dry'])"
echo.
echo Fertig - siehe Berichte\import_pruefung.txt.
pause
