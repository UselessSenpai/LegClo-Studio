import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import acbcues as A
def cue_lengths(p):
    b = A.acb_bytes(p); top = A.utf(b)[0]
    ct = A.utf(bytes(top['CueTable'])); cn = A.utf(bytes(top['CueNameTable']))
    return {r['CueName']: ct[r['CueIndex']]['Length'] / 1000.0 for r in cn}
