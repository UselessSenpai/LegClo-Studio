#!/usr/bin/env python3
"""Real-time playback of a story scene as in the game (Watch): no video; the engine (story_render.Scene.frame8, GPU) draws each picture for the current
playing time straight into the window (window_gl.py; without a copy through the main memory) while the sound (scene track mixed by story_build --audio-only) plays. Same engine and same data as rendering;
a picture that is not ready in time is skipped (sound and picture stay together, as in the game).
The text appears in the game's own text box (story/text_window.py). Full screen: only the picture; the controls appear when the mouse moves.
Keys: Space pause | Left/Right 5 s | F, F11, Alt+Enter or double click full screen | S text box | Esc leave full screen."""
__version__ = "0.1.10"
import os, sys, threading, time
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEvent, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QCursor, QImage, QPixmap
from PySide6.QtWidgets import QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSlider, QVBoxLayout, QWidget

from video_player import fmt_zeit, lade_untertitel, untertitel_bei
from ui_lang import T
import window_gl


class Clock:
    """Playing time in s: follows the system time and is brought to the sound (QMediaPlayer.position) when it is off by more than 60 ms: small differences by running a little faster or slower, which nobody sees; a jump showed as a hiccup."""
    FAR = 0.3; PACE = 0.1      # s: from here on it jumps after all; share by which it runs faster or slower
    def __init__(self):
        self.l = threading.Lock(); self.t0 = 0.0; self.p0 = None; self.e = 0.0      # e: seconds that are still to be made up

    def _now(self, p):
        if self.p0 is None: return self.t0
        d = p - self.p0; m = min(abs(self.e), d * self.PACE); return self.t0 + d + (m if self.e > 0 else -m)

    def now(self):
        with self.l: return self._now(time.perf_counter())

    def set(self, t, running):
        with self.l: self.t0 = float(t); self.p0 = time.perf_counter() if running else None; self.e = 0.0

    def follow(self, t):
        """The sound is at t (while playing)."""
        with self.l:
            p = time.perf_counter(); n = self._now(p); e = t - n
            if self.p0 is None: return
            if abs(e) > self.FAR: self.t0 = float(t); self.p0 = p; self.e = 0.0
            elif abs(e) > 0.06 or (self.e and abs(e) > 0.01): self.t0 = n; self.p0 = p; self.e = e


class Cadence:
    """Which picture is due. The clock and the screen never run quite equally (59.94 or 60.002 Hz): again and again a picture was shown twice and the next one left out, although there was time enough.
    On a screen with as many pictures per second as the scene the screen leads: every refresh shows the next picture, as long as it is less than FAR away from the clock; only then one picture is left out or stays once.
    On other screens, and when the pictures come irregularly, the clock decides as before."""
    BEHIND = 1.6; AHEAD = -0.9; STEADY = 8      # pictures between the clock and the one that comes next; refreshes in step before the screen leads
    def __init__(self, fps): self.ms = 1000.0 / fps; self.fps = fps; self.beat = 0.0; self.n = self.steady = 0; self.at = None; self.led = self.all = 0

    def shown(self, now=None):
        """A picture has just gone to the screen (the call came back with the refresh)."""
        now = time.perf_counter() if now is None else now; d = None if self.at is None else (now - self.at) * 1000.0; self.at = now
        if d is None or d > 12 * self.ms: self.steady = 0; return      # a pause
        if d > 1.7 * self.ms: return      # one late picture: the step stays
        self.n += 1; self.beat += (d - self.beat) * max(0.03, 1.0 / self.n); self.steady = self.steady + 1 if abs(self.beat / self.ms - 1.0) < 0.05 else 0

    def due(self, t, last, limit):
        """Number of the picture for time t. last = the one shown before (-1 = none), limit = the last one that may be shown (choice menu, end)."""
        fi = int(t * self.fps + 1e-6); d = t * self.fps - (last + 1); lead = self.steady >= self.STEADY and last >= 0 and self.AHEAD < d < self.BEHIND
        if lead: fi = max(last, last + 1 if last < limit else last)
        elif self.steady >= self.STEADY and last - 2 <= fi < last: fi = last      # never back by a picture or two
        fi = min(fi, limit); new = fi != last; self.all += new; self.led += new and lead; return fi


_GL_JOBS = None      # 17.12.: one drawing thread for the whole program (see Renderer)


_CARD_FIRST = [None]      # answer of Windows to the wish of _card_first, for the performance log
def _card_first(on):
    """Windows: the same for the graphics card: another program that keeps it busy (a game in the background) held up single pictures for up to 0.5 s. Above normal is the highest class that needs no special rights."""
    import ctypes
    try: f = ctypes.windll.gdi32.D3DKMTSetProcessSchedulingPriorityClass
    except AttributeError: _CARD_FIRST[0] = None; return
    f.argtypes = [ctypes.c_void_p, ctypes.c_int]; f.restype = ctypes.c_uint32; r = f(ctypes.c_void_p(-1), 3 if on else 2)      # D3DKMT_SCHEDULINGPRIORITYCLASS_ABOVE_NORMAL, _NORMAL
    if on: _CARD_FIRST[0] = r


