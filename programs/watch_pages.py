"""Watch app pages in the game's look (layout of the Watch design boards, 1280x720 like the game's CanvasScaler reference).
Pages: Title -> Char Story (hub) -> Story Theater / Reprint Events; Back on Theater/Reprint returns to Char Story, Back on Char Story to the title.
Every picture comes from the game files (watch_bilder), every text from the master tables (watch_texte); nothing is drawn or written by hand.
"""
__version__ = "0.1.2"
import datetime
import random
import re

from PySide6.QtCore import QObject, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap, QRegion, QTransform)
from PySide6.QtWidgets import (QAbstractButton, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

import numpy as np
import watch_event
import watch_figure
from ui_lang import T
from version import STUDIO_VERSION

W, H = 1280, 720
BROWN = QColor("#5a3a22"); OUTLINE = QColor("#6b3d1c"); WHITE = QColor("#ffffff")
FONT_FAMILIES = ["M PLUS Rounded 1c", "Meiryo UI", "Segoe UI", "Yu Gothic UI", "Noto Sans CJK JP", "DejaVu Sans"]


class G:
    """Pictures of this run: QPixmaps made from watch_images.Images (GUI thread only)."""
    b = None
    _pm = {}

    @classmethod
    def pm(cls, name):
        if name not in cls._pm:
            im, _m = cls.b.sprite(name) if cls.b else (None, None)
            cls._pm[name] = QPixmap.fromImage(im) if im is not None else QPixmap()
        return cls._pm[name]

    @classmethod
    def fine(cls, name, k):
        """(picture, its points per point of the sprite) for drawing the sprite k times as large on the screen: with twice the points where the plain one would become soft."""
        if k > 0.8:
            q = "2x:" + name
            if q not in cls._pm: im = cls.b.sharp(name) if cls.b else None; cls._pm[q] = QPixmap.fromImage(im) if im is not None else QPixmap()
            if not cls._pm[q].isNull(): return cls._pm[q], 2
        return cls.pm(name), 1

    @classmethod
    def tinted(cls, name, c):
        """Sprite multiplied with a colour (Image.color in the game's page)."""
        k = "%s|%s" % (name, c)
        if k not in cls._pm:
            pm = cls.pm(name); im = pm.toImage().convertToFormat(QImage.Format_ARGB32)
            if not pm.isNull():
                q = QPainter(im); q.setCompositionMode(QPainter.CompositionMode_Multiply); q.fillRect(im.rect(), QColor(c)); q.setCompositionMode(QPainter.CompositionMode_DestinationIn); q.drawPixmap(0, 0, pm); q.end()
            cls._pm[k] = QPixmap.fromImage(im)
        return cls._pm[k]

    @classmethod
    def border(cls, name):
        _im, m = cls.b.sprite(name) if cls.b else (None, None)
        return m or {"l": 0, "t": 0, "r": 0, "b": 0}

    @classmethod
    def res(cls, rel):
        k = "res:" + (rel or "")
        if k not in cls._pm:
            im = cls.b.res_image(rel) if (cls.b and rel) else None
            cls._pm[k] = QPixmap.fromImage(im) if im is not None else QPixmap()
        return cls._pm[k]


def font(px, bold=True):
    f = QFont(); f.setFamilies(FONT_FAMILIES); f.setPixelSize(max(1, int(round(px)))); f.setBold(bold); f.setWeight(QFont.ExtraBold if bold else QFont.Medium)
    return f


def draw_sprite(p, name, r, opacity=1.0):
    pm = G.pm(name)
    if pm.isNull():
        return False
    pm, _z = G.fine(name, QRectF(r).width() * abs(p.deviceTransform().m11()) / pm.width())
    if opacity != 1.0:
        p.save(); p.setOpacity(opacity)
    p.drawPixmap(QRectF(r), pm, QRectF(pm.rect()))
    if opacity != 1.0:
        p.restore()
    return True


def nine_slice(p, name, r, scale=1.0, opacity=1.0, center=True):
    """9-slice like the game's Image (Sliced): sprite border (m_Border) kept, middle stretched; skala scales the border size."""
    pm = G.pm(name)
    if pm.isNull():
        return False
    m = G.border(name); r = QRectF(r); fine, z = G.fine(name, scale * abs(p.deviceTransform().m11()))
    sw, sh = pm.width(), pm.height()
    l, t, rr, b = m["l"], m["t"], m["r"], m["b"]
    L, T_, R, B = l * scale, t * scale, rr * scale, b * scale
    if L + R > r.width() and L + R > 0:
        f = r.width() / (L + R); L *= f; R *= f
    if T_ + B > r.height() and T_ + B > 0:
        f = r.height() / (T_ + B); T_ *= f; B *= f
    xs = [(0, l, r.x(), L), (l, sw - l - rr, r.x() + L, r.width() - L - R), (sw - rr, rr, r.right() - R, R)]
    ys = [(0, t, r.y(), T_), (t, sh - t - b, r.y() + T_, r.height() - T_ - B), (sh - b, b, r.bottom() - B, B)]
    p.save(); p.setRenderHint(QPainter.Antialiasing, False); fx, fy = _snap(p)
    xs = [(a, b_, fx(c), fx(c + d) - fx(c)) for a, b_, c, d in xs]; ys = [(a, b_, fy(c), fy(c + d) - fy(c)) for a, b_, c, d in ys]
    if opacity != 1.0:
        p.setOpacity(opacity)
    for i, (sx, sw_, dx, dw) in enumerate(xs):
        for j, (sy, sh_, dy, dh) in enumerate(ys):
            if not center and i == 1 and j == 1:
                continue
            if sw_ > 0 and sh_ > 0 and dw > 0 and dh > 0:
                p.drawPixmap(QRectF(dx, dy, dw, dh), fine, QRectF(sx * z, sy * z, sw_ * z, sh_ * z))
    p.restore()
    return True


def _snap(p):
    """Functions that move a coordinate (x, y) of the painter to the next whole point of the screen. Pictures put together from pieces show thin lines at the joints otherwise: both neighbours cover a point only in
    part there, and the ground shines through."""
    t = p.deviceTransform()
    if t.m12() or t.m21() or t.m11() <= 0 or t.m22() <= 0: return (lambda v: v), (lambda v: v)
    return (lambda v: (round(v * t.m11() + t.dx()) - t.dx()) / t.m11()), (lambda v: (round(v * t.m22() + t.dy()) - t.dy()) / t.m22())


def cover(p, pm, r):
    """Picture filling r completely (CSS cover: scaled to the larger side, centred, cut)."""
    if pm.isNull():
        return
    r = QRectF(r); k = max(r.width() / pm.width(), r.height() / pm.height())
    w, h = r.width() / k, r.height() / k
    p.drawPixmap(r, pm, QRectF((pm.width() - w) / 2, (pm.height() - h) / 2, w, h))


def tile(p, name, r, w, h, opacity=1.0, tint=None):
    pm = G.tinted(name, tint) if tint else G.pm(name)
    if pm.isNull():
        return
    p.save(); p.setOpacity(opacity); p.setClipRect(QRectF(r)); p.setRenderHint(QPainter.Antialiasing, False); fx, fy = _snap(p)
    y = r.y()
    while y < r.bottom():
        x = r.x()
        while x < r.right():
            p.drawPixmap(QRectF(fx(x), fy(y), fx(x + w) - fx(x), fy(y + h) - fy(y)), pm, QRectF(pm.rect())); x += w
        y += h
    p.restore()


def outlined_text(p, r, s, px, fill=WHITE, outline=OUTLINE, width_=2.4, align=Qt.AlignCenter, elide=True):
    """White text with a brown outline like the game's labels (.txt of the design)."""
    r = QRectF(r); f = font(px); fm = QFontMetricsF(f)
    if elide:
        s = fm.elidedText(s, Qt.ElideRight, r.width())
    tw = fm.horizontalAdvance(s)
    x = r.x() + ((r.width() - tw) / 2 if align & Qt.AlignHCenter else (r.width() - tw if align & Qt.AlignRight else 0))
    y = r.y() + (r.height() + fm.ascent() - fm.descent()) / 2
    path = QPainterPath(); path.addText(QPointF(x, y), f, s)
    p.save(); p.setRenderHint(QPainter.Antialiasing)
    p.strokePath(path, QPen(outline, width_ * 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); p.fillPath(path, fill)
    p.restore()


def plain_text(p, r, s, px, color=BROWN, flags=Qt.AlignLeft | Qt.AlignVCenter, bold=True):
    p.save(); p.setFont(font(px, bold)); p.setPen(color); p.drawText(QRectF(r), flags, s); p.restore()


def scene_mark(p, m, right, y):
    """Only in LegeClo Translate: how far an entry is translated. m = (saved lines, all lines, finished) or None; right, y = right edge and middle of the mark."""
    if not m: return
    a, b, done = m; w = 26 if done else 18 + 8.2 * len("%d/%d" % (a, b)); r = QRectF(right - w, y - 13, w, 26); path = QPainterPath(); path.addRoundedRect(r, 13, 13); p.save(); p.setRenderHint(QPainter.Antialiasing)
    p.fillPath(path, QColor("#4f9e4a" if done else "#e8862a")); p.setPen(QPen(QColor("#ffffff"), 2)); p.drawPath(path)
    if done: p.setPen(QPen(QColor("#ffffff"), 3.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); c = r.center(); p.drawPolyline([QPointF(c.x() - 6, c.y()), QPointF(c.x() - 1.5, c.y() + 4.8), QPointF(c.x() + 6.5, c.y() - 5)])
    else: plain_text(p, r, "%d/%d" % (a, b), 14, WHITE, Qt.AlignCenter)
    p.restore()


class Button(QAbstractButton):
    """Button painted by a function (p, rect, hover, down) - the look comes from the game's sprites."""
    def __init__(self, parent, rect, painter, tip=""):
        super().__init__(parent); self.setGeometry(*[int(round(v)) for v in rect]); self.painter = painter; self.setToolTip(tip)
        self.setCursor(Qt.PointingHandCursor); self._hover = False

    def enterEvent(self, e):
        self._hover = True; self.update(); super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False; self.update(); super().leaveEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self); p.setRenderHint(QPainter.SmoothPixmapTransform)
        if not self.isEnabled():
            p.setOpacity(0.55)
        self.painter(p, QRectF(self.rect()), self._hover, self.isDown())
        if self._hover and self.isEnabled():
            p.fillRect(self.rect(), QColor(255, 255, 255, 18))


def sprite_button(parent, rect, name, tip=""):
    return Button(parent, rect, lambda p, r, h, d, n=name: draw_sprite(p, n, r), tip)


QSS_FIELDS = ("QLineEdit{background:#fffaf0;border:2px solid #d7b073;border-radius:8px;padding:2px 6px;color:#5a3a22;font-weight:700}"
            "QComboBox{background:#fffaf0;border:2px solid #d7b073;border-radius:8px;padding:2px 8px;color:#5a3a22;font-weight:800}"
            "QComboBox QAbstractItemView{background:#fffaf0;color:#5a3a22;selection-background-color:#ffe2cc;selection-color:#5a3a22}"
            "QCheckBox{color:#5a3a22;font-weight:800}QCheckBox::indicator{width:20px;height:20px}"
            "QLabel{color:#5a3a22;font-weight:800;background:transparent}")


def scroll_qss(cache):
    """Scroll bar with the game's sprites (CommonScrollBarPlateL2 track, CommonScrollBarL2 handle 9-slice)."""
    tr = (cache / "sprites" / "CommonScrollBarPlateL2.png").as_posix(); hd = (cache / "sprites" / "CommonScrollBarL2.png").as_posix()
    m = G.border("CommonScrollBarL2")
    return ("QScrollBar:vertical{width:9px;background:transparent;border-image:url(%s) 0 0 0 0 stretch;margin:0}"
            "QScrollBar::handle:vertical{min-height:30px;border-image:url(%s) %d 0 %d 0 stretch;border-width:%dpx 0 %dpx 0}"
            "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0}QScrollBar::add-page,QScrollBar::sub-page{background:none}"
            % (tr, hd, int(m["t"]), int(m["b"]), int(m["t"]), int(m["b"])))


class Switch(QAbstractButton):
    """On/off switch of the game (ToggleSwitchOn / Off / Button)."""
    def __init__(self, parent, rect, on, tip=""):
        super().__init__(parent); self.setGeometry(*rect); self.setCheckable(True); self.setChecked(on); self.setCursor(Qt.PointingHandCursor); self.setToolTip(tip)

    def paintEvent(self, _e):
        p = QPainter(self); p.setRenderHint(QPainter.SmoothPixmapTransform); on = self.isChecked(); r = QRectF(self.rect()); h = r.height()
        nine_slice(p, "ToggleSwitchOn" if on else "ToggleSwitchOff", r.adjusted(0, 1, 0, -1)); draw_sprite(p, "ToggleSwitchButton", QRectF(r.right() - h + 1 if on else r.x() + 1, r.y() + 1, h - 2, h - 2))
        outlined_text(p, QRectF(r.x() + (6 if on else h - 2), r.y(), r.width() - h - 4, h), T("ON") if on else T("OFF"), 15, width_=1.6)


class Popup(QWidget):
    """Window of the game in front of a page: the page behind it is darkened, a click beside the window closes it."""
    def __init__(self, page, box):
        super().__init__(page); self.f = page.f; self.setGeometry(0, 0, W, H); self.hide(); self._pic = None; self.box = box
        self.close_button = sprite_button(self, (box.right() - 74, box.y() + 20, 50, 48), "CommonButtonClose", T("Close")); self.close_button.clicked.connect(self.hide)

    def mousePressEvent(self, e):
        if not self.box.contains(e.position()): self.hide()
        e.accept()

    def paintEvent(self, _e):
        """Painted once, then copied (the figure behind it goes on moving)."""
        p = QPainter(self); k = round(p.deviceTransform().m11(), 4)
        if self._pic is None or self._pic[0] != k:
            pm = QPixmap(max(1, int(round(W * k))), max(1, int(round(H * k)))); pm.fill(Qt.transparent); q = QPainter(pm); q.scale(pm.width() / W, pm.height() / H)
            q.setRenderHint(QPainter.SmoothPixmapTransform); q.fillRect(self.rect(), QColor(30, 20, 12, 150)); nine_slice(q, "CharaListPlate01_rep", self.box); nine_slice(q, "CharaListPlate01_rep", self.box)
            self._paint(q); q.end(); self._pic = (k, pm)
        p.drawPixmap(self.rect(), self._pic[1])


class PartsWindow(Popup):
    """Episodes of an event (as in the game) or scenes of a chapter: play everything or start at one of them. play(i) = start at scene i."""
    def __init__(self, page):
        super().__init__(page, QRectF(290, 40, 700, 640)); self.title = ""; self._play = None
        self.all = Button(self, (510, 116, 260, 54), _pill("CommonButtonAM", T("Play all"), 19), T("Play all")); self.all.clicked.connect(lambda: self._start(0))
        self.scroll = QScrollArea(self); self.scroll.setGeometry(336, 184, 610, 456); self.scroll.setFrameShape(QFrame.NoFrame); self.scroll.setWidgetResizable(True); self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea{background:transparent}" + scroll_qss(page.f.image_cache)); self.scroll.viewport().setAutoFillBackground(False)

    def _start(self, i):
        self.hide(); self._play(i)

    def open(self, title, scenes, play, parts=None):
        """Only one scene: it is played at once."""
        self._play = play
        if len(scenes) < 2: play(0); return
        self.title = title; self._pic = None; w = QWidget(); w.setStyleSheet("background:transparent"); g = QGridLayout(w); g.setContentsMargins(2, 2, 8, 2); g.setHorizontalSpacing(12); g.setVerticalSpacing(9)
        rows = episodes(scenes, parts); cols, bw = (1, 588) if parts else (2, 288)
        for k, (no, label, l) in enumerate(rows):
            b = Button(None, (0, 0, bw, 48), self._part_painter(no, label, l), label); b.setFixedSize(bw, 48); b.setEnabled(any(self.f.scene_available(n) for n in l)); b.clicked.connect(lambda _=False, i=scenes.index(l[0]): self._start(i)); g.addWidget(b, k // cols, k % cols)
        g.setRowStretch(len(rows) // cols + 1, 1); self.scroll.setWidget(w); self.show(); self.raise_()

    def _part_painter(self, no, label, scenes):
        def m(p, r, h, d):
            nine_slice(p, "NormalVoicePlate", r, scale=r.height() / max(1.0, float(G.pm("NormalVoicePlate").height() or 1)))
            plain_text(p, QRectF(r.x() + 34, r.y(), 40, r.height()), str(no), 20, QColor("#c8702a")); plain_text(p, QRectF(r.x() + 74, r.y(), r.width() - 84, r.height()), label, 16); scene_mark(p, self.f.scene_mark(scenes), r.right() - 14, r.center().y())
        return m

    def _paint(self, p):
        outlined_text(p, QRectF(350, 62, 560, 44), self.title, 25)


def episodes(scenes, parts=None):
    """Rows of the list: (number, name, scenes). parts = episodes of the event from the quest table (watch_texts); the scene in front of the first episode is the opening of the event (AdvId of the event table); other scenes that belong to no episode, and entries without episodes, scene by scene."""
    if not parts: return [(i + 1, part_name(n), [n]) for i, n in enumerate(scenes)]
    rows = [(no, T("Episode %d") % no, [n for n in l if n in scenes]) for no, l in parts]; known = {n for _, _, l in rows for n in l}
    return sorted([r for r in rows if r[2]] + [("", T("Opening") if n == scenes[0] else part_name(n), [n]) for n in scenes if n not in known], key=lambda r: scenes.index(r[2][0]))


def tap_lines(voices, now=None):
    """Voice lines the game chooses from when a character is tapped: My Page 1 to 3, and the Season lines on their days (GetMyPageSeasonVoice 0x2c10e38: start <= now < end, both with the year of today)."""
    now = now or datetime.datetime.now(); out = []
    for v in voices:
        if v.get("tap") is None: continue
        if v["tap"]:
            a, b = [[int(x) for x in re.findall(r"\d+", s)][-5:] for s in v["tap"]]
            if not (datetime.datetime(now.year, *a) <= now < datetime.datetime(now.year, *b)): continue
        out.append(v)
    return out


def part_name(n):
    """Name of a scene in the list, from its number in the game: sc_event2_1_3 -> Scene 1-3; _koma = dialogue during a battle."""
    m = re.match(r"sc_[a-z_]+?\d+_(\d+(?:_\d+)*)(_koma)?$", n, re.I)
    if not m: return n
    return (T("Scene %s") % m.group(1).replace("_", "-")) + (" (" + T("battle") + ")" if m.group(2) else "")


class OptionsWindow(Popup):
    """Options as a window in front of the page, the same on every page: three sheets, every row with a short explanation (as in the Rust player). Values live in the main window (opt_*)."""
    QUALITY = ("small", "medium", "large", "lossless"); RIGHT = 950; TOP = 192; STEP = 80

    def __init__(self, page):
        super().__init__(page, QRectF(270, 40, 740, 644)); f = self.f; self.setStyleSheet(QSS_FIELDS); self.sheet = 0; self.tabs = []; self.groups = []; self.rows = ([], [], [])
        from ui_lang import LANGS, lang
        pick = lambda k, d: lambda v: str(f.opt_value(k, d)) == v
        # ---- general ----
        y = self._row(0, "Language", "of the buttons and menus, after a restart"); self.language = self._choices(0, y, LANGS, 126, lambda v: f.opt_value("lang", lang()) == v, "lang")
        y = self._row(0, "Import folder", "your game data; it is only read"); self.import_edit = self._edit(0, y, f.opt_res(), 218, "res"); self._pill(0, (616, y + 8, 104, 40), T("Browse"), lambda: f.choose_folder("res"))
        y = self._row(0, "Your name", "what the characters call you, from the next scene on"); self.name_edit = self._edit(0, y, f.player_name(), 274); self.name_edit.setMaxLength(24); self.name_edit.setPlaceholderText("the captain")
        self.name_edit.editingFinished.connect(lambda: (f.opt_set("name", " ".join(self.name_edit.text().split())), self.name_edit.setText(f.player_name())))
        # ---- playback ----
        y = self._row(1, "Picture size", "Auto fits it to your computer; smaller is easier for weak ones"); self.live = self._choices(1, y, (("auto", T("Auto")), ("1080", "1080p"), ("900", "900p"), ("720", "720p")), 86, pick("live_rows", "auto"), "live_rows")      # saved videos keep their size
        y = self._row(1, "Auto play (next video)", "the next episode starts by itself"); self.autoplay_box = self._add(1, Switch(self, (self.RIGHT - 96, y + 10, 96, 36), f.opt_bool("autoplay"), T("Auto play (next video)"))); self.autoplay_box.toggled.connect(lambda v: f.opt_set("autoplay", v))
        # ---- saving ----
        y = self._row(2, "Save video", "nothing, while you watch, or only saving without playing"); self.saving = self._choices(2, y, (("off", T("Off")), ("watch", T("Watching")), ("only", T("Only save"))), 114, lambda v: f.save_mode() == v, "save_mode")      # only: nothing is played, the video goes straight to the export folder
        y = self._row(2, "Quality", "larger files look better; lossless is very large"); self.quality = self._choices(2, y, [(q, T(q)) for q in self.QUALITY], 86, pick("qual", "large"), "qual")
        y = self._row(2, "Export folder", "saved videos go there"); self.export_edit = self._edit(2, y, f.opt_value("export_folder", ""), 218, "export_folder"); self._pill(2, (616, y + 8, 104, 40), T("Browse"), lambda: f.choose_folder("export_folder")); self._pill(2, (770, y + 60, 180, 44), T("Open folder"), f.open_export)
        for i, t in enumerate((T("General"), T("Playback"), T("Saving"))):
            b = Button(self, (340 + i * 204, 112, 192, 38), self._tab(i, t), t); b.clicked.connect(lambda _=False, i=i: self.open_sheet(i)); self.tabs.append(b)
        self.open_sheet(0); f.option_forms.append(self)

    # ---- parts of a sheet ----
    def _add(self, sheet, w): self.groups.append((sheet, w)); return w

    def _row(self, sheet, name, why):
        l = self.rows[sheet]; y = self.TOP + self.STEP * len(l); l.append((y, T(name), T(why))); return y

    def _edit(self, sheet, y, text, wide, key=None):
        e = self._add(sheet, QLineEdit(self)); e.setGeometry(self.RIGHT - wide, y + 10, wide, 36); e.setFont(font(13, False)); e.setText(text)
        if key: e.editingFinished.connect(lambda: self.f.opt_set(key, e.text()))
        return e

    def _pill(self, sheet, r, t, do):
        b = self._add(sheet, Button(self, r, _pill("CommonButtonBM", t, 15), t)); b.clicked.connect(lambda _=False: do()); return b

    def _choices(self, sheet, y, l, wide, on, key):
        o = {}
        for i, (k, t) in enumerate(l):
            b = o[k] = self._add(sheet, Button(self, (self.RIGHT - (len(l) - i) * (wide + 4) + 4, y + 8, wide, 40), self._choice(t, lambda k=k: on(k), 14), t)); b.clicked.connect(lambda _=False, k=k: self.f.opt_set(key, k))
        return o

    @staticmethod
    def _choice(t, on, px=17):
        return lambda p, r, h, d: _pill("CommonButtonCM" if on() else "CommonButtonBM", t, px)(p, r, h, d)

    def _tab(self, i, t):
        def m(p, r, h, d):
            on = self.sheet == i; p.setPen(Qt.NoPen); p.setBrush(QColor("#ee944a" if on else "#f3e6cb")); p.drawRoundedRect(r, 10, 10); plain_text(p, r, t, 17, QColor("#ffffff") if on else BROWN, Qt.AlignCenter)
        return m

    def open_sheet(self, i):
        self.sheet = i; self._pic = None
        for k, w in self.groups: w.setVisible(k == i)
        for b in self.tabs: b.update()
        self.update()

    def reload(self):
        """Another page changed a value: show it here too."""
        for w, v in ((self.import_edit, self.f.opt_res()), (self.name_edit, self.f.player_name()), (self.export_edit, self.f.opt_value("export_folder", ""))):
            if w.text() != v:
                w.setText(v)
        for w, k in ((self.autoplay_box, "autoplay"),):
            w.blockSignals(True); w.setChecked(self.f.opt_bool(k)); w.blockSignals(False)
        for b in list(self.language.values()) + list(self.quality.values()) + list(self.saving.values()) + list(self.live.values()): b.update()

    def toggle(self):
        self.setVisible(not self.isVisible()); self.raise_()

    def _paint(self, p):
        outlined_text(p, QRectF(270, 60, 740, 44), T("Options"), 28); p.fillRect(QRectF(322, 158, 636, 2), QColor("#e6cd9e"))
        for y, t, why in self.rows[self.sheet]:
            plain_text(p, QRectF(330, y, 300, 24), t, 18); plain_text(p, QRectF(330, y + 25, 262, 38), why, 13, QColor("#a0825c"), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, False)
        plain_text(p, QRectF(770, 632, 180, 28), "Version " + STUDIO_VERSION, 14, flags=Qt.AlignRight | Qt.AlignVCenter)


def _pill(name, t, px):
    """Button of the game with a label."""
    def m(p, r, h, d):
        nine_slice(p, name, r, scale=min(1.0, r.height() / max(1.0, float(G.pm(name).height() or 1)))); outlined_text(p, r.adjusted(8, -3, -8, -3), t, px, width_=2.0)
    return m


def _select_painter(t, px):
    def m(p, r, h, d):
        nine_slice(p, "CommonSelectButton", r, scale=float(r.height()) / max(1.0, G.pm("CommonSelectButton").height()) if not G.pm("CommonSelectButton").isNull() else 1.0)
        outlined_text(p, r.adjusted(4, -2, -4, -2), t, px)
    return m


class Page(QWidget):
    """One page, 1280x720 logical pixels."""
    def __init__(self, window):
        super().__init__(); self.f = window; self.setFixedSize(W, H); self.setAttribute(Qt.WA_StyledBackground, False)
        self.status = QLabel(self); self.status.setGeometry(330, 690, 620, 26); self.status.setAlignment(Qt.AlignCenter)
        self.status.setStyleSheet("QLabel{color:#fff;background:rgba(40,25,15,0.62);border-radius:10px;font-weight:800;padding:0 10px}"); self.status.setFont(font(13)); self.status.hide()

    def show_status(self, s, click=None):
        """click = what a click on the line does (or None)."""
        self.status.mousePressEvent = (lambda e: click()) if click else (lambda e: None); self.status.setCursor(Qt.PointingHandCursor if click else Qt.ArrowCursor)
        self.status.setText(s); self.status.setVisible(bool(s)); self.status.raise_()

    def header(self, p, title, width_=290):
        nine_slice(p, "CommonHeaderTitleLine", QRectF(112, 22, width_, 34))
        outlined_text(p, QRectF(112, 16, width_, 34), title, 26)

    def layers(self, p, back, figure, front, key):
        """Paint the page: back (what does not move, or None), the moving picture, front (panels). back and front are painted once in screen size and then only copied point by point, because the page is
        painted again for every picture of the figure; what lies behind an opaque part of the panels is not drawn at all."""
        t = p.deviceTransform(); k = t.m11(); w, h = max(1, int(round(W * k))), max(1, int(round(H * k))); d = self.__dict__.setdefault("_layers", {})

        def make(name, key_, paint, ground):
            if d.get(name, (None,))[0] != (key_, w, h):
                im = QImage(w, h, QImage.Format_RGB32 if ground else QImage.Format_ARGB32_Premultiplied); im.fill(QColor("#d8cdb5") if ground else Qt.transparent)
                q = QPainter(im); q.setRenderHint(QPainter.SmoothPixmapTransform); q.setRenderHint(QPainter.Antialiasing); q.scale(w / W, h / H); paint(q); q.end()
                parts = []; free = QRegion(0, 0, w, h)
                if not ground:      # fields of 48 points: empty ones are left out, opaque ones hide what lies behind them
                    al = np.frombuffer(im.constBits(), np.uint8).reshape(h, im.bytesPerLine() // 4, 4)[:, :w, 3]
                    for y in range(0, h, 48):
                        run = None
                        for x in range(0, w + 48, 48):
                            f = al[y:y + 48, x:x + 48] if x < w else None; kind = 0 if f is None or not f.any() else 2 if f.min() == 255 else 1; r = QRect(x, y, min(48, w - x), min(48, h - y))
                            if kind == 2: free -= QRegion(r)
                            if kind and run is not None: run.setRight(r.right())
                            elif kind: run = r
                            elif run is not None: parts.append(run); run = None
                d[name] = ((key_, w, h), im, parts, free)
            return d[name]
        f = make("front", key, front, False); b = make("back", 0, back, True) if back else None
        p.save(); p.setWorldTransform(self._points(p, t)); p.setRenderHint(QPainter.SmoothPixmapTransform, False)
        p.setClipRegion(f[3])
        if b: p.drawImage(0, 0, b[1])
        figure(p, k); p.setClipping(False)
        for r in f[2]: p.drawImage(r.topLeft(), f[1], r)
        p.restore()

    @staticmethod
    def _points(p, t):
        """World transform with which one unit of the painter is one point of the screen (t = deviceTransform at the moment)."""
        s = p.worldTransform().inverted()[0] * t      # what the window adds
        return QTransform.fromTranslate(round(t.dx()), round(t.dy())) * s.inverted()[0]

    def on_enter(self):
        pass

    def on_leave(self):
        pass


class GearMenu:
    """Gear button top right, opens the options."""
    def __init__(self, page):
        self.k = sprite_button(page, (W - 16 - 56, 12, 56, 56), "ButtonConfigIcon", T("Options"))
        self.k.painter = lambda p, r, h, d: draw_sprite(p, "ButtonConfigIcon", QRectF(r.center().x() - 25.5, r.center().y() - 18, 51, 36))      # sprite 34 x 24
        self.panel = OptionsWindow(page); self.k.clicked.connect(self.panel.toggle)


# ------------------------------------------------------------------ Title
class TitlePage(Page):
    """UITitlePage: TitleBG2nd, logo group upper left (TitleLogo + TitleFont), GameStart button bottom centre."""
    def __init__(self, window):
        super().__init__(window)
        self.start = sprite_button(self, (470, 630, 340, 60), "buttongamestart", T("Game Start"))
        self.start.clicked.connect(lambda: window.show_page("char"))

    def paintEvent(self, _e):
        p = QPainter(self); p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor("#7fb6e8"))
        cover(p, G.res(self.f.images.find("titlebg2nd", "ui/components/pages/title")), QRectF(0, 0, W, H))
        draw_sprite(p, "TitleLogo", QRectF(-17, 8, 501, 304)); draw_sprite(p, "TitleFont", QRectF(18, 140, 432, 149))


# ------------------------------------------------------------------ Char Story
F = 0.8      # right column of the design is drawn at 80 % (smaller, more room for the figure)


class _NameList(QListWidget):
    def __init__(self, parent, cache):
        super().__init__(parent); self.setFrameShape(QFrame.NoFrame); self.setFont(font(16))
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn); self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QListWidget.ScrollPerPixel); self.verticalScrollBar().setSingleStep(16)      # one step of the wheel: about one name and not three
        self.setStyleSheet("QListWidget{background:transparent;color:#5a3a22;outline:0}"
                           "QListWidget::item{padding:9px 10px;border:2px solid transparent;border-radius:8px;margin:1px 2px}"
                           "QListWidget::item:selected{background:#ffe2cc;border:2px solid #e8724a;color:#5a3a22}"
                           "QListWidget::item:hover{background:rgba(255,226,204,0.5)}" + scroll_qss(cache))


class FigureView(QObject):
    """Moving picture of a page (standing model from watch_figure, event picture from watch_event), as large as the page. The page paints it between its background and its panels,
    so that wings, weapons and capes disappear behind the panels like in the game instead of being cut off or making the figure smaller."""
    def __init__(self, page, spec=None, right=W):
        super().__init__(page); self.page = page; self.right = right; self.spec = spec; self.img = None; self.stand = None; self.voice_text = ""

    def width(self): return W

    def height(self): return H

    def set_frame(self, stand, q):
        """Picture from the preview worker; late pictures of the figure shown before are ignored."""
        if stand == self.stand:
            self.set_image(q)

    def set_image(self, q):
        self.img = q; self.update()

    def update(self):
        if self.right < W: self.page.update(0, 0, self.right, H)      # nothing of the picture is visible further to the right
        else: self.page.update()

    def hit(self, x, y):
        """Is there something of the figure at this point of the page (units)?"""
        if self.img is None: return False
        base, _, *at = self.img; ax, ay, fw, fh = at[0] if at else (0, 0, base.width(), base.height()); u, v = int(x * fw / W) - ax, int(y * fh / H) - ay
        return 0 <= u < base.width() and 0 <= v < base.height() and base.pixelColor(u, v).alpha() > 0

    def paint(self, p, k, x=0.0):
        """In points of the screen (k = points per unit)."""
        if self.img is None: return
        base, glow, *at = self.img; w, h = int(round(W * k)), int(round(H * k)); ox = int(round(x * k)); ax, ay, fw, fh = at[0] if at else (0, 0, base.width(), base.height())
        if (fw, fh) == (w, h): r = QRect(ox + ax, ay, base.width(), base.height())
        else: r = QRectF(ox + ax * w / fw, ay * h / fh, base.width() * w / fw, base.height() * h / fh); p.setRenderHint(QPainter.SmoothPixmapTransform)      # the window has just got another size
        p.drawImage(r, base)
        if glow is not None:      # light of additive effects, see watch_figure.split_premultiplied
            p.setCompositionMode(QPainter.CompositionMode_Plus); p.drawImage(r, glow); p.setCompositionMode(QPainter.CompositionMode_SourceOver)


class CharStoryPage(Page):
    def __init__(self, window):
        super().__init__(window)
        self.data = window.main; self.sel = 0; self.tab = "episode"
        self.back = sprite_button(self, (20, 14, 82, 46), "CommonButtonReturn", T("Back")); self.back.clicked.connect(lambda: window.show_page("title"))
        self.names = _NameList(self, window.image_cache); self.names.setGeometry(18 + 30, 74 + 56, 300 - 54, 470 - 82)
        self.search = QLineEdit(self); self.search.setGeometry(18 + 32, 74 + 18, 300 - 64, 32); self.search.setPlaceholderText(T("Search name ...")); self.search.setClearButtonEnabled(True); self.search.setFont(font(14))
        self.search.setStyleSheet("QLineEdit{background:#ecdcc8;border:1px solid #d9c3a4;border-radius:10px;padding:0 4px;color:#5a3a22}"); self.search.addAction(QIcon(G.tinted("SearchIcon", "#a0763f")), QLineEdit.LeadingPosition); self.search.textChanged.connect(self.filter)
        for c in self.data:
            it = QListWidgetItem(("%s (%s)" % (c["name"], c["version"]) if c["version"] != "base" else c["name"]) + (" - JP" if c.get("jp") else "")); self.names.addItem(it)
        self.names.currentRowChanged.connect(self.select)
        self.th = sprite_button(self, (22, 560, 150, 145), "ui_Album_btn", T("Story Theater")); self.th.clicked.connect(lambda: window.show_page("theater"))
        self.rp = sprite_button(self, (172, 566, 156, 139), "reprint_event_list_button", T("Reprint Events")); self.rp.clicked.connect(lambda: window.show_page("reprint"))
        self.figure = FigureView(self, watch_figure.CHARACTER + ((318 + 871) / 2.0, 360.0))      # middle of the free space between the list and the panel, like in the game
        # right column: plate 496x560 at 80 %, right edge 1268; the tabs hang on its upper edge and overlap it like in the game (UIStoryCharaPage)
        self.px0 = 1268 - 496 * F; self.py0 = 136
        self.tabs = {}; x = self.px0 + 20 * F
        for k_, label in (("episode", T("Episode")), ("voice", T("Voice"))):
            b = Button(self, (x, self.py0 + 11 * F - 66 * F, 190 * F, 66 * F), self._tab_painter(k_, label), label); b.clicked.connect(lambda _=False, k=k_: self.set_tab(k)); self.tabs[k_] = b; x += 200 * F
        self.content = QScrollArea(self); self.content.setFrameShape(QFrame.NoFrame); self.content.setWidgetResizable(True)
        self.content.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.content.setStyleSheet("QScrollArea{background:transparent}QScrollArea>QWidget>QWidget{background:transparent}" + scroll_qss(window.image_cache))
        self.content.viewport().setAutoFillBackground(False)
        lr = self.legend_rect(); self.record = 0; self.record_tabs = []
        for i in range(3):      # Legend Record 1 to 3 (CharacterProfileText.csv), tabs 170x52 at the window 527 wide in the game
            b = Button(self, (lr.x() + 3 + i * 116, lr.y() - 33, 114, 35), self._record_painter(i), "Legend Record %d" % (i + 1)); b.clicked.connect(lambda _=False, i=i: self.set_record(i)); self.record_tabs.append(b)
        self.legend = QLabel(self); self.legend.setWordWrap(True); self.legend.setAlignment(Qt.AlignTop | Qt.AlignLeft); self.legend.setFont(font(14, False))
        self.legend.setStyleSheet("QLabel{color:#5a3a22;background:transparent}")
        self.legend_scroll = QScrollArea(self); self.legend_scroll.setWidget(self.legend); self.legend_scroll.setWidgetResizable(True); self.legend_scroll.setFrameShape(QFrame.NoFrame)
        self.legend_scroll.setStyleSheet("QScrollArea{background:transparent}" + scroll_qss(window.image_cache)); self.legend_scroll.viewport().setAutoFillBackground(False)
        self.legend_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.legend_scroll.verticalScrollBar().setSingleStep(8)      # two lines per step of the wheel
        self.gear = GearMenu(self); self.set_tab("episode")
        if self.data:
            start = next((i for i, c in enumerate(self.data) if c["base"] == window.opt_value("char_sel", "")), 0)
            self.names.setCurrentRow(start)

    def legend_rect(self):
        return QRectF(self.px0 + 28 * F, self.py0 + (560 - 22 - 205) * F, 496 * F - 56 * F, 205 * F)

    def _tab_painter(self, k, label):
        def m(p, r, h, d):
            on = self.tab == k; q = r if on else r.adjusted(0, 8 * F, 0, 0)
            nine_slice(p, "ui_tab_red_02" if on else "ui_tab_white_02", q, scale=F)
            ic = {"episode": ("ui_icon_episode_", 40, 32, "ui_font_episode_", 101, 33), "voice": ("ui_icon_voice_", 28, 36, "ui_font_voice_", 74, 28)}[k]
            s = "on" if on else "off"; x = q.center().x() - (ic[1] + 8 + ic[4]) * F / 2; y = q.center().y() - 4 * F
            draw_sprite(p, ic[0] + s, QRectF(x, y - ic[2] * F / 2, ic[1] * F, ic[2] * F)); draw_sprite(p, ic[3] + s, QRectF(x + (ic[1] + 8) * F, y - ic[5] * F / 2, ic[4] * F, ic[5] * F))
        return m

    def _record_painter(self, i):
        def m(p, r, h, d):
            on = self.record == i; s = "on" if on else "off"; k = 0.67; q = r.adjusted(2.5, 3, -2.5, -5) if on else r
            nine_slice(p, "ui_tab_legend_01" if on else "ui_tab_legend_off", q, scale=k)
            draw_sprite(p, "ui_icon_legend_" + s, QRectF(r.x() + 15, r.y() + 6, 28 * k, (32 if on else 36) * k)); draw_sprite(p, "ui_font_legend%02d_%s" % (i + 1, s), QRectF(r.x() + 37, r.y() + 3, 87 * k, 41 * k))
        return m

    def set_record(self, i):
        c = self.data[self.sel] if self.data else {}; l = c.get("records") or []; self.record = min(i, max(0, len(l) - 1))
        for j, b in enumerate(self.record_tabs): b.setVisible(j < max(1, len(l))); b.update()
        self.legend.setText(l[self.record] if l else ""); self.legend_scroll.verticalScrollBar().setValue(0)

    def filter(self, s):
        """Search field: every word must occur in the name or version."""
        w = s.lower().split()
        for i in range(self.names.count()):
            it = self.names.item(i); it.setHidden(not all(x in it.text().lower() for x in w))
        if self.names.currentItem() and not self.names.currentItem().isHidden(): self.names.scrollToItem(self.names.currentItem())

    def set_tab(self, k):
        self.tab = k
        for b in self.tabs.values():
            b.update()
        self._build_content(); self.update()

    def mousePressEvent(self, e):
        """The character is tapped: one of its lines at random, like in the game."""
        q = e.position(); l = tap_lines(self.data[self.sel]["voices"]) if self.data and e.button() == Qt.LeftButton and 318 < q.x() < self.px0 and self.figure.hit(q.x(), q.y()) else []
        if l: self.f.play_voice(random.choice(l), self.figure)
        else: super().mousePressEvent(e)

    def select(self, i):
        if i < 0 or i >= len(self.data):
            return
        self.sel = i; c = self.data[i]; self.f.opt_set("char_sel", c["base"])
        self.set_record(0); self._build_content(); self.update()
        self.figure.voice_text = ""; self.figure.set_image(None); self.f.show_figure(c.get("stand"), self.figure)

    def _build_content(self):
        c = self.data[self.sel] if self.data else None
        w = QWidget(); w.setAttribute(Qt.WA_TranslucentBackground); w.setStyleSheet("background:transparent")
        width_ = int(496 * F - 54 * F - 14)
        if c and self.tab == "episode":
            v = QVBoxLayout(w); v.setContentsMargins(0, 4, 0, 4); v.setSpacing(int(8 * F))
            for i, e in enumerate(c["episodes"]):
                b = Button(None, (0, 0, width_, 58 * F), self._episode_painter(i, e["title"]), e["title"]); b.setFixedSize(width_, int(58 * F))
                b.setEnabled(self.f.scene_available(e["adv"])); b.clicked.connect(lambda _=False, j=i: self.f.play_character(self.sel, j)); v.addWidget(b, 0, Qt.AlignHCenter)
            v.addStretch(1)
        elif c and self.tab == "voice":
            g = QGridLayout(w); g.setContentsMargins(0, 4, 0, 4); g.setSpacing(int(8 * F))
            bw = (width_ - int(8 * F)) // 2
            for i, vo in enumerate(c["voices"]):
                b = Button(None, (0, 0, bw, 46 * F), self._voice_painter(vo), vo["parts"][0]["text"]); b.setFixedSize(bw, int(46 * F))
                b.clicked.connect(lambda _=False, x=vo: self.f.play_voice(x, self.figure)); g.addWidget(b, i // 2, i % 2)
            g.setRowStretch(len(c["voices"]) // 2 + 1, 1)
        self.content.setWidget(w)
        top = self.py0 + 24 * F; bottom = self.py0 + (560 - 22) * F - (205 + 41 + 6) * F
        self.content.setGeometry(int(self.px0 + 28 * F), int(top), int(496 * F - 50 * F), int(bottom - top))
        lr = self.legend_rect()
        self.legend_scroll.setGeometry(int(lr.x() + 16 * F), int(lr.y() + 14 * F), int(lr.width() - 22 * F), int(lr.height() - 22 * F))
        self.legend.setFixedWidth(int(lr.width() - 22 * F - 12))

    def _episode_painter(self, i, title):
        ep = self.data[self.sel]["episodes"][i]
        name = "CharaStoryEpisodeListPlate" + "ABC"[min(max(int(ep.get("button", 1)), 1), 3) - 1]      # StoryList.ButtonType 1..3

        def m(p, r, h, d):
            k = r.height() / max(1.0, float(G.pm(name).height() or 1)); b = G.border(name)
            nine_slice(p, name, r, scale=k)
            x0 = r.x() + b["l"] * k + 6; w = r.width() - (b["l"] + b["r"]) * k + b["r"] * k * 0.55 - 12
            plain_text(p, QRectF(x0, r.y(), w, r.height()), QFontMetricsF(font(17 * F)).elidedText(title, Qt.ElideRight, w), 17 * F); scene_mark(p, self.f.scene_mark([ep["adv"]]), r.right() - 8, r.center().y())
        return m

    def _voice_painter(self, vo):
        def m(p, r, h, d):
            name = "ActiveVoicePlate" if self.f.voice_playing(vo) else "NormalVoicePlate"
            k = r.height() / max(1.0, float(G.pm(name).height() or 1)); b = G.border(name)
            nine_slice(p, name, r, scale=k)
            x0 = r.x() + b["l"] * k * 0.62; w = r.right() - b["r"] * k * 0.4 - x0
            plain_text(p, QRectF(x0, r.y(), w, r.height()), QFontMetricsF(font(14 * F)).elidedText(vo["name"], Qt.ElideRight, w), 14 * F)
        return m

    def paintEvent(self, _e):
        p = QPainter(self); p.setRenderHint(QPainter.SmoothPixmapTransform); p.setRenderHint(QPainter.Antialiasing)
        self.layers(p, self._paint_back, self.figure.paint, self._paint_front, (self.sel, self.figure.voice_text))

    def _paint_back(self, p):
        p.fillRect(QRectF(0, 0, W, H), QColor("#c9b79a"))
        cover(p, G.res(self.f.images.find("bg_story", "background/materials")), QRectF(0, 0, W, H))

    def _paint_front(self, p):
        self.header(p, T("Char Story"))
        nine_slice(p, "CharaListPlate01_rep", QRectF(18, 74, 300, 470), scale=0.6)
        if self.data:
            c = self.data[self.sel]
            outlined_text(p, QRectF(340, 640, 520, 40), "%s (%s)" % (c["name"], c["version"]) if c["version"] != "base" else c["name"], 30)
        else:
            outlined_text(p, QRectF(340, 330, 520, 60), T("Master texts missing (Data\\Master\\Master_Tables.zip)"), 18)
        nine_slice(p, "CharaListPlate01_rep", QRectF(self.px0, self.py0, 496 * F, 560 * F), scale=0.6 * F)
        nine_slice(p, "ui_window_legend", self.legend_rect(), scale=0.6 * F)
        if self.figure.voice_text:
            r = QRectF(324, 512, 526, 108)      # wider to the left only: the text stays where it is and keeps clear of the tail and the outline
            nine_slice(p, "reprint_event_baloon", r) or p.fillRect(r, QColor(255, 255, 255, 220))
            plain_text(p, r.adjusted(70, 8, -30, -8), self.figure.voice_text, 15, BROWN, Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap, False)

    def on_enter(self):
        if self.data:
            self.f.show_figure(self.data[self.sel].get("stand"), self.figure)


# ------------------------------------------------------------------ Story Theater
class TheaterPage(Page):
    """AlbumPage: tabs Main Pt.1 / Pt.2 / Sub, film strip on the right, screen image + summary on the left. Play = album player order."""
    KEYS = ("main1", "main2", "sub")

    def __init__(self, window):
        super().__init__(window)
        self.data = window.theater; self.tab = 0; self.sel = 0
        self.back = sprite_button(self, (20, 14, 82, 46), "CommonButtonReturn", T("Back")); self.back.clicked.connect(lambda: window.show_page("char"))
        self.tab_buttons = []
        for i, (n, label) in enumerate((("main_1st", T("Main Quest Pt.1")), ("main_2nd", T("Main Quest Pt.2")), ("sub", T("Sub Quest")))):
            b = Button(self, (115 + i * 162, 82, 156, 64), lambda p, r, h, d, j=i, n=n: draw_sprite(p, "ui_Album_%s_%s" % (n, "on" if self.tab == j else "off"), r), label)
            b.clicked.connect(lambda _=False, j=i: self.set_tab(j)); self.tab_buttons.append(b)
        self.scroll = QScrollArea(self); self.scroll.setGeometry(799 - 14, 40, 408 + 28, 640); self.scroll.setFrameShape(QFrame.NoFrame); self.scroll.setWidgetResizable(True)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea{background:transparent}"); self.scroll.viewport().setAutoFillBackground(False)
        up = sprite_button(self, (1212, 486, 56, 56), "ui_Album_Block_Btn", T("Scroll up"))
        up.painter = lambda p, r, h, d: (p.save(), p.translate(r.center()), p.rotate(180), p.translate(-r.center()), draw_sprite(p, "ui_Album_Block_Btn", r), p.restore())
        down = sprite_button(self, (1212, 586, 56, 56), "ui_Album_Block_Btn", T("Scroll down"))
        sbar = self.scroll.verticalScrollBar(); up.clicked.connect(lambda: sbar.setValue(sbar.value() - 136 * 3)); down.clicked.connect(lambda: sbar.setValue(sbar.value() + 136 * 3))
        self.gear = GearMenu(self)
        self.set_tab(0)

    def set_tab(self, j):
        self.tab = j; self.sel = 0
        for b in self.tab_buttons:
            b.update()
        w = QWidget(); w.setStyleSheet("background:transparent"); v = QVBoxLayout(w); v.setContentsMargins(14, 22, 14, 22); v.setSpacing(8)
        for i, e in enumerate(self.data.get(self.KEYS[j], [])):
            v.addWidget(_FilmStrip(self, i, e))
        v.addStretch(1); self.scroll.setWidget(w); self.update()

    def select(self, i):
        self.sel = i; self.scroll.widget().update(); self.update()

    def entry(self):
        l = self.data.get(self.KEYS[self.tab], [])
        return l[self.sel] if 0 <= self.sel < len(l) else None

    def paintEvent(self, _e):
        p = QPainter(self); p.setRenderHint(QPainter.SmoothPixmapTransform); p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#1c1814"))
        cover(p, G.res(self.f.images.find("bg_album", "background/materials")), QRectF(0, 0, W, H))
        draw_sprite(p, "ui_Album_curtain_L", QRectF(-20, 0, 124, 720)); draw_sprite(p, "ui_Album_curtain_R", QRectF(618, 0, 168, 720))
        self.header(p, T("Story Theater"), 330)
        nine_slice(p, "ui_Album_Edge", QRectF(96, 150, 517, 305), opacity=0.3)
        e = self.entry()
        sr = QRectF(115, 166, 480, 272); p.fillRect(sr, QColor("#5c5954"))
        if e:
            pm = G.res(self.f.images.find(e["screen"], "ui/components/pages/album"))
            if not pm.isNull():
                p.drawPixmap(sr, pm, QRectF(pm.rect()))
            outlined_text(p, QRectF(125, 262, 460, 26), e["no"] + (" - " + T("Japanese only") if e.get("jp") else ""), 18)
            outlined_text(p, QRectF(125, 288, 460, 32), e["title"], 22)
            nine_slice(p, "ui_Album_line", QRectF(128, 324, 453, 8))
            plain_text(p, QRectF(232, 472, 370, 210), e["summary"], 18, QColor(0, 0, 0, 150), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap)
            plain_text(p, QRectF(230, 470, 370, 210), e["summary"], 18, WHITE, Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap)


class _FilmStrip(QWidget):
    def __init__(self, page, i, e):
        super().__init__(); self.s = page; self.i = i; self.e = e; self.setFixedSize(408, 128); self.setCursor(Qt.PointingHandCursor)
        self.play = Button(self, (279, 16, 86, 46), self._play_painter, T("Play")); self.play.setEnabled(any(page.f.scene_available(x) for x in e["scenes"]))
        self.play.clicked.connect(lambda: (page.select(i), page.f.play_theater(page.KEYS[page.tab], i)))

    @staticmethod
    def _play_painter(p, r, h, d):
        nine_slice(p, "ui_Album_button_Plate", r)
        draw_sprite(p, "ui_Album_button", QRectF(r.center().x() - 9, r.center().y() - 11.5, 18, 23))

    def mousePressEvent(self, _e):
        self.s.select(self.i)

    def paintEvent(self, _e):
        """Painted once, then copied: a part of the row lies over the moving picture and is painted again with every picture."""
        p = QPainter(self); k = p.deviceTransform().m11(); key = (self.s.sel == self.i, round(k, 4))
        if getattr(self, "_pic", (None,))[0] != key:
            pm = QPixmap(max(1, int(round(self.width() * k))), max(1, int(round(self.height() * k)))); pm.fill(Qt.transparent); q = QPainter(pm); q.scale(pm.width() / self.width(), pm.height() / self.height()); self._paint(q); q.end(); self._pic = (key, pm)
        p.drawPixmap(self.rect(), self._pic[1])

    def _paint(self, p):
        p.setRenderHint(QPainter.SmoothPixmapTransform); p.setRenderHint(QPainter.Antialiasing)
        if self.s.sel == self.i:
            nine_slice(p, "ui_Album_film_on", QRectF(-12, -12, 432, 152), opacity=0.85)
        p.fillRect(QRectF(29, 9, 351, 109), QColor("#c9baa3"))
        pm = G.res(self.s.f.images.find(self.e["thumb"], "ui/components/pages/album"))
        if not pm.isNull():
            cover(p, pm, QRectF(29, 9, 224, 109))
        nine_slice(p, "ui_Album_Film_01", QRectF(0, 0, 408, 128))
        outlined_text(p, QRectF(41, 63, 332, 20), self.e["no"] + (" - JP" if self.e.get("jp") else ""), 13, align=Qt.AlignLeft | Qt.AlignVCenter)
        outlined_text(p, QRectF(41, 84, 332, 24), self.e["title"], 16, align=Qt.AlignLeft | Qt.AlignVCenter); scene_mark(p, self.s.f.scene_mark(self.e["scenes"]), 246, 30)


# ------------------------------------------------------------------ Reprint Events
TILING = "#f6ecd0"      # colour of TilingPlate and Dot01 in ReEventIndexPage (0.965, 0.925, 0.816)


class ReprintPage(Page):
    """ReEvent list: events by year (year selector like the game), event background + event character on the left."""
    def __init__(self, window):
        super().__init__(window)
        self.data = window.reprint; self.years = list(self.data.keys()); self.yi = 0; self.sel = 0
        self.back = sprite_button(self, (20, 14, 82, 46), "CommonButtonReturn", T("Back")); self.back.clicked.connect(lambda: window.show_page("char"))
        self.figure = FigureView(self, right=868)
        self.scroll = QScrollArea(self); self.scroll.setGeometry(872, 72, 400, 532); self.scroll.setFrameShape(QFrame.NoFrame); self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.scroll.setStyleSheet("QScrollArea{background:transparent}" + scroll_qss(window.image_cache))
        self.scroll.viewport().setAutoFillBackground(False)
        self.minus = Button(self, (900, 631, 72, 46), self._year_painter("ー", lambda: self.yi > 0), T("Previous year")); self.minus.clicked.connect(lambda: self.change_year(-1))
        self.plus = Button(self, (1166, 631, 72, 46), self._year_painter("+", lambda: self.yi < len(self.years) - 1), T("Next year")); self.plus.clicked.connect(lambda: self.change_year(1))
        self.story = Button(self, (720, 556, 138, 152), lambda p, r, h, d: draw_sprite(p, "reprint_story_button", r.adjusted(3, 3, -3, -3) if d else r), T("Play"))
        self.story.clicked.connect(self._open_parts); self.parts = PartsWindow(self)
        self.gear = GearMenu(self)
        self.change_year(0)

    def _year_painter(self, z, on):
        def m(p, r, h, d):
            if not on():
                p.setOpacity(0.6)
            nine_slice(p, "CommonSelectButton", r)
            outlined_text(p, r, z, 26)
        return m

    def change_year(self, d):
        if not self.years:
            return
        self.yi = max(0, min(len(self.years) - 1, self.yi + d)); self.sel = 0
        w = QWidget(); w.setStyleSheet("background:transparent"); v = QVBoxLayout(w); v.setContentsMargins(0, 2, 0, 12); v.setSpacing(16)
        for i, e in enumerate(self.data[self.years[self.yi]]):
            v.addWidget(_EventRow(self, i, e))
        v.addStretch(1); self.scroll.setWidget(w); self.minus.update(); self.plus.update(); self._show_figure(); self.update()

    def entry(self):
        l = self.data.get(self.years[self.yi], []) if self.years else []
        return l[self.sel] if 0 <= self.sel < len(l) else None

    def select(self, i):
        self.sel = i; self.scroll.widget().update(); self._show_figure(); self.update()

    def _open_parts(self):
        e = self.entry()
        if e: self.parts.open(e["name"], e["scenes"], lambda k, y=self.years[self.yi], i=self.sel: self.f.play_reprint(y, i, k), e.get("parts"))

    def _show_figure(self):
        e = self.entry(); self.figure.set_image(None); self.story.setEnabled(bool(e) and any(self.f.scene_available(x) for x in e["scenes"]))
        if e and self.isVisible(): self.f.show_event(e, self.figure)

    def on_enter(self):
        self._show_figure()

    def paintEvent(self, _e):
        p = QPainter(self); p.setRenderHint(QPainter.SmoothPixmapTransform); p.setRenderHint(QPainter.Antialiasing)
        e = self.entry(); x = watch_event.PREFAB_X if e and e.get("prefab") else 0.0
        self.layers(p, lambda q: None, lambda q, k: self.figure.paint(q, k, x), self._paint_front, (self.yi, self.sel))

    def _paint_front(self, p):
        """In front of the event picture: list ground, balloon, mascot, date plate, like the game's layer order."""
        e = self.entry()
        p.save(); p.setOpacity(0.9); g = G.tinted("Guild_Effect_LowerGradation", "#faf3e1"); p.drawPixmap(QRectF(0, 560, 868, 160), g, QRectF(g.rect())); p.restore()
        tile(p, "reprint_pattern", QRectF(860, 0, 420, 720), 128, 128, tint=TILING)
        tile(p, "dot_pattern_side", QRectF(780, 0, 88, 720), 88, 12, tint=TILING)
        self.header(p, T("Reprint Events"), 330)
        yr = QRectF(884, 622, 370, 64); nine_slice(p, "CommonPlateWhite", yr)
        cr = QRectF(990, 634, 158, 40); nine_slice(p, "CommonSubPlateC02", cr)
        outlined_text(p, cr, self.years[self.yi] if self.years else "", 26)
        if not e: return
        pm = _event_logo(self.f, e)
        if pm.isNull(): outlined_text(p, QRectF(24, 84, 640, 50), e["name"], 30, align=Qt.AlignLeft | Qt.AlignVCenter)
        else: _fit(p, pm, QRectF(24, 78, 330, 165), False)
        if e["summary"]:
            br = QRectF(170, 560, 500, 96); nine_slice(p, "reprint_event_baloon", br)
            plain_text(p, br.adjusted(48, 6, -30, -6), e["summary"], 19, BROWN, Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap)
            p.save(); p.translate(170, 540); p.scale(-1, 1)
            draw_sprite(p, "reprint_littly_wing_left", QRectF(70, 0, 85, 105)); draw_sprite(p, "reprint_littly_wing_right", QRectF(10, 10, 58, 99)); draw_sprite(p, "reprint_littly", QRectF(18, 10, 114, 143))
            p.restore()


def _event_logo(window, e):
    return G.res(window.images.find(e["logo"], "ui/event/banner")) if e.get("logo") else QPixmap()


def _fit(p, pm, r, centre=True):
    """Whole picture inside r, centred or in the upper left corner."""
    k = min(r.width() / pm.width(), r.height() / pm.height()); w, h = pm.width() * k, pm.height() * k
    p.drawPixmap(QRectF(r.center().x() - w / 2 if centre else r.x(), r.center().y() - h / 2 if centre else r.y(), w, h), pm, QRectF(pm.rect()))


class _EventRow(QWidget):
    """One event of the list: card with the logo, above it the dates. A click selects, a double click plays."""
    def __init__(self, page, i, e):
        super().__init__(); self.s = page; self.i = i; self.e = e; self.setFixedSize(388, 176); self.setCursor(Qt.PointingHandCursor); self.setToolTip(e["name"])

    def mousePressEvent(self, _e):
        self.s.select(self.i)

    def mouseDoubleClickEvent(self, _e):
        if self.s.story.isEnabled():
            self.s.f.play_reprint(self.s.years[self.s.yi], self.i)

    def paintEvent(self, _e):
        """Painted once, then copied."""
        p = QPainter(self); k = p.deviceTransform().m11(); key = (self.s.sel == self.i, round(k, 4))
        if getattr(self, "_pic", (None,))[0] != key:
            pm = QPixmap(max(1, int(round(self.width() * k))), max(1, int(round(self.height() * k)))); pm.fill(Qt.transparent); q = QPainter(pm); q.scale(pm.width() / self.width(), pm.height() / self.height()); self._paint(q); q.end(); self._pic = (key, pm)
        p.drawPixmap(self.rect(), self._pic[1])

    def _paint(self, p):
        p.setRenderHint(QPainter.SmoothPixmapTransform); p.setRenderHint(QPainter.Antialiasing)
        on = self.s.sel == self.i; e = self.e; r = QRectF(10, 16, 366, 156); path = QPainterPath(); path.addRoundedRect(r, 16, 16)
        p.fillPath(path, QColor(255, 252, 243) if on else QColor(255, 255, 255, 150)); p.setPen(QPen(QColor("#ff8a2a" if on else "#d7c49a"), 5 if on else 2)); p.drawPath(path)
        pm = _event_logo(self.s.f, e)
        if pm.isNull(): plain_text(p, r.adjusted(20, 16, -20, -8), e["name"], 18, BROWN, Qt.AlignCenter | Qt.TextWordWrap)
        else: _fit(p, pm, r.adjusted(28, 20, -28, -6))
        if e["release"]:
            d = QRectF(24, 0, 338, 32); draw_sprite(p, "CommonPlateLabelA", d); outlined_text(p, d, e["release"].replace(" held", "").replace(" (Japan)", ""), 15, width_=1.8)
        if e.get("jp"): c = QRectF(r.right() - 48, r.bottom() - 34, 38, 24); nine_slice(p, "CommonSubPlateC02", c, scale=0.8); plain_text(p, c, "JP", 13, BROWN, Qt.AlignCenter)
        scene_mark(p, self.s.f.scene_mark(e["scenes"]), r.right() - 12, 52)
