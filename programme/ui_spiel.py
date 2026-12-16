"""Spiel-Oberflaeche fuer Qt (PySide6): Tasten, Rahmen, Haken, Balken und Listen im Stil des Spiels. Alle Grafiken stammen aus dem UI-Atlas des Spiels und liegen fest im Programm (programme\\skin\\,
erzeugt von skin_bauen.py). Fehlt das Skin-Paket, wird es einmalig aus resource gebaut (wenn ein resource-Pfad bekannt ist); gelingt auch das nicht, laeuft die Oberflaeche in schlichten Farben und meldet das in fehlt_skin()."""
import json
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QCheckBox, QFrame, QLabel, QProgressBar, QPushButton, QSizePolicy

SKIN = Path(__file__).resolve().parent / "skin"
BRAUN = QColor(98, 70, 48); CREME = QColor(250, 244, 232)
_meta = None; _cache = {}


def skin_da():
    return (SKIN / "skin.json").is_file()


def skin_sicherstellen(resource=None):
    """True, wenn das Skin-Paket vorhanden ist (sonst einmalig aus resource bauen)."""
    if skin_da():
        return True
    if resource:
        try:
            from skin_bauen import bauen
            bauen(resource, SKIN); return skin_da()
        except BaseException:      # noqa: BLE001 - SystemExit aus bauen(): ohne Skin weiterlaufen
            return False
    return False


def meta(name):
    global _meta
    if _meta is None:
        _meta = json.loads((SKIN / "skin.json").read_text(encoding="utf-8")) if skin_da() else {}
    return _meta.get(name)


def pm(name):
    if name not in _cache:
        _cache[name] = QPixmap(str(SKIN / (name + ".png")))
    return _cache[name]


def neun(p, name, r, hoehe=None):
    """Zeichnet Skin-Element 'name' in Rechteck r (QRectF) als 9-Felder-Bild mit den Spiel-Raendern. Ist hoehe gesetzt und die Raender oben/unten 0, wird das Bild auf diese Hoehe skaliert."""
    m = meta(name); src = pm(name)
    if not m or src.isNull():
        return False
    W, H = src.width(), src.height(); l, t, rr, b = m["l"], m["t"], m["r"], m["b"]
    x0, y0, w, h = r.x(), r.y(), r.width(), r.height()
    sy = 1.0
    if t == 0 and b == 0:
        sy = h / H
    sx = sy if (t == 0 and b == 0) else 1.0
    L, R, T, B = l * sx, rr * sx, t, b
    if L + R > w:                      # zu schmal: Raender anteilig kuerzen
        f = w / (L + R); L *= f; R *= f
    if T + B > h:
        f = h / (T + B); T *= f; B *= f
    xs = [(0, l, x0, L), (l, W - l - rr, x0 + L, w - L - R), (W - rr, rr, x0 + w - R, R)]
    ys = [(0, t, y0, T), (t, H - t - b, y0 + T, h - T - B), (H - b, b, y0 + h - B, B)] if (t or b) else [(0, H, y0, h)]
    for sxp, sw, dx, dw in xs:
        for syp, sh, dy, dh in ys:
            if sw > 0 and sh > 0 and dw > 0 and dh > 0:
                p.drawPixmap(QRectF(dx, dy, dw, dh), src, QRectF(sxp, syp, sw, sh))
    return True


def schrift(groesse=11, fett=True):
    f = QFont(); f.setFamilies(["Meiryo UI", "Segoe UI", "Yu Gothic UI", "Arial Rounded MT Bold", "Noto Sans CJK JP", "DejaVu Sans"]); f.setPixelSize(int(groesse * 1.35)); f.setBold(fett)
    return f


