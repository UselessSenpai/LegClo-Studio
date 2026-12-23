"""Place for everything temporary (work folders, parts, scene plans): _Temp inside the install folder instead of %TEMP% on C:
(16 Dec: C: had only 0.4 GB left -> "No space left on device"). Everything in it is deleted after use.
activate() points tempfile and TEMP/TMP (for sub processes) to it."""
import os, tempfile
from pathlib import Path
import paths


def base():
    """17.12.: _Temp inside the install folder (before: _Temp_LegeClo in the project folder above it)."""
    d = paths.TEMP; d.mkdir(exist_ok=True); return d


def activate():
    d = str(base()); tempfile.tempdir = d; os.environ['TEMP'] = os.environ['TMP'] = d; return d
