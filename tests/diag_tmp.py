"""Temporary: why does the drawing stand still on one core of GitHub's Windows computers?"""
import ctypes, json, os, subprocess, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE)); k = ctypes.windll.kernel32
LOW = [("rnd = np.random", "s.quiet_thread = lambda: (k32.SetThreadPriority(k32.GetCurrentThread(), -1), None)[1]; s._hurry = lambda on: None; rnd = np.random")]
NOH = [("rnd = np.random", "s._hurry = lambda on: None; rnd = np.random")]
UP = [("window_gl.attach = lambda r: ", "window_gl.attach = lambda r: k32.SetThreadPriority(k32.GetCurrentThread(), 1) and ")]
VAR = {"now": [], "helpers lower": LOW, "helpers normal, pose program lower": NOH, "drawing higher": NOH + UP, "drawing higher, helpers lower": LOW + UP}
def turns(v): import winreg; h = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\PriorityControl", 0, winreg.KEY_ALL_ACCESS); o = winreg.QueryValueEx(h, "Win32PrioritySeparation")[0]; v is None or winreg.SetValueEx(h, "Win32PrioritySeparation", 0, winreg.REG_DWORD, v); return o
def used():
    """CPU time of every thread of this process and of the pose program"""
    import threading; names = {t.native_id: t.name for t in threading.enumerate()}; out = {}; k.OpenThread.restype = ctypes.c_void_p; k.GetThreadTimes.argtypes = [ctypes.c_void_p] + [ctypes.c_void_p] * 4; k.CloseHandle.argtypes = [ctypes.c_void_p]
    class E(ctypes.Structure): _fields_ = [(n, ctypes.c_uint32) for n in ("size", "usage", "id", "owner", "base", "delta", "flags")]
    k.CreateToolhelp32Snapshot.restype = ctypes.c_void_p; h = k.CreateToolhelp32Snapshot(4, 0); e = E(); e.size = ctypes.sizeof(E); node = SR._PS[0].pid if SR._PS[0] else -1; ok = k.Thread32First(ctypes.c_void_p(h), ctypes.byref(e))
    while ok:
        if e.owner in (os.getpid(), node):
            t = k.OpenThread(0x40, 0, e.id); q = [ctypes.c_uint64() for _ in range(4)]
            if t: k.GetThreadTimes(t, *[ctypes.byref(x) for x in q]); k.CloseHandle(t); n = "pose program" if e.owner == node else names.get(e.id, "native"); out[n] = out.get(n, 0) + (q[2].value + q[3].value) / 1e7
        ok = k.Thread32Next(ctypes.c_void_p(h), ctypes.byref(e))
    return out
def procs():
    q = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Process | Select-Object Id,ProcessName,CPU | ConvertTo-Json -Compress"], capture_output=True, text=True).stdout; return {(p["Id"], p["ProcessName"]): p["CPU"] or 0 for p in json.loads(q)}
if sys.argv[1:2] == ["spin"]:      # share of a core that a plain loop gets, and its longest gap
    k.GetCurrentProcess.restype = ctypes.c_void_p; k.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]; k.SetProcessAffinityMask(k.GetCurrentProcess(), 1 << int(sys.argv[2])); a = b = time.perf_counter(); c = time.process_time(); gap = 0
    while b - a < 3: n = time.perf_counter(); gap = max(gap, n - b); b = n
    print("  core %s: share %.0f %%, longest gap %.0f ms" % (sys.argv[2], 100 * (time.process_time() - c) / (b - a), gap * 1000)); sys.exit()
if sys.argv[1:2] == ["play"]:
    v = sys.argv[2]; src = (HERE / "speed_one_core.py").read_text(encoding="utf-8")
    for a, b in VAR[v] + [("    time.sleep(seconds); r.halt", "    B = used(); time.sleep(seconds); A = used(); AFTER = {n: round(x - B.get(n, 0), 1) for n, x in A.items() if x - B.get(n, 0) > .05}; r.halt"), ("rnd = np.random", "import __main__ as M_; M_.SR = s; rnd = np.random"), ("print(\"RESULT", "print('  USED', AFTER); print(\"RESULT")]: assert src.count(a) >= 1, a; src = src.replace(a, b)
    k.GetCurrentThread.restype = ctypes.c_void_p; k.SetThreadPriority.argtypes = [ctypes.c_void_p, ctypes.c_int]; g = dict(__name__="x", __file__=str(HERE / "speed_one_core.py"), k32=k, used=used); exec(compile(src, "speed_one_core.py", "exec"), g); g["play"]("ssse3", "sc_main3_1", 0., 10.)
if __name__ == "__main__":
    print("cores", os.cpu_count(), "turns setting", turns(None), sys.getwindowsversion(), flush=True)
    for r in range(2):
        for tv, tn in ((2, "Server turns"), (0x26, "Windows 10/11 turns")):
            turns(tv)
            for v in VAR: t = time.time(); q = subprocess.run([sys.executable, __file__, "play", v], capture_output=True, text=True, errors="replace"); print("== %s, %s\n%s" % (tn, v, "\n".join(x for x in q.stdout.splitlines() if x.startswith(("RESULT", "  USED"))) or q.stderr[-1500:]), flush=True)
