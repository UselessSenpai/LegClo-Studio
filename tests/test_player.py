"""The real player loop (realtime_player.Renderer) without a window: many scenes one after the other with jumps, early ends and the text box, drawn by the processor. No errors, no left-over threads, no growing memory."""
import gc
import random
import sys
import threading
import time

import common
import placeholders as P


def main(scenes=24):
    P.install(canvas=False); common.core(); s = P.s; import raster_gl as G; assert G.use_processor()
    import perf_log, realtime_player as RP, tracemalloc, window_gl
    from PySide6.QtCore import QCoreApplication, Qt
    import UnityPy      # noqa: F401  (unpacks the scripts; loaded once, 78 MB that are no leak)
    app = QCoreApplication.instance() or QCoreApplication([]); window_gl.attach = lambda r: "processor"; window_gl.release = lambda: None; s.ensure_node = lambda: None; s.set_root = s.set_export = s.set_res = lambda *a: None; s.Scene.vorausschauen = lambda *a: None; logs = []; perf_log.Stats.write = lambda o: logs.append((len(o.rows), dict(o.cpu)))
    class View:
        dirty = False; shown = True; n = 0
        def show_picture(self, comp, full): comp.picture(full); View.n += 1
    rnd = random.Random(5); names = common.names(); battles = [n for n in names if "koma" in n]; errors = []; memory = []
    for i in range(scenes):
        n = rnd.choice(battles if i % 4 == 3 else names); sc, p = P.scene(n); clock = RP.Clock(); r = RP.Renderer(dict(root="", export="", resource="", W=P.W, H=P.H, fps=60, script=str(p), scene=sc, variants=[dict(choice=[], scene=sc)]), clock); r.view = View()
        r.error.connect(lambda m, n=n: errors.append((n, m)), Qt.DirectConnection); ready = threading.Event(); r.ready.connect(lambda t: (clock.set(0., True), ready.set()), Qt.DirectConnection); r.start(); assert ready.wait(60) or errors, "scene does not start: " + n
        end = time.time() + (.2 if i % 7 == 6 else .8)
        while time.time() < end: time.sleep(.1); clock.set(rnd.uniform(0, sc.total), True); r.set_box(rnd.random() < .7, rnd.random())
        r.halt = True; assert r.wait(15000), "scene does not end: " + n; del r, sc; app.processEvents(); gc.collect()
        if i == scenes // 3: tracemalloc.start()
        if i > scenes // 3: memory.append(tracemalloc.get_traced_memory()[0] / 1e6)
    print("  %d scenes, %d pictures, memory of Python after each scene: %.0f to %.0f MB, %d threads" % (scenes, sum(n for n, _ in logs), min(memory), max(memory), threading.active_count())); assert not errors, errors[:5]
    assert sum(n for n, _ in logs) > 10 * scenes and View.n and threading.active_count() <= 8; assert memory[-1] < memory[0] + 60, memory

    # a still picture has to be right again after the window has changed its size
    import numpy as np
    sc, p = P.scene(names[0]); sc.ev = [dict(k="bg", t=0.0, name="x", trans=0, fade=0.0)]; sc.total = 60.; sc.kg = None; s.Scene.bg = lambda o, n: np.repeat(np.repeat(np.linspace(.1, .9, P.H, dtype=np.float32)[:, None, None], P.W, 1), 3, 2); seen = []; clock = RP.Clock(); r = RP.Renderer(dict(root="", export="", resource="", W=P.W, H=P.H, fps=60, script=str(p), scene=sc, variants=[dict(choice=[], scene=sc)]), clock); ready = threading.Event()
    class Still:
        dirty = False; shown = True
        def show_picture(self, comp, full): self.dirty = False; comp.picture(full); seen.append((int(full[8, :, :3].mean()), int(full[-8, :, :3].mean())))      # top and bottom of a gradient
    r.view = v = Still(); r.error.connect(lambda m: errors.append(("still", m)), Qt.DirectConnection); r.ready.connect(lambda t: (clock.set(0., True), ready.set()), Qt.DirectConnection); r.start(); assert ready.wait(60); time.sleep(.4)
    for _ in range(3): v.dirty = True; time.sleep(.2)
    r.halt = True; assert r.wait(15000) and not errors, errors; print("  still picture, window changed 3 times: %s" % seen); assert len(seen) >= 4 and len(set(seen)) == 1 and seen[0][1] - seen[0][0] > 150, seen


if __name__ == "__main__": main(*(int(a) for a in sys.argv[1:]))
