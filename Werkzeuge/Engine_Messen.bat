@echo off
chcp 65001 >nul
rem Startet das Studio mit Engine-Diagnose: in der Konsole erscheinen [warum]-Zeilen (warum ein Teil NICHT den schnellen Weg nimmt) und [Zeit]-Zeilen (ms je Bild).
rem Danach eine kurze Szene produzieren (z. B. cs_astaroth_02) und die Konsole an Claude schicken.
set LEGECLO_WARUM=1
call "%~dp0..\Start_Studio.bat"
