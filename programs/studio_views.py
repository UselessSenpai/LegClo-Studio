"""Zusatzansichten fuer LegeClo Studio: Pipeline-Leiste, Produktion (Warteschlange + Vollstaendigkeit & Probleme),
Pfad-Pruefung und Einrichtungsassistent."""
__version__ = "0.1.0"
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
        return ("warn", "not set") if key == "extra_source" else (("warn", "empty - asks every time you export") if key == "export_dir" else ("bad", "empty"))
    p = Path(t)
    if key == "resource":
        if not p.is_dir():
            return "bad", "folder does not exist"
        n = sum(1 for _ in p.glob("*"))
        return ("ok", "folder found") if n else ("warn", "folder is empty (nothing synced yet?)")
    if key == "export":
        if p.name.lower() in ("video", "video_szene_voll", "video_climax_blend", "bild"):
            return "warn", "points to a subfolder - corrected to the main Export folder on start"
        if not p.is_dir():
            return "bad", "folder does not exist"
        return ("ok", "Export folder with Sound/Text/Video") if (p / "Sound").exists() or (p / "Text").exists() else ("warn", "folder without Sound/Text (still empty?)")
    if key == "export_dir":
        if p.is_dir():
            return "ok", "folder found"
        return ("warn", "folder is created on first export") if p.parent.exists() else ("bad", "drive/parent folder not reachable")
    if key == "extra_source":
        return ("ok", "folder found") if p.is_dir() else ("bad", "folder does not exist")
    return ("ok", "")


LEVEL = {"ok": (GREEN, "✓"), "warn": (AMBER, "!"), "bad": (RED, "✗")}


def level_text(level, msg):
    col, sym = LEVEL[level]
    return f'<span style="color:{col};font-weight:600">{sym}</span> <span style="color:{MUTED}">{T(msg)}</span>'


# ------------------------------------------------------------------ Pipeline-Leiste
class PipelineBar(QFrame):
    NAMES = ("Phone", "Sync", "Conversion", "Production", "Export")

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
        self.set(0, "Phone", "—", MUTED)

    def set(self, i, name, detail, color):
        r, g, b = int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)
        self.w[i].setText(f"{T(name)}: {T(detail)}" if detail else T(name))
        self.w[i].setStyleSheet(f"background: rgba({r},{g},{b},38); color:{color}; border-radius:9px; padding:5px 8px; font-weight:600;")


# ------------------------------------------------------------------ Produktion
def _hint(item):
    if item.startswith("mo_"):
        return "Clip missing - sync fetches it from the phone (Phone & Bot → Live sync), then conversion"
    if item.startswith("st_"):
        return "Still missing - sync fetches it from the phone, then conversion"
    if item.startswith("Language"):
        return "Voice file missing - catch up sync/conversion; if the game has none, the scene stays silent"
    return "Script missing - sync fetches it; after several checks the video is built from pictures without a script"


