#!/usr/bin/env python3
"""Echtzeit-Wiedergabe einer Story-Szene wie im Spiel (Watch): kein Video, die Engine (story_render.Scene.frame8, GPU) zeichnet jedes Bild zur aktuellen
Abspielzeit direkt ins Fenster, der Ton (fertig gemischte Szenen-Tonspur von story_build --audio-only) laeuft dazu. Gleiche Engine und gleiche Daten
wie beim Rendern; ist ein Bild nicht rechtzeitig fertig, wird es uebersprungen (Ton und Bild bleiben gleichzeitig, wie im Spiel).
Bedienung: Leertaste Pause | Links/Rechts 5 s | F Vollbild | S Untertitel | Esc Vollbild beenden."""
__version__ = "1.3.0"
import sys, threading, time
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Qt, QUrl, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSlider, QVBoxLayout

from video_player import fmt_zeit, lade_untertitel, untertitel_bei
from ui_lang import T


class Uhr:
    """Abspielzeit in s: laeuft mit der Systemzeit, wird am Ton (QMediaPlayer.position) nachgezogen, wenn er mehr als 60 ms abweicht."""
    def __init__(self):
        self.l = threading.Lock(); self.t0 = 0.0; self.p0 = None

    def jetzt(self):
        with self.l:
            return self.t0 if self.p0 is None else self.t0 + time.perf_counter() - self.p0

    def setze(self, t, laeuft):
        with self.l:
            self.t0 = float(t); self.p0 = time.perf_counter() if laeuft else None


_GL_JOBS = None      # 17.12.: one drawing thread for the whole program (see Zeichner)


def _gl_worker(q):
    while True:
        job = q.get()
        try:
            job()
        except Exception:      # noqa: BLE001  (the job reports its own errors through its signals)
            pass


class Zeichner(QObject):
    """Legt die Szene an und zeichnet laufend das Bild zur Uhrzeit - im OpenGL-Faden des Programms.
    17.12.: before, every scene had its own QThread, but raster_gl keeps ONE OpenGL context, which is current only in the thread that created it:
    from the 2nd scene of a Watch session on, every texture failed ("cannot create texture", Werkzeuge GL_Thread_Test). Now all scenes are drawn,
    one after the other, in the same long-lived thread; start()/wait() behave like the QThread methods used here."""
    bereit = Signal(float); bild = Signal(QImage, float); fehler = Signal(str); menue = Signal(list, float)      # menue: Texte, Zeit (Auswahl wie im Spiel)

    def __init__(self, cfg, uhr):
        super().__init__(); self.cfg = cfg; self.uhr = uhr; self.halt = False; self.n = 0; self.ms = 0.0
        self.szenen = {}; self.aktiv = (); self.gewaehlt = []; self._gemeldet = None; self._fertig = threading.Event()

    def start(self):
        global _GL_JOBS
        if _GL_JOBS is None:
            import queue
            _GL_JOBS = queue.Queue(); threading.Thread(target=_gl_worker, args=(_GL_JOBS,), daemon=True, name="legeclo-gl").start()
        self._fertig.clear(); _GL_JOBS.put(self._job)

    def _job(self):
        try:
            self.run()
        finally:
            self._fertig.set()

    def wait(self, ms=None):
        return self._fertig.wait(None if ms is None else ms / 1000.0)

    def menues(self):
        sc = self.szenen.get(self.aktiv)
        return [e for e in sc.ev if e["k"] == "branch"] if sc is not None else []

    def waehle(self, k):
        """Wahl am offenen Menue -> Variante, deren Wahl-Folge so beginnt (Zeitleiste bis zum Menue ist in allen gleich). Rueckgabe: Schluessel der Variante."""
        self.gewaehlt.append(int(k)); g = tuple(self.gewaehlt)
        for w in self.szenen:
            if w[:len(g)] == g: self.aktiv = w; break
        self._gemeldet = None
        return self.aktiv

    def zurueck(self, t):
        """Zurueckspringen vor ein schon gewaehltes Menue: Wahl ab dort wieder offen."""
        m = self.menues()
        while self.gewaehlt and len(self.gewaehlt) <= len(m) and m[len(self.gewaehlt) - 1]["t"] > t: self.gewaehlt.pop()
        self._gemeldet = None

    def run(self):
        c = self.cfg
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent / "story"))
            import story_render as s
            s.set_root(c["root"]); s.set_export(c["export"]); s.set_res(c["resource"])
            W, H = c["W"], c["H"]; s.set_size(W, H); s.ensure_node(); s.P["SPR_FPS"] = c["fps"]
            vars_ = c.get("varianten") or [dict(wahl=[], szene=c.get("szene"))]      # 16.12.: je Wahl-Variante (Auswahlmenue) eine Szene; ohne Menue genau eine
            for k_, v_ in enumerate(vars_):
                sc = v_.get("szene") if k_ else (c.get("szene") or v_.get("szene"))      # von der Vorbereitung schon angelegt und vorgewaermt (parallel zum Tonmischen) -> nur noch GPU-Teil
                if sc is None:
                    sc = s.Scene(c["skript"], "ab_997_black", pruefen=True, wahl=list(v_["wahl"]) or None); sc._vorausladen = True      # Posen im Voraus (kein Ruckeln alle 48 Bilder)
                    sc.vorwaermen()
                sc.gpu_vorwaermen()      # Texturen/Hintergruende/Standbilder vorab, Texturen gleich auf die GPU (kein Ruckeln beim ersten Auftreten)
                self.szenen[tuple(v_["wahl"])] = sc
            self.aktiv = tuple(vars_[0]["wahl"]); sc = self.szenen[self.aktiv]
            self.bereit.emit(float(sc.total))
        except Exception as ex:  # noqa: BLE001
            self.fehler.emit("%s: %s" % (type(ex).__name__, ex)); return
        fps = float(c["fps"]); zuletzt = -1
        while not self.halt:
            sc = self.szenen[self.aktiv]
            t = min(self.uhr.jetzt(), max(0.0, sc.total - 1e-3))
            m_ = self.menues(); k_ = len(self.gewaehlt)
            if k_ < len(m_) and t >= m_[k_]["t"]:      # Auswahlmenue erreicht: Bild steht, bis der Zuschauer waehlt (BRANCH_RESULT wartet im Spiel ebenso)
                t = m_[k_]["t"]
                if self._gemeldet != k_: self._gemeldet = k_; self.menue.emit(list(m_[k_]["texte"]), float(t))
            fi = int(t * fps + 1e-6)
            if fi == zuletzt:
                time.sleep(0.002); continue
            zuletzt = fi; tq = fi / fps; a0 = time.perf_counter()
            try:
                b = s.Scene.frame8(sc, tq)
                if b is None:
                    import numpy as np
                    b = np.clip(s.Scene.frame(sc, tq)[0] * 255, 0, 255).astype(np.uint8).tobytes()
                elif hasattr(b, "holen"): b = b.holen()
            except Exception as ex:  # noqa: BLE001
                self.fehler.emit(T("Frame at %.2f s: %s: %s") % (tq, type(ex).__name__, ex)); return
            self.n += 1; self.ms += (time.perf_counter() - a0) * 1000
            self.bild.emit(QImage(b, W, H, W * 3, QImage.Format_RGB888).copy(), tq)
            sc.vorausschauen_hinten(tq + 0.5)      # Posen fuer in 0,5 s schon jetzt im Hintergrund


