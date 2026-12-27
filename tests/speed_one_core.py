"""How smooth is the playback on ONE processor core at 1920x1080 without a graphics card? The real player loop with real poses (invented figures and film), the pose program and all helper threads on the same core.
Call: python speed_one_core.py [avx2 | ssse3] [seconds per scene]. Prints the result; it fails only if more than a third of the pictures is skipped (the computers of GitHub differ a lot)."""
import os
import subprocess
import sys
import threading
import time

import common
import numpy as np

W, H = 1920, 1080
#        scene, start in s, what happens there
SCENES = (("sc_main3_1", 0, "1 and 2 figures"), ("cs_amaterasu_01", 98, "camera zoom"), ("cs_anastasia_christmas_02", 298, "film"), ("cs_amorounagu_01", 285, "large effect"))


def one_core():
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32; k.GetCurrentProcess.restype = ctypes.c_void_p; k.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]; assert k.SetProcessAffinityMask(k.GetCurrentProcess(), 2 if os.cpu_count() > 1 else 1); k.GetPriorityClass.argtypes = [ctypes.c_void_p]; k.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]; was = k.GetPriorityClass(k.GetCurrentProcess()); k.SetPriorityClass(k.GetCurrentProcess(), 0x20); return "started with priority class 0x%x" % was      # normal priority, like a program the user starts; the busy program inherits it
    else: os.sched_setaffinity(0, {max(os.sched_getaffinity(0))})