def kontur_text(p, rect, text, font, fuell, kontur, breite=3.0, ausrichtung=Qt.AlignCenter):
    """Text mit Umrandung wie in den Spieltasten."""
    from PySide6.QtGui import QFontMetricsF
    fm = QFontMetricsF(font); tw = fm.horizontalAdvance(text)
    x = rect.x() + (rect.width() - tw) / 2 if ausrichtung & Qt.AlignHCenter else rect.x()
    y = rect.y() + (rect.height() + fm.ascent() - fm.descent()) / 2
    path = QPainterPath(); path.addText(QPointF(x, y), font, text)
    p.setRenderHint(QPainter.Antialiasing, True)
    if kontur is not None:
        p.strokePath(path, QPen(kontur, breite, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.fillPath(path, fuell)


FARBEN = {"blau": ("btn_blau", QColor(255, 255, 255), QColor(28, 78, 170)), "orange": ("btn_orange", QColor(255, 255, 255), QColor(190, 96, 20)),
          "rot": ("btn_rot", QColor(255, 255, 255), QColor(165, 36, 30)), "beige": ("btn_beige", BRAUN, None)}


class Taste(QPushButton):
    """Spiel-Taste (blau = Hauptaktion, orange, rot = Abbruch, beige = Nebenaktion)."""
    def __init__(self, text="", farbe="blau", parent=None):
        super().__init__(text, parent); self.farbe = farbe; self.setCursor(Qt.PointingHandCursor); self.setMinimumHeight(52); self.setMinimumWidth(150); self.setFocusPolicy(Qt.TabFocus)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

    def paintEvent(self, _e):
        p = QPainter(self); p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        skin, fuell, kontur = FARBEN[self.farbe]; an = self.isEnabled()
        r = QRectF(2, 2, self.width() - 4, self.height() - 4)
        if self.isDown(): r.translate(0, 2)
        if not neun(p, skin if an else "btn_aus", r):
            p.fillRect(self.rect(), QColor(200, 200, 200))
        if an and self.underMouse() and not self.isDown():
            p.setCompositionMode(QPainter.CompositionMode_Plus); p.fillRect(self.rect(), QColor(22, 22, 22, 0)); p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        f = schrift(12); r2 = QRectF(r)
        if an:
            kontur_text(p, r2, self.text(), f, fuell, kontur)
        else:
            kontur_text(p, r2, self.text(), f, QColor(150, 140, 128), None)
        if self.hasFocus():
            p.setPen(QPen(QColor(255, 255, 255, 200), 2, Qt.DotLine)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(QRectF(8, 6, self.width() - 16, self.height() - 12), 18, 18)


class Haken(QCheckBox):
    """Haken-Feld mit Rahmen und Haekchen aus dem Spiel."""
    def __init__(self, text="", parent=None):
        super().__init__(text, parent); self.setCursor(Qt.PointingHandCursor); self.setMinimumHeight(34)

    def paintEvent(self, _e):
        p = QPainter(self); p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        k = 30; box = QRectF(2, (self.height() - k) / 2, k, k)
        neun(p, "haken_rahmen", box)
        if self.isChecked():
            h = pm("haken")
            if not h.isNull():
                s = k * 1.15; p.drawPixmap(QRectF(box.center().x() - s / 2, box.center().y() - s * 0.42, s, s * h.height() / h.width()), h, QRectF(0, 0, h.width(), h.height()))
        p.setFont(schrift(11)); p.setPen(BRAUN)
        p.drawText(QRectF(k + 12, 0, self.width() - k - 12, self.height()), Qt.AlignVCenter | Qt.AlignLeft | Qt.TextWordWrap, self.text())

    def sizeHint(self):
        s = super().sizeHint(); s.setHeight(max(s.height(), 34)); return s

    def hitButton(self, pos):
        return self.rect().contains(pos)


class Balken(QProgressBar):
    """Fortschrittsbalken mit Spiel-Rahmen und blauer Fuellung."""
    def __init__(self, parent=None):
        super().__init__(parent); self.setTextVisible(False); self.setFixedHeight(26); self.setRange(0, 100)

    def paintEvent(self, _e):
        p = QPainter(self); p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        r = QRectF(0, 3, self.width(), 20)
        span = (self.maximum() - self.minimum()) or 1; f = max(0.0, min(1.0, (self.value() - self.minimum()) / span))
        neun(p, "balken_rahmen", r)
        if f > 0:
            fw = max(18.0, (r.width() - 10) * f); neun(p, "balken_fuell", QRectF(r.x() + 5, r.y() + 3, fw, r.height() - 6))


class Platte(QFrame):
    """Rahmenplatte (cremefarbene Spiel-Platte mit Goldrand)."""
    def __init__(self, parent=None, art="panel"):
        super().__init__(parent); self.art = art; self.setAttribute(Qt.WA_StyledBackground, False)

    def paintEvent(self, _e):
        p = QPainter(self); p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        if not neun(p, self.art, QRectF(0, 0, self.width(), self.height())):
            p.fillRect(self.rect(), CREME)


class Kopf(QFrame):
    """Titelleiste: Spiel-Rosette, Titel mit Kontur, Zierlinie."""
    def __init__(self, titel, unter="", parent=None):
        super().__init__(parent); self.titel = titel; self.unter = unter; self.setFixedHeight(84)

    def paintEvent(self, _e):
        p = QPainter(self); p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        k = pm("kopf_kreis")
        if not k.isNull():
            p.drawPixmap(QRectF(10, 6, 95, 95 * k.height() / k.width()), k, QRectF(0, 0, k.width(), k.height()))
        kontur_text(p, QRectF(118, 6, self.width() - 130, 44), self.titel, schrift(19), QColor(255, 255, 255), QColor(120, 78, 40), 4.5, Qt.AlignLeft)
        l = pm("kopf_linie")
        if not l.isNull():
            neun(p, "kopf_linie", QRectF(118, 52, min(320, self.width() - 140), 26))
        if self.unter:
            p.setFont(schrift(10, False)); p.setPen(QColor(120, 96, 74)); p.drawText(QRectF(450, 54, self.width() - 460, 22), Qt.AlignVCenter | Qt.AlignLeft, self.unter)


def hintergrund(p, rect):
    g = QLinearGradient(0, 0, 0, rect.height()); g.setColorAt(0, QColor(196, 226, 250)); g.setColorAt(0.55, QColor(226, 240, 250)); g.setColorAt(1, QColor(250, 240, 224)); p.fillRect(rect, g)


def qss():
    """Gemeinsames Stilblatt fuer Eingabefelder, Listen, Auswahlfelder, Zahlenfelder und Rollbalken (Grafiken aus dem Skin-Paket)."""
    d = str(SKIN).replace("\\", "/")
    def b(n, extra=""):
        m = meta(n) or {"l": 8, "t": 0, "r": 8, "b": 0}
        return "border-image: url(%s/%s.png) %d %d %d %d stretch stretch; border-width: %dpx %dpx %dpx %dpx;%s" % (d, n, m["t"], m["r"], m["b"], m["l"], m["t"], m["r"], m["b"], m["l"], extra)
    braun = "rgb(98,70,48)"
    return """
QLabel { color: %(braun)s; background: transparent; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox { %(feld)s color: %(braun)s; padding: 0px 6px; min-height: 38px; selection-background-color: rgb(255,176,90); selection-color: white; }
QComboBox { padding-right: 24px; }
QComboBox::drop-down { border: none; width: 26px; subcontrol-origin: padding; subcontrol-position: center right; }
QComboBox::down-arrow { image: url(%(d)s/pfeil_ab.png); width: 14px; height: 14px; }
QComboBox QAbstractItemView { background: rgb(252,247,238); color: %(braun)s; border: 2px solid rgb(224,176,80); selection-background-color: rgb(255,176,90); selection-color: white; outline: none; }
QSpinBox::up-button, QDoubleSpinBox::up-button { subcontrol-origin: padding; subcontrol-position: top right; width: 22px; border: none; background: transparent; }
QSpinBox::down-button, QDoubleSpinBox::down-button { subcontrol-origin: padding; subcontrol-position: bottom right; width: 22px; border: none; background: transparent; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image: url(%(d)s/pfeil_auf.png); width: 12px; height: 12px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image: url(%(d)s/pfeil_ab.png); width: 12px; height: 12px; }
QListWidget, QPlainTextEdit { %(liste)s background: transparent; color: %(braun)s; padding: 4px; outline: none; }
QListWidget::item { padding: 5px 8px; border-radius: 8px; }
QListWidget::item:selected { background: rgb(255,176,90); color: white; }
QListWidget::item:hover:!selected { background: rgba(255,200,140,110); }
QScrollBar:vertical { background: transparent; width: 14px; margin: 6px 2px 6px 2px; }
QScrollBar::handle:vertical { %(griff)s min-height: 40px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: rgba(120,90,60,40); border-radius: 3px; }
QToolTip { background: rgb(252,247,238); color: %(braun)s; border: 2px solid rgb(224,176,80); }
""" % {"braun": braun, "d": d, "feld": b("feld"), "liste": b("liste"), "griff": b("griff")}
