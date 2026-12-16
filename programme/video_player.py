#!/usr/bin/env python3
"""Video-Player des Studios (Qt Multimedia): Ton, Suchleiste, Einzelbild, Tempo, Lautstaerke, Vollbild, Untertitel (.ass/.srt neben dem Video), Infozeile, Fehleranzeige.
Bedienung: Leertaste Pause | Links/Rechts 5 s | Komma/Punkt Einzelbild (pausiert) | J/L 10 s | +/- Tempo | M Stumm | F Vollbild | S Untertitel | Esc Vollbild beenden."""
__version__ = "1.0.0"
import json
import re
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl, QSettings, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout)

SPEEDS = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0)


def fmt_zeit(ms):
    ms = max(0, int(ms)); s = ms // 1000
    return "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60) if s >= 3600 else "%d:%02d" % (s // 60, s % 60)


def _sek(x):
    x = x.strip().replace(",", ".")
    h, m, s = x.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def _ohne_tags(t):
    return re.sub(r"\{[^}]*\}", "", t).replace("\\N", " ").replace("\\n", " ").strip()


def lade_untertitel(video):
    """Liest .ass (Studio-Format: Name- und Text-Zeilen) oder .srt neben dem Video. Rueckgabe: Liste (Start s, Ende s, Text), nach Start sortiert; leer, wenn keine Datei."""
    v = Path(video)
    out = []
    ass = v.with_suffix(".ass"); srt = v.with_suffix(".srt")
    try:
        if ass.exists():
            name = {}; texte = []
            for l in ass.read_text(encoding="utf-8-sig").splitlines():
                if not l.startswith("Dialogue:"):
                    continue
                f = l[len("Dialogue:"):].split(",", 9)
                if len(f) != 10:
                    continue
                a, b, st = _sek(f[1]), _sek(f[2]), f[3].strip()
                key = (round(a, 2), round(b, 2))
                if st == "Name":
                    name[key] = _ohne_tags(f[9])
                elif st == "Text":
                    texte.append((a, b, _ohne_tags(f[9])))
            for a, b, t in texte:
                n = name.get((round(a, 2), round(b, 2)), "")
                out.append((a, b, ("%s: %s" % (n, t)) if n else t))
        elif srt.exists():
            for blk in re.split(r"\n\s*\n", srt.read_text(encoding="utf-8-sig").replace("\r\n", "\n").strip()):
                z = blk.split("\n")
                i = next((k for k, q in enumerate(z) if "-->" in q), None)
                if i is None:
                    continue
                a, b = [_sek(q) for q in z[i].split("-->")]
                out.append((a, b, " ".join(q.strip() for q in z[i + 1:] if q.strip())))
    except (OSError, ValueError):
        return []
    return sorted(out)


def untertitel_bei(liste, t):
    """Text zur Zeit t (s) - bei Ueberlappung der spaeteste Beginn; '' wenn keiner."""
    best = ""
    for a, b, tx in liste:
        if a > t:
            break
        if t < b:
            best = tx
    return best


