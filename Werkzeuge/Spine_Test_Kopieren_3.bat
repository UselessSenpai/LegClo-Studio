@echo off
chcp 65001 >nul
set P=D:\Download\LegeClo Project
mkdir "%P%\Spine_Test" 2>nul
for /d %%C in (000100101 000200102 900100300 900200300 900300300 900500300 900900300 901200300 902000300 902200305) do (
  for /d %%M in ("%P%\Export\Bild\characters\%%C\avatar\standing\export\st_*_material") do (
    copy /Y "%%M\*.png" "%P%\Spine_Test\" >nul
  )
)
echo Fertig. In Spine_Test liegen jetzt alle Stehbilder der Story-Kapitel 1.
pause
