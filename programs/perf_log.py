"""Watch: performance log of the real-time playback - one block per scene played, in Logs/Performance_log.txt.
Contains only the hardware (graphics card, driver, processor, memory, screen) and measured times, nothing personal. Meant to be sent when playback is slow."""
__version__ = "0.1.4"
import sys
import threading
import time
import traceback

import hardware
import paths
from version import STUDIO_VERSION

MAX_BYTES = 512 * 1024


class Watchdog:
    """Looks at the drawing thread from outside: if one picture takes longer than LIMIT, note where in the program it is waiting, and how long the picture took in all. At most MAX pictures per scene are kept: the longest ones."""
    LIMIT = 0.020; MAX = 100

    def __init__(self):
        self.tid = threading.get_ident(); self.cur = None; self.found = []; self.left = 0; self.on = True
        threading.Thread(target=self._run, daemon=True, name="legeclo-watchdog").start()

    def begin(self, t):
        self.cur = [time.perf_counter(), t, None]      # start, time in the scene, duration

    def end(self):
        c = self.cur; self.cur = None
        if c is not None: c[2] = time.perf_counter() - c[0]      # the whole time of the picture

    @staticmethod
    def _place(frame, n):
        return " < ".join("%s:%d %s" % (f.filename.replace("\\", "/").rsplit("/", 1)[-1], f.lineno, f.name) for f in reversed(traceback.extract_stack(frame)[-n:]))

    def _run(self):
        done = None
        while self.on:
            time.sleep(0.008); c = self.cur
            if c is None or c is done or time.perf_counter() - c[0] < self.LIMIT: continue
            fr = sys._current_frames(); me = threading.get_ident(); names = {x.ident: x.name for x in threading.enumerate()}
            if self.cur is not c or self.tid not in fr: continue
            others = ["%s: %s" % (names.get(i, "?"), self._place(f, 2)) for i, f in fr.items() if i not in (self.tid, me) and f.f_code.co_name not in ('_lauf', '_ps_watch') and not any(w in self._place(f, 1) for w in ("threading.py", "queue.py", "selectors.py"))]
            self.found.append((c, "after %.0f ms: %s%s" % ((time.perf_counter() - c[0]) * 1000, self._place(fr[self.tid], 6), (" | meanwhile " + "; ".join(others[:4])) if others else ""))); done = c
            if len(self.found) > self.MAX: self.left += 1; self.found.remove(min(self.found[:-1], key=lambda x: x[0][2] or 0.0))      # full: the shortest one goes

    def lines(self):
        """For the log, in the order of the scene."""
        return ["%.2f s, %s in all, %s" % (c[1], "%.0f ms" % (c[2] * 1000) if c[2] is not None else "not finished", x) for c, x in list(self.found)]


class Stats:
    def __init__(self, scene, w, h, fps, gl_info, way, reason):
        self.head = (scene, w, h, fps, gl_info.get("GL_RENDERER", "?"), gl_info.get("GL_VERSION", "?"), reason); self.way = way
        self.rows = []; self.skipped = 0; self.cpu = {}; self.hyb = {}; self.win = [0, 0.0]; self.notes = []; self.dog = None; self.t0 = time.monotonic()

    def add(self, t, cpu, gpu):
        self.rows.append((t, cpu, gpu))

    def watchdog(self):
        self.dog = Watchdog(); return self.dog

    def stop(self):
        if self.dog is not None: self.dog.on = False

    def note(self, text):
        self.notes.append(text)

    def window(self, s):
        if s is not None: self.win[0] += 1; self.win[1] += s

    def cpu_way(self, why):
        self.cpu[str(why)] = self.cpu.get(str(why), 0) + 1

    def steps(self, hyb):
        for k, (n, s) in (hyb or {}).items():
            a = self.hyb.setdefault(k, [0, 0.0]); a[0] += n; a[1] += s

    def text(self):
        scene, w, h, fps, gpu, ver, reason = self.head; way = self.way; n = len(self.rows)
        o = ["==== %s  %s  LegeClo %s ====" % (time.strftime("%Y-%m-%d %H:%M:%S"), scene, STUDIO_VERSION)] + hardware.report(way, gpu, ver, reason)
        o.append("Scene size %dx%d, %g pictures per second (%.1f ms per picture available)" % (w, h, fps, 1000.0 / fps))
        if n:
            total = sorted(max(r[1], r[2]) for r in self.rows); pick = lambda p: total[min(n - 1, int(n * p))]
            over = sum(1 for x in total if x > 1000.0 / fps)
            o.append("Pictures: %d shown, %d skipped, %d too slow (%.1f %%)" % (n, self.skipped, over, 100.0 * over / n))
            o.append("Time per picture: average %.1f ms, half below %.1f, 95 %% below %.1f, 99 %% below %.1f, longest %.1f ms" % (sum(total) / n, pick(.5), pick(.95), pick(.99), total[-1]))
            o.append("  processor average %.1f ms, graphics card average %.1f ms" % (sum(r[1] for r in self.rows) / n, sum(r[2] for r in self.rows) / n))
            slow = sorted(self.rows, key=lambda r: -max(r[1], r[2]))[:5]
            o.append("  slowest at: " + ", ".join("%.2f s (processor %.0f, graphics card %.0f ms)" % r[:3] for r in slow))
        if self.win[0]: o.append("  into the window: %.1f ms on average, if more than 1 ms, the driver waits for the screen (not counted above)" % (self.win[1] / self.win[0] * 1000))
        o += ["Note: " + x for x in self.notes]
        if self.cpu: o.append("Drawn completely by the processor: " + ", ".join("%s: %d" % x for x in self.cpu.items()))
        if self.dog is not None: o += ["  hang at " + x for x in self.dog.lines()] + (["  %d shorter hangs left out" % self.dog.left] if self.dog.left else [])
        for k, (c, s) in sorted(self.hyb.items(), key=lambda x: -x[1][1])[:10]: o.append("  step %-45s %6d x %7.2f ms" % (k, c, s / max(c, 1) * 1000))
        return "\n".join(o) + "\n\n"

    def write(self):
        f = paths.INSTALL / "Logs" / "Performance_log.txt"; f.parent.mkdir(parents=True, exist_ok=True)
        if f.exists() and f.stat().st_size > MAX_BYTES: f.replace(f.with_name("Performance_log_old.txt"))
        with open(f, "a", encoding="utf-8") as h: h.write(self.text())
