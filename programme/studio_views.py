"""Zusatzansichten fuer LegeClo Studio: Pipeline-Leiste, Produktion (Warteschlange + Vollstaendigkeit & Probleme),
Pfad-Pruefung und Einrichtungsassistent."""
__version__ = "6.2.8"      # Programmversion, bei JEDER Änderung erhöhen (siehe Aenderungen.txt)
import importlib.util
import shutil
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QTabWidget, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

import studio_core as core
import i18n

T = i18n.tr

GREEN, AMBER, RED, ACCENT, MUTED = "#38c172", "#e6a817", "#e5534b", "#6c8cff", "#8b91a3"


def _lbl(text, name=None):
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    return l


# ------------------------------------------------------------------ Pfad-Pruefung
def validate_path(key, text):
    """-> (stufe, Text); stufe: ok | warn | bad"""
    t = (text or "").strip()
    if not t:
        return ("warn", "nicht gesetzt") if key == "extra_source" else (("warn", "leer - beim Exportieren wird jedes Mal gefragt") if key == "export_dir" else ("bad", "leer"))
    p = Path(t)
    if key == "resource":
        if not p.is_dir():
            return "bad", "Ordner existiert nicht"
        n = sum(1 for _ in p.glob("*"))
        return ("ok", "Ordner gefunden") if n else ("warn", "Ordner ist leer (noch nichts synchronisiert?)")
    if key == "export":
        if p.name.lower() in ("video", "video_szene_voll", "video_climax_blend", "bild"):
            return "warn", "zeigt auf einen Unterordner - wird beim Start auf den Hauptordner Export korrigiert"
        if not p.is_dir():
            return "bad", "Ordner existiert nicht"
        return ("ok", "Export-Ordner mit Sound/Text/Video") if (p / "Sound").exists() or (p / "Text").exists() else ("warn", "Ordner ohne Sound/Text (noch leer?)")
    if key == "export_dir":
        if p.is_dir():
            return "ok", "Ordner gefunden"
        return ("warn", "Ordner wird beim ersten Export angelegt") if p.parent.exists() else ("bad", "Laufwerk/Elternordner nicht erreichbar")
    if key == "extra_source":
        return ("ok", "Ordner gefunden") if p.is_dir() else ("bad", "Ordner existiert nicht")
    return ("ok", "")


LEVEL = {"ok": (GREEN, "✓"), "warn": (AMBER, "!"), "bad": (RED, "✗")}


def level_text(level, msg):
    col, sym = LEVEL[level]
    return f'<span style="color:{col};font-weight:600">{sym}</span> <span style="color:{MUTED}">{T(msg)}</span>'


# ------------------------------------------------------------------ Pipeline-Leiste
class PipelineBar(QFrame):
    NAMES = ("Handy", "Sync", "Umwandlung", "Produktion", "Export")

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 8, 14, 8)
        h.setSpacing(6)
        self.w = []
        for i, n in enumerate(self.NAMES):
            if i:
                h.addWidget(_lbl("›", "muted"))
            l = QLabel(n)
            l.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            l.setAlignment(Qt.AlignCenter)
            h.addWidget(l, 1)
            self.w.append(l)
        self.set(0, "Handy", "—", MUTED)

    def set(self, i, name, detail, color):
        r, g, b = int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)
        self.w[i].setText(f"{T(name)}: {T(detail)}" if detail else T(name))
        self.w[i].setStyleSheet(f"background: rgba({r},{g},{b},38); color:{color}; border-radius:9px; padding:5px 8px; font-weight:600;")


# ------------------------------------------------------------------ Produktion
def _hint(item):
    if item.startswith("mo_"):
        return "Clip fehlt - Sync holt ihn vom Handy (Handy & Bot → Live-Sync), danach Umwandlung"
    if item.startswith("st_"):
        return "Standbild fehlt - Sync holt es vom Handy, danach Umwandlung"
    if item.startswith("Sprache"):
        return "Stimmdatei fehlt - Sync/Umwandlung nachholen; fehlt sie im Spiel, bleibt die Szene stumm"
    return "Skript fehlt - Sync holt es; nach mehreren Prüfungen wird ohne Skript aus Bildern gebaut"


