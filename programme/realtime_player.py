#!/usr/bin/env python3
"""Real-time playback of a story scene as in the game (Watch): no video; the engine (story_render.Scene.frame8, GPU) draws each picture for the current
playing time straight into the window while the sound (scene track mixed by story_build --audio-only) plays. Same engine and same data as rendering;
a picture that is not ready in time is skipped (sound and picture stay together, as in the game).
Keys: Space pause | Left/Right 5 s | F full screen | S subtitles | Esc leave full screen."""
__version__ = "0.1.0"
import sys, threading, time
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSlider, QVBoxLayout

from video_player import fmt_zeit, lade_untertitel, untertitel_bei
from ui_lang import T


class Clock:
    """Playing time in s: follows the system time and is corrected to the sound (QMediaPlayer.position) when it is off by more than 60 ms."""
    def __init__(self):
        self.l = threading.Lock(); self.t0 = 0.0; self.p0 = None

    def now(self):
        with self.l:
            return self.t0 if self.p0 is None else self.t0 + time.perf_counter() - self.p0

    def set(self, t, running):
        with self.l:
            self.t0 = float(t); self.p0 = time.perf_counter() if running else None


_GL_JOBS = None      # 17.12.: one drawing thread for the whole program (see Renderer)


def _gl_worker(q):
    while True:
        job = q.get()
        try:
            job()
        except Exception:      # noqa: BLE001  (the job reports its own errors through its signals)
            pass


class Renderer(QObject):
    """Creates the scene and keeps drawing the picture for the clock time - in the program's OpenGL thread.
    17.12.: before, every scene had its own QThread, but raster_gl keeps ONE OpenGL context, which is current only in the thread that created it:
    from the 2nd scene of a Watch session on, every texture failed ("cannot create texture"). Now all scenes are drawn,
    one after the other, in the same long-lived thread; start()/wait() behave like the QThread methods used here."""
    ready = Signal(float); picture = Signal(QImage, float); error = Signal(str); menu = Signal(list, float)      # menu: texts, time (choice as in the game)

    def __init__(self, cfg, clock):
        super().__init__(); self.cfg = cfg; self.clock = clock; self.halt = False; self.n = 0; self.ms = 0.0
        self.scenes = {}; self.active = (); self.chosen = []; self._reported = None; self._done = threading.Event()

    def start(self):
        global _GL_JOBS
        if _GL_JOBS is None:
            import queue
            _GL_JOBS = queue.Queue(); threading.Thread(target=_gl_worker, args=(_GL_JOBS,), daemon=True, name="legeclo-gl").start()
        self._done.clear(); _GL_JOBS.put(self._job)

    def _job(self):
        try:
            self.run()
        finally:
            self._release_scenes()
            r_ = sys.modules.get("raster_gl")
            if r_ is not None and r_._ctx is not None:
                r_.release_textures()      # otherwise memory grows with every scene played
            self._done.set()

    def _release_scenes(self):
        """Free the calculated poses and pictures of the scene. The scene is also referenced by cfg (created by the preparation), so its caches are emptied."""
        import gc
        scenes = list(self.scenes.values()) + [self.cfg.get("scene")] + [v.get("scene") for v in self.cfg.get("variants") or []]
        self.scenes.clear(); self.cfg["scene"] = None
        for v in self.cfg.get("variants") or []:
            v["scene"] = None
        for sc in scenes:
            for name in ("cache", "bgc", "chars", "_voraus"):
                c = getattr(sc, name, None)
                if isinstance(c, dict):
                    c.clear()
        del scenes; gc.collect()

    def wait(self, ms=None):
        return self._done.wait(None if ms is None else ms / 1000.0)

    def menus(self):
        sc = self.scenes.get(self.active)
        return [e for e in sc.ev if e["k"] == "branch"] if sc is not None else []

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
            s.set_root(c["root"]); s.set_export(c["export"]); s.set_res(c["resource"])
            W, H = c["W"], c["H"]; s.set_size(W, H); s.ensure_node(); s.P["SPR_FPS"] = c["fps"]
            vars_ = c.get("variants") or [dict(choice=[], scene=c.get("scene"))]      # one scene per choice variant (choice menu); exactly one without a menu
            for k_, v_ in enumerate(vars_):
                sc = v_.get("scene") if k_ else (c.get("scene") or v_.get("scene"))      # already created and warmed up by the preparation (parallel to mixing the sound) -> only the GPU part is left
                if sc is None:
                    sc = s.Scene(c["script"], "ab_997_black", pruefen=True, wahl=list(v_["choice"]) or None); sc._vorausladen = True      # poses in advance (no stutter every 48 frames)
                    sc.vorwaermen()
                sc.gpu_vorwaermen()      # textures, backgrounds and stills in advance, textures straight to the GPU (no stutter on first use)
                self.scenes[tuple(v_["choice"])] = sc
            self.active = tuple(vars_[0]["choice"]); sc = self.scenes[self.active]
            self.ready.emit(float(sc.total))
        except Exception as ex:  # noqa: BLE001
            self.error.emit("%s: %s" % (type(ex).__name__, ex)); return
        fps = float(c["fps"]); last = -1
        while not self.halt:
            sc = self.scenes[self.active]
            t = min(self.clock.now(), max(0.0, sc.total - 1e-3))
            m_ = self.menus(); k_ = len(self.chosen)
            if k_ < len(m_) and t >= m_[k_]["t"]:      # choice menu reached: the picture stands until the viewer chooses (BRANCH_RESULT waits in the game too)
                t = m_[k_]["t"]
                if self._reported != k_: self._reported = k_; self.menu.emit(list(m_[k_]["texte"]), float(t))
            fi = int(t * fps + 1e-6)
            if fi == last:
                time.sleep(0.002); continue
            last = fi; tq = fi / fps; a0 = time.perf_counter()
            try:
                b = s.Scene.frame8(sc, tq)
                if b is None:
                    import numpy as np
                    b = np.clip(s.Scene.frame(sc, tq)[0] * 255, 0, 255).astype(np.uint8).tobytes()
                elif hasattr(b, "holen"): b = b.holen()
            except Exception as ex:  # noqa: BLE001
                self.error.emit(T("Frame at %.2f s: %s: %s") % (tq, type(ex).__name__, ex)); return
            self.n += 1; self.ms += (time.perf_counter() - a0) * 1000
            self.picture.emit(QImage(b, W, H, W * 3, QImage.Format_RGB888).copy(), tq)
            sc.vorausschauen_hinten(tq + 0.5)      # poses for 0.5 s ahead in the background


