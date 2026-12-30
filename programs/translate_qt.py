#!/usr/bin/env python3
"""LegeClo Translate - translate the Japanese texts of the game, line by line. The pages are those of LegeClo Watch (Char Story, Story Theater, Reprint Events), but a scene opens in the translation window instead of
the player: one still picture per line, the voice line with play/pause and speed, the English text to edit, back / next and Save for every line. Texts of the pages (titles, summaries, profiles, voice lines) are
edited by a click on them. Data, save file and output: translate_store.py; pictures: translate_pictures.py. The game folder is only read."""
__version__ = "0.2.4"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import html, json, os, re, subprocess, sys, threading, time, wave
from pathlib import Path

import temp_folder; temp_folder.activate()
from PySide6.QtCore import QBuffer, QByteArray, QEvent, QIODevice, QObject, QPointF, QRectF, QSettings, QSize, QStandardPaths, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QKeySequence, QPainter, QPen, QPixmap, QShortcut, QTextBlockFormat, QTextCursor, QTextDocument
from PySide6.QtWidgets import (QAbstractButton, QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMenu, QTableWidget, QTableWidgetItem, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSizePolicy, QSlider, QTextEdit, QVBoxLayout, QWidget)

import paths, version
import translate_store as store
import watch_qt
import watch_voice
import wave_out
from ui_lang import T, set_lang, set_own

SPEEDS = (50, 150)      # percent
STYLE = """QWidget{background:#f6efe2;color:#4a3222;font-size:14px} QLabel{background:transparent} QPlainTextEdit,QLineEdit{background:#fffdf8;border:2px solid #dcc7a3;border-radius:8px;padding:6px;font-size:18px}
QPlainTextEdit:focus,QLineEdit:focus{border-color:#ff8a2a} QPushButton{background:#fffdf8;border:2px solid #dcc7a3;border-radius:10px;padding:7px 14px;font-weight:700} QPushButton:hover{border-color:#ff8a2a}
QPushButton:checked{background:#ffe0b8;border-color:#ff8a2a} QPushButton:disabled{color:#b9a88f} QPushButton#save{background:#ff9a3c;color:#fff;border-color:#e67a16} QPushButton#save[done="true"]{background:#5fae5a;border-color:#468a42}
QProgressBar{border:0;background:#e6d8bd;border-radius:3px;max-height:6px} QProgressBar::chunk{background:#5fae5a;border-radius:3px}"""


# ------------------------------------------------------------------ voice
class Silence(QIODevice):
    """Keeps the sound output of the computer awake while the scene window is open: Windows and many headphones need up to a second to wake up, and that second would be missing in every line."""
    def __init__(self, parent): super().__init__(parent); self.open(QIODevice.ReadOnly)
    def isSequential(self): return True
    def bytesAvailable(self): return 1 << 20
    def writeData(self, _): return 0
    def readData(self, n): return bytes(n)


class Speaker(QObject):
    """Plays one voice line in a thread of its own. While a line plays, no Python runs here: Qt reads the finished samples itself, with a second in advance. So the sound does not stop when the window or the pictures
    are busy (before, 0.25 seconds of work anywhere in the program were enough for a gap)."""
    _play = Signal(object, object, object, float); _stop = Signal(); _pause = Signal(bool); _loud = Signal(float); _end = Signal(); trouble = Signal(int, str); AHEAD = 1.0      # seconds

    def __init__(self):
        super().__init__(); self.sink = self.buf = self.wave = None; self.thread_ = QThread(); self.thread_.setObjectName("legeclo-voice"); self.moveToThread(self.thread_)
        for a, b in ((self._play, self._do_play), (self._stop, self._do_stop), (self._pause, self._do_pause), (self._loud, self._do_loud), (self._end, self._do_end)): a.connect(b, Qt.QueuedConnection)
        self.thread_.start(QThread.HighPriority)

    @Slot(object, object, object, float)
    def _do_play(self, device, form, job, volume):
        from PySide6.QtMultimedia import QAudioSink
        self._do_stop(); n, data = job
        if self.wave is not None:
            try: self.wave.play(data, volume)
            except RuntimeError as ex: self.trouble.emit(n, "sound output: %s" % ex)
            return
        self.data = QByteArray(data)
        self.sink = QAudioSink(device, form, self); self.buf = QBuffer(self.sink); self.buf.setData(self.data); self.buf.open(QIODevice.ReadOnly); self.sink.setBufferSize(form.bytesForDuration(int(self.AHEAD * 1e6))); self.sink.setVolume(volume); self.sink.start(self.buf)
        if self.sink.error().name not in ("NoError", "UnderrunError"): e = self.sink.error().name; self._do_stop(); self.trouble.emit(n, "sound output %s: %s" % (device.description(), e))

    @Slot()
    def _do_stop(self):
        s, self.sink, self.buf = self.sink, None, None
        if self.wave is not None: self.wave.stop()
        if s is not None: s.stop(); s.deleteLater()      # the samples belong to the sink and go with it: its thread may still read them for a moment

    @Slot(bool)
    def _do_pause(self, on):
        if self.wave is not None: self.wave.pause(on)
        if self.sink is not None: self.sink.suspend() if on else self.sink.resume()

    @Slot(float)
    def _do_loud(self, v):
        if self.wave is not None:
            try: self.wave.loud(v)
            except RuntimeError as ex: self.trouble.emit(-1, "sound output: %s" % ex)
        if self.sink is not None: self.sink.setVolume(v)

    @Slot()
    def _do_end(self): self._do_stop(); self.thread_.quit()

    def close(self):
        if self.thread_.isRunning(): self._end.emit(); self.thread_.wait(3000)


class Volume:
    """Loudness 0 to 1, passed on to the line that is playing."""
    def __init__(self, speaker): self.v = 1.0; self.speaker = speaker
    def volume(self): return self.v
    def setVolume(self, v): self.v = v; self.speaker._loud.emit(v)


def pcm(path, rate, channels, floats):
    """Samples of a WAV file (16 bit) in the format of the sound output."""
    import numpy as np
    with wave.open(str(path)) as w:
        if w.getsampwidth() != 2: raise RuntimeError("%s: not 16 bit" % Path(path).name)
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, w.getnchannels()).astype(np.float64).mean(1) / 32768; r = w.getframerate()
    if r != rate and len(x):      # exact change of the sampling rate in the frequency range; silence around it, so that end and beginning do not run into each other
        pad = r // 10; n = len(x); x = np.concatenate([np.zeros(pad), x, np.zeros(pad + (-(len(x) + 2 * pad)) % r)]); m = len(x) * rate // r; f = np.fft.rfft(x); g = np.zeros(m // 2 + 1, complex); k = min(len(f), len(g)); g[:k] = f[:k]; x = np.fft.irfft(g, m) * (m / len(x)); x = x[pad * rate // r:][:n * rate // r + 1]
    x = np.repeat(np.clip(x, -1, 1)[:, None], channels, 1); return (x.astype(np.float32) if floats else (x * 32767).round().astype(np.int16)).tobytes()