class ProductionPage(QWidget):
    def __init__(self, main):
        super().__init__()
        self.m = main
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 18)
        v.addWidget(_lbl("Produktion", "h1"))
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("QTabWidget::pane{border:none;} QTabBar::tab{background:#252937;padding:8px 16px;border-radius:8px;margin-right:6px;}"
                                "QTabBar::tab:selected{background:#6c8cff;color:white;}")
        v.addWidget(self.tabs, 1)

        q = QWidget()
        ql = QVBoxLayout(q)
        ql.setContentsMargins(0, 10, 0, 0)
        self.qtree = QTreeWidget()
        self.qtree.setHeaderLabels(["Szene", "Stand"])
        self.qtree.setRootIsDecorated(False)
        self.qtree.setColumnWidth(0, 260)
        ql.addWidget(self.qtree, 1)
        r = QHBoxLayout()
        b1 = QPushButton("Alle bereiten produzieren")
        b1.setObjectName("primary")
        b1.clicked.connect(self.m.produce_all)
        b2 = QPushButton("Warteschlange leeren")
        b2.clicked.connect(self.clear_queue)
        r.addWidget(b1)
        r.addWidget(b2)
        r.addStretch()
        ql.addLayout(r)
        self.tabs.addTab(q, "Warteschlange")

        a = QWidget()
        al = QVBoxLayout(a)
        al.setContentsMargins(0, 10, 0, 0)
        self.sum_lbl = _lbl("", "muted")
        al.addWidget(self.sum_lbl)
        self.atree = QTreeWidget()
        self.atree.setHeaderLabels(["Szene / Punkt", "Was fehlt oder ist schiefgegangen"])
        self.atree.setColumnWidth(0, 300)
        self.atree.setAlternatingRowColors(True)
        al.addWidget(self.atree, 1)
        r = QHBoxLayout()
        for txt, fn, tip in (("Liste unvollständiger Charaktere (txt)", self.export_incomplete, "schreibt Unvollstaendige_Charaktere.txt (nur Namen) und Bot_Namen.txt (fuer die Handy-App) in den Studio-Ordner"),
                             ("Jetzt synchronisieren", self.m.sync_now, "holt fehlende Dateien vom Handy und wandelt sie um"),
                             ("Alles umwandeln", self.m.convert_all, "wandelt bereits geholte Rohdateien nach Export um"),
                             ("Prüfung neu beginnen", self.m.restart_check, "setzt die Prüfzähler zurück und liest alle Dateien neu ein"),
                             ("Fehlgeschlagene neu prüfen", self.m.retry_failed, "vergisst die roten Fehler und versucht es erneut")):
            b = QPushButton(txt)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, fn=fn: fn())
            r.addWidget(b)
        r.addStretch()
        al.addLayout(r)
        self.tabs.addTab(a, "Vollständigkeit && Probleme")

    def export_incomplete(self):
        """Kompakte Namensliste: Unvollstaendige_Charaktere.txt = nur die Namen, genau so wie die Charaktere im Studio angezeigt werden (eine Version je Zeile).
        Dazu Bot_Namen.txt fuer die Handy-App (Import): dieselben Namen, dann '---', dann die Namen aller uebrigen Charaktere."""
        m = self.m
        need = set()                                 # alle Charaktere mit mindestens einer ORANGEN (unvollstaendigen, fehlende Daten) oder roten Szene
        allc = set()
        for sc in m.scenes:
            c_ = sc.char[3:] if sc.char.startswith("hs_") else sc.char
            allc.add(c_)
            if (sc.fail and not sc.produced) or m.incomplete(sc):
                need.add(c_)

        def disp(c_):                                # Anzeigename wie im Studio (siehe _title: Kennung in Woerter, gross geschrieben)
            return " ".join(w.capitalize() for w in c_.split("_"))

        def names(cids, fallback=False):
            seen, out = set(), []
            for c_ in sorted(cids):
                al = [n.strip() for n in m.bot_aliases(c_) if n.strip()]
                if not al and fallback:               # ohne Sprechername: Anzeigename und dessen Anfangsworte (das Spiel zeigt oft nur den Anfang, z. B. 'Anastasia'
                    w = disp(c_).split()              # statt 'Anastasia Gakuen'); Handy-App: schadet nicht, hoechstens wird ein Charakter zusaetzlich besucht
                    al = [" ".join(w[:i]) for i in range(len(w), 0, -1)]
                for n in al:
                    if n.lower() not in seen:
                        seen.add(n.lower())
                        out.append(n)
            return out

        first = [disp(c_) for c_ in sorted(need)]    # kompakte Liste: genau so, wie die Charaktere im Studio angezeigt werden
        visit = names(need, True)
        seen = {n.lower() for n in visit}
        rest = [n for n in names(allc - need) if n.lower() not in seen]
        out = core.HERE / "Unvollstaendige_Charaktere.txt"
        out2 = core.HERE / "Bot_Namen.txt"
        try:
            out.write_text("\n".join(first) + "\n", encoding="utf-8")
            out2.write_text("\n".join(visit + ["---"] + rest) + "\n", encoding="utf-8")
            m.log(f"{T('Liste geschrieben')}: {out.name}, {out2.name} ({len(need)})")
        except OSError as e:
            m.log(f"{T('Liste nicht geschrieben')}: {e}")
            return
        try:
            import os
            os.startfile(str(out))
        except (AttributeError, OSError):
            pass

    def clear_queue(self):
        self.m.queue.clear()
        self.refresh()

    def refresh(self):
        self.refresh_queue()
        return self.refresh_attention()

    def refresh_queue(self):
        m = self.m
        self.qtree.clear()
        for k in m.prod_jobs:
            nm = k.replace("hs_", "").replace("_mo_", " ")
            pr = m.prog.get(nm)
            it = QTreeWidgetItem([nm, ("▶ %d %%  %s" % (pr[0], T(pr[1]))) if pr else "▶ " + T("läuft") + " …"])
            it.setForeground(1, QColor(ACCENT))
            self.qtree.addTopLevelItem(it)
        for k in m.queue:
            self.qtree.addTopLevelItem(QTreeWidgetItem([k.replace("hs_", "").replace("_mo_", " "), T("wartet")]))
        if not m.prod_jobs and not m.queue:
            self.qtree.addTopLevelItem(QTreeWidgetItem([T("Nichts in Arbeit"), ""]))

    def refresh_attention(self):
        m = self.m
        keep = {self.atree.topLevelItem(i).data(0, Qt.UserRole): self.atree.topLevelItem(i).isExpanded() for i in range(self.atree.topLevelItemCount())}
        self.atree.clear()
        failed = [s for s in m.scenes if s.fail and not s.produced]
        incompl = [s for s in m.scenes if m.started(s) and not s.complete and not s.produced]
        unexp = [s for s in m.scenes if s.produced and not s.exported]
        groups = (("Fehlgeschlagen", failed, RED, True), ("Unvollständig", incompl, AMBER, True), ("Fertig, noch nicht exportiert", unexp, ACCENT, False))
        for name, lst, col, exp in groups:
            g = QTreeWidgetItem([f"{T(name)}  ({len(lst)})", ""])
            g.setData(0, Qt.UserRole, name)
            g.setForeground(0, QColor(col if lst else MUTED))
            f = g.font(0)
            f.setBold(True)
            g.setFont(0, f)
            self.atree.addTopLevelItem(g)
            for s in lst:
                sc = QTreeWidgetItem([f"{s.char.replace('hs_', '')} · {s.scene}", ""])
                if name == "Fehlgeschlagen":
                    sc.setText(1, s.fail)
                    sc.addChild(QTreeWidgetItem([T("Hinweis"), T("Ursache beheben, dann 'Fehlgeschlagene neu prüfen'. Details: produktion_fehler.txt")]))
                elif name == "Unvollständig":
                    sc.setText(1, f"{len(s.missing)} {T('Teil(e) fehlen')}")
                    for it in s.missing:
                        sc.addChild(QTreeWidgetItem([it, T(_hint(it))]))
                else:
                    sc.setText(1, T("bereit zum Export"))
                g.addChild(sc)
            g.setExpanded(keep.get(name, exp and bool(lst)))
        n = len(failed) + len(incompl)
        self.sum_lbl.setText(T("Alles vollständig.") if not n else f"{len(failed)} {T('fehlgeschlagen')}, {len(incompl)} {T('unvollständig')} - {T('Eintrag aufklappen für Details.')}")
        self.tabs.setTabText(0, T("Warteschlange"))
        self.tabs.setTabText(1, T("Vollständigkeit & Probleme").replace("&", "&&") + (f"  ●{n}" if n else ""))
        self.tabs.tabBar().setTabTextColor(1, QColor("#ff8a84" if n else "#e8eaf0"))
        return n, len(unexp)