class ProductionPage(QWidget):
    def __init__(self, main):
        super().__init__()
        self.m = main
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 18)
        v.addWidget(_lbl("Production", "h1"))
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("QTabWidget::pane{border:none;} QTabBar::tab{background:#252937;padding:8px 16px;border-radius:8px;margin-right:6px;}"
                                "QTabBar::tab:selected{background:#6c8cff;color:white;}")
        v.addWidget(self.tabs, 1)

        q = QWidget()
        ql = QVBoxLayout(q)
        ql.setContentsMargins(0, 10, 0, 0)
        self.qtree = QTreeWidget()
        self.qtree.setHeaderLabels(["Scene", "Status"])
        self.qtree.setRootIsDecorated(False)
        self.qtree.setColumnWidth(0, 260)
        ql.addWidget(self.qtree, 1)
        r = QHBoxLayout()
        b1 = QPushButton("Produce all ready")
        b1.setObjectName("primary")
        b1.clicked.connect(self.m.produce_all)
        b2 = QPushButton("Clear queue")
        b2.clicked.connect(self.clear_queue)
        r.addWidget(b1)
        r.addWidget(b2)
        r.addStretch()
        ql.addLayout(r)
        self.tabs.addTab(q, "Queue")

        a = QWidget()
        al = QVBoxLayout(a)
        al.setContentsMargins(0, 10, 0, 0)
        self.sum_lbl = _lbl("", "muted")
        al.addWidget(self.sum_lbl)
        self.atree = QTreeWidget()
        self.atree.setHeaderLabels(["Scene / item", "What is missing or went wrong"])
        self.atree.setColumnWidth(0, 300)
        self.atree.setAlternatingRowColors(True)
        al.addWidget(self.atree, 1)
        r = QHBoxLayout()
        for txt, fn, tip in (("List of incomplete characters (txt)", self.export_incomplete, "writes Incomplete_Characters.txt (names only) and Bot_Names.txt (for the phone app) into the Studio folder"),
                             ("Sync now", self.m.sync_now, "fetches missing files from the phone and converts them"),
                             ("Convert all", self.m.convert_all, "converts already fetched raw files into Export"),
                             ("Restart check", self.m.restart_check, "resets the check counters and re-reads all files"),
                             ("Re-check failed", self.m.retry_failed, "forgets the red errors and tries again")):
            b = QPushButton(txt)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, fn=fn: fn())
            r.addWidget(b)
        r.addStretch()
        al.addLayout(r)
        self.tabs.addTab(a, "Completeness && problems")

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
        out = core.HERE / "Incomplete_Characters.txt"
        out2 = core.HERE / "Bot_Names.txt"
        try:
            out.write_text("\n".join(first) + "\n", encoding="utf-8")
            out2.write_text("\n".join(visit + ["---"] + rest) + "\n", encoding="utf-8")
            m.log(f"{T('List written')}: {out.name}, {out2.name} ({len(need)})")
        except OSError as e:
            m.log(f"{T('List not written')}: {e}")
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
            it = QTreeWidgetItem([nm, ("▶ %d %%  %s" % (pr[0], T(pr[1]))) if pr else "▶ " + T("running") + " …"])
            it.setForeground(1, QColor(ACCENT))
            self.qtree.addTopLevelItem(it)
        for k in m.queue:
            self.qtree.addTopLevelItem(QTreeWidgetItem([k.replace("hs_", "").replace("_mo_", " "), T("waiting")]))
        if not m.prod_jobs and not m.queue:
            self.qtree.addTopLevelItem(QTreeWidgetItem([T("Nothing in progress"), ""]))

    def refresh_attention(self):
        m = self.m
        keep = {self.atree.topLevelItem(i).data(0, Qt.UserRole): self.atree.topLevelItem(i).isExpanded() for i in range(self.atree.topLevelItemCount())}
        self.atree.clear()
        failed = [s for s in m.scenes if s.fail and not s.produced]
        incompl = [s for s in m.scenes if m.started(s) and not s.complete and not s.produced]
        unexp = [s for s in m.scenes if s.produced and not s.exported]
        groups = (("Failed", failed, RED, True), ("Incomplete", incompl, AMBER, True), ("Done, not yet exported", unexp, ACCENT, False))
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
                if name == "Failed":
                    sc.setText(1, s.fail)
                    sc.addChild(QTreeWidgetItem([T("Note"), T("Fix the cause, then 'Re-check failed'. Details: production_errors.txt")]))
                elif name == "Incomplete":
                    sc.setText(1, f"{len(s.missing)} {T('part(s) missing')}")
                    for it in s.missing:
                        sc.addChild(QTreeWidgetItem([it, T(_hint(it))]))
                else:
                    sc.setText(1, T("ready to export"))
                g.addChild(sc)
            g.setExpanded(keep.get(name, exp and bool(lst)))
        n = len(failed) + len(incompl)
        self.sum_lbl.setText(T("Everything complete.") if not n else f"{len(failed)} {T('failed')}, {len(incompl)} {T('incomplete')} - {T('expand an entry for details.')}")
        self.tabs.setTabText(0, T("Queue"))
        self.tabs.setTabText(1, T("Completeness & problems").replace("&", "&&") + (f"  ●{n}" if n else ""))
        self.tabs.tabBar().setTabTextColor(1, QColor("#ff8a84" if n else "#e8eaf0"))
        return n, len(unexp)


# ------------------------------------------------------------------ Einrichtungsassistent
def run_checks(cfg):
    """-> Liste (stufe, Titel, Text, Hilfe)"""
    out = []
    for mod, nm in (("PySide6", "Interface (PySide6)"), ("UnityPy", "UnityPy (read game files)"), ("PIL", "Pillow (images)"),
                    ("numpy", "NumPy"), ("cv2", "OpenCV (bot image recognition)")):
        ok = importlib.util.find_spec(mod) is not None
        out.append(("ok" if ok else "bad", nm, "installed" if ok else "missing", "Starting via Legacy/Start_Studio.bat installs everything automatically"))
    import paths
    tools = {"ffmpeg": "build videos", "ffprobe": "check videos", "vgmstream-cli": "convert voices/music", "node": "story engine (Spine)", "adb": "phone connection"}
    for t, why in tools.items():
        found = paths.tool(t)      # 17.12.: only the central Tools folder counts
        out.append(("ok" if found else "bad", t, "found" if found else "not found", f"needed for: {why}. Missing programs are downloaded by the setup at the next start (Tools folder: {paths.TOOLS})"))
    for k, nm in (("resource", "Source folder resource"), ("export", "Export folder"), ("export_dir", "Target for finished videos")):
        lv, msg = validate_path(k, cfg.get(k, ""))
        out.append((lv, nm, msg, "change under Settings"))
    try:
        ok, txt = core.adb_status()
    except Exception as e:  # noqa: BLE001
        ok, txt = False, str(e)
    out.append(("ok" if ok else "warn", "Phone", txt, "Enable USB debugging and allow the connection on the phone (only needed for sync/bot)"))
    return out


class SetupDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.m = main
        self.setWindowTitle("Setup assistant")
        self.resize(720, 560)
        v = QVBoxLayout(self)
        v.addWidget(_lbl("Setup assistant", "h1"))
        self.head = _lbl("", "muted")
        v.addWidget(self.head)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Check", "Result", "Help"])
        self.tree.setRootIsDecorated(False)
        self.tree.setColumnWidth(0, 220)
        self.tree.setColumnWidth(1, 230)
        v.addWidget(self.tree, 1)
        r = QHBoxLayout()
        b = QPushButton("Check again")
        b.clicked.connect(self.run)
        c = QPushButton("Close")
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
        self.head.setText(T("All set.") if not bad and not warn else f"{bad} {T('problem(s)')}, {warn} {T('note(s)')} - {T('details in the list.')}")
        return bad
