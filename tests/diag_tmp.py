"""Temporary: which priorities help while another program with normal priority keeps the core busy?"""
import os, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE)); P = "busy = subprocess"
VAR = {"drawing > pose program > others": [], "drawing = pose program > others": [(P, "K = __import__('ctypes').windll.kernel32; F = K.SetThreadPriority; RP._go_first = (lambda o: lambda on, raised=False: (lambda r: (F(__import__('ctypes').c_void_p(-2), 0), r)[1])(o(on, raised)))(RP._go_first); " + P)], "drawing > others = pose program": [(P, "s.pose_first = lambda on=None: None; " + P)]}
if sys.argv[1:2] == ["play"]:
    src = (HERE / "speed_one_core.py").read_text(encoding="utf-8")
    for a, b in VAR[sys.argv[2]]: assert src.count(a) == 1, a; src = src.replace(a, b)
    g = dict(__name__="x", __file__=str(HERE / "speed_one_core.py")); exec(compile(src, "speed_one_core.py", "exec"), g); g["play"]("ssse3", sys.argv[3], float(sys.argv[4]), 12.)
for r in range(2):
    for busy in ("1", ""):
        for sc, t in (("sc_main3_1", 0), ("cs_amorounagu_01", 285)):
            for v in VAR:
                q = subprocess.run([sys.executable, __file__, "play", v, sc, str(t)], capture_output=True, text=True, errors="replace", env=dict(os.environ, BUSY=busy)); print("== %-33s %-17s%s %s" % (v, sc, "BUSY" if busy else "    ", next((x for x in q.stdout.splitlines() if x.startswith("RESULT")), q.stderr[-900:])), flush=True)