def _go_first(on, raised=False):
    """Windows: Watch and its pose program go slightly before other programs while a scene plays, and the calling (drawing) thread before both. Without it, another program that keeps a processor core busy left 10 of 60 pictures per second there.
    Returns whether the priority was raised (only from the normal one; one chosen by the user stays)."""
    if os.name != "nt" or not (on or raised): return False
    try:
        import ctypes
        k = ctypes.windll.kernel32; k.GetCurrentProcess.restype = k.GetCurrentThread.restype = ctypes.c_void_p; k.GetPriorityClass.argtypes = [ctypes.c_void_p]; k.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]; k.SetThreadPriority.argtypes = [ctypes.c_void_p, ctypes.c_int]; me = k.GetCurrentProcess()
        if on and k.GetPriorityClass(me) != 0x20: return False
        ok = bool(k.SetPriorityClass(me, 0x8000 if on else 0x20)); k.SetThreadPriority(k.GetCurrentThread(), 1 if on and ok else 0)      # ABOVE_NORMAL_PRIORITY_CLASS, NORMAL_PRIORITY_CLASS
        s = sys.modules.get("story_render")
        if s is not None: s.pose_first(on and ok)
        _card_first(on and ok)
        return on and ok
    except Exception: return False      # noqa: BLE001  (then with the normal priority)


def _gl_worker(q):
    while True:
        job = q.get()
        try:
            job()
        except Exception:      # noqa: BLE001  (the job reports its own errors through its signals)
            pass


def detect_hardware(log=print):
    """At the start of Watch: find out once which graphics card and which way of drawing are used, and log it. The OpenGL context created here stays for all scenes."""
    ok = window_gl.prepare()

    def job():
        import hardware
        sys.path.insert(0, str(Path(__file__).resolve().parent / "story"))
        try: import raster_gl as RG
        except Exception: RG = None      # noqa: BLE001
        way = window_gl.attach(RG); info = RG._ctx.info if RG is not None and RG._ctx is not None else {}
        for z in hardware.report(way if ok or way != "direct" else "copy", info.get("GL_RENDERER", ""), info.get("GL_VERSION", ""), window_gl.reason()): log(z)
        if window_gl.check(): log(window_gl.check())
    _gl_queue().put(job)


def _gl_queue():
    global _GL_JOBS
    if _GL_JOBS is None:
        import queue
        _GL_JOBS = queue.Queue(); threading.Thread(target=_gl_worker, args=(_GL_JOBS,), daemon=True, name="legeclo-gl").start()
    return _GL_JOBS