class EchtzeitDialog(QDialog):
    ende = Signal()      # scene played to the end (once)

    def __init__(self, name, cfg, wav, parent=None):
        super().__init__(parent)
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        self.setWindowTitle(T("%s (real time)") % name); self.resize(1100, 700); self.setFocusPolicy(Qt.StrongFocus)
        self.uhr = Uhr(); self.total = 0.0; self.subs = lade_untertitel(Path(wav)); self.wav = str(wav); self._menue_t = None
        self.wavs = {tuple(v["wahl"]): v["wav"] for v in (cfg.get("varianten") or [])}
        lay = QVBoxLayout(self)
        self.bild = QLabel(T("Preparing scene ...")); self.bild.setAlignment(Qt.AlignCenter); self.bild.setMinimumSize(320, 180)
        self.bild.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored); self.bild.setStyleSheet("background:#000;color:#ccc;")
        lay.addWidget(self.bild, 1)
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
        self.player.setSource(QUrl.fromLocalFile(str(wav))); self.player.positionChanged.connect(self._ton_pos)
        self.btn.clicked.connect(self.umschalten); self.b_back.clicked.connect(lambda: self.springe(-5)); self.b_fwd.clicked.connect(lambda: self.springe(5))
        self.b_full.clicked.connect(lambda: self.showNormal() if self.isFullScreen() else self.showFullScreen())
        self.seek.sliderReleased.connect(lambda: self.gehe(self.seek.value() / 1000.0)); self.cbsub.toggled.connect(self.sub.setVisible)
        self.wahlfeld = QFrame(self.bild); self.wahlfeld.setStyleSheet("QFrame{background:rgba(0,0,0,150);border-radius:8px;} QPushButton{font-size:17px;padding:10px 28px;}")
        self.wahl_lay = QVBoxLayout(self.wahlfeld); self.wahlfeld.hide()
        self.z = Zeichner(cfg, self.uhr); self.z.bereit.connect(self._bereit); self.z.bild.connect(self._bild); self.z.fehler.connect(self._fehler); self.z.menue.connect(self._menue); self.z.start()
        self._pm = None

    def _bereit(self, total):
        self.total = total; self.seek.setRange(0, int(total * 1000)); self.t_all.setText(fmt_zeit(total * 1000))
        self.uhr.setze(0.0, True); self.player.play()

    def _bild(self, img, t):
        self._pm = QPixmap.fromImage(img); self._zeige()
        if not self.seek.isSliderDown(): self.seek.setValue(int(t * 1000))
        self.t_now.setText(fmt_zeit(t * 1000))
        if self.subs and self.cbsub.isChecked(): self.sub.setText(untertitel_bei(self.subs, t))
        if self.z.n % 60 == 0: self.info.setText(T("Real time - engine %.1f ms per frame") % (self.z.ms / max(self.z.n, 1)))
        if t >= self.total - 0.05 and self.total > 0:
            self.uhr.setze(self.total, False); self.btn.setText(T("Play"))
            if not getattr(self, "_ende_gemeldet", False): self._ende_gemeldet = True; self.ende.emit()

    def _menue(self, texte, t):
        """Auswahlmenue (BRANCH_DISP): Ton und Uhr halten, Wahl-Knoepfe ueber dem Bild (Bedienelement des Players, keine Spielgrafik)."""
        self.player.pause(); self.uhr.setze(t, False); self._menue_t = t; self.btn.setText(T("Choice ..."))
        while self.wahl_lay.count():
            w_ = self.wahl_lay.takeAt(0).widget()
            if w_: w_.deleteLater()
        for k, tx in enumerate(texte):
            b = QPushButton(tx); b.setFocusPolicy(Qt.NoFocus); b.clicked.connect(lambda _=False, k=k: self._gewaehlt(k)); self.wahl_lay.addWidget(b)
        self.wahlfeld.adjustSize(); self._wahl_lage(); self.wahlfeld.show(); self.wahlfeld.raise_()

    def _wahl_lage(self):
        if self.wahlfeld.isVisible() or self._menue_t is not None:
            self.wahlfeld.adjustSize(); self.wahlfeld.move(max(0, (self.bild.width() - self.wahlfeld.width()) // 2), max(0, (self.bild.height() - self.wahlfeld.height()) // 2))

    def _gewaehlt(self, k):
        t = self._menue_t if self._menue_t is not None else self.uhr.jetzt()
        self.wahlfeld.hide(); self._menue_t = None; self.btn.setText(T("Pause"))
        w = self.z.waehle(k); neu = self.wavs.get(w, self.wav)
        if neu != self.wav:      # andere Variante: deren Ton (gleich bis zum Menue) an derselben Stelle weiter
            from PySide6.QtMultimedia import QMediaPlayer
            self.wav = neu; self.subs = lade_untertitel(Path(neu)) or self.subs
            def _geladen(st, t=t):
                if st in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia):
                    try: self.player.mediaStatusChanged.disconnect(_geladen)
                    except Exception: pass  # noqa: BLE001
                    self.player.setPosition(int(t * 1000)); self.player.play(); self.uhr.setze(t, True)
            self.player.mediaStatusChanged.connect(_geladen); self.player.setSource(QUrl.fromLocalFile(neu))
        else:
            self.player.setPosition(int(t * 1000)); self.player.play(); self.uhr.setze(t, True)

    def _zeige(self):
        if self._pm is not None: self.bild.setPixmap(self._pm.scaled(self.bild.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, e):
        super().resizeEvent(e); self._zeige(); self._wahl_lage()

    def _fehler(self, msg):
        self.player.stop(); self.bild.setText(T("No picture: ") + msg); self.info.setText(msg)

    def _ton_pos(self, ms):
        from PySide6.QtMultimedia import QMediaPlayer
        if self.player.playbackState() == QMediaPlayer.PlayingState and abs(self.uhr.jetzt() - ms / 1000.0) > 0.06: self.uhr.setze(ms / 1000.0, True)

    def umschalten(self):
        from PySide6.QtMultimedia import QMediaPlayer
        if self._menue_t is not None: return      # am Auswahlmenue: weiter nur per Wahl
        if self.player.playbackState() == QMediaPlayer.PlayingState: self.player.pause(); self.uhr.setze(self.uhr.jetzt(), False); self.btn.setText(T("Play"))
        else:
            if self.uhr.jetzt() >= self.total - 0.05: self.gehe(0.0)
            self.player.play(); self.uhr.setze(self.uhr.jetzt(), True); self.btn.setText(T("Pause"))

    def gehe(self, t):
        from PySide6.QtMultimedia import QMediaPlayer
        t = max(0.0, min(t, self.total))
        if self._menue_t is not None:
            if t >= self._menue_t: return      # nicht ueber ein offenes Auswahlmenue springen
            self.wahlfeld.hide(); self._menue_t = None; self.btn.setText(T("Pause")); self.player.play()
        self.z.zurueck(t)
        self.player.setPosition(int(t * 1000)); self.uhr.setze(t, self.player.playbackState() == QMediaPlayer.PlayingState)

    def springe(self, d):
        self.gehe(self.uhr.jetzt() + d)

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_Space: self.umschalten()
        elif k == Qt.Key_Left: self.springe(-5)
        elif k == Qt.Key_Right: self.springe(5)
        elif k == Qt.Key_F: self.showNormal() if self.isFullScreen() else self.showFullScreen()
        elif k == Qt.Key_S and self.subs: self.cbsub.toggle()
        elif k == Qt.Key_Escape and self.isFullScreen(): self.showNormal()
        else: super().keyPressEvent(e)

    def closeEvent(self, e):
        self.z.halt = True; self.player.stop(); self.z.wait(3000); super().closeEvent(e)