def play(cpu, name, start, seconds):
    was = one_core(); os.environ["LEGECLO_THREADS"] = "1"; import cv2; cv2.setNumThreads(1); RS = common.core(cpu); s = common.engine(); import raster_gl as G, realtime_player as RP, perf_log, window_gl; assert G.use_processor() and RS
    from PySide6.QtCore import QCoreApplication, Qt
    busy = subprocess.Popen([sys.executable, "-c", "while True: pass"]) if os.environ.get("BUSY") else None      # another program that wants the whole core
    app = QCoreApplication([]); assert app; s.set_size(W, H); s.P["SPR_FPS"] = 60; rnd = np.random.RandomState(0); y, x = np.mgrid[0:2048, 0:2048]; tex = np.dstack([127 + 120 * np.sin(x / (9. + 3 * c) + y / (13. + c)) for c in range(3)] + [np.full((2048, 2048), 255.)]).astype(np.uint8); film = common.WORK / "film.mp4"
    if not film.exists():
        w = cv2.VideoWriter(str(film), cv2.VideoWriter_fourcc(*"mp4v"), 30, (1334, 750)); b = cv2.GaussianBlur(rnd.randint(0, 255, (900, 1500, 3), np.uint8), (0, 0), 5); [w.write(np.ascontiguousarray(b[i:i + 750, i:i + 1334])) for i in range(120)]; w.release()
    S = s.Scene; figures = {}; backs = {}
    def char(o, i):
        if i not in figures: q = (90, 120, 40) if len(figures) % 2 else (40, 60, 25); figures[i] = dict(dir=common.figure(*q), stem="c", names=["idle"] * 60, pat=[], tex_img=np.ascontiguousarray(np.roll(tex, len(figures) * 100, 0)), tex="")
        return figures[i]
    def bg(o, n):
        if n not in backs: backs[n] = cv2.resize(rnd.rand(40, 70, 3).astype(np.float32), (W, H))
        return backs[n]
    S.char = char; S.anim_name = lambda *a: "idle"; S.hidden_slots = lambda *a: []; S.shown_attachments = lambda *a: []; s.anim_dauern = lambda *a: {"idle": 8.0}; S.bg = bg; S.bg_full = lambda o, n: cv2.resize(bg(o, n), (int(round(1500 * s.P["BGZ"])), int(round(845 * s.P["BGZ"])))); S.still8 = lambda o, n: (bg(o, n) * 255).astype(np.uint8); s.movie_timing = lambda n: (30., 100); S.movie_path = lambda o, n: str(film)
    s.effekt_pruefen = lambda *a: None; s.effekt_typ = lambda n: dict(kind=0, back=0, mahou=False); s.effekt_skelett = lambda n: "e"; s.eff_dur = lambda n: 1.0; S._effekt_laden = lambda o, n: o.chars.setdefault(("eff", n), dict(dir=common.figure(40, 60, 25), stem="c", an="idle", tex=tex)); window_gl.attach = lambda r: "processor"; window_gl.release = lambda: None; out = []; perf_log.Stats.write = lambda o: out.append(o); s.ensure_node = lambda: None; s.set_root = s.set_export = s.set_res = lambda *a: None
    p = common.script(name); sc = S.__new__(S); sc.name = name; sc.bg0 = "ab_997_black"; sc.wahl = None; sc.ev, sc.total = s.compile_script(p, lengths=False); sc.chars = {}; sc.cache = {}; sc.bgc = {}; sc._voraus = {}; sc._stapel_ab = {}; sc.battle = False; sc.kg = None; sc._vorausladen = True; sc.vorwaermen(1)
    class View:
        dirty = False; shown = True
        def show_picture(self, comp, full): comp.picture(full)
    clock = RP.Clock(); r = RP.Renderer(dict(root="", export="", resource="", W=W, H=H, fps=60, script=str(p), scene=sc, variants=[dict(choice=[], scene=sc)]), clock); r.view = View(); errors = []; ready = threading.Event(); r.error.connect(errors.append, Qt.DirectConnection); r.ready.connect(lambda t: (clock.set(float(start), True), ready.set()), Qt.DirectConnection); r.start(); assert ready.wait(120)
    time.sleep(seconds); r.halt = True; r.wait(15000)
    if busy: busy.kill()
    assert not errors, errors; st = out[0]; ms = sorted(x[1] for x in st.rows); n = len(ms); print("PRIORITY %s" % was); print("RESULT %d %d %.1f %.1f %.0f %.0f" % (n, st.skipped, ms[n // 2], ms[int(n * .95)], ms[-1], 100 * r.detail.share())); sys.stdout.flush(); os._exit(0)


def main(cpus=("avx2", "ssse3"), seconds=15):
    bad = []
    for cpu in cpus:
        for name, start, what in SCENES:
            q = subprocess.run([sys.executable, __file__, "play", cpu, name, str(start), str(seconds)], capture_output=True, text=True, errors="replace"); t = next((x.split()[1:] for x in q.stdout.splitlines() if x.startswith("RESULT")), None); assert t, q.stdout[-500:] + q.stderr[-2500:]
            n, skipped, half, most, longest, simple = (float(x) for x in t); print("  %-5s %-16s %4d pictures, %3d skipped, half below %4.1f ms, 95 %% below %4.1f, longest %3d ms, simple figures %3d %%" % (cpu, what, n, skipped, half, most, longest, simple), flush=True); bad += [(cpu, what)] if skipped > .33 * (n + skipped) else []
    q = subprocess.run([sys.executable, __file__, "play", cpus[-1], *map(str, SCENES[0][:2]), "12"], capture_output=True, text=True, errors="replace", env=dict(os.environ, BUSY="1")); t = next((x.split()[1:] for x in q.stdout.splitlines() if x.startswith("RESULT")), None); assert t, q.stderr[-2500:]
    print("  another program keeps the same core busy: %s pictures, %s skipped, longest %s ms (%s)" % (t[0], t[1], t[4], next((x[9:] for x in q.stdout.splitlines() if x.startswith("PRIORITY")), ""))); assert float(t[4]) < 1500 and (os.name != "nt" or float(t[1]) < 100), "the drawing stands still while another program is busy"
    assert not bad, "too many pictures skipped: %s" % bad


if __name__ == "__main__": play(sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5])) if sys.argv[1:2] == ["play"] else main(*(((sys.argv[1],),) if len(sys.argv) > 1 else ()), **(dict(seconds=float(sys.argv[2])) if len(sys.argv) > 2 else {}))