class RealtimeDialog(QDialog):
    played = Signal()      # scene played to the end (once)

    def __init__(self, name, cfg, wav, parent=None):
        super().__init__(parent)
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        self.setWindowTitle(T("%s (real time)") % name); self.resize(1100, 700); self.setFocusPolicy(Qt.StrongFocus)
        self.clock = Clock(); self.total = 0.0; self.subs = lade_untertitel(Path(wav)); self.wav = str(wav); self._menu_t = None
        self.wavs = {tuple(v["choice"]): v["wav"] for v in (cfg.get("variants") or [])}
        lay = QVBoxLayout(self)
        self.picture = QLabel(T("Preparing scene ...")); self.picture.setAlignment(Qt.AlignCenter); self.picture.setMinimumSize(320, 180)
        self.picture.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored); self.picture.setStyleSheet("background:#000;color:#ccc;")
        lay.addWidget(self.picture, 1)
        self.sub = QLabel(""); self.sub.setAlignment(Qt.AlignCenter); self.sub.setWordWrap(True); self.sub.setMinimumHeight(40); self.sub.setStyleSheet("font-size:15px;padding:4px;")
        self.sub.setVisible(bool(self.subs)); lay.addWidget(self.sub)
        self.info = QLabel(""); self.info.setStyleSheet("color:#9aa3b8;font-size:11px;"); lay.addWidget(self.info)
        sr = QHBoxLayout(); self.t_now = QLabel("0:00"); self.t_all = QLabel("0:00"); self.seek = QSlider(Qt.Horizontal); self.seek.setRange(0, 0)
        sr.addWidget(self.t_now); sr.addWidget(self.seek, 1); sr.addWidget(self.t_all); lay.addLayout(sr)
        row = QHBoxLayout(); self.btn = QPushButton(T("Pause")); self.b_back = QPushButton("-5 s"); self.b_fwd = QPushButton("+5 s")
        self.cbsub = QCheckBox(T("Subtitles")); self.cbsub.setChecked(True); self.cbsub.setVisible(bool(self.subs)); self.b_full = QPushButton(T("Fullscreen"))
        for w in (self.btn, self.b_back, self.b_fwd, self.cbsub): row.addWidget(w)
        row.addStretch(); row.addWidget(self.b_full); lay.addLayout(row)
        for w in (self.btn, self.b_back, self.b_fwd, self.cbsub, self.b_full, self.seek): w.setFocusPolicy(Qt.NoFocus)
        self.audio = QAudioOutput(self); self.audio.setVolume(0.8); self.player = QMediaPlayer(self); self.player.setAudioOutput(self.audio)
        self.player.setSource(QUrl.fromLocalFile(str(wav))); self.player.positionChanged.connect(self._sound_position)
        self.btn.clicked.connect(self.toggle); self.b_back.clicked.connect(lambda: self.skip(-5)); self.b_fwd.clicked.connect(lambda: self.skip(5))
        self.b_full.clicked.connect(lambda: self.showNormal() if self.isFullScreen() else self.showFullScreen())
        self.seek.sliderReleased.connect(lambda: self.go_to(self.seek.value() / 1000.0)); self.cbsub.toggled.connect(self.sub.setVisible)
        self.choice_box = QFrame(self.picture); self.choice_box.setStyleSheet("QFrame{background:rgba(0,0,0,150);border-radius:8px;} QPushButton{font-size:17px;padding:10px 28px;}")
        self.choice_layout = QVBoxLayout(self.choice_box); self.choice_box.hide()
        self.z = Renderer(cfg, self.clock); self.z.ready.connect(self._ready); self.z.picture.connect(self._picture); self.z.error.connect(self._error); self.z.menu.connect(self._menu); self.z.start()
        self._pm = None

    def _ready(self, total):
        self.total = total; self.seek.setRange(0, int(total * 1000)); self.t_all.setText(fmt_zeit(total * 1000))
        self.clock.set(0.0, True); self.player.play()

    def _picture(self, img, t):
        self._pm = QPixmap.fromImage(img); self._show_picture()
        if not self.seek.isSliderDown(): self.seek.setValue(int(t * 1000))
        self.t_now.setText(fmt_zeit(t * 1000))
        if self.subs and self.cbsub.isChecked(): self.sub.setText(untertitel_bei(self.subs, t))
        if self.z.n % 60 == 0: self.info.setText(T("Real time - engine %.1f ms per frame") % (self.z.ms / max(self.z.n, 1)))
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
                    try: self.player.mediaStatusChanged.disconnect(_loaded)
                    except Exception: pass  # noqa: BLE001
                    self.player.setPosition(int(t * 1000)); self.player.play(); self.clock.set(t, True)
            self.player.mediaStatusChanged.connect(_loaded); self.player.setSource(QUrl.fromLocalFile(new))
        else:
            self.player.setPosition(int(t * 1000)); self.player.play(); self.clock.set(t, True)

    def _show_picture(self):
        if self._pm is not None: self.picture.setPixmap(self._pm.scaled(self.picture.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, e):
        super().resizeEvent(e); self._show_picture(); self._place_choice()

    def _error(self, msg):
        self.player.stop(); self.picture.setText(T("No picture: ") + msg); self.info.setText(msg)

    def _sound_position(self, ms):
        from PySide6.QtMultimedia import QMediaPlayer
        if self.player.playbackState() == QMediaPlayer.PlayingState and abs(self.clock.now() - ms / 1000.0) > 0.06: self.clock.set(ms / 1000.0, True)

    def toggle(self):
        from PySide6.QtMultimedia import QMediaPlayer
        if self._menu_t is not None: return      # at the choice menu: continue only by choosing
        if self.player.playbackState() == QMediaPlayer.PlayingState: self.player.pause(); self.clock.set(self.clock.now(), False); self.btn.setText(T("Play"))
        else:
            if self.clock.now() >= self.total - 0.05: self.go_to(0.0)
            self.player.play(); self.clock.set(self.clock.now(), True); self.btn.setText(T("Pause"))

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
        elif k == Qt.Key_F: self.showNormal() if self.isFullScreen() else self.showFullScreen()
        elif k == Qt.Key_S and self.subs: self.cbsub.toggle()
        elif k == Qt.Key_Escape and self.isFullScreen(): self.showNormal()
        else: super().keyPressEvent(e)

    def closeEvent(self, e):
        self.z.halt = True; self.player.stop(); self.z.wait(3000); super().closeEvent(e)
