#!/usr/bin/env python3
"""LegeClo Studio (Qt) - Handy-Bot, Live-Sync, Bibliothek, Vorschau und Climax-Videos in einer Desktop-App."""
__version__ = "6.4.27-test"      # Programmversion, bei JEDER Änderung erhöhen (siehe Aenderungen.txt)
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent))
import utf8fix  # noqa
import os
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPixmap, QFontMetrics
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QMenu, QComboBox, QDialog, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QFrame, QScrollArea, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
                               QSizePolicy, QSlider, QSpinBox, QSplitter, QStackedWidget, QStyledItemDelegate, QStyle, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

T = lambda x: i18n.tr(x)          # kurzer Name fuer Meldungstexte
import studio_core as core
import studio_views as V
import version
import i18n


class NavDelegate(QStyledItemDelegate):
    """Menuepunkt: Name links, Zaehler (bis 4 Stellen) rechts - nie abgeschnitten, da die Breite des Menues danach berechnet wird."""
    COUNT_ROLE = Qt.UserRole + 1

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        cnt = index.data(self.COUNT_ROLE)
        if cnt in (None, "", 0):
            return
        painter.save()
        r = option.rect.adjusted(0, 0, -16, 0)
        painter.setPen(QColor(ACCENT))
        f = painter.font()
        f.setBold(True)
        painter.setFont(f)
        painter.drawText(r, Qt.AlignRight | Qt.AlignVCenter, str(cnt))
        painter.restore()


BG, PANEL, PANEL2, TEXT, MUTED, ACCENT = "#14161c", "#1d2029", "#252937", "#e8eaf0", "#8b91a3", "#6c8cff"
GREEN, AMBER, RED = "#38c172", "#e6a817", "#e5534b"

QSS = f"""
* {{ font-family: 'Segoe UI', 'Noto Sans', sans-serif; font-size: 13px; color: {TEXT}; }}
QMainWindow, QWidget#root {{ background: {BG}; }}
QWidget#side {{ background: {PANEL}; }}
QListWidget#nav {{ background: transparent; border: none; outline: 0; }}
QListWidget#nav::item {{ padding: 11px 16px; border-radius: 8px; margin: 2px 8px; color: {MUTED}; }}
QListWidget#nav::item:selected {{ background: {PANEL2}; color: {TEXT}; }}
QListWidget#nav::item:hover {{ background: {PANEL2}; }}
QFrame#card {{ background: {PANEL}; border-radius: 12px; }}
QLabel#h1 {{ font-size: 20px; font-weight: 600; }}
QLabel#h2 {{ font-size: 14px; font-weight: 600; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#img {{ background: #0d0f14; border-radius: 8px; color: {MUTED}; }}
QPushButton {{ background: {PANEL2}; border: none; border-radius: 8px; padding: 8px 14px; }}
QPushButton:hover {{ background: #303548; }}
QPushButton:disabled {{ color: #5b6073; }}
QPushButton#primary {{ background: {ACCENT}; color: white; font-weight: 600; }}
QPushButton#primary:hover {{ background: #839fff; }}
QPushButton#primary:disabled {{ background: #2c3350; color: #5b6073; }}
QPushButton#danger {{ background: #5a2a2d; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit {{ background: {PANEL2}; border: 1px solid #323750; border-radius: 8px; padding: 6px 8px; selection-background-color: {ACCENT}; }}
QComboBox QAbstractItemView {{ background: {PANEL2}; selection-background-color: {ACCENT}; }}
QTreeWidget {{ background: {PANEL}; border: none; border-radius: 12px; alternate-background-color: #1a1d26; outline: 0; }}
QTreeWidget::item {{ padding: 5px 4px; }}
QTreeWidget::item:selected {{ background: #2d3552; }}
QHeaderView::section {{ background: {PANEL}; color: {MUTED}; border: none; padding: 8px; }}
QProgressBar {{ background: {PANEL2}; border: none; border-radius: 5px; height: 10px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 5px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: #3a4058; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; width: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: #3a4058; border-radius: 5px; min-width: 30px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; height: 0; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; background: {PANEL2}; border: 1px solid #3a4058; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; }}
QPushButton:pressed {{ background: #12141b; color: #aeb4c6; }}
QPushButton#primary:pressed {{ background: #3f58b8; color: #dfe6ff; }}
QPushButton#danger:pressed {{ background: #3a1a1c; }}
QSplitter::handle {{ background: {PANEL2}; }}
QSplitter::handle:hover {{ background: {ACCENT}; }}
QLabel#flash {{ background: {ACCENT}; color: white; border-radius: 6px; padding: 4px 8px; margin: 6px 12px 0 12px; }}
"""


def card():
    f = QFrame()
    f.setObjectName("card")
    return f


def lbl(text, name=None):
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    return l


def sprach_badge(parent):
    """Kleines Sprachzeichen oben rechts in einem Vorschaubild (Skripttext: EN gruen, sonst orange mit Warnzeichen). Nur Anzeige."""
    b = QLabel("", parent)
    b.setAttribute(Qt.WA_TransparentForMouseEvents)
    b.hide()
    return b


def sprach_badge_setzen(b, parent, sp):
    if sp not in ("en", "ja", "zh", "gemischt"):
        b.hide()
        return
    col = GREEN if sp == "en" else AMBER
    b.setStyleSheet(f"background: rgba(0,0,0,150); color:{col}; border-radius:8px; padding:2px 8px; font-weight:700;")
    b.setText({"en": "EN", "ja": "\u26a0 JP", "zh": "\u26a0 ZH", "gemischt": "\u26a0 JP+EN"}[sp])
    b.setToolTip(i18n.tr("Untertitel englisch") if sp == "en" else i18n.tr("Untertitel nicht englisch - verschwindet von selbst, sobald ein englisches Skript importiert ist."))
    b.adjustSize(); b.move(max(0, parent.width() - b.width() - 8), 8); b.show(); b.raise_()


def chip(text, color):
    l = QLabel(text)
    r, g, b = int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)
    l.setStyleSheet(f"background: rgba({r},{g},{b},40); color:{color}; border-radius:9px; padding:3px 10px; font-weight:600;")
    l.setAlignment(Qt.AlignCenter)
    l.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    return l


def open_path(p):
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))


def make_deselectable(tree):
    """Auswahl in Listen wieder aufheben: Klick auf leere Flaeche oder erneuter Klick auf den einzig markierten Eintrag, sowie Esc."""
    orig = tree.mousePressEvent

    def press(e):
        if e.button() == Qt.LeftButton and not (e.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier)):
            it = tree.itemAt(e.position().toPoint())
            if it is None or (it.isSelected() and len(tree.selectedItems()) == 1):
                tree.clearSelection()
                tree.setCurrentItem(None)
                return
        orig(e)
    tree.mousePressEvent = press
    okey = tree.keyPressEvent

    def key(e):
        if e.key() == Qt.Key_Escape:
            tree.clearSelection()
            return
        okey(e)
    tree.keyPressEvent = key


class Bridge(QObject):
    log = Signal(str)
    library = Signal(object)
    adb = Signal(bool, str)


from video_player import PlayerDialog  # noqa: E402  (Video-Player: video_player.py)


class MiniBars(QWidget):
    """Sechs kleine Balken je Szene: Clips, Bilder, Skript, Stimme, Video, Export (gruen voll, gelb teilweise, rot fehlt, grau offen)."""
    NAMES = ("Clips", "Bilder", "Skript", "Stimme", "Video", "Export")

    def __init__(self, vals):
        super().__init__()
        self.vals = vals          # je Eintrag 0..1 oder None (nicht noetig)
        self.setFixedHeight(14)
        self.setMinimumWidth(96)
        tr = i18n.tr
        self.setToolTip("  ".join("%s %s" % (tr(n), "-" if v is None else "%d%%" % int(100 * v)) for n, v in zip(self.NAMES, vals)))

    def paintEvent(self, e):
        from PySide6.QtGui import QPainter
        p = QPainter(self)
        w = (self.width() - 5 * 3) / 6.0
        for i, v in enumerate(self.vals):
            x = i * (w + 3)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#2a2f40"))
            p.drawRoundedRect(int(x), 3, int(w), 8, 3, 3)
            if v is None:
                continue
            col = GREEN if v >= 1 else (AMBER if v > 0 else "#e5534b")
            p.setBrush(QColor(col))
            p.drawRoundedRect(int(x), 3, int(max(3, w * (v if v > 0 else 1))), 8, 3, 3)


class PBar(QWidget):
    """Leichter Fortschrittsbalken (ohne Stylesheet, damit auch 800+ Zeilen schnell aufgebaut werden)."""
    def __init__(self, pct, col):
        super().__init__()
        self.pct, self.col = pct, col
        self.setFixedHeight(10)

    def paintEvent(self, e):
        from PySide6.QtGui import QPainter
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2a2f40"))
        p.drawRoundedRect(0, 0, self.width(), 10, 5, 5)
        if self.pct > 0:
            p.setBrush(QColor(self.col))
            p.drawRoundedRect(0, 0, max(10, int(self.width() * self.pct / 100.0)), 10, 5, 5)