# ------------------------------------------------------------------ Einrichtungsassistent
def run_checks(cfg):
    """-> Liste (stufe, Titel, Text, Hilfe)"""
    out = []
    for mod, nm in (("PySide6", "Oberfläche (PySide6)"), ("UnityPy", "UnityPy (Spieldateien lesen)"), ("PIL", "Pillow (Bilder)"),
                    ("numpy", "NumPy"), ("cv2", "OpenCV (Bot-Bilderkennung)")):
        ok = importlib.util.find_spec(mod) is not None
        out.append(("ok" if ok else "bad", nm, "installiert" if ok else "fehlt", "Start über Start_Studio.bat installiert alles automatisch"))
    import paths
    tools = {"ffmpeg": "build videos", "ffprobe": "check videos", "vgmstream-cli": "convert voices/music", "node": "story engine (Spine)", "adb": "phone connection"}
    for t, why in tools.items():
        found = paths.tool(t)      # 17.12.: only the central Tools folder counts
        out.append(("ok" if found else "bad", t, "found" if found else "not found", f"needed for: {why}. Missing programs are downloaded by the setup at the next start (Tools folder: {paths.TOOLS})"))
    for k, nm in (("resource", "Quellordner resource"), ("export", "Export-Ordner"), ("export_dir", "Ziel für fertige Videos")):
        lv, msg = validate_path(k, cfg.get(k, ""))
        out.append((lv, nm, msg, "unter Einstellungen ändern"))
    try:
        ok, txt = core.adb_status()
    except Exception as e:  # noqa: BLE001
        ok, txt = False, str(e)
    out.append(("ok" if ok else "warn", "Handy", txt, "USB-Debugging einschalten und Verbindung am Handy erlauben (nur für Sync/Bot nötig)"))
    return out


class SetupDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.m = main
        self.setWindowTitle("Einrichtungsassistent")
        self.resize(720, 560)
        v = QVBoxLayout(self)
        v.addWidget(_lbl("Einrichtungsassistent", "h1"))
        self.head = _lbl("", "muted")
        v.addWidget(self.head)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Prüfpunkt", "Ergebnis", "Hilfe"])
        self.tree.setRootIsDecorated(False)
        self.tree.setColumnWidth(0, 220)
        self.tree.setColumnWidth(1, 230)
        v.addWidget(self.tree, 1)
        r = QHBoxLayout()
        b = QPushButton("Erneut prüfen")
        b.clicked.connect(self.run)
        c = QPushButton("Schließen")
        c.setObjectName("primary")
        c.clicked.connect(self.accept)
        r.addWidget(b)
        r.addStretch()
        r.addWidget(c)
        v.addLayout(r)
        self.run()
        i18n.retranslate(self)

    def run(self):
        res = run_checks(self.m.cfg)
        self.tree.clear()
        for lv, nm, txt, hlp in res:
            col, sym = LEVEL[lv]
            it = QTreeWidgetItem([f"{sym}  {T(nm)}", T(txt), "" if lv == "ok" else T(hlp)])
            it.setForeground(0, QColor(col))
            it.setForeground(1, QColor(col))
            self.tree.addTopLevelItem(it)
        bad = sum(1 for r in res if r[0] == "bad")
        warn = sum(1 for r in res if r[0] == "warn")
        self.head.setText(T("Alles bereit.") if not bad and not warn else f"{bad} {T('Problem(e)')}, {warn} {T('Hinweis(e)')} - {T('Details in der Liste.')}")
        return bad