class PlayerDialog(QDialog):
    def __init__(self, path, parent=None, live=False):
        super().__init__(parent)
        self._live = bool(live); self._nach_laden = None      # live: wachsende HLS-Liste (Watch), spaeter wechsel_zu(fertiges Video)
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        from PySide6.QtMultimediaWidgets import QVideoWidget
        self.path = Path(path)
        self.setWindowTitle(self.path.name)
        self._cfg = QSettings("LegeClo", "Studio")
        sz = self._cfg.value("player/size")
        self.resize(sz if isinstance(sz, QSize) and sz.width() > 300 else QSize(1000, 660))
        self.setFocusPolicy(Qt.StrongFocus)
        self._drag = False
        self.subs = lade_untertitel(self.path)
        lay = QVBoxLayout(self)
        self.video = QVideoWidget()
        lay.addWidget(self.video, 1)
        self.sub = QLabel("")
        self.sub.setAlignment(Qt.AlignCenter); self.sub.setWordWrap(True)
        self.sub.setMinimumHeight(40); self.sub.setStyleSheet("font-size:15px;padding:4px;")
        self.sub.setVisible(bool(self.subs))
        lay.addWidget(self.sub)
        self.info = QLabel("")
        self.info.setStyleSheet("color:#9aa3b8;font-size:11px;")
        lay.addWidget(self.info)
        # Suchleiste
        sr = QHBoxLayout()
        self.t_now = QLabel("0:00"); self.t_all = QLabel("0:00")
        self.seek = QSlider(Qt.Horizontal); self.seek.setRange(0, 0); self.seek.setSingleStep(1000); self.seek.setPageStep(5000)
        sr.addWidget(self.t_now); sr.addWidget(self.seek, 1); sr.addWidget(self.t_all)
        lay.addLayout(sr)
        # Tasten
        row = QHBoxLayout()
        self.btn = QPushButton("Pause")
        self.b_back = QPushButton("-5 s"); self.b_fwd = QPushButton("+5 s")
        self.b_f1 = QPushButton("|<"); self.b_f2 = QPushButton(">|")
        self.b_f1.setToolTip("Ein Bild zurueck (Komma)"); self.b_f2.setToolTip("Ein Bild vor (Punkt)")
        self.speed = QComboBox()
        for s_ in SPEEDS:
            self.speed.addItem("%gx" % s_, s_)
        self.speed.setCurrentIndex(SPEEDS.index(1.0))
        self.mute = QCheckBox("Stumm")
        self.vol = QSlider(Qt.Horizontal); self.vol.setRange(0, 100); self.vol.setFixedWidth(90)
        self.vol.setValue(int(self._cfg.value("player/volume", 80)))
        self.loop = QCheckBox("Endlos"); self.loop.setChecked(not self._live)
        self.cbsub = QCheckBox("Untertitel"); self.cbsub.setChecked(True); self.cbsub.setVisible(bool(self.subs))
        self.b_full = QPushButton("Vollbild")
        for w in (self.btn, self.b_back, self.b_fwd, self.b_f1, self.b_f2, self.speed, self.mute, self.vol, self.loop, self.cbsub):
            row.addWidget(w)
        row.addStretch(); row.addWidget(self.b_full)
        lay.addLayout(row)
        for w in (self.btn, self.b_back, self.b_fwd, self.b_f1, self.b_f2, self.speed, self.mute, self.loop, self.cbsub, self.b_full, self.seek, self.vol):
            w.setFocusPolicy(Qt.NoFocus)
        # Spieler
        self.audio = QAudioOutput(self)
        self.audio.setVolume(self.vol.value() / 100.0)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.player.setSource(QUrl.fromLocalFile(str(self.path)))
        self.player.mediaStatusChanged.connect(self._status)
        self.player.positionChanged.connect(self._pos)
        self.player.durationChanged.connect(self._dur)
        self.player.playbackStateChanged.connect(self._state)
        self.player.errorOccurred.connect(self._fehler)
        self.player.metaDataChanged.connect(self._meta)
        self.btn.clicked.connect(self.toggle)
        self.b_back.clicked.connect(lambda: self.springe(-5000)); self.b_fwd.clicked.connect(lambda: self.springe(5000))
        self.b_f1.clicked.connect(lambda: self.bild(-1)); self.b_f2.clicked.connect(lambda: self.bild(1))
        self.speed.currentIndexChanged.connect(lambda _=0: self.player.setPlaybackRate(self.speed.currentData()))
        self.mute.toggled.connect(self.audio.setMuted)
        self.vol.valueChanged.connect(self._vol)
        self.cbsub.toggled.connect(lambda _=False: self._sub_update(self.player.position()))
        self.b_full.clicked.connect(self.vollbild)
        self.seek.sliderPressed.connect(lambda: setattr(self, "_drag", True))
        self.seek.sliderReleased.connect(self._seek_fertig)
        self.seek.sliderMoved.connect(lambda v: self.t_now.setText(fmt_zeit(v)))
        self.seek.actionTriggered.connect(self._seek_aktion)
        self._fps = 0.0
        self._meta()
        self._merk = QTimer(self); self._merk.setInterval(5000); self._merk.timeout.connect(self._position_merken)
        self._merk.start()
        if not self._live:
            self._start_position()
        self.player.play()
        self.setFocus()

    # --- Anzeige ---
    def _dur(self, d):
        self.seek.setRange(0, int(d)); self.t_all.setText(fmt_zeit(d)); self._meta()

    def _pos(self, p):
        if not self._drag:
            self.seek.setValue(int(p)); self.t_now.setText(fmt_zeit(p))
        self._sub_update(p)

    def _sub_update(self, p):
        self.sub.setText(untertitel_bei(self.subs, p / 1000.0) if (self.subs and self.cbsub.isChecked()) else "")

    def _state(self, st):
        from PySide6.QtMultimedia import QMediaPlayer
        self.btn.setText("Pause" if st == QMediaPlayer.PlayingState else "Abspielen")

    def _meta(self):
        try:
            from PySide6.QtMultimedia import QMediaMetaData as M
            md = self.player.metaData()
            res = md.value(M.Resolution); fps = md.value(M.VideoFrameRate)
            self._fps = float(fps) if fps else 0.0
            teile = []
            if res is not None and getattr(res, "width", None) and res.width() > 0:
                teile.append("%dx%d" % (res.width(), res.height()))
            if self._fps > 0:
                teile.append("%g Bilder/s" % round(self._fps, 3))
            if self.player.duration() > 0:
                teile.append("Dauer %s" % fmt_zeit(self.player.duration()))
                if self._fps > 0:
                    teile.append("%d Bilder" % round(self.player.duration() / 1000.0 * self._fps))
            teile.append("Untertitel: %s" % ("%d Zeilen (%s)" % (len(self.subs), "ass" if self.path.with_suffix(".ass").exists() else "srt") if self.subs else "keine Datei"))
            self.info.setText("  |  ".join(teile))
        except Exception as ex:      # Anzeige darf das Abspielen nie stoeren; aber nicht still: Hinweis in der Infozeile
            self.info.setText("Info nicht lesbar (%s)" % ex)

    def _fehler(self, err, text=""):
        self.info.setText("FEHLER beim Abspielen: %s %s - Datei: %s" % (err, text, self.path))
        self.info.setStyleSheet("color:#e5534b;font-size:12px;")

    # --- Bedienung ---
    def toggle(self):
        from PySide6.QtMultimedia import QMediaPlayer
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def springe(self, dms):
        d = self.player.duration()
        p = self.player.position() + dms
        self.player.setPosition(max(0, min(p, d - 1 if d > 0 else p)))

    def bild(self, n):
        """Einzelbild: pausiert und springt um 1/Bildrate. Ohne gemeldete Bildrate wird NICHT geraten, sondern ein Hinweis gezeigt."""
        if self._fps <= 0:
            self.info.setText("Bildrate unbekannt - Einzelbild nicht moeglich"); return
        self.player.pause()
        self.springe(int(round(n * 1000.0 / self._fps)))

    def _vol(self, v):
        self.audio.setVolume(v / 100.0); self._cfg.setValue("player/volume", int(v))

    def _seek_aktion(self, a):
        if not self.seek.isSliderDown():      # Tastatur/Seitenklick auf der Leiste
            self.player.setPosition(self.seek.sliderPosition())

    def _seek_fertig(self):
        self._drag = False; self.player.setPosition(self.seek.value())

    def vollbild(self):
        if self.isFullScreen():
            self.showNormal(); self.b_full.setText("Vollbild")
        else:
            self.showFullScreen(); self.b_full.setText("Fenster")

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_Space: self.toggle()
        elif k == Qt.Key_Left: self.springe(-5000)
        elif k == Qt.Key_Right: self.springe(5000)
        elif k == Qt.Key_J: self.springe(-10000)
        elif k == Qt.Key_L: self.springe(10000)
        elif k == Qt.Key_Comma: self.bild(-1)
        elif k == Qt.Key_Period: self.bild(1)
        elif k in (Qt.Key_Plus, Qt.Key_Equal): self.speed.setCurrentIndex(min(self.speed.count() - 1, self.speed.currentIndex() + 1))
        elif k == Qt.Key_Minus: self.speed.setCurrentIndex(max(0, self.speed.currentIndex() - 1))
        elif k == Qt.Key_M: self.mute.toggle()
        elif k == Qt.Key_S and self.cbsub.isVisible(): self.cbsub.toggle()
        elif k == Qt.Key_F: self.vollbild()
        elif k == Qt.Key_Escape and self.isFullScreen(): self.vollbild()
        else: super().keyPressEvent(e); return
        e.accept()

    def wechsel_zu(self, datei):
        """Live -> fertiges Video: gleiche Stelle, gleicher Zustand (spielt/pausiert), Untertitel von der neuen Datei."""
        from PySide6.QtMultimedia import QMediaPlayer
        self._nach_laden = (self.player.position(), self.player.playbackState() == QMediaPlayer.PlayingState)
        self._live = False; self.path = Path(datei); self.setWindowTitle(self.path.name)
        self.subs = lade_untertitel(self.path); self.cbsub.setVisible(bool(self.subs)); self.sub.setVisible(bool(self.subs))
        self.player.setSource(QUrl.fromLocalFile(str(self.path)))

    def _status(self, st):
        from PySide6.QtMultimedia import QMediaPlayer
        if self._nach_laden is not None and st in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia):
            p, spielt = self._nach_laden; self._nach_laden = None
            self.player.setPosition(int(p))
            if spielt: self.player.play()
            self._meta(); return
        if st == QMediaPlayer.EndOfMedia and self.loop.isChecked():
            self.player.setPosition(0); self.player.play()

    # --- Stelle merken ---
    def _key(self):
        return "player/pos/" + re.sub(r"[^A-Za-z0-9_.-]", "_", str(self.path))[-120:]

    def _start_position(self):
        try:
            p = int(self._cfg.value(self._key(), 0))
            if p > 2000:
                self.player.setPosition(p)
        except (TypeError, ValueError):
            pass

    def _position_merken(self):
        if self._live: return      # Live-Liste ist temporaer
        d = self.player.duration(); p = self.player.position()
        self._cfg.setValue(self._key(), int(p) if (d <= 0 or p < d - 3000) else 0)

    def closeEvent(self, e):
        self._position_merken()
        self._cfg.setValue("player/size", self.size())
        self.player.stop()
        super().closeEvent(e)