class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"LegeClo Studio {version.STUDIO_VERSION}")
        self.resize(1320, 800)
        self.cfg = core.load_config()
        self._cfg_msg = self.cfg.pop("_export_fixed", "")
        self.bridge = Bridge()
        self.bridge.log.connect(self.append_log)
        self.bridge.library.connect(self.set_scenes)
        self.bridge.adb.connect(self.set_adb)
        self.jobs = {}
        self.scenes = []
        self.by_key = {}
        self.queue = []
        self.prod_jobs = {}            # Climax-Stem -> Job (laufende Produktionen)
        self.prog = {}                 # Jobname -> (Prozent, Text)
        self.prog_d = {}
        self.last = {}

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        side = QWidget()
        side.setObjectName("side")
        side.setFixedWidth(236)                          # feste Breite: Menue immer vollstaendig sichtbar, nicht verschiebbar
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 18, 0, 12)
        t = lbl("LegeClo Studio", "h1")
        t.setContentsMargins(18, 0, 0, 12)
        sl.addWidget(t)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        for n in ("Charakter-Story", "Story", "Produktion", "Handy & Bot", "Einstellungen", "Protokoll"):
            self.nav.addItem(QListWidgetItem(n))
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)       # Menue: feste Groesse, kein Scrollen/Ziehen
        self.nav.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav.setDragEnabled(False)
        self.nav.setMovement(QListWidget.Static)
        self.nav.setFocusPolicy(Qt.NoFocus)
        self.nav.setItemDelegate(NavDelegate(self.nav))
        self.nav.setTextElideMode(Qt.ElideNone)
        self.nav.setWordWrap(False)
        self.nav.setSelectionMode(QAbstractItemView.SingleSelection)
        self.nav.setDragDropMode(QAbstractItemView.NoDragDrop)
        self.nav.setFixedHeight(self.nav.count() * (self.nav.fontMetrics().height() + 11 + 11 + 2 + 2 + 4) + 8)   # Zeilenhoehe nach Schrift (Padding 11+11, Rand 2+2)
        sl.addWidget(self.nav)
        self.side = side
        self.fit_nav()
        sl.addStretch()
        self.auto_paused = False
        ab = QFrame()
        ab.setObjectName("card")
        abl = QVBoxLayout(ab)
        abl.setContentsMargins(12, 10, 12, 10)
        abl.addWidget(lbl("Automatik", "h2"))
        self.auto_lbl = lbl("", "muted")
        self.auto_lbl.setWordWrap(True)
        abl.addWidget(self.auto_lbl)
        self.auto_btn = QPushButton("Pausieren")
        self.auto_btn.clicked.connect(self.toggle_auto)
        abl.addWidget(self.auto_btn)
        am = QHBoxLayout()
        am.setContentsMargins(8, 0, 8, 6)
        am.addWidget(ab)
        sl.addLayout(am)
        self.adb_lbl = lbl("Handy: prüfe …", "muted")
        self.adb_lbl.setWordWrap(True)
        self.adb_lbl.setContentsMargins(18, 0, 12, 0)
        self.job_lbl = lbl("", "muted")
        self.job_lbl.setWordWrap(True)
        self.job_lbl.setContentsMargins(18, 6, 12, 0)
        self.flash_lbl = lbl("", "flash")
        self.flash_lbl.setWordWrap(True)
        self.flash_lbl.hide()
        self.flash_timer = QTimer(self)
        self.flash_timer.setSingleShot(True)
        self.flash_timer.timeout.connect(self.flash_lbl.hide)
        sl.addWidget(self.flash_lbl)
        sl.addWidget(self.adb_lbl)
        sl.addWidget(self.job_lbl)
        rightw = QWidget()
        rl = QVBoxLayout(rightw)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)
        self.pipe = V.PipelineBar()
        pw = QWidget()
        pl = QVBoxLayout(pw)
        pl.setContentsMargins(22, 14, 22, 0)
        pl.addWidget(self.pipe)
        self.health_row = QHBoxLayout()
        self.health_row.setSpacing(8)
        pl.addLayout(self.health_row)
        rl.addWidget(pw)
        self.pages = QStackedWidget()
        rl.addWidget(self.pages, 1)
        h.addWidget(side)
        h.addWidget(rightw, 1)
        w_phone = self.build_phone()                   # setzt Q_OPTS, wird vom Story-Tab gebraucht
        self.pages.addWidget(self.build_library())
        self.pages.addWidget(self.build_story("story"))
        self.prod_page = V.ProductionPage(self)
        self.pages.addWidget(self.prod_page)
        self.pages.addWidget(w_phone)
        self.pages.addWidget(self.build_settings())
        self.pages.addWidget(self.build_log())
        self.nav.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.nav.setCurrentRow(0)
        for b_ in self.findChildren(QPushButton):
            b_.clicked.connect(lambda _=False, b_=b_: self.flash(b_.text()))
        i18n.set_lang(self.cfg.get("ui_lang", "de"))
        i18n.retranslate(self)
        self.log(version.summary())

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)
        self.slow_timer = QTimer(self)
        self.slow_timer.timeout.connect(self.slow_tick)
        self.slow_timer.start(30000)
        QApplication.instance().installEventFilter(self)
        QTimer.singleShot(300, self.refresh_library)
        QTimer.singleShot(600, self.check_adb)
        QTimer.singleShot(900, self.startup_checks)

    def eventFilter(self, obj, ev):
        """Markierung in der Liste aufheben, wenn irgendwo anders geklickt wird (Menue links, obere Leiste, leere Flaechen).
        Liste, Vorschau/Detailbereich, Auswahl-Leiste und die Knoepfe der Bibliothek behalten die Markierung."""
        try:
            if ev.type() == QEvent.MouseButtonPress and self.tree.selectedItems():
                w = QApplication.widgetAt(ev.globalPosition().toPoint())
                if w is not None and w.window() is self:
                    keep = [self.tree, getattr(self, "_detail", None), getattr(self, "bulk", None)] + list(getattr(self, "_lib_bar", []))
                    p_ = w
                    inside = False
                    while p_ is not None:
                        if any(p_ is k for k in keep if k is not None):
                            inside = True
                            break
                        p_ = p_.parentWidget()
                    if not inside:
                        self.tree.clearSelection()
                        self.tree.setCurrentItem(None)
        except Exception:  # noqa: BLE001
            pass
        return False

    # -------------------------------------------------------- Bibliothek
    def build_library(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(22, 18, 22, 18)
        top = QHBoxLayout()
        top.addWidget(lbl("Charakter-Story", "h1"))
        top.addStretch()
        self.chip_box = QHBoxLayout()
        top.addLayout(self.chip_box)
        v.addLayout(top)
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Suchen (Charakter, Szene) …")
        self.search.textChanged.connect(self.fill_tree)
        self.flt = QComboBox()
        self.flt.addItems(["Handlungsbedarf", "Begonnene", "Alle", "Bereit zum Produzieren", "Fertig produziert", "Noch nicht exportiert", "Exportiert", "Fehlgeschlagen", "Unvollständig", "Nur nicht englisch"])
        self.flt.currentIndexChanged.connect(self.fill_tree)
        b = QPushButton("Aktualisieren")
        b.setToolTip("liest Dateien neu ein und prüft nur die unvollständigen Einträge neu (fehlende Daten); komplette Einträge und ihre Prüfzähler bleiben unverändert. Alles zurücksetzen: \"Prüfung neu beginnen\"")
        b.clicked.connect(lambda: self.restart_check(only_incomplete=True))
        self.chr_cb = QComboBox()
        self.chr_cb.addItem("Alle Charaktere")
        self.chr_cb.setMinimumWidth(150)
        self.chr_cb.currentIndexChanged.connect(self.fill_tree)
        self.sort_cb = QComboBox()
        self.sort_cb.addItems(["Sortieren: Wichtigstes zuerst", "Sortieren: Name", "Sortieren: Fortschritt", "Sortieren: Status"])
        self.sort_cb.currentIndexChanged.connect(self.apply_sort)
        bar.addWidget(self.search, 1)
        bar.addWidget(self.chr_cb)
        bar.addWidget(self.flt)
        self.hide_epi = QCheckBox(i18n.tr("Episoden ausblenden"))
        self.hide_epi.setChecked(bool(self.cfg.get("hide_episodes", False)))
        self.hide_epi.toggled.connect(lambda on: (self.cfg.__setitem__("hide_episodes", bool(on)), core.save_config(self.cfg) if hasattr(core, "save_config") else None, self.fill_tree()))
        bar.addWidget(self.hide_epi)
        bar.addWidget(self.sort_cb)
        bar.addWidget(b)
        b_rc = QPushButton("Prüfung neu beginnen")
        b_rc.setToolTip("setzt die Prüfzähler der unvollständigen Szenen (z. B. fehlendes Skript) zurück und liest alle Dateien neu ein")
        b_rc.clicked.connect(lambda: self.restart_check())
        bar.addWidget(b_rc)
        b_rs = QPushButton("Auswahl neu prüfen")
        b_rs.setToolTip("setzt den Check nur der markierten Zeilen zurück (Prüfzähler) und prüft sie neu (Skripte und Dateien werden neu eingelesen); die übrige Liste bleibt unverändert")
        b_rs.clicked.connect(self.recheck_selected)
        bar.addWidget(b_rs)
        b_ra = QPushButton("Merker zurücksetzen")
        b_ra.setToolTip("löscht den Merker \"fertig/exportiert\" (auch von Hand gesetzte): für die gewählten Szenen, ohne Auswahl für alle. Danach gelten sie als offen, sofern kein Video im Ausgabeordner liegt. Dateien werden nicht gelöscht.")
        b_ra.clicked.connect(self.reset_all)
        bar.addWidget(b_ra)
        v.addLayout(bar)
        self._lib_bar = [self.search, self.chr_cb, self.flt, self.hide_epi, self.sort_cb, b, b_rc, b_rs, b_ra]
        self.overall = QProgressBar()
        v.addWidget(self.overall)
        self.bulk = QFrame()
        self.bulk.setObjectName("card")
        bl = QHBoxLayout(self.bulk)
        bl.setContentsMargins(12, 6, 12, 6)
        self.bulk_lbl = lbl("", "h2")
        bl.addWidget(self.bulk_lbl)
        bl.addStretch()
        for txt, fn in (("Produzieren", self.produce_selected), ("Auswahl neu prüfen", self.recheck_selected), ("Merker zurücksetzen", self.reset_all), ("Neu produzieren", self.reset_selected), ("Fertig umschalten", self.set_complete_selected), ("Exportieren ...", self.export_clicked),
                        ("Untertitel neu schreiben", self.rewrite_subs), ("Auswahl aufheben", lambda: self.tree.clearSelection())):
            bb = QPushButton(txt)
            bb.clicked.connect(lambda _=False, fn=fn: fn())
            bl.addWidget(bb)
        self.bulk.hide()
        v.addWidget(self.bulk)

        sp = QSplitter()
        self.tree = QTreeWidget()
        self.tree.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)      # Balken bleibt immer sichtbar
        self.tree.setColumnCount(8)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.tree_menu)
        self.tree.setHeaderLabels(["Charakter", "Szene", "Fortschritt", "Teile", "Clips", "Bilder", "", "Status"])
        self.tree.setColumnHidden(6, True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        make_deselectable(self.tree)
        self.tree.setSortingEnabled(True)
        self.tree.setColumnWidth(0, 150)
        self.tree.setColumnWidth(1, 60)
        self.tree.setColumnWidth(2, 110)
        self.tree.setColumnWidth(3, 110)
        self.tree.setColumnWidth(4, 50)
        self.tree.setColumnWidth(5, 50)
        self.tree.setColumnWidth(6, 120)
        self.tree.verticalScrollBar().valueChanged.connect(lambda *_: self.attach_t.start(30))
        self.attach_t = QTimer(self)
        self.attach_t.setSingleShot(True)
        self.attach_t.timeout.connect(self.attach_visible)
        self.tree.header().sortIndicatorChanged.connect(lambda *_: self.attach_t.start(60))
        self.tree.itemSelectionChanged.connect(self.show_detail)
        self.tree.itemDoubleClicked.connect(lambda *a: self.play())
        sp.addWidget(self.tree)

        d = card()
        self._detail = d
        dl = QVBoxLayout(d)
        dl.setContentsMargins(16, 16, 16, 16)
        self.d_title = lbl("Szene wählen", "h2")
        dl.addWidget(self.d_title)
        self.d_chip_row = QHBoxLayout()
        dl.addLayout(self.d_chip_row)
        g = QGridLayout()
        self.img_start = lbl("Startbild", "img")
        self.img_end = lbl("Abschlussbild", "img")
        self.img_start.setMinimumSize(160, 90)
        self.img_start.setMaximumSize(1600, 900)
        self.img_start.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.img_start.setAlignment(Qt.AlignCenter)
        self.img_pm = QPixmap()
        self.img_warn = sprach_badge(self.img_start)

        def _rs(e, l=self.img_start):
            # 16:9 folgt dem verfuegbaren Platz (Tabelle ein-/ausblenden -> Bild waechst/schrumpft)
            if not self.img_pm.isNull():
                l.setPixmap(self.img_pm.scaled(l.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
            QLabel.resizeEvent(l, e)
            if self.img_warn.isVisible():
                self.img_warn.move(max(0, l.width() - self.img_warn.width() - 8), 8)
        self.img_start.resizeEvent = _rs
        self.img_start.setCursor(Qt.PointingHandCursor)
        self.img_start.mousePressEvent = lambda e: self.play()
        self.img_end.hide()
        g.addWidget(self.img_start, 0, 0)
        g.setRowMinimumHeight(0, 225)
        dl.addLayout(g, 1)
        self.d_more = QPushButton("Details ▾")
        self.d_more.setCheckable(True)
        self.d_more.setChecked(True)
        self.d_more.toggled.connect(lambda on: (self.d_scroll.setVisible(on), self.d_more.setText(i18n.tr("Details ▾" if on else "Details ▸"))))
        dl.addWidget(self.d_more)
        self.d_info = lbl("", "muted")
        self.d_info.setWordWrap(True)
        self.d_info.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.d_scroll = QScrollArea()                   # lange Checklisten scrollen, statt das Bild zu verdraengen
        self.d_scroll.setWidgetResizable(True)
        self.d_scroll.setFrameShape(QFrame.NoFrame)
        self.d_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.d_scroll.setMinimumHeight(70)
        self.d_scroll.setMaximumHeight(210)
        self.d_scroll.setStyleSheet("QScrollArea{background:transparent;} QScrollArea > QWidget > QWidget{background:transparent;}")
        self.d_scroll.setWidget(self.d_info)
        dl.addWidget(self.d_scroll)
        dl.addStretch()
        bg = QGridLayout()
        bg.setHorizontalSpacing(8)
        bg.setVerticalSpacing(8)
        self.b_prod = QPushButton("Produzieren")
        self.b_prod.setObjectName("primary")
        self.b_prod.clicked.connect(self.produce_selected)
        self.b_play = QPushButton("▶  Ansehen")
        self.b_play.clicked.connect(self.play)
        b_all = QPushButton("Alle bereiten produzieren")
        b_all.clicked.connect(self.produce_all)
        b_re = QPushButton("Fehlgeschlagene neu prüfen")
        b_re.setToolTip("vergisst die Fehler (rot) und versucht diese Szenen erneut zu produzieren")
        b_re.clicked.connect(self.retry_failed)
        b_exp = QPushButton("Exportieren …")
        b_exp.clicked.connect(self.export_clicked)
        b_rst = QPushButton("Neu produzieren")
        b_rst.setToolTip("Merker der markierten Szenen löschen, danach neu bauen")
        b_rst.clicked.connect(self.reset_selected)
        b_xr = QPushButton("Export zurücksetzen")
        b_xr.setToolTip("setzt bei den markierten (oder allen) Videos den Haken 'exportiert' zurück, damit sie erneut exportiert werden können")
        b_xr.clicked.connect(self.reset_export)
        b_sub = QPushButton("Untertitel neu schreiben")
        b_sub.setToolTip("schreibt .ass und .srt aller (bzw. markierter) fertigen Videos mit dem aktuellen Spielernamen neu")
        b_sub.clicked.connect(self.rewrite_subs)
        b_dir = QPushButton("Ordner öffnen")
        b_dir.clicked.connect(lambda: open_path(core.out_dir(self.cfg)))
        b_ph = QPushButton("Aufs Handy")
        b_ph.clicked.connect(self.push_to_phone)
        for i, b in enumerate((self.b_prod, self.b_play, b_all, b_re, b_exp, b_xr, b_rst, b_sub, b_dir, b_ph)):
            b.setMinimumHeight(34)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            bg.addWidget(b, i // 2, i % 2, 1, 2 if i == 9 else 1)
        dl.addLayout(bg)
        self.v_move = QCheckBox("Beim Export verschieben (aus dem Ausgabeordner entfernen)")
        self.v_move.setChecked(bool(self.cfg.get("move_on_export", False)))
        self.v_move.stateChanged.connect(lambda *a: self.save_cfg())
        dl.addWidget(self.v_move)
        self.q_lbl = lbl("", "muted")
        dl.addWidget(self.q_lbl)
        d.setMinimumWidth(380)
        sp.addWidget(d)
        sp.setStretchFactor(0, 1)
        sp.setStretchFactor(1, 0)
        sp.setChildrenCollapsible(False)
        sp.setHandleWidth(8)
        sp.setSizes([940, 520])
        v.addWidget(sp, 1)
        return w

    def restart_check(self, only_incomplete=False):
        """only_incomplete=True (automatisch bei neuen Dateien): schon komplette Eintraege behalten ihr Ergebnis, Pruefzaehler laufen weiter;
        nur unvollstaendige Eintraege werden neu geprueft. Der Knopf "Prüfung neu beginnen" setzt dagegen alles zurueck."""
        if not only_incomplete:
            core._NOSCRIPT.clear()
            core._SO_CACHE.clear()
        try:
            n_ = core.forget_missing(self.cfg)
            if n_:
                self.log(f"[Bibliothek] {n_} Videos nicht mehr vorhanden - Merker entfernt, Szenen gelten wieder als offen.")
        except Exception as e:  # noqa: BLE001
            self.log(f"[Bibliothek] Merker-Prüfung: {e}")
        try:
            sys.path.insert(0, str(core.APP / "story"))
            import story_need
            story_need._cache.clear(); story_need._info.clear(); story_need._hol.clear(); story_need.clear_index()
        except Exception:  # noqa: BLE001
            pass
        if only_incomplete:
            self.log("[Bibliothek] Nur unvollständige Einträge werden neu geprüft - komplette und deren Prüfzähler bleiben unverändert.")
        else:
            self.log("[Bibliothek] Prüfung neu begonnen - alle Prüfzähler zurückgesetzt, Dateien werden neu eingelesen.")
        self.refresh_library(only_incomplete=only_incomplete)

    def recheck_selected(self):
        """Nur die gewaehlten Eintraege neu pruefen (Skript/Dateien neu einlesen), der Rest der Liste bleibt unveraendert."""
        sel = self.selected()
        if not sel:
            self.flash("Erst Einträge markieren")
            self.log("[Bibliothek] Einzelprüfung: nichts markiert.")
            return
        if getattr(self, "_scanning", False) or getattr(self, "_deep", False):
            self.log("[Bibliothek] Die volle Prüfung läuft noch - Einzelprüfung danach erneut starten.")
            return
        core._SO_CACHE.clear()
        for s_ in sel:
            core._NOSCRIPT.pop(s_.key, None)          # Pruefzaehler nur dieser Zeilen zuruecksetzen
        try:
            sys.path.insert(0, str(core.APP / "story"))
            import story_need
            story_need._cache.clear(); story_need._info.clear(); story_need._hol.clear(); story_need.clear_index()
        except Exception:  # noqa: BLE001
            pass
        for s_ in sel:
            s_.deep_ok = False
        self.fill_tree()
        self.log(f"[Bibliothek] {len(sel)} Eintrag/Einträge werden neu geprüft ...")
        cfg_ = dict(self.cfg)
        beg = cfg_.get("h_from") == "beginning"
        keys = [s_.key for s_ in sel]

        def work():
            try:
                ex = Path(cfg_["export"])
                for k_ in keys:
                    s_ = self.by_key.get(k_)
                    if s_ is not None and (beg or s_.is_episode):
                        core.apply_need(cfg_, s_, ex)
                    elif s_ is not None:
                        s_.deep_ok = True
                self.bridge.log.emit("[Bibliothek] Einzelprüfung abgeschlossen.")
            except Exception as e:  # noqa: BLE001
                self.bridge.log.emit(f"[Bibliothek] Einzelprüfung Fehler: {e}")
                for k_ in keys:
                    if k_ in self.by_key:
                        self.by_key[k_].deep_ok = True
            self.bridge.library.emit(self.scenes)
        threading.Thread(target=work, daemon=True).start()
        QTimer.singleShot(400, lambda: self.refresh_library(fast=True))

    def _take_stamp(self):
        try:
            self._stamp = core.files_stamp(self.cfg)
        except Exception:  # noqa: BLE001
            self._stamp = None

    def refresh_library(self, fast=False, only_incomplete=False):
        """Volle Pruefung (Liste + Skript-Pruefung) nur beim Start, per Knopf (restart_check) oder wenn neue Dateien da sind.
        fast=True: nur Stand der Videos/Merker neu lesen (nach Produktion, Statusknoepfen) - Skripte werden NICHT erneut gelesen."""
        if fast and self.scenes:
            if getattr(self, "_scanning", False) or getattr(self, "_deep", False):
                QTimer.singleShot(5000, lambda: self.refresh_library(fast=True))      # volle Pruefung laeuft noch - danach nachholen, nicht abbrechen
            else:
                self._fast_refresh()
            return
        self._take_stamp()
        self._scan_gen = getattr(self, "_scan_gen", 0) + 1
        gen = self._scan_gen
        self._scanning = True
        try:
            self.fill_tree()
        except Exception:  # noqa: BLE001
            pass
        old_ = dict(self.by_key) if only_incomplete else {}
        def work():
            try:
                cfg_ = dict(self.cfg)
                sc = core.scan_library(cfg_, deep=False)          # Stufe 1: Liste sofort
                if gen != self._scan_gen:
                    return                                         # neuere Pruefung gestartet - diese verwerfen
                skip = core.carry_complete(old_, sc, cfg_) if only_incomplete else None
                self._deep = True
                self.bridge.library.emit(sc)
                self.bridge.log.emit(f"[Bibliothek] {len(sc)} Einträge geladen" + (" - Skript-Prüfung läuft im Hintergrund ..." if self._deep else ""))
                if self._deep:                                    # Stufe 2: Skripte/Daten im Hintergrund pruefen, Status fuellt sich nach und nach
                    core.deep_check(cfg_, sc, progress=lambda k, n: self.bridge.library.emit(sc) if (k % 300 == 0 and k < n and gen == self._scan_gen) else None,
                                    cancel=lambda: gen != self._scan_gen, skip=skip)
                    if gen != self._scan_gen:
                        return
                    self._deep = False
                    self.bridge.library.emit(sc)
                    self.bridge.log.emit("[Bibliothek] Prüfung abgeschlossen.")
            except Exception as e:  # noqa: BLE001
                if gen == self._scan_gen:
                    self._deep = False
                    self.bridge.log.emit(f"[Bibliothek] Fehler: {e} (Pfad zu resource/fileInfo prüfen)")
                    self.bridge.library.emit([])
        threading.Thread(target=work, daemon=True).start()

    def _fast_refresh(self):
        """Nur Stufe 1 (Dateien/Merker), Ergebnisse der Skript-Pruefung der letzten vollen Pruefung bleiben erhalten."""
        gen = self._scan_gen                       # bewusst KEIN neuer Zaehler: eine laufende volle Pruefung wird nicht abgebrochen
        old = dict(self.by_key)
        cfg_ = dict(self.cfg)
        beg = cfg_.get("h_from") == "beginning"
        def work():
            try:
                sc = core.scan_library(cfg_, deep=False)
                if gen != self._scan_gen:
                    return
                for s in sc:
                    o = old.get(s.key)
                    if o is not None and (beg or s.is_episode):
                        for a in ("extra_missing", "hol", "no_start", "fallback", "ep_list", "deep_ok"):
                            if hasattr(o, a):
                                setattr(s, a, getattr(o, a))
                self.bridge.library.emit(sc)
            except Exception as e:  # noqa: BLE001
                self.bridge.log.emit(f"[Bibliothek] Fehler: {e}")
        threading.Thread(target=work, daemon=True).start()

    def set_scenes(self, sc):
        self._scanning = False
        self.scenes = sc
        self.by_key = {s.key: s for s in sc}
        try:
            if sc: core.write_names_template(sc)     # szenen_namen.txt einmalig anlegen (eigene Titel eintragen)
        except Exception:
            pass
        self.fill_tree()

    def flash(self, text):
        t = (text or "").replace("&", "").strip()
        if not t:
            return
        self.flash_lbl.setText("✓ " + i18n.tr(t))
        self.flash_lbl.show()
        self.flash_timer.start(1800)

    def apply_ui_lang(self, code):
        i18n.set_lang(code)
        i18n.retranslate(self)
        for b_ in self.findChildren(QPushButton):                      # einklappbare Einstellungs-Abschnitte
            t_ = b_.property("_sec")
            if t_:
                b_.setText(("▾ " if b_.isChecked() else "▸ ") + i18n.tr(t_))
        self._pill_key = None
        self.fill_tree()
        self.check_paths()
        for k_ in [k for k in list(vars(self)) if k.startswith("st_") and isinstance(getattr(self, k), dict)]:   # Story-Tabellen/Zaehler neu aufbauen
            try:
                self.story_fill(k_[3:])
            except Exception:
                pass
        for f_ in (self.refresh_views, getattr(getattr(self, "prod_page", None), "refresh", None)):
            try:
                if f_:
                    f_()
            except Exception:
                pass

    def producing(self, s):
        """Wird gerade produziert (laeuft oder wartet in der Warteschlange)."""
        return s.climax_stem in self.prod_jobs or s.climax_stem in self.queue

    def incomplete(self, s):
        """Unvollstaendig und noch nicht fertig produziert (Von Anfang an: alles, was nicht komplett im Export liegt)."""
        if s.produced or s.complete:
            return False
        return True if (self.cfg.get("h_from") == "beginning" or s.is_episode) else self.started(s)

    def needs_attention(self, s):
        prod = s.produced and not (self.cfg.get("h_from") == "beginning" and s.extra_missing)
        return bool((s.fail and not prod) or self.incomplete(s) or (prod and not s.exported))

    def started(self, s):
        if self.cfg.get("h_from") == "beginning":      # Von Anfang an: begonnen = es fehlt/liegt noch etwas, aber die Szene ist nicht unmoeglich
            return bool(s.hol or (s.extra_missing and not s.no_start)) and not s.produced
        return sum(s.clips.values()) + sum(s.stills.values()) > 0

    def _short(self, s):
        """Spalte 'Szene': eigener Titel (szenen_namen.txt) oder Episode / Szene N."""
        own = core.scene_names().get(s.key) or core.scene_names().get(s.key.replace("hs_", "", 1))
        if own:
            return ("▶ " if s.is_episode else "") + own
        if s.is_episode:
            return "▶ " + i18n.tr("Episode")
        return f"{i18n.tr('Szene')} {max(1, int(s.scene) - 1) if s.scene.isdigit() else s.scene}"

    def _title(self, s):
        own = core.scene_names().get(s.key) or core.scene_names().get(s.key.replace("hs_", "", 1))
        fig = " ".join(w.capitalize() for w in s.char.replace("hs_", "", 1).split("_"))
        return f"{fig} · {own or self._short(s).replace('▶ ', '')}"

    def fill_tree(self, *a):
        keys = {s.key for s in self.selected()}
        _scroll = self.tree.verticalScrollBar().value()      # Scrollposition merken - die Liste springt bei Pruefung/Aktualisierung nicht mehr nach oben
        _chars = sorted({x.char.replace("hs_", "") for x in self.scenes})
        if _chars != getattr(self, "_chars_cached", None):
            self._chars_cached = _chars
            _cur = self.chr_cb.currentData()
            self.chr_cb.blockSignals(True)
            self.chr_cb.clear()
            self.chr_cb.addItem(i18n.tr("Alle Charaktere"), None)
            for c_ in _chars:
                self.chr_cb.addItem(c_, c_)
            if _cur in _chars:
                self.chr_cb.setCurrentIndex(_chars.index(_cur) + 1)
            self.chr_cb.blockSignals(False)
        _fl = ["Handlungsbedarf", "Begonnene", "Alle", "Bereit zum Produzieren", "Fertig produziert", "Noch nicht exportiert", "Exportiert", "Fehlgeschlagen", "Unvollständig", "Nur nicht englisch"]
        _i = self.flt.currentIndex()
        f, q = (_fl[_i] if 0 <= _i < len(_fl) else "Alle"), self.search.text().strip().lower()
        self.tree.setSortingEnabled(False)
        self.tree.setUpdatesEnabled(False)
        self.tree.clear()
        n_started = n_ready = n_done = n_exp = n_fail = 0
        for s in self._ordered():
            if s.is_episode and self.cfg.get("hide_episodes"):
                continue
            prod = s.produced and not (self.cfg.get("h_from") == "beginning" and s.extra_missing)
            st = self.started(s)
            n_started += bool(self.producing(s))
            n_done += prod
            n_ready += bool(s.has_climax and s.complete and not prod)
            n_exp += bool(prod and s.exported)
            n_fail += bool(s.fail)
            if f == "Handlungsbedarf" and not self.needs_attention(s):
                continue
            if f == "Begonnene" and not self.producing(s):
                continue
            if f == "Bereit zum Produzieren" and not (s.has_climax and s.complete and not prod):
                continue
            if f == "Fertig produziert" and not prod:
                continue
            if f == "Noch nicht exportiert" and not (prod and not s.exported):
                continue
            if f == "Exportiert" and not s.exported:
                continue
            if f == "Fehlgeschlagen" and not s.fail:
                continue
            if f == "Unvollständig" and not self.incomplete(s):
                continue
            if f == "Nur nicht englisch" and self.skript_sprache(s) not in ("ja", "zh", "gemischt"):
                continue
            if q and q not in s.key.lower():
                continue
            _cs = self.chr_cb.currentIndex()
            if _cs > 0 and s.char.replace("hs_", "") != self.chr_cb.currentData():
                continue
            prod = prod and not (self.cfg.get("h_from") == "beginning" and s.extra_missing)   # Von Anfang an: fehlende Spieldaten zaehlen auch bei vorhandenem Video
            have = sum(s.clips.values()) + sum(s.stills.values())
            tot = len(s.clips) + len(s.stills) + len(s.extra_missing)
            pct = 100 if prod else (int(100 * have / tot) if tot else 0)
            if s.is_episode:                 # Episode: ein Balken = Anteil der benoetigten Dateien, die da sind oder beim Produzieren geholt werden
                _tot = len(s.ep_list); _okn = sum(1 for x in s.ep_list if x[2] != "fehlt")
                pct = 100 if prod else (int(100 * _okn / _tot) if _tot else 0)
            it = QTreeWidgetItem([s.char.replace("hs_", ""), self._short(s), "%03d" % pct, "", ("" if s.is_episode else (i18n.tr("Standbilder") if s.stills_only else f"{sum(s.clips.values())}/{len(s.clips)}")),
                                  "" if s.is_episode else f"{sum(s.stills.values())}/{len(s.stills)}",
                                  "",
                                  (i18n.tr("exportiert") if s.exported else i18n.tr("fertig produziert - noch nicht exportiert")) if prod else i18n.tr(s.status)])
            it.setData(0, Qt.UserRole, s.key)
            it.setIcon(0, self.avatar(s.char.replace("hs_", "")))
            if s.is_episode:
                it.setForeground(1, QColor("#b48ead"))
            col = GREEN if prod else ("#e5534b" if s.fail else (ACCENT if (s.has_climax and s.complete) else (AMBER if st else MUTED)))
            it.setForeground(7, QColor(col))
            if prod and not s.exported:
                it.setForeground(7, QColor(AMBER))
            if prod:                       # fertige Szenen brauchen keine Balken: nur Text (spart Aufbau und Aktualisierung)
                it.setText(2, "100 %")
                it.setText(3, "✓ " + i18n.tr("komplett"))
                it.setForeground(2, QColor(GREEN))
                it.setForeground(3, QColor(GREEN))
            else:
                it.setForeground(2, QColor("#1d2029"))
            it.setToolTip(2, "%d %%" % pct)
            self.tree.addTopLevelItem(it)
            _pcol = GREEN if prod else ("#e5534b" if s.fail else (ACCENT if pct >= 100 else AMBER))
            _sk = [x for x in s.extra_missing if not x.startswith("Sprache")]
            _vo = [x for x in s.extra_missing if x.startswith("Sprache")]
            _fine = s.fallback or s.stills_only
            if s.is_episode and not prod:
              it.setData(0, Qt.UserRole + 1, (pct, _pcol, None))
            elif not prod:
              it.setData(0, Qt.UserRole + 1, (pct, _pcol, [
                (sum(s.clips.values()) / len(s.clips)) if s.clips else 0.0,
                (sum(s.stills.values()) / len(s.stills)) if s.stills else None,
                None if _fine else (0.0 if _sk else 1.0),
                None if (_fine or not self.cfg.get("full_scene")) else (0.0 if _vo else 1.0),
                1.0 if prod else (0.0 if s.fail else None),
                1.0 if s.exported else (None if not prod else 0.5)]))
            if s.key in keys:
                it.setSelected(True)
        self.tree.setUpdatesEnabled(True)
        self.tree.setSortingEnabled(True)
        if self.sort_cb.currentIndex() == 0:
            self.tree.sortByColumn(-1, Qt.AscendingOrder)
        self.attach_visible()
        QTimer.singleShot(0, lambda v=_scroll: (self.tree.verticalScrollBar().setValue(v), self.attach_visible()))
        while self.chip_box.count():
            w = self.chip_box.takeAt(0).widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        T = i18n.tr
        n_need = sum(1 for x in self.scenes if self.needs_attention(x))
        for txt, col, flt_ in ((("… " + T("Prüfung läuft")) if (getattr(self, "_scanning", False) or getattr(self, "_deep", False)) else f"{len(self.scenes)} {T('im Katalog')}", MUTED, "Alle"), (f"{n_need} {T('Handlungsbedarf')}", AMBER, "Handlungsbedarf"),
                               (f"{n_started} {T('begonnen')}", AMBER, "Begonnene"), (f"{n_ready} {T('bereit')}", ACCENT, "Bereit zum Produzieren"),
                               (f"{n_done} {T('fertig')}", GREEN, "Fertig produziert"), (f"{n_exp} {T('exportiert')}", GREEN, "Exportiert"),
                               (f"{n_fail} {T('Fehler')}", "#e5534b", "Fehlgeschlagen")):
            b_ = QPushButton(txt)
            b_.setCursor(Qt.PointingHandCursor)
            r_, g_, bb_ = int(col[1:3], 16), int(col[3:5], 16), int(col[5:7], 16)
            act = _fl[_i] == flt_
            b_.setStyleSheet(f"QPushButton{{background: rgba({r_},{g_},{bb_},{70 if act else 36}); color:{col}; border-radius:9px; padding:3px 10px; font-weight:600;"
                             f"{'border:1px solid ' + col + ';' if act else ''}}}")
            b_.clicked.disconnect() if False else None
            b_.clicked.connect(lambda _=False, f_=flt_: self.flt.setCurrentIndex(_fl.index(f_)))
            self.chip_box.addWidget(b_)
        self.overall.setMaximum(max(len(self.scenes), 1))
        self.overall.setValue(n_done)
        self.refresh_views()

    def refresh_views(self):
        """Produktion-Reiter, rote Zahl und Pipeline-Leiste aktualisieren."""
        n_att, n_unexp = self.prod_page.refresh()
        self.update_pipe(n_att, n_unexp)

    def toggle_auto(self):
        self.auto_paused = not self.auto_paused
        self.log("Automatik pausiert." if self.auto_paused else "Automatik läuft wieder.")
        self.update_health()

    def update_health(self):
        """Gesundheits-Pills (Export-Ordner, GPU, freier Platz), Automatik-Kasten und Zähler in der Navigation."""
        T = i18n.tr
        if time.time() - getattr(self, "_free_t", 0) > 20:
            self._free_t = time.time()
            self._free = core.free_gb(self.cfg.get("export", ""))
        lv, msg = V.validate_path("export", self.cfg.get("export", ""))
        pills = [(T("Export-Ordner") + (" OK" if lv == "ok" else " !"), GREEN if lv == "ok" else (AMBER if lv == "warn" else RED)),
                 (T("GPU (NVENC) an") if self.cfg.get("gpu", True) else T("CPU-Kodierung"), GREEN if self.cfg.get("gpu", True) else MUTED),
                 (f"{getattr(self, '_free', 0):.0f} GB " + T("frei"), RED if getattr(self, "_free", 999) < float(self.cfg.get("min_free_gb", 5)) else MUTED)]
        key = tuple(pills)
        if key != getattr(self, "_pill_key", None):
            self._pill_key = key
            while self.health_row.count():
                w = self.health_row.takeAt(0).widget()
                if w:
                    w.hide()
                    w.setParent(None)
                    w.deleteLater()
            for t, c in pills:
                self.health_row.addWidget(chip(t, c))
            self.health_row.addStretch()
        on = bool(self.cfg.get("auto_sync") or self.v_auto.isChecked())
        self.auto_lbl.setText(T("pausiert") if self.auto_paused else (T("Sync, Bot und Produktion laufen selbständig.") if on else T("Aus - unter Einstellungen → Produktion einschalten.")))
        self.auto_btn.setText(T("Fortsetzen") if self.auto_paused else T("Pausieren"))
        self.auto_btn.setEnabled(on or self.auto_paused)
        n_att = sum(1 for x in self.scenes if (x.fail and not x.produced) or (self.started(x) and not x.complete and not x.produced))
        for i, (nm, cnt) in ((0, ("Charakter-Story", len(self.scenes))), (2, ("Produktion", n_att))):
            it = self.nav.item(i)
            if it is not None and self.scenes:
                it.setText(T(nm))
                it.setData(NavDelegate.COUNT_ROLE, cnt if cnt else None)
        self.fit_nav()

    def fit_nav(self):
        """Feste Menuebreite: breitester Name (aktuelle Sprache) + Zaehler mit 4 Stellen + Abstaende; Menue bleibt unveraenderlich, ohne Scrollen/Ziehen."""
        fm = self.nav.fontMetrics()
        names = [self.nav.item(i).text() for i in range(self.nav.count())]
        w_txt = max(fm.horizontalAdvance(n) for n in names) if names else 100
        w_cnt = fm.horizontalAdvance("9999")
        need = 8 + 16 + w_txt + 24 + w_cnt + 16 + 8 + 4          # Rand + Innenabstand + Text + Luecke + Zahl + Innenabstand + Rand
        w = max(236, need)
        if self.side.width() != w or self.side.minimumWidth() != w:
            self.side.setFixedWidth(w)

    def update_pipe(self, n_att=None, n_unexp=None):
        self.update_health()
        if n_att is None:
            n_att = sum(1 for s in self.scenes if (s.fail and not s.produced) or (self.started(s) and not s.complete and not s.produced))
            n_unexp = sum(1 for s in self.scenes if s.produced and not s.exported)
        n_ready = sum(1 for s in self.scenes if s.has_climax and s.complete and not s.produced)
        ok = getattr(self, "_adb_ok", None)
        self.pipe.set(0, "Handy", "—" if ok is None else ("verbunden" if ok else "getrennt"), MUTED if ok is None else (GREEN if ok else RED))
        T = i18n.tr
        sj = self.jobs.get("rundlauf") if self.cycle_running() else self.jobs.get("sync")
        busy = core.sync_busy()
        sp_ = self.prog.get("sync")
        sp_t = (" %d %%" % sp_[0]) if (sp_ and sp_[0] < 100 and (busy or (sj and sj.running))) else ""
        self.pipe.set(1, "Sync", ("überträgt" + sp_t) if busy else ("wartet auf Neues" if (sj and sj.running) else "aus"), ACCENT if busy else (GREEN if (sj and sj.running) else MUTED))
        cj = self.jobs.get("convert")
        cp_ = self.prog.get("konvertieren")
        if cj and cj.running:
            self.pipe.set(2, "Umwandlung", T("läuft") + ((" %d %%" % cp_[0]) if cp_ else ""), ACCENT)
        else:
            self.pipe.set(2, "Umwandlung", (f"{n_att} " + T("offen")) if n_att else "komplett", AMBER if n_att else GREEN)
        run, q = len(self.prod_jobs), len(self.queue)
        self.pipe.set(3, "Produktion", f"{run} " + T("läuft") + (" %d %%" % self._avg_prod() if self.prod_jobs and self._avg_prod() is not None else "") + f", {q} " + T("wartet") if (run or q) else f"{n_ready} " + T("bereit"), ACCENT if (run or q) else (AMBER if n_ready else MUTED))
        self.pipe.set(4, "Export", f"{n_unexp} " + T("offen") if n_unexp else "alles exportiert", AMBER if n_unexp else GREEN)

    def _avg_prod(self):
        v = [self.prog[k.replace("hs_", "").replace("_mo_", " ")][0] for k in self.prod_jobs if k.replace("hs_", "").replace("_mo_", " ") in self.prog]
        return int(sum(v) / len(v)) if v else None

    def attach_visible(self):
        """Balken nur fuer die sichtbaren Zeilen anlegen (bei 800+ Szenen sonst zu langsam); weitere kommen beim Scrollen."""
        t = self.tree
        if t.topLevelItemCount() == 0:
            return
        top = t.indexAt(t.viewport().rect().topLeft())
        first = top.row() if top.isValid() else 0
        last = min(t.topLevelItemCount() - 1, first + t.viewport().height() // 24 + 12)
        for r in range(max(0, first - 6), last + 1):
            it = t.topLevelItem(r)
            if it is None or t.itemWidget(it, 2) is not None:
                continue
            d = it.data(0, Qt.UserRole + 1)
            if d:
                t.setItemWidget(it, 2, PBar(d[0], d[1]))
                if d[2] is not None:                      # Episoden: nur der eine Balken
                    t.setItemWidget(it, 3, MiniBars(d[2]))

    def avatar(self, name):
        from PySide6.QtGui import QIcon, QPainter
        c = self._av.get(name) if hasattr(self, "_av") else None
        if c is None:
            if not hasattr(self, "_av"):
                self._av = {}
            h = sum(ord(ch) for ch in name) * 47 % 360
            pm = QPixmap(22, 22)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            p.setBrush(QColor.fromHsv(h, 120, 170))
            p.setPen(Qt.NoPen)
            p.drawEllipse(0, 0, 22, 22)
            p.setPen(QColor("white"))
            f = QFont()
            f.setBold(True)
            f.setPixelSize(12)
            p.setFont(f)
            p.drawText(pm.rect(), Qt.AlignCenter, (name[:1] or "?").upper())
            p.end()
            c = self._av[name] = QIcon(pm)
        return c

    def _duration(self, path):
        import shutil
        import subprocess
        c = getattr(self, "_dur_cache", None)
        if c is None:
            c = self._dur_cache = {}
        k = str(path)
        if k in c:
            return c[k]
        fp = shutil.which("ffprobe") or next((str(Path(d) / "ffprobe.exe") for d in core.tool_dirs() if (Path(d) / "ffprobe.exe").exists()), None)
        d = 0.0
        if fp:
            try:
                d = float(subprocess.run([fp, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", k], capture_output=True, text=True, timeout=10,
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip() or 0)
            except Exception:  # noqa: BLE001
                d = 0.0
        c[k] = d
        return d

    def _ordered(self):
        if self.sort_cb.currentIndex() != 0:
            return self.scenes
        def pr(x):
            st = self.started(x)
            return (0 if (x.fail and not x.produced) else 1 if (st and not x.complete and not x.produced) else
                    2 if (x.has_climax and x.complete and not x.produced) else 3 if (x.produced and not x.exported) else 4, x.char, x.scene)
        return sorted(self.scenes, key=pr)

    def apply_sort(self, *a):
        i = self.sort_cb.currentIndex()
        col, order = ((6, Qt.AscendingOrder), (0, Qt.AscendingOrder), (2, Qt.AscendingOrder), (7, Qt.AscendingOrder))[i if 0 <= i < 4 else 0]
        if i == 0:
            self.fill_tree()
            return
        self.tree.sortByColumn(col, order)

    def update_live(self):
        """Prozentanzeige der laufenden Produktionen in der Liste (jede Sekunde, ohne die Liste neu aufzubauen)."""
        if not self.prod_jobs and not getattr(self, "_live_shown", False):
            return
        keys = {s.climax_stem: s.key for s in self.scenes}
        run = {keys[k]: self.prog.get(k.replace("hs_", "").replace("_mo_", " ")) for k in self.prod_jobs if k in keys}
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            k = it.data(0, Qt.UserRole)
            if k in run:
                pr = run[k]
                it.setText(7, ("▶ %d %%  %s" % (pr[0], i18n.tr(pr[1]))) if pr else "▶ " + i18n.tr("läuft"))
                it.setForeground(7, QColor(ACCENT))
        self._live_shown = bool(run)

    def selected(self):
        return [self.by_key[i.data(0, Qt.UserRole)] for i in self.tree.selectedItems() if i.data(0, Qt.UserRole) in self.by_key]

    def skript_sprache(self, s):
        """Sprache des Skripttextes der Szene (Export\\Text\\adv\\scenario): 'en' | 'ja' | 'zh' | 'gemischt' | 'leer' | None (kein Skript). Nur Anzeige/Filter; gemerkt je Datei + Aenderungszeit."""
        cache = self.__dict__.setdefault("_spr_cache", {})
        try:
            sys.path.insert(0, str(core.APP / "story"))
            import story_need
            f = Path(self.cfg["export"]) / "Text" / "adv" / "scenario" / (core.beginning_script(self.cfg, s.char, s.scene) + ".evsc")
            key = (str(f), f.stat().st_mtime)
            if key not in cache:
                cache[key] = story_need.sprache_text(f.read_bytes())
            return cache[key]
        except Exception:  # noqa: BLE001
            return None

    def show_detail(self):
        sel = self.selected()
        n_sel = len(sel)
        self.bulk.setVisible(n_sel > 1)
        if n_sel > 1:
            self.bulk_lbl.setText(f"{n_sel} " + i18n.tr("Szenen gewählt"))
        if not sel:
            return
        s = sel[0]
        self.d_title.setText(self._title(s))
        while self.d_chip_row.count():
            w = self.d_chip_row.takeAt(0).widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        col = GREEN if s.produced else (AMBER if (s.hol and self.cfg.get('h_from') == 'beginning') else (ACCENT if (s.has_climax and s.complete) else AMBER))
        self.d_chip_row.addWidget(chip(i18n.tr(s.status) if len(s.status) < 40 else i18n.tr("Unvollständig"), col))
        self.d_chip_row.addStretch()
        for l, var, txt in ((self.img_start, "01", "Vorschau fehlt"),):
            p = core.still_path(self.cfg, s, var)
            pm = QPixmap(str(p)) if p.exists() else QPixmap()
            self.img_pm = pm
            if pm.isNull():
                l.setPixmap(QPixmap())
                l.setText(txt)
            else:
                l.setPixmap(pm.scaled(l.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        sprach_badge_setzen(self.img_warn, self.img_start, self.skript_sprache(s))
        T = i18n.tr
        ok_, no_ = f'<span style="color:{GREEN}">✓</span>', f'<span style="color:{RED}">✗</span>'
        facts = []
        try:
            pp = core.produced_path(self.cfg, s)
            if pp.exists():
                facts.append(f"{pp.stat().st_size / 1e6:.0f} MB")
                dur = self._duration(pp)
                if dur:
                    facts.append(f"{int(dur // 60)}:{int(dur % 60):02d} min")
        except OSError:
            pass
        rec = core.load_state()["done"].get(s.climax_stem)
        hist = ""
        if rec:
            hist = f"{T('produziert')} {rec.get('time', '')}"
        head = ("<b>" + " · ".join(facts) + "</b><br>" if facts else "") + (f'<span style="color:{MUTED}">{hist}</span><br><br>' if hist else "")
        rows = []
        if self.cfg.get("h_from") == "beginning" or s.is_episode:     # Von Anfang an / Episode: Checkliste aus dem Skript (jeder Punkt einzeln)
            rows += [f"{ok_ if v else no_} {T('Clip')} {k}" for k, v in sorted(s.clips.items())]
            rows += [f"{ok_ if v else no_} {T('Standbild')} {k}" for k, v in sorted(s.stills.items())]
            try:
                sys.path.insert(0, str(core.APP / "story"))
                import story_need
                hol_ = f'<span style="color:{AMBER}">↓</span>'
                grp_rows = {}
                cl_ = s.ep_list if (s.is_episode and s.ep_list) else story_need.checklist(self.cfg["export"], core.beginning_script(self.cfg, s.char, s.scene), self.cfg.get("resource"))
                if s.is_episode:                              # Episode: jede Datei einzeln, scrollbar (Plan: alles mit Beleg)
                    n_ok_ = sum(1 for x in cl_ if x[2] == "ok"); n_hol_ = sum(1 for x in cl_ if x[2] == "hol"); n_no_ = sum(1 for x in cl_ if x[2] == "fehlt")
                    rows.append(f"<b>{len(cl_)} {T('Dateien')}</b>: {n_ok_} {T('vorhanden')}, {n_hol_} {T('werden geholt')}, {n_no_} {T('fehlen')}")
                    for grp_, nm_, zs_ in cl_:
                        rows.append(f"{ok_ if zs_ == 'ok' else (hol_ if zs_ == 'hol' else no_)}&nbsp;{T(grp_)}: {nm_}")
                else:
                  for grp_, nm_, zs_ in cl_:
                    mark_ = ok_ if zs_ == "ok" else (hol_ if zs_ == "hol" else no_)
                    grp_rows.setdefault(grp_, []).append(f"{mark_}&nbsp;{nm_}")
                  for g_, items_ in grp_rows.items():            # eine Zeile je Gruppe (kompakt), Pfeil = liegt nur im Spielordner
                    rows.append(f"<b>{T(g_)}</b> " + " &nbsp; ".join(items_))
                if any("↓" in r_ for r_ in rows):
                    rows.append(f'<span style="color:{MUTED}">↓ = {T("wird beim Rendern geholt")}</span>')
            except Exception as e_:  # noqa: BLE001
                rows.append(f"{no_} Checkliste: {e_}")
        else:
            rows = [f"{ok_ if v else no_} {T('Clip')} {k}" for k, v in sorted(s.clips.items())]
            rows += [f"{ok_ if v else no_} {T('Standbild')} {k}" for k, v in sorted(s.stills.items())]
            rows += [f"{no_} {x}" for x in s.extra_missing]
        rows.append(f"{ok_ if s.produced else '○'} {T('Video')}")
        rows.append(f"{ok_ if s.exported else '○'} {T('Export')}")
        if s.fail:
            rows.append(f'{no_} <span style="color:{RED}">{s.fail}</span>')
        self.d_info.setTextFormat(Qt.RichText)
        self.d_info.setText(head + "<br>".join(rows))
        self.d_scroll.setVisible(self.d_more.isChecked())
        self.b_prod.setEnabled(bool(s.has_climax and s.can_produce and not s.produced))
        self.b_play.setEnabled(s.file_exists or (not s.stills_only and core.clip_path(self.cfg, s, "04").exists()))

    def play(self):
        sel = self.selected()
        if not sel:
            return
        s = sel[0]
        p = core.produced_path(self.cfg, s)
        if not p.exists() and not s.stills_only:
            p = core.clip_path(self.cfg, s, "04")
        if not p.exists():
            return
        try:
            PlayerDialog(p, self).show()
        except Exception:  # noqa: BLE001
            open_path(p)

    # -------------------------------------------------------- Produktion
    def enqueue(self, scenes, force=False, manual=False):
        n = 0
        self._enq_block = ""
        free = core.free_gb(self.cfg["export"])
        if free < float(self.cfg.get("min_free_gb", 5)):
            self._enq_block = T("Nur noch {free} GB frei auf dem Export-Laufwerk (Mindestfreier Platz in den Einstellungen).").format(free=f"{free:.1f}")
            if time.time() - getattr(self, "_disk_warn", 0) > 300:
                self._disk_warn = time.time()
                self.log(f"[Produktion] Nur noch {free:.1f} GB frei auf dem Export-Laufwerk - Produktion pausiert, bitte Platz schaffen.")
            return 0
        if core.sync_busy():
            self._enq_block = T("Live-Sync holt/prüft gerade Dateien - Produktion wartet, bis alles übertragen ist.")
            if time.time() - getattr(self, "_sync_warn", 0) > 120:
                self._sync_warn = time.time()
                self.log("[Produktion] Live-Sync holt/prüft gerade Dateien - Produktion wartet, bis alles übertragen ist.")
            return 0
        for s in scenes:
            if s.has_climax and (s.can_produce if manual else s.complete) and not s.produced and s.climax_stem not in self.queue and s.climax_stem not in self.prod_jobs \
                    and (force or not s.fail):
                self.queue.append(s.climax_stem)
                n += 1
        if n:
            self.log(f"{n} Szene(n) zur Produktion eingereiht.")
        self.run_queue()
        return n

    def export_clicked(self):
        sel = [s for s in self.selected() if s.file_exists]
        if not sel:
            sel = [s for s in self.scenes if s.file_exists and not s.exported]
            what = T("alle noch nicht exportierten fertigen Videos")
        else:
            what = T("{n} markierte Video(s)").format(n=len(sel))
        if not sel:
            QMessageBox.information(self, T("Hinweis"), T("Nichts zu exportieren (keine fertigen, noch nicht exportierten Videos im Ausgabeordner)."))
            return
        d = self.cfg.get("export_dir") or ""
        if not d or not Path(d).exists():
            d = QFileDialog.getExistingDirectory(self, T("Zielordner für {what}").format(what=what), str(core.out_dir(self.cfg).parent))
            if not d:
                return
            self.cfg["export_dir"] = d
            self.save_cfg()
        if QMessageBox.question(self, T("Exportieren"), T("{what} nach\n{d}\n{verb}?").format(what=what, d=d, verb=T('verschieben' if self.v_move.isChecked() else 'kopieren'))) != QMessageBox.Yes:
            return
        mv = self.v_move.isChecked()
        self.log(f"[Export] {len(sel)} Video(s) -> {d} ({'verschieben' if mv else 'kopieren'}) ...")

        def work():
            n = core.export_scenes(self.cfg, sel, d, mv, log=self.log)
            self.log(f"[Export] fertig: {n} von {len(sel)} Video(s)")
            self.bridge.library.emit(core.scan_library(self.cfg))
        threading.Thread(target=work, daemon=True).start()

    def retry_failed(self):
        sel = [s for s in self.selected() if s.fail] or [s for s in self.scenes if s.fail]
        if not sel:
            QMessageBox.information(self, T("Hinweis"), T("Keine fehlgeschlagenen Szenen (rot)."))
            return
        st = core.load_state()
        for s in sel:
            st["failed"].pop(s.climax_stem, None)
            s.fail = ""
        core.save_state(st)
        self.log(f"[Produktion] {len(sel)} fehlgeschlagene Szene(n) werden erneut versucht ...")
        self.enqueue(sel, force=True)
        self.refresh_library(fast=True)

    def rewrite_subs(self):
        sel = [s for s in self.selected() if s.file_exists] or [s for s in self.scenes if s.file_exists]
        if not sel:
            QMessageBox.information(self, T("Hinweis"), T("Keine fertigen Videos im Ausgabeordner."))
            return
        groups = {}
        neu_ = [s.climax_stem for s in sel if core.has_zeiten(self.cfg, s.climax_stem)]       # Videos mit gespeicherten Zeiten: Zeilen bleiben exakt wie im Video
        for s in sel:
            if s.climax_stem not in neu_:
                groups.setdefault(s.climax_stem[-2:], []).append(s.climax_stem)
        self.log(f"[Untertitel] schreibe {len(sel)} Untertitel-Datei(en) neu (Spielername: {self.cfg.get('player_name')}) ...")

        def work():
            if neu_:
                j = core.Job("untertitel", core.cmd_subs_neu(self.cfg, neu_), self.jobcb)
                j.start()
                j.wait()
            for pat, stems in groups.items():
                cmd = core.cmd_subs_only(self.cfg, stems)
                cmd[cmd.index("--pattern") + 1] = pat
                j = core.Job("untertitel", cmd, self.jobcb)
                j.start()
                j.wait()
            self.log("[Untertitel] fertig")
        threading.Thread(target=work, daemon=True).start()

    def reset_export(self):
        sel = [s for s in self.selected() if s.exported]
        what = f"{len(sel)} markierte(n) Video(s)"
        if not sel:
            sel = [s for s in self.scenes if s.exported]
            what = T("alle {n} exportierten Videos").format(n=len(sel))
        if not sel:
            QMessageBox.information(self, T("Hinweis"), T("Keine exportierten Videos."))
            return
        gone = [s for s in sel if not s.file_exists]
        msg = T("Den Haken 'exportiert' bei {what} zurücksetzen?").format(what=what)
        if gone:
            msg += "\n\n" + T("{n} davon wurden beim Export verschoben und liegen nicht mehr im Ausgabeordner; sie müssen für einen erneuten Export neu produziert werden ('Neu produzieren').").format(n=len(gone))
        if QMessageBox.question(self, T("Export zurücksetzen"), msg) != QMessageBox.Yes:
            return
        st = core.load_state()
        n = 0
        for s in sel:
            rec = st["done"].get(s.climax_stem)
            if rec and rec.get("exported"):
                rec["exported"] = False
                rec.pop("dest", None)
                n += 1
        core.save_state(st)
        self.log(f"[Export] Haken bei {n} Video(s) zurückgesetzt")
        self.refresh_library(fast=True)

    def reset_selected(self):
        sel = self.selected()
        if not sel:
            return
        if QMessageBox.question(self, T("Neu produzieren"), T("Merker für {n} Szene(n) löschen? Sie werden danach neu gebaut (vorhandene Datei bleibt, Neubau nur wenn sie fehlt).").format(n=len(sel))) != QMessageBox.Yes:
            return
        st = core.load_state()
        for s in sel:
            st["done"].pop(s.climax_stem, None)
            st["failed"].pop(s.climax_stem, None)
        core.save_state(st)
        self.refresh_library(fast=True)

    def set_complete_selected(self):
        """Umschalten: sind alle gewaehlten fertig -> Merker weg (offen), sonst -> von Hand als fertig markieren."""
        sel = self.selected()
        if not sel:
            return
        st = core.load_state()
        if all(s.produced for s in sel):
            for s in sel:
                st["done"].pop(s.climax_stem, None)
            self.log(f"[Bibliothek] {len(sel)} Szene(n) auf offen gesetzt (vorhandene Videos zählen weiter als fertig).")
        else:
            for s in sel:
                st["done"].setdefault(s.climax_stem, {"time": time.strftime("%Y-%m-%d %H:%M"), "exported": False})["manual"] = True
                st["failed"].pop(s.climax_stem, None)
            self.log(f"[Bibliothek] {len(sel)} Szene(n) als fertig markiert.")
        core.save_state(st)
        self.refresh_library(fast=True)

    def tree_menu(self, pos):
        if not self.selected():
            return
        m = QMenu(self)
        for txt, fn in (("Produzieren", self.produce_selected), ("Check dieser Zeile zurücksetzen", self.recheck_selected), ("Neu produzieren", self.reset_selected), ("Merker zurücksetzen", self.reset_all), ("Fertig umschalten", self.set_complete_selected), ("Exportieren ...", self.export_clicked)):
            m.addAction(i18n.tr(txt)).triggered.connect(lambda _=False, fn=fn: fn())
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def reset_all(self):
        """Mit Auswahl: nur deren Merker (auch von Hand gesetzte) loeschen; ohne Auswahl: alle."""
        sel = self.selected()
        st = core.load_state()
        if sel:
            if QMessageBox.question(self, T("Merker zurücksetzen"), T("Merker für {n} gewählte Szene(n) löschen (auch von Hand gesetzte)?\nEs werden keine Dateien gelöscht.").format(n=len(sel))) != QMessageBox.Yes:
                return
            for s in sel:
                st["done"].pop(s.climax_stem, None)
                st["failed"].pop(s.climax_stem, None)
            self.log(f"[Bibliothek] Merker von {len(sel)} Szene(n) zurückgesetzt.")
        else:
            if QMessageBox.question(self, T("Alle Merker zurücksetzen"), T("Keine Szene gewählt - Merker für ALLE ({d} fertige, {f} Fehlschläge) löschen, auch von Hand gesetzte?\nEs werden keine Dateien gelöscht.").format(d=len(st['done']), f=len(st['failed']))) != QMessageBox.Yes:
                return
            st["done"].clear()
            st["failed"].clear()
            self.log("[Bibliothek] Alle Merker zurückgesetzt.")
        core.save_state(st)
        self.restart_check()

    def startup_checks(self):
        """Beim Start: falschen Export-Ordner korrigieren (und speichern), Cue-Zuordnung im Hintergrund nachziehen."""
        if self._cfg_msg:
            self.log(self._cfg_msg)
            try:
                core.save_config(self.cfg)
            except Exception as e:  # noqa: BLE001
                self.log(f"Konfiguration nicht gespeichert: {e}")

        def work():
            nn, sh = core.ensure_cues(self.cfg)
            if nn:
                self.bridge.log.emit(f"Cue-Zuordnung aktualisiert: {nn} Sprachdateien" + (f", verschobene Nummern: {', '.join(x.replace('cs_', '') for x in sh[:6])}" if sh else ""))
        import threading
        threading.Thread(target=work, daemon=True).start()
        QTimer.singleShot(1800, self.maybe_setup)
        if self.cfg.get("cycle_on") and self.cycle_mode():
            self._cycle_wait = 0
            QTimer.singleShot(8000, self.cycle_autostart)     # erst Bibliothek pruefen (Start), danach Rundlauf: Import -> Kabel -> IP
        elif (self.cfg.get("extra_source") or "").strip():
            QTimer.singleShot(6000, lambda: self.import_extra(True))      # Import ist wiederholbar: ergaenzt nur Fehlendes bzw. ersetzt kleinere Dateien

    def produce_selected(self):
        sel = self.selected()
        if not sel:
            return
        if not self.enqueue(sel, force=True, manual=True):
            nos = [f"{x.key}: {x.no_start}" for x in sel if x.no_start]
            why = []
            if getattr(self, "_enq_block", ""):
                why.append(self._enq_block)
            else:
                for x in sel[:8]:
                    if x.climax_stem in self.queue or x.climax_stem in self.prod_jobs:
                        why.append(f"{x.key}: " + T("läuft schon / steht in der Warteschlange"))
                    elif x.produced:
                        why.append(f"{x.key}: schon fertig (zum Wiederholen \"Neu produzieren\")")
                    elif not x.has_climax:
                        why.append(f"{x.key}: kein Climax-Clip")
                    elif not x.can_produce:
                        why.append(f"{x.key}: " + T("unvollständig - ") + ", ".join(T(m) for m in x.missing[:4]))
            QMessageBox.information(self, T("Hinweis"), (T("Von Anfang an nicht möglich:\n") + "\n".join(nos[:12]) + "\n\n" if nos else "") + (T("Nichts zu produzieren:\n") + "\n".join(why[:10]) if why else T("Nichts zu produzieren.")))

    def produce_all(self):
        if not self.enqueue(self.scenes):
            QMessageBox.information(self, T("Hinweis"), T("Keine bereiten Szenen (alle Clips, Bilder, Skript und Stimme da) ohne fertiges Video."))

    def run_queue(self):
        n = max(1, int(self.cfg.get("workers", 2)))
        if self.queue:
            nn, sh = core.ensure_cues(self.cfg)
            if nn:
                self.log(f"Cue-Zuordnung aktualisiert: {nn} Sprachdateien" + (f", verschobene Nummern: {', '.join(x.replace('cs_', '') for x in sh[:6])}" if sh else ""))
        while self.queue and sum(1 for j in self.prod_jobs.values() if j.running) < n:
            stem = self.queue.pop(0)
            self.log(f"Produziere {stem} …" + (" (Skript fehlt - nur aus Clips und Bildern)" if any(x.climax_stem == stem and x.fallback for x in self.scenes) else ""))
            j = core.Job(stem.replace("hs_", "").replace("_mo_", " "), core.cmd_produce(self.cfg, [stem], fallback=any(x.climax_stem == stem and x.fallback for x in self.scenes)), self.jobcb)
            self.prod_jobs[stem] = j
            j.start()

    def push_to_phone(self):
        adb = core.find_adb()
        src = core.out_dir(self.cfg)
        if not adb or not src.exists():
            QMessageBox.information(self, T("Hinweis"), T("adb nicht gefunden oder noch keine fertigen Videos."))
            return
        self.log("Kopiere aufs Handy: /sdcard/Movies/LegeClo/ …")
        _ser = (self.cfg.get("adb_serial") or "").strip()
        core.Job("handy", [adb] + (["-s", _ser] if _ser else []) + ["push", str(src), "/sdcard/Movies/LegeClo/"], self.jobcb).start()

    # -------------------------------------------------------- Handy
    def build_phone(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(22, 18, 22, 18)
        v.addWidget(lbl("Handy & Bot", "h1"))
        c1 = card()
        l1 = QGridLayout(c1)
        l1.setContentsMargins(16, 14, 16, 14)
        l1.addWidget(lbl("StoryBot", "h2"), 0, 0, 1, 6)
        l1.addWidget(lbl("lädt die H-Szenen im Spiel herunter (Spiel in Story › Char Story, Charakterliste, Handy per USB)", "muted"), 1, 0, 1, 6)
        self.v_mode = QComboBox()
        for key_, txt_ in (("both", "Main + Support"), ("main", "Main"), ("support", "Support"), ("current", "Aktuelle Ansicht")):
            self.v_mode.addItem(i18n.tr(txt_), key_)
        self.v_mode.setCurrentIndex(max(0, self.v_mode.findData(self.cfg["bot_mode"])))
        self.v_skm = QSpinBox()
        self.v_skm.setRange(0, 999)
        self.v_skm.setValue(int(self.cfg["skip_main"]))
        self.v_sks = QSpinBox()
        self.v_sks.setRange(0, 999)
        self.v_sks.setValue(int(self.cfg["skip_support"]))
        l1.addWidget(lbl("Modus"), 2, 0)
        l1.addWidget(self.v_mode, 2, 1)
        l1.addWidget(lbl("Main überspringen"), 2, 2)
        l1.addWidget(self.v_skm, 2, 3)
        l1.addWidget(lbl("Support überspringen"), 2, 4)
        l1.addWidget(self.v_sks, 2, 5)
        self.v_watch = QSpinBox()
        self.v_watch.setRange(0, 120)
        self.v_watch.setValue(int(self.cfg.get("bot_watch", 0)))
        self.v_watch.setSuffix(" s")
        self.v_watch.valueChanged.connect(lambda *a: self.save_cfg())
        l1.addWidget(lbl("Langsam-Modus: jede Szene so lange laufen lassen (0 = sofort skippen)"), 4, 0, 1, 4)
        l1.addWidget(self.v_watch, 4, 4)
        self.v_tap = QCheckBox("Während die Szene läuft einmal pro Sekunde auf den Bildschirm tippen (nur im Langsam-Modus)")
        self.v_tap.setChecked(bool(self.cfg.get("bot_tap", False)))
        self.v_tap.stateChanged.connect(lambda *a: self.save_cfg())
        l1.addWidget(self.v_tap, 6, 0, 1, 6)
        self.v_tgt = QCheckBox("Nur Charaktere besuchen, bei denen noch Dateien fehlen (Name wird vom Bildschirm gelesen)")
        self.v_tgt.setChecked(bool(self.cfg.get("bot_targets", False)))
        self.v_tgt.stateChanged.connect(lambda *a: self.save_cfg())
        l1.addWidget(self.v_tgt, 5, 0, 1, 6)
        self.v_parts = {}
        pp = [p for p in str(self.cfg.get("bot_parts", "secret1,secret2")).split(",") if p]
        for i_, (key_, txt_) in enumerate((("episode", "Episode (EPISODE)"), ("secret1", "Szene 1 (SECRET1)"), ("secret2", "Szene 2 (SECRET2)"))):
            cb_ = QCheckBox(txt_); cb_.setChecked(key_ in pp or (key_ == "episode" and bool(self.cfg.get("h_episode"))))
            cb_.stateChanged.connect(lambda *a: self.save_cfg())
            self.v_parts[key_] = cb_
            l1.addWidget(cb_, 7, i_ * 2, 1, 2)
        l1.addWidget(lbl("Von Anfang an / Reward: unter Einstellungen → H-Szenen. Episode hier und dort gleich.", "sub"), 8, 0, 1, 6)
        self.bot_btn = QPushButton("Bot starten")
        self.bot_btn.setObjectName("primary")
        self.bot_btn.clicked.connect(lambda: self.toggle("bot"))
        l1.addWidget(self.bot_btn, 3, 0, 1, 2)
        self.bot_pause_btn = QPushButton("Pause")
        self.bot_pause_btn.setToolTip("Hält den Bot an (nach der laufenden Aktion). 'Weiter' macht genau dort weiter, wo er stand - Wartezeiten laufen in der Pause nicht ab.")
        self.bot_pause_btn.clicked.connect(self.toggle_bot_pause)
        l1.addWidget(self.bot_pause_btn, 3, 2, 1, 1)
        self.bot_state = lbl("", "muted")
        l1.addWidget(self.bot_state, 3, 3, 1, 3)
        v.addWidget(c1)

        c2 = card()
        l2v = QVBoxLayout(c2)
        l2v.setContentsMargins(16, 14, 16, 14)
        l2 = QHBoxLayout()
        t = QVBoxLayout()
        t.addWidget(lbl("Live-Sync", "h2"))
        t.addWidget(lbl("holt neue Dateien vom Handy und konvertiert sie sofort", "muted"))
        l2.addLayout(t, 1)
        self.sync_state = lbl("", "muted")
        l2.addWidget(self.sync_state)
        self.sync_btn = QPushButton("Live-Sync starten")
        self.sync_btn.clicked.connect(self.toggle_sync)
        l2.addWidget(self.sync_btn)
        self.sync_now_btn = QPushButton("Sync jetzt erzwingen")
        self.sync_now_btn.clicked.connect(self.sync_now)
        l2.addWidget(self.sync_now_btn)
        l2v.addLayout(l2)
        l2b = QHBoxLayout()
        self.cycle_chk = QCheckBox("Rundlauf: alle Quellen nacheinander abarbeiten (Import-Ordner → Kabel → IP; jede Quelle komplett fertig, dann trennen; erst danach neue Bibliotheksdateien prüfen)")
        self.cycle_chk.setChecked(self.cycle_mode())
        self.cycle_chk.stateChanged.connect(lambda *_: (self.cfg.__setitem__("cycle_mode", self.cycle_chk.isChecked()), core.save_config(self.cfg)))
        l2b.addWidget(self.cycle_chk, 1)
        l2b.addWidget(QLabel(i18n.tr("Pause (Min.):")))
        self.cycle_min = QSpinBox()
        self.cycle_min.setRange(1, 240)
        self.cycle_min.setValue(int(self.cfg.get("cycle_minutes", 5) or 5))
        self.cycle_min.valueChanged.connect(lambda *_: (self.cfg.__setitem__("cycle_minutes", int(self.cycle_min.value())), core.save_config(self.cfg)))
        l2b.addWidget(self.cycle_min)
        l2v.addLayout(l2b)
        v.addWidget(c2)

        c3 = card()
        l3 = QVBoxLayout(c3)
        l3.setContentsMargins(16, 14, 16, 14)
        l3.addWidget(lbl("Automatik", "h2"))
        self.v_auto = QCheckBox("Bereite Szenen automatisch produzieren (Standard: aus - stattdessen \"Alle bereiten produzieren\" in der Bibliothek)")
        self.v_auto.setChecked(bool(self.cfg["auto_produce"]))
        self.v_auto.stateChanged.connect(lambda *a: self.save_cfg())
        # (Haken lebt jetzt unter Einstellungen -> Produktion; v_auto bleibt als interner Wert)
        self.v_full = QCheckBox("Szenen-Videos im Originalablauf (Sprache, Pausen, Untertitel als .ass)")
        self.v_full.setChecked(bool(self.cfg.get("full_scene", True)))
        self.v_full.stateChanged.connect(lambda *a: (self.save_cfg(), self.restart_check()))
        l3.addWidget(self.v_full)
        self.v_gpu = QCheckBox("Grafikkarte (NVIDIA NVENC) zum Kodieren nutzen - schneller, Dateien etwas groesser")
        self.v_gpu.setChecked(bool(self.cfg.get("gpu", True)))
        self.v_gpu.stateChanged.connect(lambda *a: self.save_cfg())
        l3.addWidget(self.v_gpu)
        rq = QHBoxLayout()
        rq.addWidget(QLabel(i18n.tr("Videoqualitaet:")))
        self.v_q = QComboBox()
        self.Q_OPTS = [("lossless", "Unkomprimiert (verlustfrei)", 1500), ("large", "Gross (sehr gut)", 90), ("medium", "Mittel", 30), ("small", "Klein", 11)]
        for k, name, mb in self.Q_OPTS:
            self.v_q.addItem(i18n.tr(name), k)
        i_ = self.v_q.findData(self.cfg.get("quality", "large"))
        self.v_q.setCurrentIndex(max(i_, 0))
        self.v_q_est = QLabel("")
        self.v_q.currentIndexChanged.connect(lambda *a: (self.save_cfg(), self.update_q_est()))
        rq.addWidget(self.v_q)
        rq.addWidget(self.v_q_est, 1)
        l3.addWidget(lbl("Videoformat (Auflösung, Bildrate, Qualität): unter Einstellungen → Produktion.", "sub"))
        self.update_q_est()
        r = QHBoxLayout()
        b1 = QPushButton("Alles starten (Sync + Bot + Automatik)")
        b1.setObjectName("primary")
        b1.clicked.connect(self.start_all)
        b2 = QPushButton("Alles stoppen")
        b2.setObjectName("danger")
        b2.clicked.connect(self.stop_all)
        b3 = QPushButton("Ganzen resource-Ordner neu konvertieren")
        b3.clicked.connect(self.convert_all)
        b4 = QPushButton("Zusätzliche Quelle importieren")
        b4.clicked.connect(self.import_extra)
        for b in (b1, b2, b3, b4):
            r.addWidget(b)
        r.addStretch()
        l3.addLayout(r)
        v.addWidget(c3)
        v.addStretch()
        return w

    def check_adb(self):
        if getattr(self, "_adb_busy", False):
            return
        self._adb_busy = True
        _cyc = self.cycle_running()                     # waehrend des Rundlaufs keine IP-Verbindung aufbauen (der Rundlauf verbindet/trennt selbst)

        def work():
            try:
                ok, txt = core.adb_status(self.cfg, connect=not _cyc)
            except Exception as e:  # noqa: BLE001
                ok, txt = False, f"adb-Pruefung fehlgeschlagen: {e}"
            self._adb_busy = False
            self.bridge.adb.emit(ok, txt)
        threading.Thread(target=work, daemon=True).start()

    def set_adb(self, ok, txt):
        self.adb_lbl.setText(("● " if ok else "○ ") + i18n.tr(txt))
        self.adb_lbl.setStyleSheet(f"color:{GREEN if ok else RED};")
        self._adb_ok = ok
        self.update_pipe()
        if ok and not getattr(self, "_adb_was_ok", False) and self.cfg.get("auto_sync") and not self.auto_paused and not self.cycle_running():
            j = self.jobs.get("sync")
            if not (j and j.running):
                self.log("Automatik: Handy verbunden - " + ("Rundlauf" if self.cycle_mode() else "Live-Sync") + " startet.")
                self.toggle_cycle() if self.cycle_mode() else self.toggle("sync")
        self._adb_was_ok = ok

    def cycle_running(self):
        j = self.jobs.get("rundlauf")
        return bool(j and j.running)

    def cycle_mode(self):
        """Option 'Rundlauf' im Live-Sync; ohne gespeicherte Wahl gilt der bisherige Rundlauf-Zustand (cycle_on)."""
        v = self.cfg.get("cycle_mode")
        return bool(self.cfg.get("cycle_on")) if v is None else bool(v)

    def toggle_sync(self):
        """Ein Knopf fuer beides: laeuft der Rundlauf oder der Live-Sync, wird gestoppt; sonst startet je nach Option der Rundlauf oder der einfache Live-Sync."""
        if self.cycle_running():
            self.toggle_cycle()
        elif (self.jobs.get("sync") and self.jobs["sync"].running) or not self.cycle_mode():
            self.toggle("sync")
        else:
            self.toggle_cycle()

    def cycle_autostart(self):
        """Rundlauf beim Studio-Start: wartet, bis die erste Bibliothekspruefung fertig ist (hoechstens 10 Minuten), dann geht es los."""
        if self.cycle_running():
            return
        if (getattr(self, "_scanning", False) or getattr(self, "_deep", False)) and self._cycle_wait < 200:
            self._cycle_wait += 1
            QTimer.singleShot(3000, self.cycle_autostart)
            return
        self.log("Rundlauf: Bibliothek geprüft - starte Import-Ordner → Kabel → IP.")
        self.toggle("rundlauf")

    def toggle_cycle(self):
        """Rundlauf starten/stoppen; der Zustand wird gemerkt (startet beim naechsten Studio-Start von selbst)."""
        on = not self.cycle_running()
        self.cfg["cycle_on"] = on
        try:
            core.save_config(self.cfg)
        except Exception as e:  # noqa: BLE001
            self.log(f"Konfiguration nicht gespeichert: {e}")
        self.toggle("rundlauf")

    def toggle(self, name):
        j = self.jobs.get(name)
        if j and j.running:
            j.stop()
            return
        if name == "rundlauf" and (self.jobs.get("sync") and self.jobs["sync"].running):
            self.log("Live-Sync läuft - wird beendet, danach startet der Rundlauf (nie beides gleichzeitig).")
            self.jobs["sync"].stop()
            QTimer.singleShot(2500, lambda: None if self.cycle_running() else self.toggle("rundlauf"))
            return
        if name == "sync" and self.cycle_running():
            self.log("Rundlauf läuft - der Rundlauf steuert die Quellen. Für einen manuellen Live-Sync den Rundlauf erst stoppen.")
            return
        if name == "bot" and core.bot_pid():
            pid = core.kill_bot()
            self.log(f"Ein Bot-Prozess lief noch (PID {pid}, nicht von diesem Studio gestartet) - beendet.")
            return
        self.save_cfg()
        if name == "bot" and self.cfg.get("bot_targets"):
            self.write_targets()
        cmd = core.cmd_bot(self.cfg) if name == "bot" else (core.cmd_cycle(self.cfg) if name == "rundlauf" else core.cmd_sync(self.cfg))
        if name == "bot":
            self.log(f"Bot startet im Modus '{self.cfg['bot_mode']}'" + (" - nur Support, Main wird nicht besucht" if self.cfg['bot_mode'] == "support" else ""))
        j = core.Job(name, cmd, self.jobcb)
        self.jobs[name] = j
        j.start()

    def toggle_bot_pause(self):
        """Bot anhalten / fortsetzen: Datei bot_pause.flag (der Bot prueft sie bei jeder Wartezeit)."""
        f = core.HERE / "bot_pause.flag"
        try:
            if f.exists():
                f.unlink()
                self.log("Bot: weiter.")
            else:
                f.write_text("1", encoding="utf-8")
                self.log("Bot: Pause (stoppt nach der laufenden Aktion).")
        except OSError as e:
            self.log(f"Pause-Signal nicht geschrieben: {e}")
        self.bot_pause_btn.setText(i18n.tr("Weiter" if f.exists() else "Pause"))

    def sync_now(self):
        """Live-Sync sofort ausloesen (ohne die 20-s-Pause und ohne Zwei-Abfragen-Wartezeit); startet ihn, falls er nicht laeuft."""
        if self.cycle_running():                                   # Rundlauf laeuft: sofort den naechsten Rundlauf anfordern (wartet er gerade)
            try:
                (core.HERE / "cycle_now.flag").write_text("1", encoding="utf-8")
                self.log("Rundlauf wird jetzt angefordert ...")
            except OSError as e:
                self.log(f"Rundlauf-Signal nicht geschrieben: {e}")
            return
        if self.cycle_mode() and not (self.jobs.get("sync") and self.jobs["sync"].running):
            self.toggle_cycle()                                    # Rundlauf starten: laeuft sofort los
            return
        j = self.jobs.get("sync")
        if not (j and j.running):
            self.toggle("sync")
        try:
            (core.HERE / "sync_now.flag").write_text("1", encoding="utf-8")
            self.log("Sync wird jetzt erzwungen ...")
        except OSError as e:
            self.log(f"Sync-Signal nicht geschrieben: {e}")

    def bot_aliases(self, cid):
        """Namen, unter denen der Charakter im Spiel (englisch) erscheint: Sprecher aus den Skripten plus bot_aliases.json (von Hand)."""
        import json
        from collections import Counter
        out = []
        try:
            f = core._d("bot_aliases.json")
            if f.exists():
                out += [str(x) for x in (json.loads(f.read_text(encoding="utf-8")).get(cid) or [])]
        except (OSError, ValueError):
            pass
        try:
            if str(core.APP) not in sys.path:
                sys.path.insert(0, str(core.APP))
            import scene_audio as SA
            scr = Path(self.cfg["export"]) / "Text" / "adv" / "scenario"
            cnt = Counter()
            for ss in ("02", "03"):
                sp = scr / f"cs_{cid}_{ss}.evsc"
                if sp.exists():
                    for e in SA.entries(sp):
                        s_ = (e.get("speaker") or "").strip()
                        if e["kind"] == "voiced" and s_ and "<name>" not in s_ and s_.replace("?", ""):
                            cnt[s_] += 1
            out += [n for n, _ in cnt.most_common(2)]
        except Exception:  # noqa: BLE001
            pass
        seen, res = set(), []
        for x in out:
            if x.lower() not in seen and "|" not in x:
                seen.add(x.lower())
                res.append(x)
        return res

    def write_targets(self):
        """Charaktere mit mindestens einer gelben Szene der Liste (begonnen, aber es fehlt eine Datei)."""
        need = set(); other = set()                 # other = Charakter braucht auch etwas, das nur die Skriptpruefung nicht abdeckt (rote/H-Szenen)
        for s in self.scenes:
            c_ = s.char[3:] if s.char.startswith("hs_") else s.char
            if s.fail and not s.produced:          # rote Szenen: Bot besucht den Charakter mit (Skript/Stimme koennten fehlen)
                need.add(c_); other.add(c_)
                continue
            if s.produced or s.complete or not self.started(s):
                continue
            need.add(c_)
            if s.char.startswith("hs_"):
                other.add(c_)
        lines = [c + "".join("|" + x for x in self.bot_aliases(c)) for c in sorted(need)]
        try:
            (core.DAT / "bot_targets_voll.txt").write_text("\n".join(sorted(other)), encoding="utf-8")
            (core.DAT / "bot_targets.txt").write_text("\n".join(lines), encoding="utf-8")
            self.log(f"Bot-Zielliste: {len(need)} Charaktere (gelbe Szenen)")
        except OSError as e:
            self.log(f"Zielliste nicht geschrieben: {e}")

    def start_all(self):
        for n in ("sync", "bot"):
            j = self.jobs.get(n)
            if n == "sync" and (self.cycle_running() or (self.cycle_mode() and not (j and j.running))):
                if not self.cycle_running():
                    self.toggle_cycle()                      # Option 'Rundlauf': statt des einfachen Live-Syncs
                continue
            if not (j and j.running):
                self.toggle(n)

    def stop_all(self):
        self.queue.clear()
        self.stopped = set(self.prod_jobs)
        for j in list(self.jobs.values()) + list(self.prod_jobs.values()):
            j.stop()

    def import_extra(self, auto=False):
        src = (self.cfg.get("extra_source") or "").strip()
        if not src or not os.path.isdir(src):
            if src:
                self.log(f"Import: Ordner nicht gefunden: {src}")
            if not auto:
                QMessageBox.information(self, T("Import"), T("Bitte zuerst in den Einstellungen den Ordner der zusätzlichen Quelle wählen und speichern."))
            return
        j0 = self.jobs.get("import")
        if j0 and j0.running:
            return
        if self.cycle_running():                                   # der Rundlauf macht den Import selbst (als erster Schritt)
            if not auto:
                QMessageBox.information(self, "Import", T("Der Rundlauf läuft und arbeitet den Import-Ordner als ersten Schritt selbst ab. Zum manuellen Import den Rundlauf erst stoppen."))
            return
        if core.sync_busy():
            if auto:
                self.log("Import: Live-Sync holt gerade Dateien - Import startet beim nächsten Versuch.")
                QTimer.singleShot(30000, lambda: self.import_extra(True))
            else:
                QMessageBox.information(self, T("Import"), T("Live-Sync holt gerade Dateien - bitte gleich nochmal versuchen."))
            return
        if not auto and QMessageBox.question(self, T("Import"), T("Fehlende Dateien aus der zusätzlichen Quelle ergänzen? Eine größere Datei ersetzt eine kleinere lokale (vollständiger), sonst bleibt alles wie es ist.")) != QMessageBox.Yes:
            return
        self.log(f"Import: prüfe zusätzliche Quelle {src} ...")
        j = core.Job("import", core.cmd_import(self.cfg), self.jobcb)
        self.jobs["import"] = j
        j.start()

    def convert_all(self):
        if self.cycle_running():
            QMessageBox.information(self, T("Konvertieren"), T("Der Rundlauf läuft und wandelt fehlende Dateien selbst um (beim ersten Durchlauf nach dem Start). Zum manuellen Umwandeln den Rundlauf erst stoppen."))
            return
        if QMessageBox.question(self, T("Konvertieren"), T("Ganzen resource-Ordner neu durchgehen? Fertige Dateien werden übersprungen, es kann lange dauern.")) != QMessageBox.Yes:
            return
        j = core.Job("konvertieren", core.cmd_convert_all(self.cfg), self.jobcb)
        self.jobs["convert"] = j
        j.start()

    # -------------------------------------------------------- Einstellungen
    def build_settings(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(22, 18, 22, 18)
        v.addWidget(lbl("Einstellungen", "h1"))
        f = self._settings_section(v, "Ordner und Pfade", True)
        f2 = self._settings_section(v, "Szenen und Produktion", False)
        f3 = self._settings_section(v, "Sprache und Untertitel", False)
        self.sw = {}
        for k, label in (("resource", "Quellordner resource (vom Handy)"), ("export", "Export-Ordner"), ("extra_source", "Zusätzliche Quelle (Ordner von anderen, wird nur ergänzt)"), ("export_dir", "Zielordner für \"Exportieren\" (leer = jedes Mal fragen)")):
            e = QLineEdit(str(self.cfg[k]))
            e.setMinimumHeight(34)
            e.setMinimumWidth(420)
            b = QPushButton("Wählen")
            b.setMinimumHeight(34)
            b.setMinimumWidth(90)
            b.clicked.connect(lambda _=False, e=e: self.pick(e))
            row = QHBoxLayout()
            row.addWidget(e, 1)
            row.addWidget(b)
            if k in ("extra_source", "export_dir"):          # Eintrag leeren (und sofort speichern): wirkt auch wenn Tippen/Entf im Feld nicht greift
                bc = QPushButton("Leeren")
                bc.setMinimumHeight(34)
                bc.setMinimumWidth(80)
                bc.clicked.connect(lambda _=False, e=e: (e.clear(), self.save_settings(True)))
                row.addWidget(bc)
            box = QVBoxLayout()
            box.setSpacing(3)
            box.addLayout(row)
            vl = QLabel()
            vl.setTextFormat(Qt.RichText)
            box.addWidget(vl)
            f.addRow(label, box)
            self.sw[k] = e
            self.sw_val = getattr(self, "sw_val", {})
            self.sw_val[k] = vl
            e.textChanged.connect(lambda _t="", k=k: self.check_paths())
        e_ser = QLineEdit(str(self.cfg.get("adb_serial", "")))
        e_ser.setMinimumHeight(34)
        e_ser.setPlaceholderText("leer = Handy per USB;  BlueStacks: 127.0.0.1:5555")
        f.addRow(i18n.tr("ADB-Gerät (BlueStacks)"), e_ser)
        self.sw["adb_serial"] = e_ser
        self.s_from = QComboBox()
        self.s_from.addItem(i18n.tr("Nur Reward-Szene (Engine, ab der Belohnungsszene)"), "reward")
        self.s_from.addItem(i18n.tr("Von Anfang an (Szene komplett aus den Spieldaten)"), "beginning")
        self.s_from.setCurrentIndex(max(self.s_from.findData(self.cfg.get("h_from", "reward")), 0))
        f2.addRow(i18n.tr("H-Szenen: Umfang"), self.s_from)
        for w_ in (self.s_from,):
            w_.currentIndexChanged.connect(lambda *a: (self.save_cfg(), self.restart_check()))
        self.s_jobs = QSpinBox()
        self.s_jobs.setRange(0, 8)
        self.s_jobs.setSpecialValueText(i18n.tr("Automatisch"))
        self.s_jobs.setValue(int(self.cfg.get("render_jobs", 1) or 0))
        self.s_jobs.setToolTip(i18n.tr("Parallele Render-Prozesse für die Bild-für-Bild-Abschnitte (Multi-Render). 1 = wie bisher, Automatisch = bis zu 4. Ergebnis ist bildgleich; jeder Prozess braucht zusätzlichen Arbeitsspeicher."))
        self.s_jobs.valueChanged.connect(lambda *a: self.save_cfg())
        f2.addRow(i18n.tr("Multi-Render (Prozesse)"), self.s_jobs)

        # ---- Videoformat (einzige Stelle fuer Aufloesung, Bildrate, Qualitaet, Kodierung; gilt fuer Produktion und die Story-Dialoge) ----
        PRESETS = {"archiv": ("1920x1080", 60, "lossless", "schnell"), "gross": ("1920x1080", 60, "large", "schnell"), "mittel": ("1280x720", 60, "medium", "schnell"), "klein": ("1280x720", 30, "small", "schnell")}
        self.s_preset = QComboBox()
        for k_, t_ in (("archiv", "Archiv - 1080p, 60 Bilder/s, verlustfrei"), ("gross", "Groß (Standard) - 1080p, 60 Bilder/s, sehr gut"), ("mittel", "Mittel - 720p, 60 Bilder/s"), ("klein", "Klein - 720p, 30 Bilder/s"), ("eigene", "Eigene Werte (unten einzeln wählen)")):
            self.s_preset.addItem(i18n.tr(t_), k_)
        self.s_res = QComboBox()
        for k_, t_ in (("1280x720", "720p - 1280 × 720"), ("1920x1080", "1080p - 1920 × 1080 (Standard)"), ("3840x2160", "4K - 3840 × 2160 (hochskaliert, langsam, sehr große Dateien)"), ("2424x1080", "Handy-Zuschnitt - 2424 × 1080")):
            self.s_res.addItem(i18n.tr(t_), k_)
        self.s_fps = QComboBox()
        self.s_fps.addItem(i18n.tr("60 Bilder/s (Spielbildrate, Original)"), 60); self.s_fps.addItem(i18n.tr("30 Bilder/s (halbe Renderzeit und Dateigröße)"), 30)
        self.s_qual = QComboBox()
        for k_, t_, mb_ in self.Q_OPTS: self.s_qual.addItem(i18n.tr(t_), k_)
        self.s_enc = QComboBox()
        self.s_enc.addItem(i18n.tr("Schnell (Standard)"), "schnell"); self.s_enc.addItem(i18n.tr("Kleiner (gleiche Qualität, kleinere Datei, längere Kodierzeit)"), "kleiner")
        self.s_vf_est = QLabel(""); self.s_vf_est.setWordWrap(True)
        def _fps_cfg():
            try: v_ = int(float(self.cfg.get("story_fps", 60)))
            except (TypeError, ValueError): v_ = 60
            return 30 if v_ <= 30 else 60      # 24 und andere Werte passen nicht zu den 60 Spielbildern
        self.s_res.setCurrentIndex(max(self.s_res.findData(str(self.cfg.get("video_res", "1920x1080"))), 0))
        self.s_fps.setCurrentIndex(max(self.s_fps.findData(_fps_cfg()), 0))
        self.s_qual.setCurrentIndex(max(self.s_qual.findData(self.cfg.get("quality", "large")), 0))
        self.s_enc.setCurrentIndex(max(self.s_enc.findData(self.cfg.get("video_enc", "schnell")), 0))
        def _vf_cur():
            return (self.s_res.currentData(), int(self.s_fps.currentData()), self.s_qual.currentData(), self.s_enc.currentData())
        def _vf_est():
            try: w_, h_ = [int(x) for x in str(self.s_res.currentData()).split("x")]
            except ValueError: return
            # Richtwert je Minute bei 1080p/60: "Groß" gemessen (Szene 608,75 s = 575 MB, Engine-Lauf), die anderen Stufen im Verhältnis der bisherigen Tabelle (Groß 90 : Verlustfrei 1500 : Mittel 30 : Klein 11)
            mb = 57.0 * {"lossless": 1500 / 90.0, "large": 1.0, "medium": 30 / 90.0, "small": 11 / 90.0}.get(self.s_qual.currentData(), 1.0) * (w_ * h_) / (1920.0 * 1080.0) * (int(self.s_fps.currentData()) / 60.0) * (0.85 if self.s_enc.currentData() == "kleiner" else 1.0)
            self.s_vf_est.setText(i18n.tr("ca. %s pro Minute, 10 Minuten Szene ca. %s (Richtwert; verlustfrei wird sehr groß)") % (self._fmt_mb(mb), self._fmt_mb(mb * 10)))
        def _vf_preset_set(*_a):
            k_ = self.s_preset.currentData()
            if k_ in PRESETS:
                for w_ in (self.s_res, self.s_fps, self.s_qual, self.s_enc): w_.blockSignals(True)
                r_, f_, q_, e_ = PRESETS[k_]
                self.s_res.setCurrentIndex(max(self.s_res.findData(r_), 0)); self.s_fps.setCurrentIndex(max(self.s_fps.findData(f_), 0))
                self.s_qual.setCurrentIndex(max(self.s_qual.findData(q_), 0)); self.s_enc.setCurrentIndex(max(self.s_enc.findData(e_), 0))
                for w_ in (self.s_res, self.s_fps, self.s_qual, self.s_enc): w_.blockSignals(False)
            _vf_est(); self.save_cfg()
        def _vf_single(*_a):
            cur = _vf_cur(); name = next((k_ for k_, v_ in PRESETS.items() if v_ == cur), "eigene")
            self.s_preset.blockSignals(True); self.s_preset.setCurrentIndex(max(self.s_preset.findData(name), 0)); self.s_preset.blockSignals(False)
            _vf_est(); self.save_cfg()
        cur_ = _vf_cur(); self.s_preset.setCurrentIndex(max(self.s_preset.findData(next((k_ for k_, v_ in PRESETS.items() if v_ == cur_), "eigene")), 0))
        self.s_preset.currentIndexChanged.connect(_vf_preset_set)
        for w_ in (self.s_res, self.s_fps, self.s_qual, self.s_enc): w_.currentIndexChanged.connect(_vf_single)
        f2.addRow(i18n.tr("Videoformat: Voreinstellung"), self.s_preset)
        f2.addRow(i18n.tr("Auflösung"), self.s_res)
        f2.addRow(i18n.tr("Bildrate"), self.s_fps)
        f2.addRow(i18n.tr("Qualität"), self.s_qual)
        f2.addRow(i18n.tr("Kodierung"), self.s_enc)
        f2.addRow("", self.s_vf_est)
        _vf_est()

        def _regler(key, titel, tip, std):
            sl = QSlider(Qt.Horizontal); sl.setRange(0, 200); sl.setSingleStep(1); sl.setPageStep(10)      # Schritte zu 0,5 %
            sl.setValue(int(round(float(self.cfg.get(key, std)) * 2))); sl.setToolTip(i18n.tr(tip))
            lb = QLabel(); lb.setMinimumWidth(56)
            def _chg(v, lb=lb):
                lb.setText(("%.1f %%" % (v / 2.0)).replace(".", ",")); self.save_cfg()
            lb.setText(("%.1f %%" % (sl.value() / 2.0)).replace(".", ","))
            sl.valueChanged.connect(_chg)
            row = QWidget(); hl = QHBoxLayout(row); hl.setContentsMargins(0, 0, 0, 0); hl.addWidget(sl, 1); hl.addWidget(lb)
            f2.addRow(i18n.tr(titel), row)
            return sl
        self.s_ton_musik = _regler("ton_musik", "Lautstärke Musik (Spiel: 50 %)", "Lautstärke der Hintergrundmusik im Story-Video, 0–100 % wie die Sound-Einstellung des Spiels (Mitte 50 % = Spielstandard). Voreinstellung 50 % = Spielstandard. Gilt für alle folgenden Produktionen.", 50)
        self.s_ton_stimme = _regler("ton_stimme", "Lautstärke Stimmen (Spiel: 50 %)", "Lautstärke der Stimmen (Voice) im Story-Video, 0–100 % wie die Sound-Einstellung des Spiels (Mitte 50 % = Spielstandard). Voreinstellung 50 % = Spielstandard. Gilt für alle folgenden Produktionen.", 50)
        self.s_ton_effekt = _regler("ton_effekte", "Lautstärke Effekttöne (Spiel: 50 %)", "Lautstärke der Effekttöne (SE) im Story-Video, 0–100 % wie die Sound-Einstellung des Spiels (Mitte 50 % = Spielstandard). Voreinstellung 50 % = Spielstandard. Gilt für alle folgenden Produktionen.", 50)
        self.s_auto = QCheckBox(i18n.tr("Bereite Szenen automatisch produzieren (Produktion startet von selbst)"))
        self.s_auto.setChecked(self.v_auto.isChecked())
        self.s_auto.stateChanged.connect(lambda *a: self.v_auto.setChecked(self.s_auto.isChecked()))
        self.v_auto.stateChanged.connect(lambda *a: self.s_auto.setChecked(self.v_auto.isChecked()))
        f2.addRow(i18n.tr("Produktion"), self.s_auto)
        self.v_parts["episode"].stateChanged.connect(lambda *a: self.save_cfg())
        self.names = {}
        for code, nm in i18n.LANGS:
            pn = QLineEdit(str((self.cfg.get("player_names") or {}).get(code, "")))
            f3.addRow(f"Spielername · {nm}", pn)
            self.names[code] = pn
        uc = QComboBox()
        for code, nm in i18n.LANGS:
            uc.addItem(nm, code)
        uc.setCurrentIndex(max(0, [c for c, _ in i18n.LANGS].index(self.cfg.get("ui_lang", "de"))))
        f3.addRow("Sprache der Oberfläche", uc)
        self.ui_cb = uc
        sl_ = QComboBox()
        for code, nm in i18n.LANGS:
            sl_.addItem(nm, code)
        sl_.setCurrentIndex(max(0, [c for c, _ in i18n.LANGS].index(self.cfg.get("sub_lang", "en"))))
        f3.addRow("Sprache der Untertitel", sl_)
        self.sublang_cb = sl_
        mc = QComboBox()
        for code, t_ in (("skip", "Video nicht erstellen"), ("english", "Englisch verwenden"), ("request", "Übersetzung anfordern (Datei mit offenen Zeilen)")):
            mc.addItem(t_, code)
        mc.setCurrentIndex(max(0, ["skip", "english", "request"].index(self.cfg.get("sub_missing", "english"))))
        f3.addRow("Fehlt die Übersetzung", mc)
        self.missing_cb = mc
        self.sub_modes = [("sidecar", "Datei .ass daneben (Standard)"), ("none", "Keine Untertitel"), ("embed", "Eingebettet, im Player umschaltbar"), ("srt", "Datei .srt daneben (ohne Stil, fast überall)"),
                          ("burn", "Fest ins Bild eingebrannt")]
        cb = QComboBox()
        for k_, t_ in self.sub_modes:
            cb.addItem(t_, k_)
        cb.setCurrentIndex(max(0, [k_ for k_, _ in self.sub_modes].index(self.cfg.get("sub_mode", "sidecar")) if self.cfg.get("sub_mode", "sidecar") in [k_ for k_, _ in self.sub_modes] else 0))
        f3.addRow("Untertitel in neuen Videos", cb)
        self.sub_cb = cb
        j = QSpinBox()
        j.setRange(1, 32)
        j.setValue(int(self.cfg["jobs"]))
        f2.addRow("Parallele Konvertierungen", j)
        self.sw["jobs"] = j
        w2 = QSpinBox()
        w2.setRange(1, 6)
        w2.setValue(int(self.cfg.get("workers", 2)))
        f2.addRow("Parallele Produktionen (Videos gleichzeitig)", w2)
        self.sw["workers"] = w2
        for f_ in (f, f2, f3):
            for r_ in range(f_.rowCount()):
                li = f_.itemAt(r_, QFormLayout.LabelRole)
                if li and li.widget():
                    li.widget().setMinimumWidth(300)
                    li.widget().setWordWrap(True)
        self.autosave_t = QTimer(self)
        self.autosave_t.setSingleShot(True)
        self.autosave_t.timeout.connect(lambda: self.save_settings(quiet=True))
        for wd in list(self.sw.values()) + list(self.names.values()) + [uc, sl_, mc, cb]:
            if isinstance(wd, QLineEdit):
                wd.editingFinished.connect(lambda: self.autosave_t.start(600))
                wd.textChanged.connect(lambda *_: self.autosave_t.start(2000))
            elif isinstance(wd, QComboBox):
                wd.currentIndexChanged.connect(lambda *_: self.autosave_t.start(600))
            else:
                wd.valueChanged.connect(lambda *_: self.autosave_t.start(600))
        self.check_paths()
        row2 = QHBoxLayout()
        self.v_autosync = QCheckBox("Live-Sync automatisch starten, sobald das Handy verbunden ist")
        self.v_autosync.setChecked(bool(self.cfg.get("auto_sync", False)))
        self.v_autosync.stateChanged.connect(lambda *_: (self.cfg.__setitem__("auto_sync", self.v_autosync.isChecked()), self.autosave_t.start(600)))
        v.addWidget(self.v_autosync)
        b = QPushButton("Einrichtungsassistent …")
        b.clicked.connect(self.open_setup)
        row2.addWidget(b)
        row2.addWidget(lbl("Änderungen werden automatisch gespeichert.", "muted"))
        row2.addStretch()
        v.addLayout(row2)
        vs_ = lbl(version.summary(), "muted")
        vs_.setWordWrap(True)
        v.addWidget(vs_)
        v.addStretch()
        for cb_ in w.findChildren(QComboBox):   # lange Eintraege duerfen die Seite nicht verbreitern
            cb_.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            cb_.setMinimumContentsLength(46)
        sc = QScrollArea()                      # Seite scrollt in sich, das Fenster waechst nicht ueber den Bildschirm
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setWidget(w)
        return sc

    def _settings_section(self, v, title, open_):
        """einklappbarer Abschnitt der Einstellungen; liefert das Formular-Layout"""
        tt = i18n.tr(title)
        btn = QPushButton(("▾ " if open_ else "▸ ") + tt)
        btn.setProperty("_sec", title)
        btn.setCheckable(True)
        btn.setChecked(open_)
        btn.setStyleSheet("text-align:left; font-weight:700; padding:8px 12px;")
        c = card()
        f = QFormLayout(c)
        f.setContentsMargins(16, 16, 16, 16)
        f.setVerticalSpacing(12)
        f.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        c.setVisible(open_)
        btn.toggled.connect(lambda on, c=c, btn=btn, title=title: (c.setVisible(on), btn.setText(("▾ " if on else "▸ ") + i18n.tr(title))))
        v.addWidget(btn)
        v.addWidget(c)
        return f

    def check_paths(self):
        for k, e in self.sw.items():
            if isinstance(e, QLineEdit) and k in self.sw_val:
                lv, msg = V.validate_path(k, e.text())
                self.sw_val[k].setText(V.level_text(lv, msg))

    def open_setup(self):
        V.SetupDialog(self).exec()

    def maybe_setup(self):
        if self.cfg.get("setup_done"):
            return
        if any(r[0] == "bad" for r in V.run_checks(self.cfg)):
            self.open_setup()
        self.cfg["setup_done"] = True
        self.save_cfg()

    def pick(self, edit):
        d = QFileDialog.getExistingDirectory(self, T("Ordner wählen"), edit.text())
        if d:
            edit.setText(d)

    def save_settings(self, quiet=False):
        _old_extra = (self.cfg.get("extra_source") or "").strip()
        _old_paths = tuple(self.cfg.get(k) for k in ("resource", "export", "h_from", "full_scene", "no_script_fallback", "script_checks"))
        for k, w in self.sw.items():
            if isinstance(w, QLineEdit):
                self.cfg[k] = w.text().strip()
            elif isinstance(w, QSpinBox):
                self.cfg[k] = int(w.value())
            else:
                self.cfg[k] = float(w.value())
        self.cfg["sub_mode"] = self.sub_cb.currentData()
        self.cfg["sub_lang"] = self.sublang_cb.currentData()
        self.cfg["sub_missing"] = self.missing_cb.currentData()
        self.cfg["player_names"] = {c: (e.text().strip() or core.DEFAULTS["player_names"][c]) for c, e in self.names.items()}
        self.cfg["player_name"] = self.cfg["player_names"]["en"]
        _lang_changed = self.cfg.get("ui_lang") != self.ui_cb.currentData()
        self.cfg["ui_lang"] = self.ui_cb.currentData()
        self.cfg["auto_sync"] = self.v_autosync.isChecked()
        self.save_cfg()
        if _lang_changed:
            self.apply_ui_lang(self.cfg["ui_lang"])
        _new_paths = tuple(self.cfg.get(k) for k in ("resource", "export", "h_from", "full_scene", "no_script_fallback", "script_checks"))
        self.refresh_library(fast=(_new_paths == _old_paths))     # volle Pruefung nur, wenn Pfade/Modus geaendert wurden
        _new_extra = (self.cfg.get("extra_source") or "").strip()
        if _new_extra and _new_extra != _old_extra:
            QTimer.singleShot(500, lambda: self.import_extra(True))
        if quiet:
            self.flash("Gespeichert")
        else:
            QMessageBox.information(self, T("Gespeichert"), T("Einstellungen gespeichert."))

    def _vf_text(self):
        q = {o[0]: o[1] for o in getattr(self, "Q_OPTS", [])}.get(self.cfg.get("quality", "large"), str(self.cfg.get("quality", "large")))
        return i18n.tr("Videoformat") + ": %s, %s %s, %s  (" % (str(self.cfg.get("video_res", "1920x1080")).replace("x", " × "), int(float(self.cfg.get("story_fps", 60) or 60)), i18n.tr("Bilder/s"), i18n.tr(q)) + i18n.tr("ändern unter Einstellungen → Produktion") + ")"

    def update_q_est(self):
        """Groessenschaetzung der Szenen-Videos je Qualitaet (Richtwerte, 720p/60 fps, Anime-Inhalt)"""
        k = self.v_q.currentData()
        mb = {o[0]: o[2] for o in self.Q_OPTS}.get(k, 90)
        txt = i18n.tr("ca. %s pro Minute, 10 Minuten Szene ca. %s") % (self._fmt_mb(mb), self._fmt_mb(mb * 10))
        self.v_q_est.setText(txt)

    @staticmethod
    def _fmt_mb(mb):
        return ("%.1f GB" % (mb / 1000.0)) if mb >= 1000 else ("%d MB" % mb)

    def save_cfg(self):
        for k in ("pre_seconds", "total", "start_hold", "slow", "still_fade", "start_fade"):
            self.cfg.pop(k, None)
        self.cfg["bot_mode"] = self.v_mode.currentData() or "both"
        self.cfg["skip_main"] = self.v_skm.value()
        self.cfg["skip_support"] = self.v_sks.value()
        self.cfg["bot_watch"] = self.v_watch.value()
        self.cfg["bot_tap"] = self.v_tap.isChecked()
        if hasattr(self, "s_from"):
            self.cfg["h_from"] = self.s_from.currentData()
            self.cfg["h_episode"] = bool(self.v_parts.get("episode") is not None and self.v_parts["episode"].isChecked())
            self.cfg["bot_from"] = self.cfg["h_from"]
        if hasattr(self, "v_parts"):
            self.cfg["bot_parts"] = ",".join(k for k in ("episode", "secret1", "secret2") if (self.v_parts.get(k) is not None and self.v_parts[k].isChecked()) or (k == "episode" and self.cfg.get("h_episode"))) or "secret1,secret2"
        self.cfg["bot_targets"] = self.v_tgt.isChecked()
        if hasattr(self, "s_jobs"):
            self.cfg["render_jobs"] = self.s_jobs.value()
        if hasattr(self, "s_ton_musik"):
            self.cfg["ton_musik"] = self.s_ton_musik.value() / 2.0; self.cfg["ton_effekte"] = self.s_ton_effekt.value() / 2.0
            if hasattr(self, "s_ton_stimme"): self.cfg["ton_stimme"] = self.s_ton_stimme.value() / 2.0
        self.cfg["auto_produce"] = self.v_auto.isChecked()
        self.cfg["full_scene"] = self.v_full.isChecked()
        self.cfg["gpu"] = self.v_gpu.isChecked()
        if hasattr(self, "s_qual"):      # Videoformat: Einstellungen -> Produktion (einzige Stelle)
            self.cfg["quality"] = self.s_qual.currentData() or "large"
            self.cfg["video_res"] = self.s_res.currentData() or "1920x1080"
            self.cfg["story_fps"] = int(self.s_fps.currentData() or 60)
            self.cfg["video_enc"] = self.s_enc.currentData() or "schnell"
            self.cfg["video_preset"] = self.s_preset.currentData() or "eigene"
        elif hasattr(self, "v_q"):
            self.cfg["quality"] = self.v_q.currentData() or "large"
        if hasattr(self, "v_move"):
            self.cfg["move_on_export"] = self.v_move.isChecked()
        try:
            core.save_config(self.cfg)
        except OSError as e:
            self.log(f"Konfiguration konnte nicht gespeichert werden: {e}")

    # -------------------------------------------------------- Protokoll
    # ---------- Story-Tab (Hauptstory sc_*) und H-Szenen-Tab (cs_*: Episode _01, Szene 1 _02, Szene 2 _03) ----------
    def story_dir(self):
        return Path(self.cfg["export"]) / "Text" / "adv" / "scenario"

    def build_story(self, mode="story"):
        """Gleicher Aufbau wie die Bibliothek: Suche/Filter oben, Tabelle links, Vorschau + Details + Knoepfe rechts."""
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(22, 18, 22, 18)
        h = mode == "h"
        W = {"mode": mode, "items": {}}
        setattr(self, "st_" + mode, W)
        top = QHBoxLayout()
        top.addWidget(lbl("H-Szenen" if h else "Story", "h1"))
        top.addStretch()
        W["chips"] = QHBoxLayout()
        top.addLayout(W["chips"])
        v.addLayout(top)
        bar = QHBoxLayout()
        W["search"] = QLineEdit()
        W["search"].setPlaceholderText(i18n.tr("Suchen (Charakter, Szene) …" if h else "Suchen (z. B. main1) …"))
        W["search"].textChanged.connect(lambda *_: self.story_fill(mode))
        bar.addWidget(W["search"], 1)
        if h:
            W["kind"] = QComboBox()
            for k, n in (("all", "Alle Teile"), ("01", "Episode (_01)"), ("02", "Szene 1 (_02)"), ("03", "Szene 2 (_03)")):
                W["kind"].addItem(i18n.tr(n), k)
            W["kind"].currentIndexChanged.connect(lambda *_: self.story_fill(mode))
            bar.addWidget(W["kind"])
        W["flt"] = QComboBox()
        for k, n in (("all", "Alle"), ("todo", "Noch nicht gerendert"), ("ready", "Bereit zum Rendern"), ("miss", "Unvollständig"), ("done", "Fertig gerendert"), ("nonen", "Nur nicht englisch")):
            W["flt"].addItem(i18n.tr(n), k)
        W["flt"].currentIndexChanged.connect(lambda *_: self.story_fill(mode))
        bar.addWidget(W["flt"])
        bu = QPushButton("Aktualisieren")
        bu.clicked.connect(lambda: self.story_fill(mode, rescan=True))
        bar.addWidget(bu)
        v.addLayout(bar)
        sp = QSplitter()
        W["tree"] = QTreeWidget()
        tr = W["tree"]
        tr.setColumnCount(4)
        tr.setHeaderLabels([i18n.tr("Charakter") if h else i18n.tr("Szene"), i18n.tr("Teil") if h else i18n.tr("Datei"), i18n.tr("Dauer"), i18n.tr("Status")])
        tr.setAlternatingRowColors(True)
        tr.setRootIsDecorated(False)
        tr.setSelectionMode(QAbstractItemView.ExtendedSelection)
        make_deselectable(tr)
        tr.setSortingEnabled(True)
        tr.setColumnWidth(0, 190)
        tr.setColumnWidth(1, 90)
        tr.setColumnWidth(2, 70)
        tr.itemSelectionChanged.connect(lambda: self.story_detail(mode))
        tr.itemDoubleClicked.connect(lambda *a: self.story_play(mode))
        sp.addWidget(tr)
        d = card()
        dl = QVBoxLayout(d)
        dl.setContentsMargins(16, 16, 16, 16)
        W["title"] = lbl("Szene wählen", "h2")
        dl.addWidget(W["title"])
        W["chip_row"] = QHBoxLayout()
        dl.addLayout(W["chip_row"])
        W["img"] = lbl("Vorschau", "img")
        W["img"].setMinimumSize(160, 90)
        W["img"].setMaximumSize(1600, 900)
        W["img"].setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        W["img"].setAlignment(Qt.AlignCenter)
        W["pm"] = QPixmap()

        def _rs(e, W=W):
            if not W["pm"].isNull():
                W["img"].setPixmap(W["pm"].scaled(W["img"].size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
            QLabel.resizeEvent(W["img"], e)
            if W.get("warn") is not None and W["warn"].isVisible():
                W["warn"].move(max(0, W["img"].width() - W["warn"].width() - 8), 8)
        W["img"].resizeEvent = _rs
        W["warn"] = QLabel("", W["img"])      # kleines Warnzeichen oben rechts im Vorschaubild (Skript nicht englisch); verschwindet von selbst, sobald ein englisches Skript da ist
        W["warn"].setStyleSheet(f"background: rgba(0,0,0,150); color:{AMBER}; border-radius:8px; padding:2px 8px; font-weight:700;")
        W["warn"].setAttribute(Qt.WA_TransparentForMouseEvents)
        W["warn"].hide()
        W["img"].setCursor(Qt.PointingHandCursor)
        W["img"].mousePressEvent = lambda e: self.story_play(mode)
        dl.addWidget(W["img"], 1)
        W["info"] = lbl("", "muted")
        W["info"].setWordWrap(True)
        dl.addWidget(W["info"])
        bg = QGridLayout()
        bg.setHorizontalSpacing(8)
        bg.setVerticalSpacing(8)
        W["b_go"] = QPushButton("Rendern")
        W["b_go"].setObjectName("primary")
        W["b_go"].clicked.connect(lambda: self.story_start(mode))
        W["b_play"] = QPushButton("▶  Ansehen")
        W["b_play"].clicked.connect(lambda: self.story_play(mode))
        b_all = QPushButton("Alle bereiten rendern")
        b_all.clicked.connect(lambda: self.story_start(mode, all_ready=True))
        b_dir = QPushButton("Ordner öffnen")
        b_dir.clicked.connect(lambda: (self.story_out(mode).mkdir(parents=True, exist_ok=True), open_path(self.story_out(mode))))
        for i, b_ in enumerate((W["b_go"], W["b_play"], b_all, b_dir)):
            b_.setMinimumHeight(34)
            b_.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            bg.addWidget(b_, i // 2, i % 2)
        dl.addLayout(bg)
        o = QHBoxLayout()
        W["fmt"] = lbl(self._vf_text(), "muted")      # Videoformat steht unter Einstellungen -> Produktion; hier nur Anzeige
        o.addWidget(W["fmt"], 1)
        dl.addLayout(o)
        W["skip"] = QCheckBox(i18n.tr("Vorhandene überspringen"))
        W["skip"].setChecked(True)
        dl.addWidget(W["skip"])
        if h:
            W["join"] = QCheckBox(i18n.tr("Episode vor die Szene setzen (ein Video)"))
            W["join"].setChecked(True)
            dl.addWidget(W["join"])
        W["status"] = lbl("", "muted")
        dl.addWidget(W["status"])
        d.setMinimumWidth(380)
        sp.addWidget(d)
        sp.setStretchFactor(0, 3)
        sp.setStretchFactor(1, 2)
        v.addWidget(sp, 1)
        QTimer.singleShot(500, lambda: self.story_fill(mode))
        return w

    def story_out(self, mode):
        if mode == "h":                                    # fertige H-Videos: derselbe Pfad wie bei der reinen H-Szenen-Produktion
            return core.out_dir(self.cfg)
        return Path(self.cfg["export"]) / "Video_Story"

    def story_label(self, mode, n):
        if mode != "h":
            return n, "—"
        c, _, nr = n[3:].rpartition("_")
        return c, {"01": "Episode", "02": "Szene 1", "03": "Szene 2"}.get(nr, nr)

    def story_fill(self, mode, rescan=False):
        """Skripte im Hintergrund pruefen (sonst friert das Fenster ein), danach Tabelle fuellen."""
        import threading
        W = getattr(self, "st_" + mode)
        if W.get("busy"):
            return
        sys.path.insert(0, str(core.APP / "story"))
        import story_need
        if rescan:
            story_need._cache.clear()
            story_need._info.clear()
        ex = Path(self.cfg["export"])
        d = self.story_dir()
        pre = "cs_" if mode == "h" else "sc_"
        names = sorted(q.stem for q in d.glob("*.evsc") if q.stem.startswith(pre)) if d.exists() else []
        W["busy"] = True
        W["res"] = {}
        W["status"].setText(i18n.tr("Prüfe Skripte ...") + f" (0/{len(names)})")

        def work():
            for n in names:
                try:
                    W["res"][n] = story_need.info(ex, n, self.cfg.get("resource"))
                except Exception:  # noqa: BLE001
                    W["res"][n] = dict(total=0, lines=0, preview=None, missing=["nicht lesbar"])
            W["fin"] = True
        W["fin"] = False
        threading.Thread(target=work, daemon=True).start()

        def poll():
            if not W["fin"]:
                W["status"].setText(i18n.tr("Prüfe Skripte ...") + f" ({len(W['res'])}/{len(names)})")
                QTimer.singleShot(250, poll)
                return
            W["busy"] = False
            W["status"].setText("")
            self.story_populate(mode, names)
        QTimer.singleShot(250, poll)

    def story_populate(self, mode, names):
        W = getattr(self, "st_" + mode)
        flt = W["search"].text().strip().lower()
        kind = W["kind"].currentData() if mode == "h" else "all"
        fl = W["flt"].currentData()
        out = self.story_out(mode)
        W["tree"].setSortingEnabled(False)
        W["tree"].clear()
        W["items"] = {}
        cnt = {"done": 0, "ready": 0, "miss": 0}
        for n in names:
            lab, part = self.story_label(mode, n)
            if flt and flt not in n.lower() and flt not in lab.lower():
                continue
            if kind != "all" and not n.endswith("_" + kind):
                continue
            inf = W["res"].get(n) or dict(total=0, lines=0, preview=None, missing=["nicht lesbar"])
            done = (out / (n + ".mp4")).exists()
            ready = not inf["missing"]
            st = "fertig" if done else ("bereit" if ready else "unvollständig: " + ", ".join(inf["missing"][:3]) + (" …" if len(inf["missing"]) > 3 else ""))
            cnt["done" if done else ("ready" if ready else "miss")] += 1
            if fl == "nonen" and inf.get("sprache") not in ("ja", "zh", "gemischt"):
                continue
            if (fl == "todo" and done) or (fl == "ready" and not (ready and not done)) or (fl == "miss" and ready) or (fl == "done" and not done):
                continue
            tot = int(inf["total"])
            it = QTreeWidgetItem([lab, part, f"{tot // 60}:{tot % 60:02d}" if tot else "", i18n.tr(st) if len(st) < 12 else st])
            it.setData(0, Qt.UserRole, n)
            it.setForeground(3, QColor(GREEN if done else (ACCENT if ready else AMBER)))
            W["tree"].addTopLevelItem(it)
            W["items"][n] = (it, inf, done, ready)
        W["tree"].setSortingEnabled(True)
        W["tree"].sortByColumn(0, Qt.AscendingOrder)
        while W["chips"].count():
            x = W["chips"].takeAt(0).widget()
            if x:
                x.hide(); x.setParent(None); x.deleteLater()
        for k_, txt, col in (("done", "fertig", GREEN), ("ready", "bereit", ACCENT), ("miss", "unvollständig", AMBER)):
            W["chips"].addWidget(chip(f"{cnt[k_]} {i18n.tr(txt)}", col))
        if not names:
            W["status"].setText(i18n.tr("Keine Skripte gefunden - zuerst unter Einstellungen die Spieldaten umwandeln (Text/adv/scenario)."))

    def story_sel(self, mode):
        W = getattr(self, "st_" + mode)
        return [i.data(0, Qt.UserRole) for i in W["tree"].selectedItems()]

    def story_detail(self, mode):
        W = getattr(self, "st_" + mode)
        sel = self.story_sel(mode)
        if not sel:
            return
        n = sel[0]
        it, inf, done, ready = W["items"][n]
        lab, part = self.story_label(mode, n)
        W["title"].setText(f"{lab} · {part}" if mode == "h" else n)
        while W["chip_row"].count():
            x = W["chip_row"].takeAt(0).widget()
            if x:
                x.hide(); x.setParent(None); x.deleteLater()
        W["chip_row"].addWidget(chip(i18n.tr("fertig") if done else (i18n.tr("bereit") if ready else i18n.tr("Unvollständig")), GREEN if done else (ACCENT if ready else AMBER)))
        W["chip_row"].addStretch()
        pm = QPixmap(inf["preview"]) if inf.get("preview") else QPixmap()
        W["pm"] = pm
        sp_ = inf.get("sprache")
        if sp_ in ("en", "ja", "zh", "gemischt"):
            col_ = GREEN if sp_ == "en" else AMBER
            W["warn"].setStyleSheet(f"background: rgba(0,0,0,150); color:{col_}; border-radius:8px; padding:2px 8px; font-weight:700;")
            W["warn"].setText({"en": "EN", "ja": "\u26a0 JP", "zh": "\u26a0 ZH", "gemischt": "\u26a0 JP+EN"}[sp_])
            W["warn"].setToolTip(i18n.tr("Untertitel englisch") if sp_ == "en" else i18n.tr("Untertitel nicht englisch - verschwindet von selbst, sobald ein englisches Skript importiert ist."))
            W["warn"].adjustSize(); W["warn"].move(max(0, W["img"].width() - W["warn"].width() - 8), 8); W["warn"].show(); W["warn"].raise_()
        else:
            W["warn"].hide()
        if pm.isNull():
            W["img"].setPixmap(QPixmap())
            W["img"].setText(i18n.tr("Vorschau fehlt"))
        else:
            W["img"].setPixmap(pm.scaled(W["img"].size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        tot = int(inf["total"])
        lines = [f"{n} · {tot // 60}:{tot % 60:02d} min · {inf['lines']} " + i18n.tr("Textzeilen")]
        if inf["missing"]:
            lines.append(i18n.tr("Fehlt:") + " " + ", ".join(inf["missing"][:12]) + (" …" if len(inf["missing"]) > 12 else ""))
        if len(sel) > 1:
            lines.insert(0, f"{len(sel)} " + i18n.tr("Szenen gewählt"))
        W["info"].setText("\n".join(lines))

    def story_play(self, mode):
        sel = self.story_sel(mode)
        if sel:
            p = self.story_out(mode) / (sel[0] + ".mp4")
            if p.exists():
                open_path(p)

    def story_start(self, mode, all_ready=False):
        W = getattr(self, "st_" + mode)
        j = self.jobs.get("story_" + mode)
        if j and j.running:
            return
        if all_ready:
            sel = [n for n, (it, inf, done, ready) in W["items"].items() if ready and not done]
        else:
            sel = [n for n in self.story_sel(mode) if W["items"][n][3]]
        if not sel:
            W["status"].setText(i18n.tr("Nichts gewählt."))
            return
        self.save_cfg()
        out = self.story_out(mode)
        out.mkdir(parents=True, exist_ok=True)
        root = Path(self.cfg["export"]).parent
        join = mode == "h" and W["join"].isChecked()
        steps = []
        built_eps, temp_files = set(), []

        def build(n, dst):
            return [sys.executable, "-u", str(core.APP / "story" / "story_temp_lauf.py"), str(self.story_dir() / (n + ".evsc")), str(dst),      # 16.12.: wie Watch je Szene frisch aus resource (temporaerer Export)
                    "--root", str(root), "--resource", self.cfg["resource"], "--fps", str(self.cfg.get("story_fps", 60)), "--quality", str(self.cfg.get("quality", "large")), "--size", str(self.cfg.get("video_res", "1920x1080")), "--enc", str(self.cfg.get("video_enc", "schnell")),
                    "--player", self.cfg.get("player_name", "the captain"), "--jobs", str(self.cfg.get("render_jobs", 1)),
                    "--musik-prozent", str(self.cfg.get("ton_musik", 50)), "--stimme-prozent", str(self.cfg.get("ton_stimme", 50)), "--effekt-prozent", str(self.cfg.get("ton_effekte", 50))]
        for n in sel:
            if n.endswith("_01") and join and mode == "h":
                continue                                   # Episode kommt als Vorspann vor die Szenen (eigenes Video nur ohne Haken)
            dst = out / (n + ".mp4")
            if W["skip"].isChecked() and dst.exists():
                continue
            if join and n.startswith("cs_") and not n.endswith("_01"):
                ep = n.rsplit("_", 1)[0] + "_01"
                if (self.story_dir() / (ep + ".evsc")).exists():
                    import tempfile
                    tdir = Path(tempfile.gettempdir()) / "LegeClo_Teile"      # Teilvideos nur voruebergehend, am Ende geloescht
                    epv = tdir / (ep + ".mp4")
                    epv.parent.mkdir(parents=True, exist_ok=True)
                    if ep not in built_eps:
                        steps.append(build(ep, epv)); built_eps.add(ep); temp_files.append(str(epv))
                    tmp = tdir / (n + ".mp4")
                    temp_files.append(str(tmp))
                    steps.append(build(n, tmp))
                    steps.append(["@concat", str(dst), str(epv), str(tmp)])
                    continue
            steps.append(build(n, dst))
        if not steps:
            W["status"].setText(i18n.tr("Alles schon vorhanden."))
            return
        if temp_files:
            steps.append(["@rm"] + temp_files)
        import json as _j
        cmd = [sys.executable, "-u", str(core.APP / "story" / "story_batch.py"), _j.dumps(steps)]
        W["status"].setText(i18n.tr("Läuft ... (Fortschritt im Protokoll)"))
        j = core.Job("story_" + mode, cmd, self.jobcb)
        self.jobs["story_" + mode] = j
        j.start()

    def build_log(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(22, 18, 22, 18)
        v.addWidget(lbl("Protokoll", "h1"))
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(5000)
        self.log_view.setFont(QFont("Consolas", 10))
        v.addWidget(self.log_view, 1)
        return w

    def log(self, s):
        self.bridge.log.emit(s)

    def jobcb(self, name, line):
        if line.startswith("@@CYCLE recheck"):            # Rundlauf hat umgewandelt: Bibliothek nach dem Rundlauf neu pruefen (Dateistempel sieht diese Ordner nicht)
            self._cycle_recheck = True
            return
        if line.startswith("@@P "):                       # Fortschritt: @@P <Prozent> <Text>
            try:
                parts = line[4:].split(" ", 1)
                self.prog[name] = (max(0, min(100, int(parts[0]))), parts[1] if len(parts) > 1 else "")
            except ValueError:
                pass
            return
        if line.startswith("@@D "):                       # Dauer des Videos in s (fuer die ffmpeg-Prozente)
            try:
                self.prog_d[name] = float(line[4:])
            except ValueError:
                pass
            return
        if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
            d = self.prog_d.get(name)
            try:
                us = int(line.split("=", 1)[1])
            except ValueError:
                return
            if d and us > 0:
                self.prog[name] = (int(10 + 70 * min(1.0, us / 1e6 / d)), "Video bauen")
            return
        if line.startswith(core._PROG_PREFIX):
            return
        self.last[name] = line
        if line.startswith("INFO ") and "nicht exportiert" in line:      # Umwandlung meldet tausende Hinweise - das Protokoll nicht damit fluten (Oberflaeche wird sonst traege)
            return
        now = time.time()
        lt = getattr(self, "_lt", None)
        if lt is None:
            lt = self._lt = {}
        sec, cnt = lt.get(name, (0, 0))
        if int(now) != sec:
            if cnt > 25:
                self.bridge.log.emit(f"[{name}] ... {cnt - 25} weitere Zeilen ausgeblendet")
            sec, cnt = int(now), 0
        cnt += 1
        lt[name] = (sec, cnt)
        if cnt > 25:
            return
        self.bridge.log.emit(f"[{name}] {line}")


    def append_log(self, s):
        try:
            import logtr
            s = logtr.tr(s)
        except Exception:
            pass
        self.log_view.appendPlainText(s)

    # -------------------------------------------------------- Takt
    def tick(self):
        done = [k for k, j in self.prod_jobs.items() if not j.running and j.thread and not j.thread.is_alive()]
        if done:
            st = core.load_state()
            for k in done:
                j = self.prod_jobs.pop(k)
                self.prog.pop(k.replace("hs_", "").replace("_mo_", " "), None)
                if k in getattr(self, "stopped", set()):
                    continue
                s = next((x for x in self.scenes if x.climax_stem == k), None)
                ok = core.final_path(self.cfg, k).exists()
                if ok:
                    st["failed"].pop(k, None)
                    st["done"][k] = {"time": time.strftime("%Y-%m-%d %H:%M"), "exported": False, "mode": self.cfg.get("h_from", "reward")}
                else:
                    why = core.fail_reason(j.tail, j.returncode)
                    self.log(f"[Produktion] {k} nicht erzeugt: {why}")
                    try:
                        with open(core.BER / "produktion_fehler.txt", "a", encoding="utf-8") as ff_:
                            ff_.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {k}  {why}\n    " + "\n    ".join(j.tail[-6:]) + "\n")
                    except OSError:
                        pass
                    if why != "Festplatte voll" and s is not None:     # Platzmangel: beim naechsten Takt erneut versuchen
                        st["failed"][k] = {"time": time.strftime("%Y-%m-%d %H:%M"), "reason": why, "sig": s.sig}
            core.save_state(st)
            self.refresh_library(fast=True)
        self.run_queue()
        self.update_pipe()
        self.update_live()
        if self.pages.currentIndex() == 1:
            self.prod_page.refresh_queue()
        for n, btn, a, b, st in (("bot", self.bot_btn, "Bot stoppen", "Bot starten", self.bot_state),
                                 ("sync", self.sync_btn, "Live-Sync stoppen", "Live-Sync starten", self.sync_state)):
            if n == "sync" and self.cycle_running():               # Rundlauf ist die Betriebsart des Live-Syncs
                n = "rundlauf"
            j = self.jobs.get(n)
            run = bool(j and j.running)
            if n == "bot" and not run and self._orphan_bot():
                run = True
                self.last["bot"] = "läuft noch (alter Prozess, Stoppen beendet ihn)"
            btn.setText(i18n.tr(a if run else b))
            paused_ = n == "bot" and run and (core.HERE / "bot_pause.flag").exists()
            st.setText(i18n.tr("pausiert - 'Weiter' drücken") if paused_ else (i18n.tr((self.last.get(n, "") or "läuft …")[:90]) if run else ""))
            if n == "bot":
                self.bot_pause_btn.setEnabled(run)
                self.bot_pause_btn.setText(i18n.tr("Weiter" if paused_ else "Pause"))
        run = [n for n, j in self.jobs.items() if j.running] + [(i18n.tr("Produktion") + " x%d" % len(self.prod_jobs))] * bool(self.prod_jobs)
        self.job_lbl.setText(i18n.tr("Läuft: ") + ", ".join(i18n.tr(x) for x in run) if run else "")
        self.q_lbl.setText((i18n.tr("Produziere: ") + ", ".join(k.replace("hs_", "").replace("_mo_", " ") for k in self.prod_jobs) + f" · {i18n.tr('Warteschlange')} {len(self.queue)}")
                           if self.prod_jobs else (f"{i18n.tr('Warteschlange')}: {len(self.queue)}" if self.queue else ""))

    def _orphan_bot(self):
        if time.time() - getattr(self, "_ob_t", 0) > 4:
            self._ob_t = time.time()
            self._ob = bool(core.bot_pid())
        return getattr(self, "_ob", False)

    def slow_tick(self):
        self.check_adb()
        # Bibliothek nur neu pruefen, wenn neue Dateien da sind (billiger Fingerabdruck der Quellordner) - nicht mehr alle 30 s
        if not self.prod_jobs and not getattr(self, "_scanning", False) and getattr(self, "_stamp", None) is not None and not core.cycle_busy():
            # (waehrend des Rundlaufs keine Pruefung: erst wenn Import, Kabel und IP alle durch sind, wird auf neue Dateien geprueft)
            try:
                now = core.files_stamp(self.cfg)
            except Exception:  # noqa: BLE001
                now = None
            if now is not None and now != self._stamp:
                self._stamp = now
                self.log("[Bibliothek] Neue Dateien erkannt - unvollständige Einträge werden neu geprüft.")
                self.restart_check(only_incomplete=True)          # Zwischenspeicher der Dateilisten leeren, aber komplette Eintraege und Pruefzaehler behalten
        if getattr(self, "_cycle_recheck", False) and not core.cycle_busy() and not self.prod_jobs and not getattr(self, "_scanning", False):
            self._cycle_recheck = False
            try:
                self._stamp = core.files_stamp(self.cfg)
            except Exception:  # noqa: BLE001
                pass
            self.log("[Bibliothek] Rundlauf hat Dateien umgewandelt - unvollständige Einträge werden neu geprüft.")
            self.restart_check(only_incomplete=True)
        if self.v_auto.isChecked() and not self.auto_paused:
            QTimer.singleShot(3000, lambda: self.enqueue(self.scenes))

    def closeEvent(self, e):
        if any(j.running for j in list(self.jobs.values()) + list(self.prod_jobs.values())):
            if QMessageBox.question(self, T("Beenden"), T("Es laufen noch Prozesse. Alle beenden und schließen?")) != QMessageBox.Yes:
                e.ignore()
                return
        self.stop_all()
        e.accept()


def main():
    try:                                           # eigene Taskleisten-Gruppe, damit das Icon dort erscheint
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LegeClo.Studio")
    except Exception:
        pass
    app = QApplication(sys.argv)
    try:
        from PySide6.QtGui import QIcon
        _ico = Path(__file__).resolve().parent / "Jeanne.ico"
        if _ico.exists():
            app.setWindowIcon(QIcon(str(_ico)))
    except Exception:
        pass
    app.setStyleSheet(QSS)
    import paths, setup_tools      # 17.12.: first-start setup (external programs into Tools), then only Tools is used
    if setup_tools.missing() and not setup_tools.gui(studio=True):
        sys.exit("LegeClo Studio: required programs missing (setup cancelled)")
    os.environ["PATH"] = os.pathsep.join(paths.tool_dirs() + [os.environ.get("PATH", "")])
    try:      # Voruebergehendes (Teilvideos, Ablaufplaene) auf das Projektlaufwerk statt C:\\...\\Temp
        import temp_ort; temp_ort.setze()
    except Exception as _ex:
        print("Temp-Ort:", _ex)
    w = Main()
    w.show()
    try:      # Video-Kodierer (NVENC/AMF/QSV/libx264) einmal erkennen und merken (programme\kodierer_erkennung.json)
        sys.path.insert(0, str(Path(__file__).resolve().parent / "story")); import kodierer; kodierer.starte_erkennung()
    except Exception as _ex:
        print("Kodierer-Erkennung:", _ex)
    if "--shot" in sys.argv:                       # Selbsttest: Screenshots speichern und beenden
        out = Path(sys.argv[sys.argv.index("--shot") + 1])
        def snap():
            for i, n in enumerate(("bib", "prod", "handy", "story", "h", "einst", "log")):
                w.nav.setCurrentRow(i)
                app.processEvents()
                if i == 0 and w.tree.topLevelItemCount():
                    w.tree.topLevelItem(w.tree.topLevelItemCount() - 1).setSelected(True)
                    w.show_detail()
                app.processEvents()
                w.grab().save(str(out / f"qt_{n}.png"))
            app.quit()
        QTimer.singleShot(3500, snap)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
