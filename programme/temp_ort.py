"""Ort fuer alles Voruebergehende von LegeClo (Arbeitsordner, Teile, Ablaufplaene, Testvideos): <Projekt>\\_Temp_LegeClo auf dem Laufwerk des Projekts
statt %TEMP% auf C: (16.12.: C: hatte nur noch 0,4 GB frei -> "No space left on device"). Alles darin wird nach Gebrauch geloescht wie vorher im Temp-Ordner.
setze() stellt tempfile und TEMP/TMP (fuer Unterprozesse) darauf um."""
import os, tempfile
from pathlib import Path
PROJEKT = Path(__file__).resolve().parent.parent.parent


def basis():
    d = PROJEKT / '_Temp_LegeClo'; d.mkdir(exist_ok=True); return d


def setze():
    d = str(basis()); tempfile.tempdir = d; os.environ['TEMP'] = os.environ['TMP'] = d; return d
