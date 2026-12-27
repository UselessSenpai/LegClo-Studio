"""Temporary: Python's own time per picture with several processor cores, version 0.1.60 against now. The drawing itself is left out (as with a fast graphics card)."""
import os, re, statistics, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
if sys.argv[1:2] == ["play"]:
    prog, var, cores, scene, start = sys.argv[2:7]; sys.path.insert(0, str(HERE)); src = (HERE / "speed_one_core.py").read_text(encoding="utf-8"); import common
    if prog != "now": sys.path[:] = [p for p in sys.path if not p.startswith(str(common.PROGRAMS))]; common.PROGRAMS = Path(prog); sys.path[:0] = [prog + "/story", prog]
    def rep(a, b):
        global src
        assert src.count(a) >= 1, a; src = src.replace(a, b)
    if int(cores): rep("2 if os.cpu_count() > 1 else 1)", cores + ")")
    else: rep("was = one_core();", "was = '';")
    rep('os.environ["LEGECLO_THREADS"] = "1"', "pass"); iv = {"as it is": "", "0.5 ms": "s.switch_after = lambda x: sys.setswitchinterval(.0005); ", "5 ms": "s.switch_after = lambda x: sys.setswitchinterval(.005); ", "no priority": "RP._go_first = lambda *a, **k: False; "}[var]
    rep("rnd = np.random", iv + "RS.SoftCompositor.picture = lambda o, out, bgr=True: (RS._L.soft_drop(o.j), o.refs.clear(), out)[2]; rnd = np.random")
    i = src.index("st = out[0]; ms = sorted("); j = src.index("\n", i); src = src[:i] + 'st = out[0]; ms = sorted(x[1] for x in st.rows[60:]); n = len(ms); print("RESULT %.3f %.3f %.2f %.1f %d %d" % (sum(ms) / n, ms[n // 2], ms[int(n * .95)], ms[-1], st.skipped, n)); sys.stdout.flush(); os._exit(0)' + src[j:]
    g = dict(__name__="x", __file__=str(HERE / "speed_one_core.py")); exec(compile(src, "s", "exec"), g); g["play"](None, scene, float(start), 8.); sys.exit()
old = sys.argv[1]; print("mean, median, 95 %, longest ms, skipped, pictures", flush=True); all_ = {}
for r in range(3):
    for cores in (sys.argv[2],):
        for scene, start in (("cs_asaka_ushio_02", 100), ("cs_asaka_ushio_02", 60), ("cs_asaka_ushio_02", 0)):
            for prog, var in ((old, "as it is"), ("now", "as it is"), ("now", "0.5 ms"), ("now", "no priority")):
                q = subprocess.run([sys.executable, __file__, "play", prog, var, cores, scene, str(start)], capture_output=True, text=True, errors="replace"); l = next((x for x in q.stdout.splitlines() if x.startswith("RESULT")), None); k = ("from %d s" % start + " " + {"0": "all cores", "3": "2 cores", "2": "1 core"}[cores], scene, "0.1.60" if prog != "now" else "now, " + var)
                if l is None: print("FAILED", k, q.stderr[-700:], flush=True); continue
                all_.setdefault(k, []).append([float(v) for v in l.split()[1:]])
for k, v in all_.items(): print("== %-20s %-18s %-17s mean %s  median %.2f  95 %% %.2f  longest %.0f  skipped %s of %d" % (*k, "/".join("%.2f" % x[0] for x in v), statistics.median(x[1] for x in v), statistics.median(x[2] for x in v), max(x[3] for x in v), "/".join("%d" % x[4] for x in v), v[0][5]), flush=True)