class Voice(QObject):
    """One voice line: play / pause, speed with the pitch kept. A changed speed is made by ffmpeg (atempo) from the decoded file, so it sounds the same on every computer."""
    state = Signal(bool); failed = Signal(str); note = Signal(str); _ready = Signal(int, object); _broken = Signal(int, str)

    def __init__(self, resource, parent=None):
        super().__init__(parent)
        from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices
        self.F = QAudioFormat; self.S = QAudioSink; self.D = QMediaDevices
        self.resource = resource; self.speed = 100; self.parts = []; self.left = []; self.n = 0; self.made = {}; self.dir = None; self.waiting = False; self.device = self.refused = None; self.speaker = Speaker(); self.second = False; self.speaker.trouble.connect(self._trouble); self.out = Volume(self.speaker); self.sink = None; self.format = None; self.on = self.paused = False
        self.length = self.past = self.since = 0.0; self.clock = QTimer(self); self.clock.setInterval(40); self.clock.timeout.connect(self._look); self.silence = Silence(self); self.devices = QMediaDevices(self); self.devices.audioOutputsChanged.connect(self._new_devices); self._ready.connect(self._start); self._broken.connect(self._error)

    # ---- the sound output ----
    def _open(self):
        """Open the output of the computer. Returns the format (rate, channels, floats)."""
        if self.sink is not None and self.sink.state().name != "StoppedState": return self.format
        if self.speaker.wave is not None: return self.format
        if self.refused and time.monotonic() - self.refused[0] < 5: raise RuntimeError(self.refused[1])      # every try can take a moment: not again for every line
        self._shut(); d = self.D.defaultAudioOutput(); tried = []; begin = time.monotonic(); self.refused = None
        if d.isNull(): raise RuntimeError(T("no sound output found"))
        say = lambda f: "%d Hz, %d channels, %s" % (f.sampleRate(), f.channelCount(), f.sampleFormat().name)
        for f in [] if self.second else self._formats(d):      # some devices refuse a format although they claim to know it: then the next one
            k = self.S(d, f, self); k.setVolume(0.0); k.start(self.silence); e = k.error().name
            if e in ("NoError", "UnderrunError"):
                self.sink, self.device, self.qformat = k, d, f; self.format = (f.sampleRate(), f.channelCount(), f.sampleFormat() == self.F.Float); self.made = {}
                self.note.emit("Sound output: %s, %s%s" % (d.description(), say(f), " (refused before: %s)" % "; ".join(tried) if tried else "")); return self.format
            k.stop(); k.deleteLater(); tried.append("%s: %s" % (say(f), e))
        try:
            self.speaker.wave = wave_out.Player(); self.device = d; self.qformat = None; self.format = (wave_out.RATE, wave_out.CHANNELS, False); self.made = {}
            self.note.emit("Sound output: %s, second way (waveOut), after %.1f s (refused before: %s)" % (d.description(), time.monotonic() - begin, "; ".join(tried))); return self.format
        except RuntimeError as ex: tried.append(str(ex))
        s = "sound output %s: %s" % (d.description(), "; ".join(tried)); self.refused = (time.monotonic(), s); raise RuntimeError(s)

    def _formats(self, d):
        """The formats to try, the best one first: that of the device in 16 bit, unchanged, then stereo in the usual kinds."""
        p = d.preferredFormat(); out = []
        def add(rate, channels, kind):
            f = self.F(p) if (rate, channels) == (p.sampleRate(), p.channelCount()) else self.F()
            f.setSampleRate(rate); f.setSampleFormat(kind)
            if channels != f.channelCount(): f.setChannelCount(channels)
            if f not in out: out.append(f)
        if d.isFormatSupported(self._as(p, self.F.Int16)): add(p.sampleRate(), p.channelCount(), self.F.Int16)
        for a in ((p.sampleRate(), p.channelCount()), (p.sampleRate(), 2), (48000, 2), (44100, 2)):
            for k in (self.F.Float, self.F.Int16): add(a[0], a[1], k)
        return [f for f in out if d.isFormatSupported(f)] or out      # Qt refuses the others anyway

    def _as(self, f, kind): g = self.F(f); g.setSampleFormat(kind); return g

    def _shut(self):
        s, self.sink = self.sink, None; self.speaker._stop.emit(); w, self.speaker.wave = self.speaker.wave, None
        if s is not None: s.stop(); s.deleteLater()
        if w is not None: w.close()

    def _new_devices(self):
        """Windows reports every change of any sound device (a screen with sound wakes up, a headset connects). Only if the standard output is another one now, the line starts again there; otherwise it simply goes on."""
        self.refused = None      # after a failure the next line tries at once
        if self.device is None or self.sink is None and self.speaker.wave is None or self.D.defaultAudioOutput().id() == self.device.id(): return
        self.second = False; again = self.playing(); self.note.emit("Sound output changed"); self.stop(); self._shut()
        if again and not self.D.defaultAudioOutput().isNull(): self.play()

    # ---- lines ----
    def playing(self): return self.waiting or self.on and not self.paused

    def set_parts(self, parts):
        """parts = [(sheet, cue)], played one after the other."""
        self.stop(); self.parts = [p for p in parts if p[1]]

    def set_speed(self, percent):
        if percent == self.speed: return
        again = self.playing(); self.stop(); self.speed = percent
        if again: self.play()

    def play(self):
        self.stop()
        if self.parts: self.left = list(self.parts); self._next()

    def toggle(self):
        if self.waiting: return
        if not self.on: self.play()
        else:
            now = time.monotonic()
            if self.paused: self.since = now
            else: self.past += now - self.since
            self.paused = not self.paused; self.speaker._pause.emit(self.paused); self.state.emit(self.playing())

    def stop(self):
        self.n += 1; self.waiting = self.on = False; self.paused = False; self.left = []; self.clock.stop(); self.speaker._stop.emit(); self.state.emit(False)

    def _next(self):
        p = self.left.pop(0); self.waiting = True; self.state.emit(True)
        try: f = self._open()
        except RuntimeError as ex: self._error(self.n, str(ex)); return
        threading.Thread(target=self._make, args=(self.n, p, self.speed, f), daemon=True).start()

    def _make(self, n, part, speed, form):
        try:
            key = (part, speed); b = self.made.get(key)
            if b is None:
                f = str(watch_voice.wav(self.resource, *part))
                if speed != 100:
                    if self.dir is None: self.dir = temp_folder.work_dir("legeclo_voice_")
                    ff = paths.tool("ffmpeg")
                    if not ff: raise RuntimeError("ffmpeg missing in Tools")
                    o = str(Path(self.dir) / ("%s_%d.wav" % (part[1], speed)))
                    r = subprocess.run([ff, "-y", "-v", "error", "-i", f, "-filter:a", "atempo=%.2f" % (speed / 100.0), o], capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    if r.returncode: raise RuntimeError("ffmpeg: " + r.stderr.strip()[:200])
                    f = o
                b = pcm(f, *form); self.made[key] = b
            self._ready.emit(n, b)
        except Exception as ex:      # noqa: BLE001
            self._broken.emit(n, str(ex))

    def _start(self, n, b):
        if n != self.n: return
        rate, channels, floats = self.format; self.length = len(b) / float(rate * channels * (4 if floats else 2)); self.past = 0.0; self.since = time.monotonic(); self.paused = False
        self.speaker._play.emit(self.device, self.qformat, (n, b + bytes(rate // 5 * channels * (4 if floats else 2))), self.out.v); self.on = True; self.waiting = False; self.clock.start(); self.state.emit(True)      # a little silence behind it, so that the end is not cut off

    def _look(self):
        """Has the line played to its end? By the clock: the sound itself needs nothing from here."""
        if self.on and not self.paused and self.past + time.monotonic() - self.since >= self.length + 0.2: self.clock.stop(); self._end(self.n)

    def _end(self, n):
        if n != self.n or not self.on: return
        if self.left: self.on = False; self._next()
        else: self.on = False; self.state.emit(False)

    def _trouble(self, n, s):
        """The line itself could not be started on the open output: once more on the second way."""
        if n != self.n: return
        if self.second or wave_out.library() is None: self._error(n, s); return
        self.note.emit("Voice: %s, trying the second way" % s); self.second = True; self.stop(); self._shut(); self.play()

    def _error(self, n, s):
        if n == self.n: self.stop(); self.failed.emit(s)

    def close(self):
        self.stop(); self._shut(); self.speaker.close()
        if self.dir: temp_folder.remove(self.dir)


class VoiceBar(QWidget):
    """Play / pause button, speed, volume."""
    def __init__(self, voice, cfg):
        super().__init__(); self.v = voice; self.cfg = cfg; l = QHBoxLayout(self); l.setContentsMargins(0, 0, 0, 0); self.b = QPushButton(); self.b.setFixedWidth(120); self.b.clicked.connect(voice.toggle); l.addWidget(self.b)
        self.speed = QSlider(Qt.Horizontal); self.speed.setRange(SPEEDS[0] // 5, SPEEDS[1] // 5); self.speed.setFixedWidth(170); self.speed.setToolTip(T("Speed of the voice (the pitch stays)")); self.sl = QLabel(); self.sl.setFixedWidth(52)
        l.addWidget(QLabel(T("Speed"))); l.addWidget(self.speed); l.addWidget(self.sl); self.speed.valueChanged.connect(self._speed); self.speed.setValue(int(cfg.value("speed", 100)) // 5); self._speed(self.speed.value())
        self.vol = QSlider(Qt.Horizontal); self.vol.setRange(0, 100); self.vol.setFixedWidth(100); self.vol.valueChanged.connect(self._volume); self.vol.setValue(int(cfg.value("volume", 80))); self._volume(self.vol.value()); l.addWidget(QLabel(T("Volume"))); l.addWidget(self.vol); l.addStretch()
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(250); self.timer.timeout.connect(lambda: voice.set_speed(self.speed.value() * 5)); voice.state.connect(self._state); self.none = False; self._state(False)
        for w in (self.b, self.speed, self.vol): w.setFocusPolicy(Qt.NoFocus)

    def has_voice(self, on): self.none = not on; self.b.setEnabled(on); self._state(False)
    def _state(self, on): self.b.setText(T("No voice") if self.none else "❚❚  " + T("Pause") if on else "▶  " + T("Play"))
    def _speed(self, v): self.sl.setText("%.2fx" % (v / 20.0)); self.cfg.setValue("speed", v * 5); self.timer.start() if hasattr(self, "timer") else self.v.set_speed(v * 5)
    def _volume(self, v): self.v.out.setVolume((v / 100.0) ** 2); self.cfg.setValue("volume", v)


# ------------------------------------------------------------------ one scene
class Picture(QWidget):
    """The still picture. Drag to the left = next line, to the right = line before, a click = play / pause."""
    swipe = Signal(int); clicked = Signal()

    def __init__(self):
        super().__init__(); self.pm = None; self.text = ""; self.dx = 0.0; self.at = None; self.setMinimumSize(480, 270); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding); self.setCursor(Qt.PointingHandCursor)

    def sizeHint(self): return QSize(1120, 630)
    def show_picture(self, im): self.pm = QPixmap.fromImage(im) if im is not None and not im.isNull() else None; self.update()
    def show_text(self, s): self.text = s; self.update()

    def paintEvent(self, _e):
        p = QPainter(self); p.fillRect(self.rect(), QColor("#1c1814")); p.setRenderHint(QPainter.SmoothPixmapTransform); r = QRectF(self.rect())
        if self.pm:
            k = min(r.width() / self.pm.width(), r.height() / self.pm.height()); w, h = self.pm.width() * k, self.pm.height() * k; p.drawPixmap(QRectF((r.width() - w) / 2 + self.dx, (r.height() - h) / 2, w, h), self.pm, QRectF(self.pm.rect()))
        if self.text: p.setPen(QColor("#e8dcc4")); p.drawText(r.adjusted(40, 20, -40, -20), Qt.AlignCenter | Qt.TextWordWrap, self.text)

    def mousePressEvent(self, e): self.at = e.position() if e.button() == Qt.LeftButton else None
    def mouseMoveEvent(self, e):
        if self.at is not None: self.dx = e.position().x() - self.at.x(); self.update()
    def mouseReleaseEvent(self, _e):
        if self.at is None: return
        d, self.dx, self.at = self.dx, 0.0, None; self.update()
        if abs(d) > max(60, self.width() * 0.08): self.swipe.emit(1 if d < 0 else -1)
        elif abs(d) < 5: self.clicked.emit()


_WORDS = []


def words():
    """The dictionary, loaded when it is needed for the first time; None if the file is missing."""
    if not _WORDS:
        import jp_words
        try: _WORDS.append(jp_words.Words())
        except (OSError, ValueError, KeyError): _WORDS.append(None)
    return _WORDS[0]


_STARTED = []


def start_reader():
    """Makes the reader for the furigana (Janome's dictionary takes a moment) without stopping the window."""
    if _STARTED: return
    import jp_reading
    w = words(); _STARTED.append(threading.Thread(target=lambda: jp_reading.load(w), daemon=True)); _STARTED[0].start()


def furigana_button(cfg, orig, texts):
    """Button that shows the readings above the kanji; works together with the Original text button, and the program remembers it."""
    b = QPushButton(T("Furigana")); b.setCheckable(True); b.setAutoDefault(False); b.setToolTip(T("Show the reading above the kanji. Dotted line: the reading is uncertain") + " (F3)"); b.setChecked(str(cfg.value("furigana", "false")) == "true"); b.setVisible(orig.isChecked())
    def switch(on):
        cfg.setValue("furigana", "true" if on else "false")
        for x in texts(): x.set_furigana(on)
    b.toggled.connect(switch); orig.toggled.connect(b.setVisible)
    for x in texts(): x.set_furigana(b.isChecked())
    return b


class JapaneseText(QTextEdit):
    """The Japanese text. The mouse over a word shows its reading and meaning, below it the kanji under the mouse (JMdict, KANJIDIC2). With furigana the readings stand small and pale above the kanji;
    uncertain ones (jp_reading) are paler and have a dotted line. The rows always keep the room for them, so nothing moves when they are switched on or off."""
    ROW = 36; SMALL = 11; SURE = "#8f6c45"; UNSURE = "#b59c7a"

    def __init__(self, text=""):
        super().__init__(); self.setReadOnly(True); self.setMouseTracking(True); self.viewport().setMouseTracking(True); self.setFrameShape(QTextEdit.NoFrame); self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded); self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet("QTextEdit{background:#efe3cc;border:0;border-radius:8px;padding:4px;font-size:20px}"); self.setFocusPolicy(Qt.ClickFocus); self.last = None; self.tip = None; self.furigana = False; self.given = []; self.above = []; self.setText(text)

    def setText(self, s):
        import jp_reading
        rows = [jp_reading.split_ruby(x) for x in s.split("\n")]; self.given = [f for _, f in rows]; self.above = []; self.setPlainText("\n".join(t for t, _ in rows))
        c = QTextCursor(self.document()); c.select(QTextCursor.Document); f = c.blockFormat(); f.setLineHeight(self.ROW, QTextBlockFormat.FixedHeight.value); c.mergeBlockFormat(f)
        self.last = None; self.setExtraSelections([]); self._hide_tip(); self._read(); self._fit()

    def set_furigana(self, on): self.furigana = bool(on); self._read()

    def _read(self):
        """The readings of all rows. The reader is made in the background once; until then the text stands without them."""
        self.above = []; self.viewport().update()
        if not self.furigana or not self.toPlainText(): return
        import jp_reading
        r = jp_reading.ready()
        if r is None: start_reader(); QTimer.singleShot(150, self._read_again); return
        b = self.document().begin()
        for f in self.given:
            if not b.isValid(): break
            self.above.append((b.blockNumber(), r.read(b.text(), f))); b = b.next()

    def _read_again(self):
        if not self.above: self._read()

    def paintEvent(self, e):
        super().paintEvent(e)
        if not self.above: return
        p = QPainter(self.viewport()); p.setRenderHint(QPainter.TextAntialiasing); f = QFont(self.font()); f.setPixelSize(self.SMALL); p.setFont(f); m = QFontMetricsF(f)
        for nr, found in self.above:
            b = self.document().findBlockByNumber(nr); top = self.document().documentLayout().blockBoundingRect(b).topLeft(); free = -1e9; row = None
            for a, n, reading, sure in found:
                l = b.layout().lineForTextPosition(a)
                if not l.isValid(): continue
                if row != l.lineNumber(): row = l.lineNumber(); free = -1e9
                x0 = l.cursorToX(a); x1 = l.cursorToX(min(a + n, l.textStart() + l.textLength())); x0 = x0[0] if isinstance(x0, tuple) else x0; x1 = x1[0] if isinstance(x1, tuple) else x1
                w = m.horizontalAdvance(reading); room = x1 - x0 + self.SMALL * 0.9; k = min(1.0, room / w); left = max((x0 + x1 - w * k) / 2, free + 2, 0.0); free = left + w * k      # wider than its kanji: a little over the edge, then narrower letters
                y = top.y() + l.y() + l.ascent() - self.verticalScrollBar().value() - QFontMetricsF(self.font()).capHeight() - self.RISE; p.save(); p.translate(top.x() + left, y); p.scale(k, 1.0); p.setPen(QColor(self.SURE if sure else self.UNSURE)); p.drawText(QPointF(0, 0), reading)
                if not sure: q = QPen(QColor(self.UNSURE), 1, Qt.DotLine); p.setPen(q); p.drawLine(QPointF(0, 2.5), QPointF(w, 2.5))
                p.restore()
        p.end()

    RISE = 6

    def _fit(self): self.document().setTextWidth(self.viewport().width()); self.setFixedHeight(min(260, int(self.document().size().height()) + 14))

    def resizeEvent(self, e): super().resizeEvent(e); QTimer.singleShot(0, self._fit)
    def showEvent(self, e): super().showEvent(e); QTimer.singleShot(0, self._fit)
    def leaveEvent(self, e): self.last = None; self.setExtraSelections([]); self._hide_tip(); super().leaveEvent(e)

    def place(self, p):
        """(row of the text, number of the letter) under the point p, or None."""
        c = self.cursorForPosition(p)
        for d in (0, -1):      # the cursor stands between two letters
            i = c.positionInBlock() + d; t = c.block().text()
            if not 0 <= i < len(t): continue
            a = QTextCursor(c.block()); a.setPosition(c.block().position() + i); r = self.cursorRect(a); a.setPosition(a.position() + 1); q = self.cursorRect(a)
            if r.top() <= p.y() <= r.bottom() and r.left() <= p.x() < (q.left() if q.top() == r.top() else self.viewport().width()): return c.block(), i
        return None

    def mouseMoveEvent(self, e):
        super().mouseMoveEvent(e); q = self.place(e.position().toPoint()); key = (q[0].blockNumber(), q[1]) if q else None
        if key == self.last: return
        self.last = key; w = words(); n = 0; h = ""
        if q and w: n, h = explain(w, q[0].text(), q[1])
        if not h: self.setExtraSelections([]); self._hide_tip(); return
        x = QTextEdit.ExtraSelection(); x.format.setBackground(QColor("#ffc98a")); x.cursor = QTextCursor(q[0]); x.cursor.setPosition(q[0].position() + q[1]); x.cursor.setPosition(q[0].position() + q[1] + max(1, n), QTextCursor.KeepAnchor); self.setExtraSelections([x])
        a = QTextCursor(q[0]); a.setPosition(q[0].position() + q[1]); self._show_tip(h, self.cursorRect(a))

    def _show_tip(self, h, word):
        """Above the word, so that the text stays readable; below it only without room above."""
        w = self.window()
        if self.tip is None or self.tip.parent() is not w: self.tip = QLabel(w); self.tip.setWordWrap(True); self.tip.setAttribute(Qt.WA_TransparentForMouseEvents); self.tip.setStyleSheet("background:#fffdf8;color:#4a3222;border:2px solid #ff8a2a;border-radius:8px;padding:8px;font-size:14px")
        self.tip.setText(h); self.tip.setFixedWidth(min(460, w.width() - 20)); self.tip.ensurePolished(); d = QTextDocument(); d.setDefaultFont(self.tip.font()); d.setHtml(h); d.setTextWidth(self.tip.width() - 24); self.tip.setFixedHeight(int(d.size().height()) + 18); p = self.viewport().mapTo(w, word.topLeft()); y = p.y() - self.tip.height() - 6
        self.tip.move(max(6, min(p.x() - 12, w.width() - self.tip.width() - 6)), y if y >= 4 else p.y() + word.height() + 6); self.tip.show(); self.tip.raise_()

    def _hide_tip(self):
        if self.tip is not None: self.tip.hide()


def explain(w, text, i):
    """(length of the word, HTML) for the place i of a Japanese text."""
    x = html.escape; n, found, shorter = w.at(text, i); out = []
    for e, forms in found[:3]:
        out.append("<p style='margin:0 0 6px 0'><span style='font-size:19px;font-weight:700'>%s</span>%s%s<br>%s</p>" % (x("、".join(e[0][:2] or e[1][:1])), "&nbsp; <span style='color:#b4481e'>%s</span>" % x("、".join(e[1])) if e[0] else "", "&nbsp; <i>(%s)</i>" % x(", ".join(forms)) if forms else "",
                   "<br>".join(x(m) if len(e[3]) == 1 else "%d. %s" % (k + 1, x(m)) for k, m in enumerate(e[3][:3]))))
    for s, e in shorter[:1]: out.append("<p style='margin:0 0 6px 0;color:#7a5a3a'>%s&nbsp; %s&nbsp; %s</p>" % (x((e[0] or e[1])[0]), x(e[1][0]) if e[0] else "", x(e[3][0] if e[3] else "")))
    k = w.kanji.get(text[i])
    if k: out.append("<p style='margin:4px 0 0 0;color:#4a3222'><b style='font-size:19px'>%s</b>&nbsp; %s<br>%s</p>" % (text[i], x("、".join(k[0] + k[1])), x(", ".join(k[2]))))
    return n, "<div style='white-space:normal'>%s</div>" % "".join(out) if out else ""


class SceneWindow(QDialog):
    """The scenes of one entry, line after line."""
    changed = Signal()

    def __init__(self, scenes, start, st, cfg, root, resource, player, log, parent=None):
        super().__init__(parent)
        import translate_pictures
        self.scenes = scenes; self.st = st; self.cfg = cfg; self.resource = resource; self.log = log; self.player_name = player; self.i = -1; self.lines = []; self.data = b""; self.wish = 0; self.loading = False; self.fit = translate_pictures.fit
        self.setStyleSheet(STYLE); self.resize(1120, 940); self.setWindowFlag(Qt.WindowMaximizeButtonHint, True); v = QVBoxLayout(self); v.setContentsMargins(12, 10, 12, 12); v.setSpacing(8)
        self.head = QLabel(); self.bar = QProgressBar(); self.bar.setTextVisible(False); self.state = QLabel(); self.state.setAlignment(Qt.AlignRight | Qt.AlignVCenter); h = QHBoxLayout(); h.addWidget(self.head); h.addStretch(); h.addWidget(self.state); v.addLayout(h); v.addWidget(self.bar)
        self.pic = Picture(); v.addWidget(self.pic, 1); self.voice = Voice(resource, self); self.vbar = VoiceBar(self.voice, cfg); h = QHBoxLayout(); h.addWidget(self.vbar, 1)
        self.orig = QPushButton(T("Original text")); self.orig.setCheckable(True); self.orig.setToolTip(T("Show the Japanese text below the English text") + " (F2)"); h.addWidget(self.orig); self.jp = JapaneseText(); self.jp.hide(); self.furi = furigana_button(cfg, self.orig, lambda: [self.jp]); h.insertWidget(h.indexOf(self.orig), self.furi); self.sug = QPushButton(T("Suggestion")); self.sug.setToolTip(T("Take the suggested text again")); h.addWidget(self.sug); v.addLayout(h)
        self.name = QLineEdit(); self.name.setPlaceholderText(T("Name of the speaker")); self.name.setMaximumWidth(420); self.edit = QPlainTextEdit(); self.edit.setPlaceholderText(T("English text")); self.edit.setFixedHeight(112); self.edit.setTabChangesFocus(True)
        h = QHBoxLayout(); h.addWidget(self.name); self.note = QLabel(); self.note.setWordWrap(True); self.note.setStyleSheet("color:#b4481e"); h.addWidget(self.note, 1); h.addWidget(symbols(lambda: self.name if self.name.hasFocus() else self.edit)); v.addLayout(h); v.addWidget(self.edit); v.addWidget(self.jp)
        self.back = QPushButton("◀  " + T("Back")); self.next = QPushButton(T("Next") + "  ▶"); self.save = QPushButton(); self.save.setObjectName("save"); self.save.setToolTip("Ctrl+S  /  " + T("Save and go on") + ": Ctrl+Enter"); h = QHBoxLayout(); h.addWidget(self.back); h.addStretch(); self.by = QLabel(); self.by.setStyleSheet("color:#8a6a4a;font-size:12px"); h.addWidget(self.save); h.addWidget(self.by); h.addStretch(); h.addWidget(self.next); v.addLayout(h)
        for b in (self.back, self.next, self.save): b.setMinimumWidth(200)
        for b in self.findChildren(QPushButton): b.setAutoDefault(False); b.setFocusPolicy(Qt.NoFocus)
        self.back.clicked.connect(lambda: self.move_line(-1)); self.next.clicked.connect(lambda: self.move_line(1)); self.save.clicked.connect(self.save_line); self.orig.toggled.connect(self.jp.setVisible); self.orig.toggled.connect(self.show_line_picture); self.sug.clicked.connect(self.take_suggestion)
        self.pic.swipe.connect(self.move_line); self.pic.clicked.connect(self.voice.toggle); self.voice.failed.connect(self._voice_failed); self.voice.note.connect(log); self.edit.textChanged.connect(self._typed); self.name.textChanged.connect(self._typed)
        for keys, f in (("Ctrl+S", self.save_line), ("Ctrl+Return", self.save_and_next), ("Ctrl+Enter", self.save_and_next), ("Alt+Right", lambda: self.move_line(1)), ("Alt+Left", lambda: self.move_line(-1)), ("PgDown", lambda: self.move_line(1)), ("PgUp", lambda: self.move_line(-1)),
                        ("Ctrl+Space", self.voice.toggle), ("F2", self.orig.toggle), ("F3", lambda: self.furi.toggle() if self.orig.isChecked() else None)): QShortcut(QKeySequence(keys), self, activated=f)
        self.typing = QTimer(self); self.typing.setSingleShot(True); self.typing.setInterval(180); self.typing.timeout.connect(self._after_typing)
        self.pics = translate_pictures.Pictures(root, resource, player); self.pics.picture.connect(self._picture); self.pics.prepared.connect(self.show_line_picture); self.pics.failed.connect(self._no_picture); self.pics.line.connect(log); self.open_scene(start)

    # ---- moving ----
    def open_scene(self, k, last=False):
        self.keep(); self.k = k; self.why_not = ""; name = self.scenes[k]
        try: self.data = script(self.resource, name); self.lines = [l for l in store.lines_of(self.data)]
        except Exception as ex: self.log("%s: %s" % (name, ex)); self.data = b""; self.lines = []      # noqa: BLE001
        self.jps = self._originals(name)
        self.opened = time.monotonic(); self.pic.show_picture(None); self.pic.show_text(T("Preparing the pictures ... the text can already be edited.") if self.lines else T("%s has no texts") % name)
        if self.lines: self.pics.open(name, self.data, self.lines)
        todo = next((i for i, l in enumerate(self.lines) if not self.st.line(name, l)[1]), 0); self.i = -1; self.show_line(len(self.lines) - 1 if last else todo)

    def _originals(self, name):
        """{key: Japanese text} of the lines. An official English script has none of its own: then the Japanese script of the same scene, if there is a folder with it."""
        d = {l["key"]: l["text"] for l in self.lines if store.japanese(l["text"])}
        if len(d) == len(self.lines): return d
        try:
            jp = store.original_script(store.originals_folders(self.cfg), name)
            if jp:
                o = store.originals(self.data, jp); self.log("%s: Japanese text for %d of %d lines" % (name, len(o), len(self.lines)))
                for k, (_, t) in o.items(): d.setdefault(k, t)
        except Exception as ex: self.log("%s: Japanese script: %s" % (name, ex))      # noqa: BLE001
        return d

    def original(self, l): return self.jps.get(l["key"], "") if l else ""

    def move_line(self, d):
        self.keep(); self.st.end_note(); i = self.i + d
        if 0 <= i < len(self.lines): self.show_line(i)
        elif 0 <= self.k + d < len(self.scenes): self.open_scene(self.k + d, d < 0)

    def line(self): return self.lines[self.i] if 0 <= self.i < len(self.lines) else None

    def show_line(self, i):
        self.i = i; l = self.line(); self.loading = True; self.name.setVisible(bool(l and l["kind"] == "line" and l["name"])); self.edit.setEnabled(bool(l)); self.back.setEnabled(self.i > 0 or self.k > 0); self.next.setEnabled(self.i + 1 < len(self.lines) or self.k + 1 < len(self.scenes))
        self.jp.setText(store.shown(self.original(l)) or (T("No Japanese text for this line. The Japanese scripts belong into the folder Translate/Originals (or another one, button Originals).") if l else ""))
        if l:
            self.name.setText(self.st.name(l["name"]).replace(store.PLAYER, self.player_name)); self.name.setEnabled(store.japanese(l["name"])); self.edit.setPlainText(store.shown(self.st.line(self.scenes[self.k], l)[0])); self.edit.moveCursor(self.edit.textCursor().MoveOperation.End)
            self.voice.set_parts([(l["sheet"], l["cue"])]); self.vbar.has_voice(bool(l["cue"]))
        self.loading = False; self._labels(); self._check(); self.show_line_picture()
        if l and l["cue"] and str(self.cfg.value("auto_voice", "true")) == "true": self.voice.play()

    # ---- text ----
    def now(self): return store.stored(self.edit.toPlainText())

    def _typed(self, *_):
        if not self.loading: self.typing.start()

    def _after_typing(self): self.keep(); self._labels(); self._check(); self.show_line_picture()

    def keep(self, ok=None):
        """What was typed goes into the save file at once; without Save the line stays open. A saved line that is changed is open again."""
        self.typing.stop(); l = self.line()
        if not l: return
        s = self.scenes[self.k]; en = self.now(); old, was, where = self.st.line(s, l); did = False
        if en == store.typed(old): en = old      # the text field drops spaces at the end of a row: that is no change
        if l["kind"] == "line" and store.japanese(l["name"]): did = self.st.set_text(l["name"], self.name.text().strip(), bool(self.name.text().strip()) and (ok or self.st.text(l["name"])[1]), T("Name")) or did
        if ok is not None: did = self.st.set_line(s, l, en, ok) or did
        elif en != old: did = self.st.set_line(s, l, en, False) or did
        if did: self.changed.emit(); self._finish()

    def _finish(self):
        try: p, why = self.st.finish(self.scenes[self.k], self.data, self.lines)
        except OSError as ex: p, why = None, T("The finished scene could not be written: %s") % ex; QTimer.singleShot(0, lambda: self.note.setText(why))      # disk full, folder gone: the text itself is in the save file
        self.why = why; self.log("%s: %s" % (self.scenes[self.k], p or why))

    def save_line(self):
        l = self.line()
        if not l: return False
        if not self.now(): self.note.setText(T("An empty line cannot be saved")); return False
        self.keep(True); self._labels(); return True

    def save_and_next(self):
        if self.save_line(): self.move_line(1)

    def take_suggestion(self):
        l = self.line(); t = self.st.sug.line(self.scenes[self.k], l) if l else ""
        if t: self.edit.setPlainText(store.shown(t))

    ORIGIN = dict(game="Official English text of the game", suggestion="Suggestion, not checked by a person", imported="From the imported scene")

    def _labels(self):
        s = self.scenes[self.k]; l = self.line(); a, b = self.st.progress(s, self.lines); self.bar.setMaximum(max(1, b)); self.bar.setValue(a); self.setWindowTitle("LegeClo Translate - %s" % s)
        self.head.setText("<b>%s</b>  -  %s" % (s, T("line %d of %d") % (self.i + 1, len(self.lines)))); done = bool(l) and self.st.line(s, l)[1]; full = b and a == b and self.st.target(s).is_file() and not self.st.foreign(s, self.lines)
        other = self.st.finished_elsewhere(s, self.lines) if self.lines else None
        if other and not full: self.bar.setValue(self.bar.maximum())
        self.state.setText(T("Scene finished and written to the output folder") if full else T("Finished scene, imported (%s)") % (other["by"] or T("unknown translator")) if other else T("All lines saved, but no English name yet for: %s") % ", ".join(self.st.names_missing(self.lines)) if b and a == b and self.st.names_missing(self.lines) else T("Official English scene") if not b else T("%d of %d saved") % (a, b)); self.save.setText("✓  " + (T("Saved") if done else T("Save line"))); self.save.setProperty("done", "true" if done else "false"); self.save.style().unpolish(self.save); self.save.style().polish(self.save)
        by, when = self.st.who(s, l) if l else ("", ""); where = self.st.line(s, l)[2] if l else ""; self.by.setText(T("%s, %s") % (by or T("unknown"), when) if when else T(self.ORIGIN.get(where, "No English text yet")) if l else ""); self.sug.setEnabled(bool(l) and store.typed(self.st.sug.line(s, l)) not in ("", self.now()))

    def _check(self):
        """What the translator should know before saving. Nothing is forbidden, except an empty line."""
        l = self.line(); out = []; t = self.now()
        if l and t:
            if l["text"].count(store.PLAYER) and not t.count(store.PLAYER): out.append(T("The name of the player (%s) is missing") % store.PLAYER)
            if store.japanese(t): out.append(T("There are still Japanese letters in the text"))
            try:
                if l["kind"] == "line":
                    ok, size, _, miss = self.fit(t, self.player_name)
                    if not ok: out.append(T("Too long for the text box"))
                    elif size < 90: out.append(T("Long text: the game makes the letters smaller (%d %%)") % size)
                    if miss: out.append(T("Letters the game's font does not have: %s") % miss)
                else:
                    from choice_menu_image import check_text
                    ok, miss = check_text(store.choice_text(t))
                    if "$n" in t: out.append(T("A choice has only one line"))
                    elif not ok: out.append(T("Too long for the button of the choice"))
                    if miss.strip("$n") and "$n" not in t: out.append(T("Letters the game's font does not have: %s") % miss)
            except Exception as ex: self.log("fit: %s" % ex)      # noqa: BLE001
        self.note.setText("   ".join(out))

    # ---- picture and voice ----
    def _job(self, i):
        l = self.lines[i]; s = self.scenes[self.k]
        en = self.now() if i == self.i else self.st.line(s, l)[0]
        return l["key"], self.st.name(l["name"]) or l["name"], (together(self.original(l), en) if self.orig.isChecked() and self.original(l) else en) or " "

    def show_line_picture(self, *_):
        if self.line(): self.wish = self.pics.want(*self._job(self.i), ahead=[self._job(j) for j in (self.i + 1, self.i + 2, self.i - 1) if 0 <= j < len(self.lines)])

    def _picture(self, n, im):
        if self.opened and not im.isNull(): self.log("%s: first picture after %.1f s" % (self.scenes[self.k], time.monotonic() - self.opened)); self.opened = 0.0
        if n == self.wish and not im.isNull(): self.why_not = ""; self.pic.show_text(""); self.pic.show_picture(im)

    def _no_picture(self, why):
        if self.why_not: return      # the first reason is the cause of the others
        self.why_not = why; self.pic.show_picture(None); self.pic.show_text(T("No picture for this scene - the text can still be edited.") + "\n\n" + why)
    def _voice_failed(self, s): self.note.setText(T("Voice: %s") % s); self.log("Voice: %s" % s)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape: self.close(); return
        super().keyPressEvent(e)

    def closeEvent(self, e): self.done(0); super().closeEvent(e)
    def done(self, r):
        self.keep(); self.st.end_note(); self.pics.close(); self.voice.close()
        try: self.st.save()
        except OSError as ex: self.log("save file: %s" % ex); self.changed.emit()      # the main window tries again and says it; this window must close all the same, otherwise no other scene opens
        super().done(r)


def symbols(target):
    """Buttons for the special characters of the game (note, star, heart ...). target() = the text field that gets them, at the place of the cursor."""
    w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(3)
    def put(c):
        t = target()
        if t is None or not t.isEnabled(): return
        if isinstance(t, QLineEdit): t.insert(c)
        else: t.insertPlainText(c)
        t.setFocus()
    for c in store.SYMBOLS:
        b = QPushButton(c); b.setObjectName("symbol"); b.setAutoDefault(False); b.setFocusPolicy(Qt.NoFocus); b.setToolTip(T("Insert %s at the cursor") % c); b.setStyleSheet("QPushButton{padding:0;min-width:30px;max-width:30px;min-height:28px;max-height:28px;border-radius:8px;font-size:17px}"); b.clicked.connect(lambda _=False, c=c: put(c)); h.addWidget(b)
    return w


def together(jp, en):
    """The Japanese text as a second subtitle: every row of it directly below its English row, a little smaller (the normal letters are 22 high); with different numbers of rows below the whole English text."""
    a, b = en.split("$n") if en.strip() else [], ["<size=18>%s</size>" % x if x else "" for x in re.sub(r"</?size[^>]*>", "", jp).split("$n")]
    return "$n".join(x for q in zip(a, b) for x in q) if len(a) == len(b) else "$n".join(a + b)


def script(resource, name):
    """The script of the game folder (bytes), never a finished translation."""
    from adv_text_english import text_von_buendel
    _, o, _, data = text_von_buendel(Path(resource) / "adv" / "scenario" / (name + ".evsc.bytes"))
    if o is None: raise RuntimeError("no script in the bundle")
    return data


# ------------------------------------------------------------------ texts of the pages
class TextWindow(QDialog):
    """Edit one text of a page, or a voice line of the voice list. fields = [(label, text of the game, Japanese text or "")]."""
    def __init__(self, title, fields, st, cfg, resource, parts=(), parent=None, places=0):
        super().__init__(parent); self.st = st; self.where = title; self.fields = []; self.setWindowTitle("LegeClo Translate - %s" % title); self.setStyleSheet(STYLE); self.resize(720, 200); v = QVBoxLayout(self); self.voice = None
        if parts: self.voice = Voice(resource, self); bar = VoiceBar(self.voice, cfg); v.addWidget(bar); self.voice.set_parts(parts); self.voice.failed.connect(lambda s: self.note.setText(s))
        self.orig = QPushButton(T("Original text")); self.orig.setCheckable(True); self.orig.setAutoDefault(False); h = QHBoxLayout(); h.addWidget(QLabel("<b>%s</b>" % title)); h.addStretch(); h.addWidget(self.orig); v.addLayout(h); jps = []
        for label, jp, shown in fields:      # shown = Japanese text; for an official English text it comes from page_texts.json
            v.addWidget(QLabel(label)); o = JapaneseText(shown or jp); o.hide(); jps.append(o); self.orig.toggled.connect(o.setVisible)
            e = QPlainTextEdit(st.text(jp)[0]); e.setTabChangesFocus(True); e.setFixedHeight(64 if len(jp) < 60 else 190); v.addWidget(e); v.addWidget(o); self.fields.append((jp, e))
        self.furi = furigana_button(cfg, self.orig, lambda: jps); h.insertWidget(h.indexOf(self.orig), self.furi); self.last = self.fields[0][1] if self.fields else None
        QApplication.instance().focusChanged.connect(self._field); h = QHBoxLayout(); h.addStretch(); h.addWidget(symbols(lambda: self.last)); v.addLayout(h)
        self.note = QLabel(); self.note.setStyleSheet("color:#b4481e"); v.addWidget(self.note); self.note.setText(T("This text of the game is used at %d places. The change counts for all of them.") % places if places > 1 else ""); b = QPushButton("✓  " + T("Save")); b.setObjectName("save"); b.setAutoDefault(False); b.clicked.connect(self.save); v.addWidget(b, 0, Qt.AlignHCenter)
        for k in ("Ctrl+S", "Ctrl+Return", "Ctrl+Enter"): QShortcut(QKeySequence(k), self, activated=self.save)
        QShortcut(QKeySequence("F2"), self, activated=self.orig.toggle); QShortcut(QKeySequence("F3"), self, activated=lambda: self.furi.toggle() if self.orig.isChecked() else None)

    def save(self):
        for jp, e in self.fields:
            if e.toPlainText().strip(): self.st.set_text(jp, e.toPlainText().strip(), True, self.where)
        self.accept()

    def _field(self, _, new):
        if any(new is e for _, e in self.fields): self.last = new

    def done(self, r):
        QApplication.instance().focusChanged.disconnect(self._field)
        if self.voice: self.voice.close()
        super().done(r)


class TranslateWindow(watch_qt.WatchWindow):
    """The pages of Watch: a scene opens in SceneWindow, a click on a text opens TextWindow (buttons: right click)."""
    changed = Signal(); closed = Signal(); LOG = "Translate_log.txt"

    def __init__(self, images, data, st, tcfg):
        self.st = st; self.tcfg = tcfg; self.labels = store.Labels(lambda jp: st.text(jp)[0]); self.labels.add(list(data)); self.data3 = data; self.read_originals(); self.window = None; self._lines = {}
        super().__init__(images, data); QApplication.instance().installEventFilter(self); self.refresh()

    # a still picture is enough here: every figure stops after its first picture
    def read_originals(self):
        """Japanese texts for the official English texts of the pages, if there is a file with them."""
        try: self.japanese = store.original_pages(store.originals_folders(self.tcfg), self.data3)
        except Exception as ex: self.japanese = {}; self._log("page_texts.json: %s: %s" % (type(ex).__name__, ex))      # noqa: BLE001

    def _show(self, worker, key, what, view):
        super()._show(worker, key, what, view); f = self._figures.get(id(view))
        if f is not None and not getattr(f, "_still", False): f._still = True; f.frame_ready.connect(lambda *_a, f=f: f.pause(True))

    def _play(self, names, follow, part=0):
        if self.window is not None: return
        if not self.opt_res(): self.page().show_status(T("Set the import folder (resource) in the options")); return
        have = [self.scene_file(n) for n in names if self.scene_file(n)]
        if not have: self.page().show_status(T("No scene of this entry is in the game data")); return
        start = sum(1 for n in names[:part] if self.scene_file(n)); g = self.settings()
        self.window = w = SceneWindow(have, start if start < len(have) else 0, self.st, self.tcfg, watch_qt.PROJECT, g["resource"], g["player"], self._log, self); w.changed.connect(self.changed); w.setAttribute(Qt.WA_DeleteOnClose); w.finished.connect(self._scene_closed); w.show()

    def opt_set(self, k, v):
        if k == "res": self._lines = {}      # another game folder: the lines of its scripts are read anew
        super().opt_set(k, v)

    def _scene_closed(self, _=0): self.window = None; self.refresh(); self.closed.emit()

    # ---- how far the scenes are ----
    def scene_mark(self, names):
        """(saved lines, all lines, finished) of the scenes of one entry, None if nobody has begun. Only then the scripts are read; the texts of a script stay in memory."""
        if not any(self.st.d["scenes"].get(n.lower()) or self.st.imported(n) for n in names): return None
        a = b = 0; done = True
        for n in names:
            f = self.scene_file(n)
            if not f: continue
            if n.lower() not in self._lines:
                try: self._lines[n.lower()] = store.lines_of(script(self.opt_res(), f))
                except Exception as ex: self._log("%s: %s" % (n, ex)); self._lines[n.lower()] = []      # noqa: BLE001
            l = self._lines[n.lower()]; x, y = self.st.progress(n, l)
            if self.st.finished_elsewhere(n, l): y = y or len(l); a += y; b += y; continue
            a += x; b += y
            if x < y or y and self.st.names_missing(l): done = False
        return (a, b, done) if a else None

    # ---- texts of the pages ----
    def eventFilter(self, o, e):
        if e.type() == QEvent.MouseButtonPress and isinstance(o, QWidget) and self.window is None and self._page:
            pg = self.page()
            if o is pg or pg.isAncestorOf(o):
                hit = self.text_at(pg, o, o.mapTo(pg, e.position().toPoint()), e.position().toPoint()); button = isinstance(o, QAbstractButton) or bool(hit and hit[0] == "row")
                if hit and (e.button() == Qt.RightButton or e.button() == Qt.LeftButton and not button): QTimer.singleShot(0, lambda h=hit[1:]: self.edit(*h)); return True
        return super().eventFilter(o, e)

    def text_at(self, pg, o, q, inside):
        """What Japanese text lies at the point q of the page: (kind, title, [(label, dict or list, key)], voice parts) or None. kind row = right click only, because a click selects or plays."""
        kind = type(pg).__name__; f = None; parts = []
        if kind == "CharStoryPage" and pg.data:
            c = pg.data[pg.sel]
            if o is pg.names.viewport():
                it = pg.names.itemAt(inside)
                if it is None: return None
                f = ("row", T("Name of the character"), self._name_fields(pg.data[pg.names.row(it)]))
            elif isinstance(o, QAbstractButton) and pg.content.widget() is not None and pg.content.widget().isAncestorOf(o):
                i = pg.content.widget().layout().indexOf(o)
                if pg.tab == "episode" and 0 <= i < len(c["episodes"]): f = ("row", T("Title of the episode"), [(T("Title"), c["episodes"][i], "title")])
                elif pg.tab == "voice" and 0 <= i < len(c["voices"]): f, parts = self._voice_fields(c["voices"][i])
            elif pg.legend_scroll.isAncestorOf(o) and c.get("records"): f = ("text", "%s - Legend Record %d" % (c["name"], pg.record + 1), [("Legend Record %d" % (pg.record + 1), c["records"], pg.record)])
            elif o is pg and QRectF(340, 636, 520, 48).contains(QPointF(q)): f = ("text", T("Name of the character"), self._name_fields(c))
            elif o is pg and pg.figure.voice_text and QRectF(350, 512, 500, 108).contains(QPointF(q)):
                v = next((v for v in c["voices"] if any(p["text"] == pg.figure.voice_text for p in v["parts"])), None)
                if v: f, parts = self._voice_fields(v)
        elif kind == "TheaterPage" and o is pg and pg.entry():
            e = pg.entry()
            if QRectF(115, 256, 480, 70).contains(QPointF(q)): f = ("text", e["no"], [(T("Title"), e, "title"), (T("Chapter"), e, "no")])
            elif QRectF(225, 464, 385, 220).contains(QPointF(q)): f = ("text", e["no"], [(T("Summary"), e, "summary")])
        elif kind == "TheaterPage" and type(o).__name__ == "_FilmStrip": f = ("row", o.e["no"], [(T("Title"), o.e, "title"), (T("Chapter"), o.e, "no"), (T("Summary"), o.e, "summary")])
        elif kind == "ReprintPage":
            if type(o).__name__ == "_EventRow": f = ("row", T("Event"), [(T("Name"), o.e, "name"), (T("Summary"), o.e, "summary")])
            elif o is pg and pg.entry():
                e = pg.entry()
                if QRectF(170, 556, 500, 104).contains(QPointF(q)): f = ("text", e["name"], [(T("Summary"), e, "summary")])
                elif QRectF(24, 78, 640, 165).contains(QPointF(q)): f = ("text", e["name"], [(T("Name"), e, "name")])
        if not f: return None
        fields = [(l, self.labels.source(d, k), self.japanese.get((id(d), k), "")) for l, d, k in f[2]]; fields = [x for x in fields if x[1]]
        return (f[0], f[1], fields, parts) if fields else None

    def _name_fields(self, c): return [(T("Name (the same for all versions)") if self.labels.count.get(self.labels.source(c, "name"), 0) > 1 else T("Name"), c, "name"), (T("Version (in brackets)"), c, "version")]      # no version ("base"): the field is left out

    @staticmethod
    def _voice_fields(v):      # not "_voice": WatchWindow keeps the voice that is playing under this name
        return ("row", T("Voice line"), [(T("Name"), v, "name")] + [(T("Text"), p, "text") for p in v["parts"]]), [(v["sheet"], p["cue"]) for p in v["parts"]]

    def edit(self, title, fields, parts):
        if TextWindow(title, fields, self.st, self.tcfg, self.opt_res(), parts, self, max([self.labels.count.get(x[1], 0) for x in fields], default=0)).exec(): self.refresh(); self.changed.emit(); self.closed.emit()

    def refresh(self):
        """The new texts in all pages."""
        self.labels.refresh(); c = self.pages["char"]
        for i, x in enumerate(c.data):
            it = c.names.item(i); s = ("%s (%s)" % (x["name"], x["version"]) if x["version"] != "base" else x["name"]) + (" - JP" if x.get("jp") else ""); m = self.scene_mark([e["adv"] for e in x["episodes"]]) if x["episodes"] else None; s = ("✓ " if m[2] else "● ") + s if m else s
            if it is not None and it.text() != s: it.setText(s)
        c.set_record(c.record) if c.data else None; c.figure.voice_text = ""; c._build_content()
        for pg in self.pages.values():
            pg.__dict__.pop("_layers", None); pg.update()
            for w in pg.findChildren(QWidget):
                if hasattr(w, "_pic"): w._pic = (None,)
                w.update()

    def closeEvent(self, e):
        QApplication.instance().removeEventFilter(self); super().closeEvent(e)


class LocalModel(QDialog):
    """Suggestions from a language model on this computer (translate_local.py)."""
    told = Signal(int, int, str, str); seen = Signal(object)
    SCOPES = (("Character stories", "cs_"), ("Events", "sc_event"), ("Main Quest and Sub Quest", ("sc_main", "sc_sub", "sc_tuto")), ("All scenes", ""))

    def __init__(self, st, cfg, pages, parent=None):
        super().__init__(parent); import translate_local
        self.L = translate_local; self.st = st; self.cfg = cfg; self.pages = pages; self.work = None; self.found = []; self.setWindowTitle("LegeClo Translate - " + T("Local model")); self.setStyleSheet(STYLE); self.resize(640, 420); v = QVBoxLayout(self); v.setContentsMargins(16, 14, 16, 14); v.setSpacing(10)
        self.head = QLabel(); self.head.setWordWrap(True); self.head.setOpenExternalLinks(True); v.addWidget(self.head); h = QHBoxLayout(); v.addLayout(h); self.model = QComboBox(); self.again = QPushButton(T("Search again")); h.addWidget(QLabel(T("Model"))); h.addWidget(self.model, 1); h.addWidget(self.again)
        h = QHBoxLayout(); v.addLayout(h); self.scope = QComboBox(); [self.scope.addItem(T(a), b) for a, b in self.SCOPES]; h.addWidget(QLabel(T("Translate"))); h.addWidget(self.scope, 1); self.bar = QProgressBar(); self.bar.setTextVisible(False); v.addWidget(self.bar); self.now = QLabel(" "); self.now.setWordWrap(True); v.addWidget(self.now)
        self.last = QPlainTextEdit(); self.last.setReadOnly(True); v.addWidget(self.last, 1); h = QHBoxLayout(); v.addLayout(h); h.addStretch(); self.go = QPushButton(T("Start")); self.go.setObjectName("save"); h.addWidget(self.go)
        for b in self.findChildren(QPushButton): b.setAutoDefault(False)
        self.go.clicked.connect(self.start_stop); self.again.clicked.connect(self.look); self.told.connect(self._told); self.seen.connect(self._seen); self.model.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); self.go.setEnabled(False)

    def look(self):
        if self.work is not None: return
        self.head.setText(T("Looking for a model on this computer ...")); self.go.setEnabled(False); threading.Thread(target=lambda: self.seen.emit(self.L.find(self.cfg.value("local_url", "") or "")), daemon=True).start()

    def _seen(self, found):
        if self.work is not None: return
        self.model.clear(); self.found = found; want = self.cfg.value("local_model", "") or ""
        for n, u, ms in found:
            for m in ms: self.model.addItem("%s  (%s)" % (m, n), (u, m))
        k = next((i for i in range(self.model.count()) if self.model.itemData(i)[1] == want), 0); self.model.setCurrentIndex(k); ok = self.model.count() > 0; self.go.setEnabled(ok)
        self.head.setText(T("The model runs on this computer. No text is sent to the internet. Lines that already have a suggestion or that you have edited are left alone.") if ok else
                          T("A program with a model is running, but it has no model yet. Download one there and search again.") if found else
                          T("No model found. Install <a href='https://ollama.com'>Ollama</a> or <a href='https://lmstudio.ai'>LM Studio</a>, download a model there, start its server and search again. The user guide explains it."))

    def start_stop(self):
        if self.work is not None: self.stop(); return
        res = self.pages.opt_res(); d = self.model.currentData()
        if not res or not d: return
        pre = self.scope.currentData(); pre = tuple(pre) if isinstance(pre, (list, tuple)) else pre; names = sorted((n for n in watch_qt.scenes_in(res) if n.lower().startswith(pre)), key=lambda n: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", n.lower())])
        self.cfg.setValue("local_model", d[1]); self.last.clear(); self.names = names; self.bar.setMaximum(max(1, len(names))); self.bar.setValue(0); self.go.setText(T("Stop")); self.model.setEnabled(False); self.scope.setEnabled(False); self.now.setText(T("Starting ..."))
        self.work = self.L.Worker(d[0], d[1], names, lambda n: script(res, n), self.st, self.st.sug.local, self.L.glossary(paths.INSTALL / "Translate" / "Glossary.md"), self.told.emit); self.work.start()

    def stop(self, wait=False):
        if self.work is None: return
        self.work.stop(); self.go.setEnabled(False); self.now.setText(T("Stopping after this line ..."))
        if wait: self.work.join(10)

    def _told(self, done, n, scene, why):
        w = self.work
        if w is None: return
        if done >= 0:
            if why: self.last.appendPlainText(why)
            if scene in self.names: self.bar.setValue(self.names.index(scene))
            if n: self.now.setText(T("%s: line %d of %d") % (scene, done, n))
            return
        self.work = None; self.bar.setValue(0 if why else self.bar.maximum()); self.go.setText(T("Start")); self.go.setEnabled(True); self.model.setEnabled(True); self.scope.setEnabled(True); self.now.setText(T("%d new suggestions, %d lines without a usable answer") % (w.new, w.empty) + ("  -  " + why if why else "")); self.last.appendPlainText(self.now.text())


class MenuTexts(QDialog):
    """All menus, buttons and messages of Watch, the player and Translate in one table. Saved like the texts of the pages: save file, export and import take them along."""
    changed = Signal()

    def __init__(self, st, parent=None):
        super().__init__(parent); self.st = st; self.setWindowTitle("LegeClo Translate - %s" % T("Menu texts")); self.setStyleSheet(STYLE); self.resize(980, 640); v = QVBoxLayout(self); self.texts = store.menu_texts()
        self.search = QLineEdit(); self.search.setPlaceholderText(T("Search ...")); self.search.textChanged.connect(self._filter); v.addWidget(self.search); t = self.table = QTableWidget(len(self.texts), 3); v.addWidget(t, 1)
        t.setHorizontalHeaderLabels([T("Where"), T("Text of the program"), T("Your text")]); t.verticalHeader().hide(); t.setColumnWidth(0, 170); t.setColumnWidth(1, 380); t.horizontalHeader().setStretchLastSection(True); t.setWordWrap(True)
        for i, (part, s) in enumerate(self.texts):
            for k, x in enumerate((part, s, self.now(s))):
                it = QTableWidgetItem(x.replace("\n", "\\n")); t.setItem(i, k, it)
                if k < 2: it.setFlags(it.flags() & ~Qt.ItemIsEditable)
        t.resizeRowsToContents(); self.note = QLabel(T("Double click a text in the right column to change it. An empty field brings back the text of the program.") + "\n" + T("Parts like %s and %d are filled in by the program and must stay. Everything counts after a restart.")); self.note.setWordWrap(True); v.addWidget(self.note)
        b = QPushButton("✓  " + T("Save")); b.setObjectName("save"); b.setAutoDefault(False); b.clicked.connect(self.save); v.addWidget(b, 0, Qt.AlignHCenter); QShortcut(QKeySequence("Ctrl+S"), self, activated=self.save)

    def now(self, s): t = self.st.text(store.MENU + s)[0]; return s if t == store.MENU + s else t

    def _filter(self, q):
        for i in range(self.table.rowCount()): self.table.setRowHidden(i, not any(q.lower() in self.table.item(i, k).text().lower() for k in range(3)))

    def save(self):
        self.setFocus(); bad = []; n = 0      # setFocus: a field that is still open is taken over
        for i, (_, s) in enumerate(self.texts):
            it = self.table.item(i, 2); t = it.text().strip().replace("\\n", "\n")
            if not t: t = s; it.setText(s.replace("\n", "\\n"))
            if t == self.now(s) or t == s.strip() and self.now(s) == s: continue
            if not store.menu_fits(s, t): bad.append(it); continue
            n += bool(self.st.set_text(store.MENU + s, t, True, T("Menu texts")))
        if n: self.changed.emit()
        if bad: self.table.setCurrentItem(bad[0]); self.note.setText(T("Not saved, because a part like %%s or %%d is missing or different: %s") % ", ".join(x.text()[:40] for x in bad[:5]))
        else: self.accept()


class Main(QWidget):
    """Pages of the game above, save file and folders below."""
    def __init__(self, images, data, cfg):
        super().__init__(); self.cfg = cfg; base = paths.INSTALL / "Translate"; self.setWindowTitle("LegeClo Translate %s" % version.STUDIO_VERSION); self.resize(1400, 850); self.setStyleSheet("Main{background:#f6efe2}")
        save = Path(cfg.value("save", "") or base / "Progress" / "Translation.save.json"); notes = []
        if not save.is_file(): save = base / "Progress" / "Translation.save.json"      # chosen file is gone, e.g. with the folder of an older version
        docs = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation); self.copies = Path(docs or Path.home()) / "LegeClo Translate"
        new = lambda f: store.Store(f, store.chosen_folder(cfg, "output"), store.chosen_folder(cfg, "suggestions"), notes.append, copies=self.copies)
        try: self.st = new(save)
        except (OSError, ValueError) as ex:      # never write over a save file that cannot be read
            QMessageBox.warning(self, "LegeClo Translate", T("The save file cannot be read:\n%s\n\nA new one is started next to it.") % ex); k = 1
            while save.with_name("%s_%d.json" % (save.name.split(".")[0], k)).exists(): k += 1
            self.st = new(save.with_name("%s_%d.json" % (save.name.split(".")[0], k))); cfg.setValue("save", str(self.st.path))
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0); self.w = TranslateWindow(images, data, self.st, cfg); self.w.setMinimumSize(640, 360); v.addWidget(self.w, 1); self.bar = QWidget(); self.bar.setStyleSheet(STYLE); h = QHBoxLayout(self.bar); h.setContentsMargins(10, 6, 10, 6); v.addWidget(self.bar)
        self.info = QLabel(); h.addWidget(self.info); h.addStretch(); self.st.log = self.w._log; [self.w._log(n) for n in notes]
        m = QMenu(self); b = QPushButton(T("Save file")); b.setMenu(m); b.setFocusPolicy(Qt.NoFocus); h.addWidget(b); m.setToolTipsVisible(True)
        for t, f, tip in ((T("Restore ..."), self.restore, T("Bring back your work after an update, from a safety copy or from the save file of the old version")), (T("Back up ..."), self.back_up, T("Write a copy of your work to a place of your choice")), (T("Add another save file ..."), self.merge, T("Take over the lines of another translator")), (T("Open ..."), self.open_save, T("Go on working in another save file")), (T("Save as ..."), self.save_as, T("Go on working in a new save file")),
                          (T("Export finished scenes ..."), self.export, T("All finished scenes in one file. LegeClo Watch plays them without your save file")), (T("Import finished scenes ..."), self.import_, T("Finished scenes of another translator (exported file or single .evsc files)"))):
            a = m.addAction(t); a.setToolTip(tip); a.triggered.connect(lambda _=False, f=f: f())
        for t, f, tip in ((T("Local model"), self.local_model, T("Let a language model on this computer translate the lines that have no suggestion yet")), (T("Menu texts"), self.menu_texts, T("Change the menus, buttons and messages of the program")), (T("Suggestions"), lambda: self.folder("suggestions"), T("Folder with the prepared translations")), (T("Output"), lambda: self.folder("output"), T("Folder for the finished scripts")),
                          (T("Originals"), lambda: self.folder("originals"), T("Folder with Japanese scripts (.evsc or .evsc.bytes). They are shown with Original text in scenes that are already in English"))):
            b = QPushButton(t); b.setToolTip(tip); b.clicked.connect(f); b.setFocusPolicy(Qt.NoFocus); h.addWidget(b)
        self.st.ask = self.ask_version; self.answer = None; self.st.user = cfg.value("user", "") or ""; self.user = QPushButton(); self.user.setToolTip(T("Your name is stored with every line you translate")); self.user.setFocusPolicy(Qt.NoFocus); self.user.clicked.connect(self.ask_user); h.insertWidget(0, self.user)
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(1000); self.timer.timeout.connect(self.save); self.w.changed.connect(lambda: self.timer.start()); self.labels()
        self.first = True; self.names = set(); self.todo = []; self.w.closed.connect(self.names_done); QTimer.singleShot(3000, self.names_done)

    def ask_user(self):
        s, ok = QInputDialog.getText(self, "LegeClo Translate", T("Your name or nickname. It is stored with every line you translate, so that everybody can see later who translated what:"), text=self.st.user)
        if ok: self.st.user = s.strip(); self.cfg.setValue("user", self.st.user); self.labels()

    def labels(self):
        self.user.setText(T("Translator: %s") % (self.st.user or T("no name"))); d = self.st.d; n = sum(bool(e.get("ok")) for l in d["scenes"].values() for e in l.values()); t = sum(bool(e.get("ok")) for e in d["texts"].values())
        self.info.setText("%s  |  %s" % (T("%d lines and %d names or page texts saved") % (n, t), T("Click a text to edit it (buttons and lists: right click)"))); self.info.setToolTip(str(self.st.path))

    def save(self):
        try: self.st.save()
        except OSError as ex: QMessageBox.warning(self, "LegeClo Translate", T("The save file could not be written:\n%s") % ex)
        self.labels()

    def open_save(self):
        f, _ = QFileDialog.getOpenFileName(self, T("Open save file"), str(self.st.path.parent), "*.json")
        if not f: return
        self.st.end_note(); self.save()
        try: self.st.d = store.Store.read(f)
        except (OSError, ValueError) as ex: QMessageBox.warning(self, "LegeClo Translate", str(ex)); return
        self.st.path = Path(f); self.st.changed = False; self.cfg.setValue("save", f); self.st.write_texts(); self.w_all(); self.w.refresh(); self.labels()

    def restore(self, f=None):
        if f is None: f, _ = QFileDialog.getOpenFileName(self, T("Restore"), str(self.copies if self.copies.is_dir() else self.st.path.parent), "*.json")
        if not f: return
        if self.st.entries(self.st.d) and QMessageBox.question(self, "LegeClo Translate", T("The work you see now is replaced by the chosen save file. A copy of it stays in\n%s\n\nGo on?") % self.copies) != QMessageBox.Yes: return
        self.save()
        try: n = self.st.restore(f)
        except (OSError, ValueError) as ex: QMessageBox.warning(self, "LegeClo Translate", str(ex)); return
        written = self.w_all(); self.save(); self.w.refresh(); QMessageBox.information(self, "LegeClo Translate", T("%d entries restored, %d finished scenes in the output folder") % (n, written))

    def offer_copy(self):
        """New version in a new folder: nothing translated here yet, but there is a safety copy."""
        if self.st.entries(self.st.d): return
        c = store.Store.newest_copy(self.copies)
        if c and QMessageBox.question(self, "LegeClo Translate", T("Your work from another LegeClo folder was found:\n%d entries, last change %s\n\nRestore it here?") % (self.st.entries(c[1]), c[2])) == QMessageBox.Yes: self.restore(str(c[0]))

    def back_up(self):
        f, _ = QFileDialog.getSaveFileName(self, T("Back up"), str(self.copies.parent / ("LegeClo_Translate_%s.json" % time.strftime("%Y-%m-%d"))), "*.json")
        if not f: return
        self.save()
        try: store.write(f, json.dumps(self.st.d, ensure_ascii=False, indent=1))
        except OSError as ex: QMessageBox.warning(self, "LegeClo Translate", str(ex))

    def save_as(self):
        f, _ = QFileDialog.getSaveFileName(self, T("Save as"), str(self.st.path), "*.json")
        if f: self.st.fork(f); self.cfg.setValue("save", f); self.save()

    def merge(self):
        f, _ = QFileDialog.getOpenFileName(self, T("Add another save file"), str(self.st.path.parent), "*.json")
        if not f: return
        try: n = self.st.merge(f)
        except (OSError, ValueError) as ex: QMessageBox.warning(self, "LegeClo Translate", str(ex)); return
        written = self.w_all(); self.save(); self.w.refresh(); QMessageBox.information(self, "LegeClo Translate", T("%d entries taken over, %d finished scenes in the output folder") % (n, written))

    @staticmethod
    def version_text(v): return T("%s, %s") % (v["by"] or T("unknown translator"), store.local(v["t"]) if v["t"] else T("unknown time"))

    def ask_version(self, scene, there, new, many=False):
        """Two different finished versions of a scene: True = the new one replaces the one that is there. The answer can count for all following ones of an import."""
        if many and self.answer is not None: return self.answer
        b = QMessageBox(QMessageBox.Question, "LegeClo Translate", T("There are two finished versions of %s.") % scene, parent=self.w.window or self); newer = bool(there["t"] and new["t"] and new["t"] > there["t"])
        b.setInformativeText(T("In the output folder: %s\nNew: %s%s\n\nReplace the version in the output folder?") % (self.version_text(there), self.version_text(new), "  (%s)" % T("newer") if newer else ""))
        yes = b.addButton(T("Replace"), QMessageBox.AcceptRole); no = b.addButton(T("Keep"), QMessageBox.RejectRole); b.setDefaultButton(no); b.setEscapeButton(no); box = QCheckBox(T("Do the same for all other scenes")) if many else None
        if box: b.setCheckBox(box)
        b.exec(); a = b.clickedButton() is yes
        if box and box.isChecked(): self.answer = a
        return a

    def export(self):
        self.save(); name = re.sub(r"[^\w-]+", "_", self.st.user) if self.st.user else "translation"
        f, _ = QFileDialog.getSaveFileName(self, T("Export finished scenes"), str(self.copies.parent / ("LegeClo_%s_%s.zip" % (name, time.strftime("%Y-%m-%d")))), "*.zip")
        if not f: return
        try: n = self.st.export(f)
        except OSError as ex: QMessageBox.warning(self, "LegeClo Translate", str(ex)); return
        QMessageBox.information(self, "LegeClo Translate", T("%d finished scenes were written to\n%s") % (n, f))

    def import_(self):
        fs, _ = QFileDialog.getOpenFileNames(self, T("Import finished scenes"), str(self.copies.parent), "*.zip *.evsc")
        if not fs: return
        self.save(); self.answer = None; scenes, texts, bad = self.st.read_export(fs)
        try: r = self.st.import_scenes(scenes, texts, lambda n: script(self.w.opt_res(), n), self.w.scene_file, lambda *a: self.ask_version(*a, many=True))
        except OSError as ex: QMessageBox.warning(self, "LegeClo Translate", str(ex)); return
        t = T("New: %d\nReplaced: %d\nKept: %d\nAlready there: %d") % (r["new"], r["replaced"], r["kept"], r["same"]); bad += r["refused"]
        if bad: t += "\n\n" + T("Not taken over, because they do not belong to the scripts of the game folder or cannot be read: %s") % (", ".join(sorted(bad)[:20]) + (" ..." if len(bad) > 20 else "")); self.w._log("import: refused: %s" % ", ".join(bad))
        self.first = True; self.names_done()      # own scenes that only waited for one of the imported names
        self.w.refresh(); QMessageBox.information(self, "LegeClo Translate", t)

    def names_done(self, at_once=False):
        """Finished scenes that waited for the name of a speaker or contain a name that was changed elsewhere are written (again), a few at a time so that the window goes on answering."""
        if self.w.window is not None and not at_once or at_once and not self.st.renamed and not self.todo: return      # when the window of the scene is closed
        if self.st.renamed or self.first:
            self.names |= self.st.renamed; self.st.renamed = set(); self.todo = [s for s in self.st.d["scenes"]]; self.first = False
        end = time.monotonic() + 0.03
        while self.todo and (at_once or time.monotonic() < end):
            s = self.todo.pop(); name = self.w.scene_file(s)
            if not name: continue
            try:
                l = self.w._lines.get(s) or store.lines_of(script(self.w.opt_res(), name)); self.w._lines[s] = l
                if self.st.waits(s, l, self.names): self.w._log("%s: %s" % (name, self.st.finish(name, script(self.w.opt_res(), name), l)[0] or "not written"))
            except Exception as ex: self.w._log("%s: %s" % (s, ex))      # noqa: BLE001
        if self.todo: QTimer.singleShot(5, self.names_done)
        else: self.names = set()

    def w_all(self):
        """Write every finished scene again (after joining save files or a new output folder)."""
        n = 0
        for s in list(self.st.d["scenes"]):
            name = self.w.scene_file(s)
            if not name: continue
            try: d = script(self.w.opt_res(), name); n += self.st.finish(name, d, store.lines_of(d))[0] is not None
            except Exception as ex: self.w._log("%s: %s" % (s, ex))      # noqa: BLE001
        return n

    def local_model(self):
        if getattr(self, "local", None) is None: self.local = LocalModel(self.st, self.cfg, self.w, self)
        self.local.show(); self.local.raise_(); self.local.look()

    def menu_texts(self):
        w = MenuTexts(self.st, self); w.changed.connect(lambda: self.timer.start()); w.exec()

    def folder(self, k):
        d = QFileDialog.getExistingDirectory(self, T("Choose folder"), str(self.st.output if k == "output" else (store.originals_folders(self.cfg) or [paths.INSTALL])[0] if k == "originals" else self.st.sug.folder))
        if not d: return
        self.cfg.setValue(k, d)
        if k == "output": self.st.end_note(); self.st.output = Path(d); self.st.write_texts(); self.w_all(); self.w.refresh()
        elif k == "originals": self.w.read_originals()
        elif k == "suggestions": self.st.sug = store.Suggestions(d, self.w._log, self.st.sug.local); self.w.refresh()

    def closeEvent(self, e):
        if self.w.window is not None: self.w.window.close()
        if getattr(self, "local", None) is not None: self.local.stop(wait=True)
        self.names_done(at_once=True); self.st.end_note()
        self.save(); self.w.close(); super().closeEvent(e)


def main():
    app = QApplication(sys.argv); set_lang(QSettings("LegeClo", "WatchRender").value("lang", "en"))
    try: set_own(store.menu_own(store.finished_texts()))      # changed menu texts
    except Exception as ex: print("Changed menu texts not used: %s: %s" % (type(ex).__name__, ex))      # noqa: BLE001
    import setup_tools
    if setup_tools.missing() and not setup_tools.gui(): sys.exit("LegeClo Translate: required programs missing (setup cancelled)")
    os.environ["PATH"] = os.pathsep.join(paths.tool_dirs() + [os.environ.get("PATH", "")])
    msg = QLabel(T("Preparing game graphics and texts ...")); msg.setAlignment(Qt.AlignCenter); msg.resize(420, 120); msg.setWindowTitle("LegeClo Translate"); msg.show(); app.processEvents(); notes = []; res = {}
    def job():
        try: res["v"] = watch_qt._prepare_data(notes.append, translated=False)
        except Exception as ex: res["why"] = "%s: %s" % (type(ex).__name__, ex)      # noqa: BLE001
    th = threading.Thread(target=job, daemon=True); th.start()
    while th.is_alive(): app.processEvents(); th.join(0.05)
    msg.close()
    if "v" not in res: sys.exit("LegeClo Translate: game data could not be prepared (%s)" % res.get("why", ""))
    w = Main(*res["v"], QSettings("LegeClo", "Translate")); [w.w._log(n) for n in notes]; w.show(); w.offer_copy()
    if not w.st.user: w.ask_user()
    if not w.w.opt_res(): QMessageBox.information(w, "LegeClo Translate", T("No game data found.\n\nCopy your folder com.dmm.johren.ntk.legeclo (with files\\resource inside) into\n%s\nand start again (or choose the resource folder in the options).") % paths.GAME_DATA)
    threading.Thread(target=temp_folder.clean_old, daemon=True).start(); sys.exit(app.exec())


if __name__ == "__main__":
    main()