class Renderer(QObject):
    """Creates the scene and keeps drawing the picture for the clock time - in the program's OpenGL thread.
    17.12.: before, every scene had its own QThread, but raster_gl keeps ONE OpenGL context, which is current only in the thread that created it:
    from the 2nd scene of a Watch session on, every texture failed ("cannot create texture"). Now all scenes are drawn,
    one after the other, in the same long-lived thread; start()/wait() behave like the QThread methods used here."""
    ready = Signal(float); picture = Signal(QImage, float); error = Signal(str); menu = Signal(list, float)      # menu: texts, time (choice as in the game)
    soft = Signal(); direct = Signal(); not_direct = Signal(); tick = Signal(float); text_box = Signal(bool)      # text_box: the scene's text is part of the picture; direct: pictures go straight to the surface; tick: time shown (about 15 per second)

    def __init__(self, cfg, clock, surface=None):
        super().__init__(); self.surface = surface; self.is_direct = self.is_soft = False; self.view = None; self.stats = None; self.cfg = cfg; self.clock = clock; self.halt = False; self.n = 0; self.ms = 0.0
        self.scenes = {}; self.active = (); self.chosen = []; self._reported = None; self._done = threading.Event(); self.boxes = []; self.box_on = True; self.opacity = None; self._box_changed = False; self._menus = None

    def start(self):
        self._done.clear(); _gl_queue().put(self._job)

    def _job(self):
        raised = False
        try:
            if not self.halt: raised = _go_first(True); self.run()      # already skipped: nothing is prepared for it any more
        finally:
            _go_first(False, raised); self._write_log(); self._release_scenes(); window_gl.release()
            r_ = sys.modules.get("raster_gl")
            if r_ is not None and self.stats is not None: r_.get_comp(self.cfg["W"], self.cfg["H"]).samples(2)      # the picture surface is shared: full figures for everything else
            if r_ is not None and (r_._ctx is not None or r_.soft is not None):      # soft: also on a computer without any OpenGL
                r_.release_textures()      # otherwise memory grows with every scene played
            self._done.set()

    def set_box(self, on, opacity):
        """GUI thread: text box on/off and opacity of its background (taken over with the next picture)."""
        self.box_on = bool(on); self.opacity = float(opacity); self._box_changed = True

    def _apply_box(self):
        for sc, b in self.boxes:
            if self.opacity is not None: b.opacity = self.opacity
            sc._text_window = b if self.box_on else None; sc._ruhe = (None, None)

    def _write_log(self):
        try:
            if self.stats is not None:
                self.stats.stop()
                if getattr(self, "step", None) is not None and self.step.all: self.stats.note("in step with the screen %.0f %% of the time (%.2f ms from one refresh to the next)" % (100 * self.step.led / max(1, self.step.all), self.step.beat))
                if getattr(self, "detail", None) is not None and self.detail.n[0]: self.stats.note("%.0f %% of the pictures with simple figures (1 instead of 4 samples), because full ones took too long" % (100 * self.detail.share()))
                for sc in self.scenes.values(): self.stats.steps(getattr(sc, "_hyb", None))
                self.stats.write()
        except Exception:      # noqa: BLE001  (the log must never disturb the playback)
            pass

    def _release_scenes(self):
        """Free the calculated poses and pictures of the scene. The scene is also referenced by cfg (created by the preparation), so its caches are emptied."""
        import gc
        gc.enable()
        scenes = list(self.scenes.values()) + [self.cfg.get("scene")] + [v.get("scene") for v in self.cfg.get("variants") or []]
        self.scenes.clear(); self.boxes.clear(); self._menus = None; self.cfg["scene"] = None
        for v in self.cfg.get("variants") or []:
            v["scene"] = None
        for sc in scenes:
            if sc is not None: sc.vorausschauen_ende()
            for name in ("cache", "bgc", "chars", "_voraus", "_off_cache", "_pose_used", "_pose_bytes"):
                c = getattr(sc, name, None)
                if isinstance(c, dict):
                    c.clear()
        del scenes; gc.collect()

    def _first_picture(self, s, sc, comp):
        """Drawing thread: the first picture is in the window before clock and sound start (a new window makes the driver wait up to 250 ms)."""
        end = time.perf_counter() + 1.0
        while not self.surface.shown and not self.halt and time.perf_counter() < end: time.sleep(0.005)
        try:
            for _ in range(3):
                if self.halt or not self.surface.shown or s.Scene.frame8(sc, 0.0) is None: return
                self.surface.show_picture(comp)
        except Exception: pass      # noqa: BLE001  (reported when the scene draws it)

    def measured(self):
        """GUI thread, once per scene: what the scene has shown about the size of the pictures (live_size.result), or None."""
        if self.stats is None or getattr(self, "_measured", False): return None
        import live_size
        self._measured = True; return live_size.result(self.stats.rows, self.way, float(self.cfg["fps"]), (self.cfg["W"], self.cfg["H"]), self.detail.share())

    def wait(self, ms=None):
        return self._done.wait(None if ms is None else ms / 1000.0)

    def menus(self):
        """Choices of the scene; asked for with every look at the clock, so the script is searched only once."""
        sc = self.scenes.get(self.active)
        if sc is None: return []
        if self._menus is None or self._menus[0] is not sc: self._menus = (sc, [e for e in sc.ev if e["k"] == "branch"])
        return self._menus[1]

    def choose(self, k):
        """Choice at the open menu -> variant whose list of choices starts like this (the timeline up to the menu is the same in all). Returns the key of the variant."""
        self.chosen.append(int(k)); g = tuple(self.chosen)
        for w in self.scenes:
            if w[:len(g)] == g: self.active = w; break
        self._reported = None
        return self.active

    def rewind(self, t):
        """Jump back before a menu already answered: the choice is open again from there."""
        m = self.menus()
        while self.chosen and len(self.chosen) <= len(m) and m[len(self.chosen) - 1]["t"] > t: self.chosen.pop()
        self._reported = None

    def run(self):
        c = self.cfg
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent / "story"))
            import story_render as s
            import raster_gl as RG, perf_log
            self.way = window_gl.attach(RG)
            if self.surface is None and self.way == "direct": self.way = "copy"
            self.is_direct = self.way == "direct"
            self.is_soft = self.way == "processor" and RG.soft is not None      # raster_soft: the processor draws the same picture with all cores
            if self.way == "processor" and not self.is_soft: s._gl_ok[0] = False      # story_render draws with the processor (slow way)
            s.set_root(c["root"]); s.set_export(c["export"]); s.set_res(c["resource"])
            W, H = c["W"], c["H"]; s.set_size(W, H); s.ensure_node(); s.P["SPR_FPS"] = c["fps"]
            vars_ = c.get("variants") or [dict(choice=[], scene=c.get("scene"))]      # one scene per choice variant (choice menu); exactly one without a menu
            for k_, v_ in enumerate(vars_):
                sc = v_.get("scene") if k_ else (c.get("scene") or v_.get("scene"))      # already created and warmed up by the preparation (parallel to mixing the sound) -> only the GPU part is left
                if sc is None:
                    sc = s.Scene(c["script"], "ab_997_black", pruefen=True, wahl=list(v_["choice"]) or None); sc._vorausladen = True      # poses in advance (no stutter every 48 frames)
                    sc.vorwaermen()
                if self.halt: return
                sc.gpu_vorwaermen()      # textures, backgrounds and stills in advance, textures straight to the GPU (no stutter on first use)
                self.scenes[tuple(v_["choice"])] = sc
            self.active = tuple(vars_[0]["choice"]); sc = self.scenes[self.active]; fps = float(c["fps"])
            self.stats = perf_log.Stats(Path(str(c["script"])).stem, W, H, fps, RG._ctx.info if RG._ctx is not None else {}, self.way, window_gl.reason())
            for x_ in self.scenes.values():
                for n_ in getattr(x_, "_kam_note", []): self.stats.note(n_)
                if getattr(x_, "_film_note", None): self.stats.note(x_._film_note)
            if _CARD_FIRST[0] is not None: self.stats.note("priority for the graphics card: " + ("above normal" if _CARD_FIRST[0] == 0 else "not changed (Windows says 0x%08X)" % _CARD_FIRST[0]))
            comp = RG.get_comp(W, H) if self.way != "processor" or self.is_soft else None
            for x_ in self.scenes.values(): x_._hyb = {}; x_._direct = self.is_direct or self.is_soft
            if comp is not None:
                import text_window
                for x_ in self.scenes.values():
                    b_ = text_window.TextWindow(x_.ev, s.CHAR_FRAMES, s.UPDATE_FPS, c.get("player") or "the captain"); miss_ = b_.prepare(); self.boxes.append((x_, b_))
                    if miss_: self.stats.note("characters without a form in the game's fonts left out: " + " ".join("U+%04X" % ord(z) for z in miss_))
                    b_.warm(comp)
                self._apply_box()
            self.text_box.emit(bool(self.boxes))
            if self.is_direct: self.direct.emit()
            if self.is_soft:
                import numpy as np
                full = np.empty((H, W, 4), np.uint8); self.soft.emit()
            if self.is_direct: self._first_picture(s, sc, comp)
            import gc
            gc.collect(); gc.disable()      # (before the clock starts) Python's memory cleanup stops everything at once (65 to 230 ms with the poses of a scene): not during the scene, _release_scenes() makes up for it
            self.ready.emit(float(sc.total))
        except Exception as ex:  # noqa: BLE001
            self.error.emit("%s: %s" % (type(ex).__name__, ex)); return
        watch = self.stats.watchdog(); import live_size; f_ = os.environ.get("LEGECLO_SAMPLES", ""); detail = self.detail = live_size.Detail(fps, int(f_) if f_ in ("1", "2") else None)
        if comp is not None: comp.samples(detail.samples)
        step = self.step = Cadence(fps); last = -1; shown = -1; queries = []; timed = []; trim = 0; failed = 0
        if self.is_direct:
            try: queries = [RG._ctx.query(time=True) for _ in range(4)]
            except Exception: queries = []      # noqa: BLE001  (then only the CPU time is known)
        while not self.halt:
            sc = self.scenes[self.active]
            t = min(self.clock.now(), max(0.0, sc.total - 1e-3))
            m_ = self.menus(); k_ = len(self.chosen)
            if k_ < len(m_) and t >= m_[k_]["t"]:      # choice menu reached: the picture stands until the viewer chooses (BRANCH_RESULT waits in the game too)
                t = m_[k_]["t"]
                if self._reported != k_: self._reported = k_; self.menu.emit(list(m_[k_]["texte"]), float(t))
            fi = int(t * fps + 1e-6)
            if self.is_direct: fi = step.due(t, shown, int((m_[k_]["t"] if k_ < len(m_) else sc.total - 1e-3) * fps + 1e-6))
            if self.is_direct:
                if self.surface.dirty: last = -1
                if not self.surface.shown:      # minimised or covered: nothing to draw, only the time goes on
                    self.tick.emit(fi / fps); last = -1; shown = -1; time.sleep(0.05); continue
            if self.is_soft and self.view is not None:
                if self.view.dirty: last = -1; sc._ruhe = (None, None)      # the processor way keeps no finished picture: a still one is drawn again
                if not self.view.shown: self.tick.emit(fi / fps); last = -1; shown = -1; time.sleep(0.05); continue
            if self._box_changed: self._box_changed = False; self._apply_box(); last = -1
            if fi == last:
                d_ = (fi + 1) / fps - self.clock.now(); time.sleep(0.001 if d_ < 0.004 else min(d_ - 0.003, 0.006)); continue      # not a thousand times per second: with one or two processor cores that time is missing elsewhere
            if shown >= 0 and fi > shown + 1 and fi - shown < fps: self.stats.skipped += fi - shown - 1
            if shown >= 0 and abs(fi - shown) > fps / 2: detail.jumped()
            same = fi == shown; last = shown = fi; tq = fi / fps; a0 = time.perf_counter(); watch.begin(tq)
            try:
                if self.is_direct:
                    qu = queries[self.n % len(queries)] if queries else None; before = sc._ruhe[0]      # what the still picture in the window consists of (None = moving picture)
                    if qu is not None and len(timed) >= len(queries): timed.pop(0)
                    if qu is not None:
                        with qu: b = s.Scene.frame8(sc, tq)
                        timed.append(qu)
                    else: b = s.Scene.frame8(sc, tq)
                    if b is None:
                        s.Scene.cpu_picture(sc, comp, tq); self.stats.cpu_way(getattr(sc, "_gl_nein", None)); before = None
                    cpu = (time.perf_counter() - a0) * 1000
                    if self.surface.shown:      # an unchanged picture too: after a still picture the graphics card had gone to sleep, and the next change hung for 100 to 150 ms
                        d_ = self.surface.show_picture(comp); step.shown(); self.stats.window(d_); failed = failed + 1 if d_ is None and self.surface.shown else 0      # not part of the work: here the driver waits for the screen (60 pictures per second)
                    gpu = timed[0].elapsed / 1e6 if len(timed) >= len(queries) > 0 else 0.0      # result of 3 pictures ago: asking for it does not wait for the graphics card
                    self.n += 1; self.ms += max(cpu, gpu)
                    if not same:
                        self.stats.add(tq, cpu, gpu)
                        if gpu and (before is None or sc._ruhe[0] != before): comp.samples(detail.add(gpu))      # only pictures that were really drawn, and only the card's own time: the processor's can contain waiting for the screen
                    if failed >= 10:      # the window refuses the pictures: former way for the rest of the scene, never a black window
                        self.is_direct = False; self.way = self.stats.way = "copy"; window_gl.release(); last = -1
                        for x_ in self.scenes.values(): x_._direct = False; x_._ruhe = (None, None)
                        self.not_direct.emit(); continue
                    if self.n % 4 == 0 or tq >= sc.total - 0.05: self.tick.emit(tq)
                elif self.is_soft:
                    before = sc._ruhe[0]; b = s.Scene.frame8(sc, tq)
                    if b is None: s.Scene.cpu_picture(sc, comp, tq); self.stats.cpu_way(getattr(sc, "_gl_nein", None)); before = None
                    if self.view is not None and (before is None or sc._ruhe[0] != before): self.view.show_picture(comp, full)
                    cpu = (time.perf_counter() - a0) * 1000; self.n += 1; self.ms += cpu
                    if not same:
                        self.stats.add(tq, cpu, 0.0)
                        if before is None or sc._ruhe[0] != before: comp.samples(detail.add(cpu))
                    if self.n % 4 == 0 or tq >= sc.total - 0.05: self.tick.emit(tq)
                else:
                    b = s.Scene.frame8(sc, tq)
                    if b is None:
                        import numpy as np
                        b = s.Scene.cpu_picture(sc, comp, tq).finish() if comp is not None else np.clip(s.Scene.frame(sc, tq)[0] * 255 + 0.5, 0, 255).astype(np.uint8).tobytes(); self.stats.cpu_way(getattr(sc, "_gl_nein", None))
                    elif hasattr(b, "holen"): b = b.holen()
                    cpu = (time.perf_counter() - a0) * 1000; self.n += 1; self.ms += cpu; self.stats.add(tq, cpu, 0.0)
                    if comp is not None: comp.samples(detail.add(cpu))
                    self.picture.emit(QImage(b, W, H, W * 3, QImage.Format_RGB888).copy(), tq)
            except Exception as ex:  # noqa: BLE001
                self.error.emit(T("Frame at %.2f s: %s: %s") % (tq, type(ex).__name__, ex)); return
            watch.end(); sc.vorausschauen_hinten(tq + 0.5)      # poses for 0.5 s ahead in the background
            trim += 1
            if trim >= 120: trim = 0; sc.trim_poses()


