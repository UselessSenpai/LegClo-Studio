"""Temporary: why does the drawing stand still on one core of GitHub's Windows computers?"""
import ctypes, json, os, subprocess, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE)); k = ctypes.windll.kernel32
VAR = {"as it is": [], "helpers lower priority": [("rnd = np.random", "s.quiet_thread = lambda: (k32.SetThreadPriority(k32.GetCurrentThread(), -1), None)[1]; s._hurry = lambda on: None; rnd = np.random")], "core 0": [(", 2 if os.cpu_count() > 1 else 1)", ", 1)")], "core 3": [(", 2 if os.cpu_count() > 1 else 1)", ", 8)")], "all cores": [("    one_core(); ", "    ")]}
def procs():
    q = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Process | Select-Object Id,ProcessName,CPU | ConvertTo-Json -Compress"], capture_output=True, text=True).stdout; return {(p["Id"], p["ProcessName"]): p["CPU"] or 0 for p in json.loads(q)}
if sys.argv[1:2] == ["spin"]:      # share of a core that a plain loop gets, and its longest gap
    k.GetCurrentProcess.restype = ctypes.c_void_p; k.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]; k.SetProcessAffinityMask(k.GetCurrentProcess(), 1 << int(sys.argv[2])); a = b = time.perf_counter(); c = time.process_time(); gap = 0
    while b - a < 3: n = time.perf_counter(); gap = max(gap, n - b); b = n
    print("  core %s: share %.0f %%, longest gap %.0f ms" % (sys.argv[2], 100 * (time.process_time() - c) / (b - a), gap * 1000)); sys.exit()
if sys.argv[1:2] == ["play"]:
    v = sys.argv[2]; src = (HERE / "speed_one_core.py").read_text(encoding="utf-8")
    for a, b in VAR[v] + [("print(\"RESULT", "[print('  HANG', x[:700]) for x in st.dog.lines()[:4]]; print(\"RESULT")]: assert src.count(a) >= 1, a; src = src.replace(a, b)
    k.GetCurrentThread.restype = ctypes.c_void_p; k.SetThreadPriority.argtypes = [ctypes.c_void_p, ctypes.c_int]; g = dict(__name__="x", __file__=str(HERE / "speed_one_core.py"), k32=k); exec(compile(src, "speed_one_core.py", "exec"), g); g["play"]("ssse3", "sc_main3_1", 0., 10.)
print("cores", os.cpu_count(), flush=True)
for r in range(2):
    for c in range(os.cpu_count()): print(subprocess.run([sys.executable, __file__, "spin", str(c)], capture_output=True, text=True).stdout.rstrip(), flush=True)
    for v in VAR:
        a = procs(); t = time.time(); q = subprocess.run([sys.executable, __file__, "play", v], capture_output=True, text=True, errors="replace"); b = procs(); d = sorted(((b[p] - a.get(p, 0), p[1], p[0]) for p in b), reverse=True)[:6]
        print("== %s (%.0f s)\n%s\n  others: %s" % (v, time.time() - t, "\n".join(x for x in q.stdout.splitlines() if x.startswith(("RESULT", "  HANG"))) or q.stderr[-1500:], ", ".join("%s %.1f s" % (n, x) for x, n, _ in d)), flush=True)