class RealtimeDialog(QDialog):
    played = Signal()      # scene played to the end (once)
    box_setting = Signal(bool, float)      # text box shown, opacity (to be remembered)
    volume_setting = Signal(int)      # 0 to 100 (to be remembered)
    step = Signal(int)      # button previous / next part: -1, +1
    HIDE_AFTER = 2500      # ms without mouse movement until the mouse pointer disappears in full screen
    EDGE = 30      # full screen: the controls appear when the mouse is this close above them (points)

    def __init__(self, name, cfg, wav, parent=None):
        super().__init__(parent)
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        self.resize(1100, 700); self.setFocusPolicy(Qt.StrongFocus)
        self.clock = Clock(); self.total = 0.0; self.subs = []; self._menu_t = None; self._sound_job = None
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0); self.setMouseTracking(True)
        self.picture = QLabel(T("Preparing scene ...")); self.picture.setAlignment(Qt.AlignCenter); self.picture.setMinimumSize(320, 180)
        self.picture.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored); self.picture.setStyleSheet("background:#000;color:#ccc;")
        lay.addWidget(self.picture, 1)
        self.sub = QLabel(""); self.sub.setAlignment(Qt.AlignCenter); self.sub.setWordWrap(True); self.sub.setMinimumHeight(40); self.sub.setStyleSheet("font-size:15px;padding:4px;")
        self.sub.hide(); lay.addWidget(self.sub)
        self.bar = QWidget(self); self.bar.setObjectName("bar"); self.bar.setMouseTracking(True); lay.addWidget(self.bar); lay = QVBoxLayout(self.bar); lay.setContentsMargins(10, 4, 10, 8); lay.setSpacing(4)
        self.info = QLabel(""); self.info.setStyleSheet("color:#9aa3b8;font-size:11px;"); lay.addWidget(self.info)
        sr = QHBoxLayout(); self.t_now = QLabel("0:00"); self.t_all = QLabel("0:00"); self.seek = QSlider(Qt.Horizontal); self.seek.setRange(0, 0)
        sr.addWidget(self.t_now); sr.addWidget(self.seek, 1); sr.addWidget(self.t_all); lay.addLayout(sr)
        row = QHBoxLayout(); self.btn = QPushButton(T("Pause")); self.b_back = QPushButton("-5 s"); self.b_fwd = QPushButton("+5 s")
        self.cbsub = QCheckBox(T("Text box")); self.cbsub.setChecked(bool(cfg.get("text_box", True))); self.b_full = QPushButton(T("Fullscreen"))
        self.op = QSlider(Qt.Horizontal); self.op.setRange(0, 100); self.op.setFixedWidth(110); self.op.setValue(int(round(100 * float(cfg.get("text_opacity", 1.0))))); self.op.setToolTip(T("Opacity of the text box"))
        for w in (self.btn, self.b_back, self.b_fwd, self.cbsub, self.op): row.addWidget(w)
        self.b_prev = QPushButton("|<"); self.b_next = QPushButton(">|"); self.part = QLabel(""); self.b_prev.setToolTip(T("Previous part") + " (P)"); self.b_next.setToolTip(T("Next part") + " (N)")
        self.b_mute = QPushButton(); self.b_mute.setCheckable(True); self.b_mute.setFixedWidth(34); self.b_mute.setToolTip(T("Mute") + " (M)")
        self.vol = QSlider(Qt.Horizontal); self.vol.setRange(0, 100); self.vol.setFixedWidth(110); self.vol.setValue(max(0, min(100, int(cfg.get("volume", 80)))))
        for w in (self.b_mute, self.vol): row.addWidget(w); w.setFocusPolicy(Qt.NoFocus)
        row.addStretch()
        for w in (self.b_prev, self.part, self.b_next): row.addWidget(w); w.hide()
        self.b_prev.clicked.connect(lambda: self._step(-1)); self.b_next.clicked.connect(lambda: self._step(1))
        row.addStretch(); row.addWidget(self.b_full); lay.addLayout(row)
        for w in (self.btn, self.b_back, self.b_fwd, self.cbsub, self.op, self.b_full, self.seek, self.b_prev, self.b_next): w.setFocusPolicy(Qt.NoFocus)
        self.audio = QAudioOutput(self); self.player = QMediaPlayer(self); self.player.setAudioOutput(self.audio)
        self.player.positionChanged.connect(self._sound_position)
        self.btn.clicked.connect(self.toggle); self.b_back.clicked.connect(lambda: self.skip(-5)); self.b_fwd.clicked.connect(lambda: self.skip(5))
        self.b_full.clicked.connect(self.toggle_full)
        self.vol.valueChanged.connect(self._volume_changed); self.b_mute.toggled.connect(self._apply_volume); self._apply_volume()
        self.seek.sliderReleased.connect(lambda: self.go_to(self.seek.value() / 1000.0)); self.cbsub.toggled.connect(self._box_changed); self.op.valueChanged.connect(self._box_changed)
        self.choice_box = QFrame(self.picture); self.choice_box.setStyleSheet("QFrame{background:rgba(0,0,0,150);border-radius:8px;} QPushButton{font-size:17px;padding:10px 28px;}")
        self.choice_layout = QVBoxLayout(self.choice_box); self.choice_box.hide()
        self.surface = self.view = self.z = None; self._pm = None
        self._pm = None; self._in_picture = False; self._mouse_at = None; self._over = False; self._stopped = 0; self.picture.setMouseTracking(True); self.picture.installEventFilter(self); self.bar.installEventFilter(self)
        self.hide_timer = QTimer(self); self.hide_timer.setSingleShot(True); self.hide_timer.setInterval(self.HIDE_AFTER); self.hide_timer.timeout.connect(self._hide_bar)
        self.mouse_timer = QTimer(self); self.mouse_timer.setInterval(100); self.mouse_timer.timeout.connect(self._look)      # full screen: also notice the mouse when the window system reports no movement
        self._begin(name, cfg, wav)

    # ---- one scene after the other in the same window ----
    def _begin(self, name, cfg, wav):
        """Start a scene: sound, drawing surface and drawing thread of its own."""
        self.setWindowTitle(T("%s (real time)") % name); self.subs = lade_untertitel(Path(wav)); self.wav = str(wav); self._menu_t = None; self._played_reported = False
        self.wavs = {tuple(v["choice"]): v["wav"] for v in (cfg.get("variants") or [])}; self.total = 0.0; self.clock.set(0.0, False); self.seek.setRange(0, 0); self._pm = None; self.view = None; self._info_n = -1
        self.t_now.setText("0:00"); self.t_all.setText("0:00"); self.btn.setText(T("Pause")); self.sub.setText(""); self.picture.setText(T("Preparing scene ..."))
        self.player.setSource(QUrl.fromLocalFile(self.wav)); self.surface = None
        if window_gl.prepare():
            self.surface = window_gl.Surface(self.keyPressEvent, self._mouse, self.toggle_full); self.picture.setAttribute(Qt.WA_NativeWindow)      # the surface must lie inside the picture area, not behind it
        self.z = Renderer(cfg, self.clock, self.surface); self.z.direct.connect(self._direct); self.z.soft.connect(self._soft); self.z.not_direct.connect(lambda: self.surface.hide()); self.z.tick.connect(self._tick); self.z.text_box.connect(self._text_box); self.z.set_box(self.cbsub.isChecked(), self.op.value() / 100.0); self.z.ready.connect(self._ready); self.z.picture.connect(self._picture); self.z.error.connect(self._error); self.z.menu.connect(self._menu); self.z.start()

    def _end(self):
        """Stop the scene that is playing and free everything that belongs to it."""
        self.z.halt = True; self.clock.set(self.clock.now(), False)
        if self._sound_job is not None: self._drop_sound_job()
        self.player.stop(); self.player.setSource(QUrl())      # let go of the sound file, otherwise Windows does not delete the scene's work folder
        if self.surface is not None: self.surface.close_surface()
        self.z.wait(3000); self.z.blockSignals(True)
        QCoreApplication.removePostedEvents(self, QEvent.MetaCall.value)      # messages of this scene that have not arrived yet
        if self.surface is not None: self.surface.leave()
        if self.view is not None: self.picture.removeEventFilter(self.view); self.view.hide(); self.view.deleteLater(); self.view = None
        self.choice_box.hide(); self._menu_t = None

    def load(self, name, cfg, wav):
        """Another scene in the same window (next or previous part); full screen, volume and text box stay as they are."""
        self._end(); self._begin(name, cfg, wav)
        if self._over: self._place_bar()

    def set_part(self, i, n, scene, scenes, before, more):
        """Part i of n of the event or chapter, scene of scenes within this part; before / more = something lies before / follows. Without other parts the buttons are not shown."""
        for w in (self.b_prev, self.part, self.b_next): w.setVisible(n > 1 or scenes > 1 or before or more)
        self.part.setText(T("Scene %s") % ("%d / %d" % (scene, scenes)) if n < 2 else T("Part %d / %d") % (i, n) + (" (%d/%d)" % (scene, scenes) if scenes > 1 else "")); self.b_prev.setEnabled(before); self.b_next.setEnabled(more)

    def hold(self, text):
        """The next part is still being prepared: the scene stops, the text says what is going on."""
        self.player.pause(); self.clock.set(self.clock.now(), False); self.btn.setText(T("Play")); self.info.setText(text)

    def _step(self, d):
        b = self.b_next if d > 0 else self.b_prev
        if b.isVisibleTo(self) and b.isEnabled(): self.step.emit(d)

    # ---- volume ----
    def _volume_changed(self, v):
        if self.b_mute.isChecked(): self.b_mute.setChecked(False)
        self._apply_volume(); self.volume_setting.emit(v)

    def _apply_volume(self, _=None):
        from PySide6.QtWidgets import QStyle
        v = self.vol.value(); off = self.b_mute.isChecked() or v == 0; self.audio.setVolume(v / 100.0); self.audio.setMuted(self.b_mute.isChecked())
        self.b_mute.setIcon(self.style().standardIcon(QStyle.SP_MediaVolumeMuted if off else QStyle.SP_MediaVolume)); self.vol.setToolTip(T("Volume: %d %%") % v)

    # ---- text box ----
    def _text_box(self, in_picture):
        """The text is drawn into the picture; the former text line below it is only needed when the processor draws everything."""
        self._in_picture = in_picture; self.op.setVisible(in_picture); self.sub.setVisible(bool(self.subs) and not in_picture and self.cbsub.isChecked())

    def _box_changed(self, _=None):
        self.z.set_box(self.cbsub.isChecked(), self.op.value() / 100.0); self.box_setting.emit(self.cbsub.isChecked(), self.op.value() / 100.0)
        if not self._in_picture: self.sub.setVisible(bool(self.subs) and self.cbsub.isChecked())

    # ---- full screen: only the picture; controls over it while paused or with the mouse at the lower edge ----
    def toggle_full(self):
        if self.isFullScreen(): self.showNormal()
        else: self.showFullScreen()

    def _set_over(self, on):
        """on = the controls leave the layout and lie over the picture (its size does not change when they appear)."""
        if on == self._over: return
        self._over = on; self.b_full.setText(T("Window") if on else T("Fullscreen"))
        if on:
            self.mouse_timer.start(); self.layout().removeWidget(self.bar); self.bar.setAttribute(Qt.WA_NativeWindow); self.bar.setAutoFillBackground(True); self._place_bar(); self._mouse(None)
        else:
            self.hide_timer.stop(); self.mouse_timer.stop(); self.layout().addWidget(self.bar); self.bar.show(); self._cursor(True)

    def _place_bar(self):
        h = self.bar.sizeHint().height(); self.bar.setGeometry(0, self.height() - h, self.width(), h); self.bar.raise_()

    def _cursor(self, shown):
        for w in (self, self.picture) + ((self.surface,) if self.surface is not None else ()):
            if shown: w.unsetCursor()
            else: w.setCursor(Qt.BlankCursor)

    def _mouse(self, pos):
        """Mouse moved (screen position; None = look again in any case): the pointer appears and goes again after a while; the controls only appear at the lower edge."""
        if pos is None: pos = QCursor.pos(); self._mouse_at = None
        if not self._over or pos == self._mouse_at: return      # Windows also reports movements without a change
        self._mouse_at = pos; self._cursor(True); self.hide_timer.start(); self._show_bar()

    def _look(self):
        """Ten times a second in full screen. A stop shorter than 0.3 s is the change to the next part and not a pause."""
        from PySide6.QtMultimedia import QMediaPlayer
        self._stopped = 0 if self.player.playbackState() == QMediaPlayer.PlayingState else self._stopped + 1; self._mouse(QCursor.pos()); self._show_bar()

    def _bar_wanted(self):
        if self._stopped >= 3 or self.seek.isSliderDown() or self.op.isSliderDown() or self.vol.isSliderDown(): return True
        p = self.mapFromGlobal(QCursor.pos()); return 0 <= p.x() < self.width() and self.height() - self.bar.sizeHint().height() - self.EDGE <= p.y() <= self.height()

    def _show_bar(self):
        if not self._over: return
        on = self._bar_wanted()
        if on and not self.bar.isVisible(): self._place_bar(); self.bar.show(); self.bar.raise_(); self._cursor(True); self.hide_timer.start()
        elif not on and self.bar.isVisible(): self.bar.hide()

    def _hide_bar(self):
        """The mouse has not moved for a while: only the pointer goes, and only where no controls are."""
        if not self._over: return
        if self.bar.isVisible(): self.hide_timer.start(); return
        self._cursor(False)

    def eventFilter(self, o, e):
        if e.type() == QEvent.MouseMove: self._mouse(e.globalPosition().toPoint())
        elif e.type() == QEvent.MouseButtonDblClick and o is self.picture: self.toggle_full(); return True
        return super().eventFilter(o, e)

    def mouseMoveEvent(self, e):
        self._mouse(e.globalPosition().toPoint()); super().mouseMoveEvent(e)

    def _ready(self, total):
        self.total = total; self.seek.setRange(0, int(total * 1000)); self.t_all.setText(fmt_zeit(total * 1000))
        self.player.play(); self.clock.set(0.0, True)      # in this order: opening the sound output holds up the whole program for 70 to 90 ms; the first picture stands meanwhile

    def _direct(self):
        """The drawing thread shows the pictures itself: put its surface over the picture area. Widgets on top of it (choice menu) must be native, too."""
        self.picture.setText(""); self.surface.show_in(self.picture)
        if self._over: self._place_bar()
        self.choice_box.setAttribute(Qt.WA_NativeWindow); self.choice_box.setStyleSheet("QFrame{background:#14161c;} QPushButton{font-size:17px;padding:10px 28px;}")

    def _soft(self):
        """The processor draws everything: its own picture area, which gets finished pictures in the size of the window."""
        from soft_view import SoftView
        self.picture.setText(""); self.view = SoftView(self.picture); self.view.sleep(self.isMinimized()); self.z.view = self.view
        if self.surface is not None: self.surface.hide()

    def _picture(self, img, t):
        self._pm = QPixmap.fromImage(img); self._show_picture(); self._tick(t)

    def _tick(self, t):
        if not self.seek.isSliderDown(): self.seek.setValue(int(t * 1000))
        self.t_now.setText(fmt_zeit(t * 1000))
        if self.subs and not self._in_picture and self.cbsub.isChecked(): self.sub.setText(untertitel_bei(self.subs, t))
        if self.z.n // 60 != getattr(self, "_info_n", -1): self._info_n = self.z.n // 60; self.info.setText(T("Real time - engine %.1f ms per frame") % (self.z.ms / max(self.z.n, 1)) + " - %dx%d" % (self.z.cfg["W"], self.z.cfg["H"]))
        if t >= self.total - 0.05 and self.total > 0:
            self.clock.set(self.total, False); self.btn.setText(T("Play"))
            if not getattr(self, "_played_reported", False): self._played_reported = True; self.played.emit()

    def _menu(self, texts, t):
        """Choice menu (BRANCH_DISP): sound and clock stop, choice buttons over the picture (control of the player, not game graphics)."""
        self.player.pause(); self.clock.set(t, False); self._menu_t = t; self.btn.setText(T("Choice ..."))
        while self.choice_layout.count():
            w_ = self.choice_layout.takeAt(0).widget()
            if w_: w_.deleteLater()
        for k, tx in enumerate(texts):
            b = QPushButton(tx); b.setFocusPolicy(Qt.NoFocus); b.clicked.connect(lambda _=False, k=k: self._chosen(k)); self.choice_layout.addWidget(b)
        self.choice_box.adjustSize(); self._place_choice(); self.choice_box.show(); self.choice_box.raise_()

    def _place_choice(self):
        if self.choice_box.isVisible() or self._menu_t is not None:
            self.choice_box.adjustSize(); self.choice_box.move(max(0, (self.picture.width() - self.choice_box.width()) // 2), max(0, (self.picture.height() - self.choice_box.height()) // 2))

    def _chosen(self, k):
        t = self._menu_t if self._menu_t is not None else self.clock.now()
        self.choice_box.hide(); self._menu_t = None; self.btn.setText(T("Pause"))
        w = self.z.choose(k); new = self.wavs.get(w, self.wav)
        if new != self.wav:      # other variant: continue with its sound (the same up to the menu) at the same position
            from PySide6.QtMultimedia import QMediaPlayer
            self.wav = new; self.subs = lade_untertitel(Path(new)) or self.subs
            def _loaded(st, t=t):
                if st in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia):
                    self._drop_sound_job()
                    self.player.setPosition(int(t * 1000)); self.player.play(); self.clock.set(t, True)
            self._sound_job = _loaded; self.player.mediaStatusChanged.connect(_loaded); self.player.setSource(QUrl.fromLocalFile(new))
        else:
            self.player.setPosition(int(t * 1000)); self.player.play(); self.clock.set(t, True)

    def _drop_sound_job(self):
        try: self.player.mediaStatusChanged.disconnect(self._sound_job)
        except Exception: pass  # noqa: BLE001
        self._sound_job = None

    def _show_picture(self):
        if self._pm is not None: self.picture.setPixmap(self._pm.scaled(self.picture.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, e):
        super().resizeEvent(e); self._show_picture(); self._place_choice()
        if self._over: self._place_bar()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() != QEvent.WindowStateChange or not hasattr(self, "hide_timer"): return
        if self.surface is not None: self.surface.sleep(self.isMinimized())
        if getattr(self, "view", None) is not None: self.view.sleep(self.isMinimized())
        if not self.isMinimized(): self._set_over(self.isFullScreen())

    def _error(self, msg):
        self.player.stop(); self._pm = None
        if self.surface is not None: self.surface.hide()
        self.picture.setText(T("No picture: ") + msg); self.info.setText(msg)

    def _sound_position(self, ms):
        from PySide6.QtMultimedia import QMediaPlayer
        if self.player.playbackState() == QMediaPlayer.PlayingState: self.clock.follow(ms / 1000.0)

    def toggle(self):
        from PySide6.QtMultimedia import QMediaPlayer
        if self._menu_t is not None: return      # at the choice menu: continue only by choosing
        if self.player.playbackState() == QMediaPlayer.PlayingState: self.player.pause(); self.clock.set(self.clock.now(), False); self.btn.setText(T("Play"))
        else:
            if self.clock.now() >= self.total - 0.05: self.go_to(0.0)
            self.player.play(); self.clock.set(self.clock.now(), True); self.btn.setText(T("Pause"))
        self._stopped = 0 if self.player.playbackState() == QMediaPlayer.PlayingState else 3; self._show_bar()      # full screen: at once, without waiting for the next look

    def go_to(self, t):
        from PySide6.QtMultimedia import QMediaPlayer
        t = max(0.0, min(t, self.total))
        if self._menu_t is not None:
            if t >= self._menu_t: return      # do not jump over an open choice menu
            self.choice_box.hide(); self._menu_t = None; self.btn.setText(T("Pause")); self.player.play()
        self.z.rewind(t)
        self.player.setPosition(int(t * 1000)); self.clock.set(t, self.player.playbackState() == QMediaPlayer.PlayingState)

    def skip(self, d):
        self.go_to(self.clock.now() + d)

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_Space: self.toggle()
        elif k == Qt.Key_Left: self.skip(-5)
        elif k == Qt.Key_Right: self.skip(5)
        elif k in (Qt.Key_F, Qt.Key_F11) or k in (Qt.Key_Return, Qt.Key_Enter) and e.modifiers() & Qt.AltModifier: self.toggle_full()
        elif k == Qt.Key_Up: self.vol.setValue(self.vol.value() + 5)
        elif k == Qt.Key_Down: self.vol.setValue(self.vol.value() - 5)
        elif k == Qt.Key_M: self.b_mute.toggle()
        elif k in (Qt.Key_N, Qt.Key_PageDown): self._step(1)
        elif k in (Qt.Key_P, Qt.Key_PageUp): self._step(-1)
        elif k == Qt.Key_S: self.cbsub.toggle()
        elif k == Qt.Key_Escape and self.isFullScreen(): self.showNormal()
        else: super().keyPressEvent(e)

    def closeEvent(self, e):
        self._end()
        super().closeEvent(e)
