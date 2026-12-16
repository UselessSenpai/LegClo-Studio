#!/usr/bin/env python3
"""LegeClo Watch/Render - die schlanke Fassung des Studios: Szene waehlen, Render-Einstellungen, Quellpfad (resource), Ausgabeordner, Haken 'Clips speichern'.
Haken AUS = Clip entsteht nur voruebergehend, wird im Player angesehen und danach geloescht. Haken AN = Clip + Untertitel bleiben im Ausgabeordner.
Ab 0.3.0: Ansehen schon waehrend des Renderns (Live-Wiedergabe ueber story_build --live); umgewandelte Dateien, Ablaufplaene und Live-Stuecke liegen je Szene nur in einem
temporaeren Arbeitsordner und werden danach geloescht. Bleiben darf nur die fertige Szene: gespeichert (Haken AN) oder bis sie angesehen ist.
Kein Sync, kein Import, kein Bot. Die Engine ist dieselbe wie im Studio (story\\story_build.py)."""
__version__ = "0.6.0"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import os, re, shutil, subprocess, sys, tempfile, threading
import temp_ort; temp_ort.setze()      # Voruebergehendes auf das Projektlaufwerk (<Projekt>\\_Temp_LegeClo), nicht C:\\...\\Temp
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QSpinBox, QTabBar, QVBoxLayout, QWidget)
import ui_spiel as ui
from ui_lang import T, LANGS, lang, set_lang

APP = Path(__file__).resolve().parent
PROJEKT = APP.parent.parent      # Projektordner (Stumme_Cues.json usw.); umgewandelte Spieldateien liegen je Szene im temporaeren Arbeitsordner (--export)
GROESSEN = ["1920x1080", "2424x1080", "1280x720", "3840x2160"]
QUALITAET = ["large", "medium", "small", "lossless"]
UNTERTITEL = [("sidecar", "file next to the video (.ass)"), ("burn", "burn into the picture"), ("embed", "embed into the video"), ("srt", "file next to the video (.srt)"), ("none", "none")]
# Scene tabs (16 Dec): category by script name prefix (cs_ = character story, sc_main = main story, sc_sub = sub story, sc_event = event story)
CATEGORIES = [("character", "Character Story", ("cs_",)), ("main", "Main Story", ("sc_main",)), ("sub", "Sub Story", ("sc_sub",)), ("event", "Event", ("sc_event",))]


def category(name):
    for k, _t, pre in CATEGORIES:
        if name.startswith(pre): return k
    return "other"


def natural_key(name):
    """sc_main2_10 after sc_main2_9 (numbers compared as numbers)."""
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", name)]


PROG = re.compile(r"^@@P (\d+)")
LIVE = re.compile(r"^@@LIVE (.+\.m3u8)\s*$")


def szenen_in(resource):
    """Szenen laut resource\\adv\\scenario (Unity-Buendel <name>.evsc.bytes)."""
    d = Path(resource) / "adv" / "scenario"
    if not d.is_dir():
        return []
    return sorted(p.name[:-len(".evsc.bytes")] for p in d.iterdir() if p.is_file() and p.name.lower().endswith(".evsc.bytes"))


def skript_bereitstellen(resource, arbeit, name):
    """Skript-Text (TextAsset) aus resource nach <arbeit>\\Export\\Text\\adv\\scenario\\<name>.evsc, nur wenn neu/anders. Rueckgabe Pfad. Fehlt das Buendel: Abbruch (kein Ersatz)."""
    from adv_text_englisch import text_von_buendel
    src = Path(resource) / "adv" / "scenario" / (name + ".evsc.bytes")
    if not src.is_file():
        raise FileNotFoundError("Skript-Buendel fehlt: %s" % src)
    e, o, t, data = text_von_buendel(src)
    if o is None:
        raise RuntimeError("%s: kein TextAsset im Buendel - kein Clip" % name)
    ziel = Path(arbeit) / "Export" / "Text" / "adv" / "scenario" / (name + ".evsc")
    ziel.parent.mkdir(parents=True, exist_ok=True)
    if not (ziel.is_file() and ziel.read_bytes() == data):
        tmp = ziel.with_suffix(".tmp"); tmp.write_bytes(data); os.replace(tmp, ziel)
    return ziel


def baue_befehl(cfg, ziel_evsc, out_mp4, arbeit, live=None):
    """Kommandozeile fuer story_build (wie im Studio); cfg = Dict der Einstellungen; live = Ordner fuer die Live-Wiedergabe."""
    c = [sys.executable, "-u", str(APP / "story" / "story_build.py"), str(ziel_evsc), str(out_mp4), "--root", str(PROJEKT), "--export", str(Path(arbeit) / "Export"), "--resource", str(cfg["resource"]),
         "--fps", str(cfg["fps"]), "--quality", cfg["quality"], "--size", cfg["size"], "--player", cfg["player"], "--subs", cfg["subs"], "--jobs", str(cfg["jobs"]),
         "--musik-prozent", str(cfg["musik"]), "--stimme-prozent", str(cfg["stimme"]), "--effekt-prozent", str(cfg["effekt"])]
    if live:
        c += ["--live", str(live)]
    return c


class Lauf(QObject):
    zeile = Signal(str); fortschritt = Signal(int); fertig = Signal(int, str, str, str); ende = Signal(); live = Signal(str, str)      # fertig: Code, Name, Ausgabedatei, Arbeitsordner; live: Name, live.m3u8

    def __init__(self):
        super().__init__(); self.proc = None; self.stop = False

    def start(self, cfg, namen, ausgabe, speichern):
        threading.Thread(target=self._lauf, args=(cfg, list(namen), Path(ausgabe) if ausgabe else None, speichern), daemon=True).start()

    def abbrechen(self):
        self.stop = True
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    def _lauf(self, cfg, namen, ausgabe, speichern):
        self.stop = False
        for i, n in enumerate(namen):
            if self.stop:
                break
            arbeit = Path(tempfile.mkdtemp(prefix="legeclo_watch_arbeit_"))      # je Szene: umgewandelte Dateien, Ablaufplan, Live-Stuecke - alles temporaer
            try:
                evsc = skript_bereitstellen(cfg["resource"], arbeit, n)
            except Exception as ex:      # noqa: BLE001
                self.zeile.emit("%s: %s" % (n, ex)); self.fertig.emit(3, n, "", str(arbeit)); continue
            if speichern:
                ausgabe.mkdir(parents=True, exist_ok=True); out = ausgabe / (n + ".mp4")
            else:
                out = Path(tempfile.mkdtemp(prefix="legeclo_watch_")) / (n + ".mp4")
            env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
            (arbeit / "tmp").mkdir(exist_ok=True); env["TEMP"] = env["TMP"] = str(arbeit / "tmp")      # Ablaufplan und andere Zwischendateien von story_build landen im Arbeitsordner
            tools = [str(APP / "tools")] + [str(p) for p in (APP / "tools").glob("*") if p.is_dir()]
            env["PATH"] = os.pathsep.join(tools) + os.pathsep + env.get("PATH", "")
            self.zeile.emit("== %s (%d/%d) ==" % (n, i + 1, len(namen)))      # 16.12. Eric: keine Live-Stuecke mehr (kein --live), stattdessen den Hauptlauf schnell machen
            self.proc = subprocess.Popen(baue_befehl(cfg, evsc, out, arbeit), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=env,
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            for l in self.proc.stdout:
                m = PROG.match(l); ml = LIVE.match(l.strip())
                if m:
                    self.fortschritt.emit(int(m.group(1)))
                elif ml:
                    self.live.emit(n, ml.group(1))
                elif l.startswith("@@LIVE_ENDE"):
                    pass
                else:
                    self.zeile.emit(l.rstrip())
            code = self.proc.wait()
            if code != 0 and not speichern:
                shutil.rmtree(out.parent, ignore_errors=True)      # nichts Halbes im Temp-Ordner liegen lassen
            self.fertig.emit(code, n, str(out) if code == 0 and out.exists() else "", str(arbeit))
        self.ende.emit()


class Vorbereitung(QObject):
    """Echtzeit-Wiedergabe: je Szene temporaerer Arbeitsordner, story_build --audio-only holt die Spieldateien, prueft die Belege und mischt Ton + Untertitel."""
    zeile = Signal(str); fertig = Signal(str, object)      # Name, dict(code, wav, arbeit, export, skript)

    def start(self, cfg, name, niedrig=False):
        threading.Thread(target=self._lauf, args=(dict(cfg), name, niedrig), daemon=True).start()

    @staticmethod
    def szene_anlegen(cfg, arbeit, evsc, wahl=None):
        """Szene im Watch-Prozess anlegen + vorwaermen (dieselben Aufrufe wie im Zeichenfaden), sobald story_build die Dateien bereitgestellt hat."""
        sys.path.insert(0, str(APP / "story"))
        import story_render as s
        W, H = [int(x) for x in cfg["size"].lower().split("x")]
        s.set_root(str(PROJEKT)); s.set_export(str(Path(arbeit) / "Export")); s.set_res(cfg["resource"]); s.set_size(W, H); s.ensure_node(); s.P["SPR_FPS"] = cfg["fps"]
        sc = s.Scene(str(evsc), "ab_997_black", pruefen=True, wahl=wahl); sc._vorausladen = True; sc.vorwaermen()
        return sc

    @staticmethod
    def varianten(evsc):
        """Wahl-Varianten des Skripts (Auswahlmenues, skript_vm): [[], ] ohne Menue, sonst je Variante die Wahl-Liste."""
        sys.path.insert(0, str(APP / "story"))
        try:
            import story_render as s, skript_vm as V
            d_, h_, r_, p_ = s.parse(str(evsc))
            if not V.hat_vm(d_): return [[]]
            return [w for w, _ in V.varianten(d_, lambda v: s.S(d_, p_, v))] or [[]]
        except Exception:      # noqa: BLE001  (VM-Fehler meldet story_build selbst mit Grund)
            return [[]]

    def _lauf(self, cfg, n, niedrig=False):
        arbeit = Path(tempfile.mkdtemp(prefix="legeclo_echtzeit_")); erg = dict(code=3, arbeit=str(arbeit))
        try:
            evsc = skript_bereitstellen(cfg["resource"], arbeit, n); cfg["subs"] = "sidecar"
            env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8"); (arbeit / "tmp").mkdir(exist_ok=True); env["TEMP"] = env["TMP"] = str(arbeit / "tmp")
            tools = [str(APP / "tools")] + [str(p) for p in (APP / "tools").glob("*") if p.is_dir()]; env["PATH"] = os.pathsep.join(tools) + os.pathsep + env.get("PATH", "")
            self.zeile.emit(T("== %s: preparing real-time playback ==") % n)
            fl_ = getattr(subprocess, "CREATE_NO_WINDOW", 0) | (getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0) if niedrig else 0)      # waehrend eine Szene laeuft: naechste mit niedriger Prioritaet (kein Ruckeln)
            vars_ = Vorbereitung.varianten(evsc)      # 16.12.: Auswahlmenue (BRANCH_DISP) -> je Wahl-Variante Ton + Untertitel; die Wahl trifft der Zuschauer in Echtzeit
            if len(vars_) > 1: self.zeile.emit(T("%s: choice menu - preparing %d variants") % (n, len(vars_)))
            liste = []
            for k_, w_ in enumerate(vars_):
                wav = arbeit / ((n + ".wav") if not w_ else ("%s__wahl_%s.wav" % (n, "_".join(str(x) for x in w_))))
                p = subprocess.Popen(baue_befehl(cfg, evsc, wav, arbeit) + ["--audio-only"] + (["--wahl", ",".join(str(x) for x in w_)] if w_ else []), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     text=True, encoding="utf-8", errors="replace", env=env, creationflags=fl_)
                bau_ = {}
                for l in p.stdout:
                    if not l.startswith("@@"): self.zeile.emit(l.rstrip())
                    if not niedrig and not bau_ and l.startswith("Ablaufplan (voruebergehend)"):      # Dateien liegen bereit: Szene schon jetzt anlegen, waehrend der Ton gemischt wird
                        def _bau(b_=bau_, w2=w_):
                            try: b_["szene"] = Vorbereitung.szene_anlegen(cfg, arbeit, evsc, w2 or None)
                            except Exception as ex_: b_["fehler"] = "%s: %s" % (type(ex_).__name__, ex_)  # noqa: BLE001
                        bau_["faden"] = threading.Thread(target=_bau, daemon=True); bau_["faden"].start()
                code_ = p.wait()
                if bau_.get("faden"): bau_["faden"].join()
                if code_ == 0 and not wav.is_file(): code_ = 3
                if code_ != 0: erg["code"] = code_; break
                liste.append(dict(wahl=list(w_), wav=str(wav), szene=bau_.get("szene")))
            else:
                erg.update(code=0, wav=liste[0]["wav"], export=str(arbeit / "Export"), skript=str(evsc), szene=liste[0]["szene"], varianten=liste)
        except Exception as ex:      # noqa: BLE001
            self.zeile.emit("%s: %s" % (n, ex))
        self.fertig.emit(n, erg)


class Fenster(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("LegeClo Watch/Render %s" % __version__); self.resize(1060, 780)
        self.cfg = QSettings("LegeClo", "WatchRender"); self.lauf = Lauf()
        self.skin_ok = ui.skin_sicherstellen(self.cfg.value("res", "") or None)
        if self.skin_ok:
            self.setStyleSheet(ui.qss())
        Taste, Haken = (ui.Taste, ui.Haken) if self.skin_ok else (_Schlicht, _SchlichtHaken)
        wurzel = QVBoxLayout(self); wurzel.setContentsMargins(14, 8, 14, 12); wurzel.setSpacing(6)
        if self.skin_ok:
            wurzel.addWidget(ui.Kopf("LegeClo Watch/Render", T("Pick a scene - watch - save")))
        L = QHBoxLayout(); wurzel.addLayout(L, 1); L.setSpacing(12)
        links = (ui.Platte if self.skin_ok else QWidget)(); L.addWidget(links, 5)
        lv = QVBoxLayout(links); lv.setContentsMargins(30, 28, 30, 30); lv.setSpacing(10)
        self.tabs = QTabBar(); self.tabs.setExpanding(False); self._tab_keys = []
        for k_, t_, _p in CATEGORIES + [("other", "Other", ())]: self.tabs.addTab(T(t_)); self._tab_keys.append(k_)
        lv.addWidget(self.tabs)
        self.suche = QLineEdit(); self.suche.setPlaceholderText(T("Search scene ..."))
        self.liste = QListWidget(); self.liste.setSelectionMode(QListWidget.ExtendedSelection)
        self.info_n = QLabel(""); lv.addWidget(self.suche); lv.addWidget(self.liste, 1); lv.addWidget(self.info_n)
        rechts = (ui.Platte if self.skin_ok else QWidget)(); L.addWidget(rechts, 7)
        rv = QVBoxLayout(rechts); rv.setContentsMargins(30, 26, 30, 28); rv.setSpacing(8)
        g = QGridLayout(); g.setHorizontalSpacing(10); g.setVerticalSpacing(6); rv.addLayout(g)
        self.res = self._pfad(g, 0, T("Source folder (resource)"), "res"); self.aus = self._pfad(g, 1, T("Output folder"), "aus")
        self.speichern = Haken(T("Save clips  (off = watch only, delete afterwards)")); self.speichern.setChecked(self.cfg.value("speichern", "true") == "true"); rv.addWidget(self.speichern)
        self.autoplay = Haken(T("Auto play  (after the selected scene, continue with the next scenes of this tab)")); self.autoplay.setChecked(self.cfg.value("autoplay", "false") == "true"); rv.addWidget(self.autoplay)
        s = QGridLayout(); s.setHorizontalSpacing(10); s.setVerticalSpacing(4); rv.addLayout(s)
        self.groesse = QComboBox(); self.groesse.addItems(GROESSEN); self.groesse.setEditable(True); self.groesse.setCurrentText(self.cfg.value("groesse", GROESSEN[0]))
        self.fps = QSpinBox(); self.fps.setRange(10, 120); self.fps.setValue(int(self.cfg.value("fps", 60)))
        self.qual = QComboBox(); self.qual.addItems(QUALITAET); self.qual.setCurrentText(self.cfg.value("qual", "large"))
        self.sub = QComboBox()
        for k, t in UNTERTITEL: self.sub.addItem(T(t), k)
        self.sub.setCurrentIndex(max(0, self.sub.findData(self.cfg.value("sub", "sidecar"))))
        self.name = QLineEdit(self.cfg.value("name", "the captain"))
        self.vm = QSpinBox(); self.vs = QSpinBox(); self.ve = QSpinBox()
        for w, k in ((self.vm, "vm"), (self.vs, "vs"), (self.ve, "ve")): w.setRange(0, 100); w.setValue(int(self.cfg.value(k, 50))); w.setSuffix(" %")
        self.sprache = QComboBox()
        for k_, t_ in LANGS: self.sprache.addItem(t_, k_)
        self.sprache.setCurrentIndex(max(0, self.sprache.findData(lang())))
        felder = [(T("Size"), self.groesse), (T("Frames/s"), self.fps), (T("Quality"), self.qual), (T("Subtitles"), self.sub), (T("Player name"), self.name), (T("Music"), self.vm), (T("Voice"), self.vs), (T("Effects"), self.ve), (T("Language (after restart)"), self.sprache)]
        for i, (t, w) in enumerate(felder):
            s.addWidget(QLabel(t), (i // 2) * 2, i % 2); s.addWidget(w, (i // 2) * 2 + 1, i % 2)
        z = QHBoxLayout(); z.setSpacing(10); rv.addLayout(z)
        self.b_start = Taste(T("Start"), "blau"); self.b_stop = Taste(T("Cancel"), "rot"); self.b_stop.setEnabled(False); self.b_ansehen = Taste(T("Watch"), "beige")
        for b in (self.b_start, self.b_stop, self.b_ansehen): z.addWidget(b)
        self.bar = ui.Balken() if self.skin_ok else _Leiste(); rv.addWidget(self.bar)
        self.log = QPlainTextEdit(); self.log.setReadOnly(True); self.log.setMinimumHeight(90); rv.addWidget(self.log, 1)
        self.info = QLabel("" if self.skin_ok else T("Skin package (programme\\skin) missing - plain interface")); rv.addWidget(self.info)
        self.suche.textChanged.connect(self.filtern); self.res.editingFinished.connect(self.laden); self.tabs.currentChanged.connect(lambda _i: self.filtern())
        self.b_start.clicked.connect(self.starten); self.b_stop.clicked.connect(self.lauf.abbrechen); self.b_ansehen.clicked.connect(self.ansehen)
        self.liste.itemDoubleClicked.connect(lambda _i: self.ansehen())
        self._prot = APP.parent / "Berichte" / "Watch_Protokoll.txt"
        try: self._prot.parent.mkdir(exist_ok=True); self._prot.write_text("", encoding="utf-8")
        except OSError: self._prot = None
        self.lauf.zeile.connect(self._protokoll)
        self.lauf.zeile.connect(self.log.appendPlainText); self.lauf.fortschritt.connect(self.bar.setValue); self.lauf.fertig.connect(self.fertig); self.lauf.ende.connect(self.alles_fertig)
        self.lauf.live.connect(self.live_start); self._live = {}      # Name -> offener Live-Player
        self.vor = Vorbereitung(); self.vor.zeile.connect(self.log.appendPlainText); self.vor.zeile.connect(self._protokoll); self.vor.fertig.connect(self.echtzeit_zeigen); self._warte = []
        import kodierer; kodierer.starte_erkennung(self.lauf.zeile.emit)      # Video-Kodierer beim ersten Start erkennen (danach gemerkt)
        self.alle = []; self.laden()

    def paintEvent(self, _e):
        if self.skin_ok:
            p = QPainter(self); ui.hintergrund(p, self.rect())

    def _pfad(self, grid, zeile, titel, key):
        e = QLineEdit(self.cfg.value(key, "")); b = (ui.Taste if self.skin_ok else _Schlicht)("...", "beige"); b.setMinimumWidth(64); b.setMaximumWidth(70)
        b.clicked.connect(lambda: self._waehle(e)); grid.addWidget(QLabel(titel), zeile * 2, 0, 1, 2); grid.addWidget(e, zeile * 2 + 1, 0); grid.addWidget(b, zeile * 2 + 1, 1)
        grid.setColumnStretch(0, 1); return e

    def _waehle(self, e):
        d = QFileDialog.getExistingDirectory(self, T("Choose folder"), e.text() or "")
        if d:
            e.setText(d); self.laden()

    def laden(self):
        self.alle = szenen_in(self.res.text()) if self.res.text() else []
        if not self.skin_ok and self.res.text():
            self.skin_ok = False
        self.info_n.setText(T("%d scenes") % len(self.alle) if self.alle else T("Source folder is not a resource folder with adv\\scenario"))
        self.filtern()

    def tab_scenes(self):
        """Scenes of the current tab in story order (natural sort)."""
        k = self._tab_keys[self.tabs.currentIndex()] if self._tab_keys else None
        return sorted((n for n in self.alle if category(n) == k), key=natural_key)

    def filtern(self):
        q = self.suche.text().lower(); self.liste.clear()
        for i_, k_ in enumerate(self._tab_keys):      # tab label with count
            base_ = T(dict((a, b) for a, b, _p in CATEGORIES + [("other", "Other", ())])[k_]); n_ = sum(1 for n in self.alle if category(n) == k_)
            self.tabs.setTabText(i_, "%s (%d)" % (base_, n_)); self.tabs.setTabVisible(i_, k_ != "other" or n_ > 0)
        for n in self.tab_scenes():
            if q in n.lower(): self.liste.addItem(QListWidgetItem(n))

    def einstellungen(self):
        return dict(resource=self.res.text(), fps=self.fps.value(), quality=self.qual.currentText(), size=self.groesse.currentText().strip(), player=self.name.text().strip() or "the captain",
                    subs=self.sub.currentData(), jobs=0, musik=self.vm.value(), stimme=self.vs.value(), effekt=self.ve.value())

    def merken(self):
        for k, v in (("res", self.res.text()), ("aus", self.aus.text()), ("speichern", "true" if self.speichern.isChecked() else "false"), ("groesse", self.groesse.currentText()), ("fps", self.fps.value()),
                     ("qual", self.qual.currentText()), ("sub", self.sub.currentData()), ("name", self.name.text()), ("vm", self.vm.value()), ("vs", self.vs.value()), ("ve", self.ve.value()), ("lang", self.sprache.currentData()), ("autoplay", "true" if self.autoplay.isChecked() else "false")):
            self.cfg.setValue(k, v)

    def starten(self):
        namen = [i.text() for i in self.liste.selectedItems()]
        if not namen or not self.res.text():
            self.info.setText(T("Enter the source folder and select at least one scene")); return
        if self.speichern.isChecked() and not self.aus.text():
            self.info.setText(T("Please set an output folder to save clips")); return
        self.merken(); self.log.clear(); self.bar.setValue(0)
        # 16.12.: Ansehen in Echtzeit wie im Spiel (Engine zeichnet direkt ins Fenster); mit Haken "Clips speichern" entsteht das Video parallel im Hintergrund
        self._warte = list(namen)
        if self.autoplay.isChecked():      # auto play: after the last selected scene, the following scenes of this tab in story order (watch only; saving stays limited to the selection)
            reihe_ = self.tab_scenes(); last_ = max((reihe_.index(n) for n in namen if n in reihe_), default=-1)
            self._warte += [n for n in reihe_[last_ + 1:] if n not in namen]
        self._naechste()
        if self.speichern.isChecked():
            self.b_start.setEnabled(False); self.b_stop.setEnabled(True)
            self.lauf.start(self.einstellungen(), namen, self.aus.text(), True)

    def _naechste(self):
        """Naechste Szene zeigen (schon vorbereitet) oder vorbereiten; waehrend eine Szene laeuft, wird die folgende schon vorbereitet."""
        if getattr(self, "_offen", False): return
        if getattr(self, "_bereit", None):
            n, erg = self._bereit.pop(0); self._zeigen(n, erg); return
        if self._warte and not getattr(self, "_vor_laeuft", False):
            n = self._warte.pop(0); self._vor_laeuft = True; self.info.setText(T("%s: preparing ...") % n); self.vor.start(self.einstellungen(), n)

    def _vorab(self):
        if self._warte and not getattr(self, "_vor_laeuft", False) and not getattr(self, "_bereit", None):
            n = self._warte.pop(0); self._vor_laeuft = True; self.vor.start(self.einstellungen(), n, niedrig=True)

    def echtzeit_zeigen(self, name, erg):
        """Vorbereitung fertig: sofort zeigen, wenn gerade keine Szene laeuft, sonst merken bis zum Schliessen."""
        self._vor_laeuft = False
        self.__dict__.setdefault("_bereit", []).append((name, erg)); self._naechste()

    def _zeigen(self, name, erg):
        """Vorbereitung fertig: Echtzeit-Fenster oeffnen; beim Schliessen Arbeitsordner loeschen und die naechste gewaehlte Szene vorbereiten."""
        if erg.get("code") != 0:
            self.info.setText(T("%s: cannot play (code %s) - see log") % (name, erg.get("code"))); self._weg(erg.get("arbeit")); self._naechste(); return
        try:
            from echtzeit_player import EchtzeitDialog
        except ImportError as ex:
            self.lauf.zeile.emit(T("Real-time player not available (%s) - start Start_Watch_Render.bat with PySide6-Addons") % ex); self._weg(erg.get("arbeit")); return
        c = self.einstellungen(); W, H = [int(x) for x in c["size"].lower().split("x")]
        cfg = dict(root=str(PROJEKT), export=erg["export"], resource=c["resource"], W=W, H=H, fps=c["fps"], skript=erg["skript"], szene=erg.get("szene"), varianten=erg.get("varianten"))
        d = EchtzeitDialog(name, cfg, erg["wav"], self); d.setAttribute(Qt.WA_DeleteOnClose)
        self._offen = True
        d.destroyed.connect(lambda _=None, a=erg["arbeit"]: (setattr(self, "_offen", False), self._weg(a), self._naechste()))
        d.ende.connect(lambda d=d: QTimer.singleShot(1500, d.close) if self.autoplay.isChecked() and (self._warte or getattr(self, "_bereit", None) or getattr(self, "_vor_laeuft", False)) else None)      # auto play: close at the end, the next scene starts
        d.show(); self.info.setText(T("%s: real time") % name); self._vorab()

    def _protokoll(self, z):
        """Jede Zeile auch nach Berichte\\Watch_Protokoll.txt (je Start neu), damit Fehler nachlesbar sind."""
        if self._prot:
            try:
                with open(self._prot, "a", encoding="utf-8") as f: f.write(z + "\n")
            except OSError: pass

    def _player(self, pfad, live=False):
        """Eingebauter Player (braucht PySide6-Addons fuer QtMultimedia); fehlt er: Meldung ins Protokoll, Rueckgabe None."""
        try:
            from video_player import PlayerDialog
            return PlayerDialog(pfad, self, live=live)
        except ImportError as ex:
            self.lauf.zeile.emit(T("Player not available (%s) - start Start_Watch_Render.bat with PySide6-Addons") % ex); return None

    def live_start(self, name, m3u8):
        """Erstes Live-Stueck ist da: Player auf der wachsenden Liste oeffnen (spaeter Wechsel auf das fertige Video)."""
        if name in self._live:
            return
        d = self._player(m3u8, live=True)
        if d is None:
            return
        d.setAttribute(Qt.WA_DeleteOnClose)
        d.setWindowTitle(T("%s (LIVE - still rendering)") % name)
        self._live[name] = d
        d.destroyed.connect(lambda _=None, n=name: self._live.pop(n, None))
        d.show(); self.info.setText(T("%s: live playback") % name)

    def fertig(self, code, name, datei, arbeit):
        """Szene fertig. Temporaer ist alles ausser der fertigen Szene: der Arbeitsordner wird geloescht, sobald ihn kein Live-Player mehr braucht."""
        d = self._live.get(name)
        loeschen = not self.speichern.isChecked()
        if code == 0 and datei:
            self.info.setText(T("%s done") % name)
            if d is not None:      # Live-Player laeuft: nahtlos auf das fertige Video wechseln (gleiche Stelle), danach braucht niemand mehr die Live-Stuecke
                d.wechsel_zu(datei)
                d.setWindowTitle(name)
                if loeschen:
                    d.destroyed.connect(lambda _=None, p=Path(datei): shutil.rmtree(p.parent, ignore_errors=True))
                self._weg(arbeit)
            else:
                self._weg(arbeit)
                self.lauf.zeile.emit(T("Saved: %s") % datei)      # angesehen wird in Echtzeit; das Video entsteht nur zum Speichern
        else:
            self.info.setText(T("%s: no clip (code %s) - see log") % (name, code))
            if d is not None:      # Live-Stuecke werden noch abgespielt: Arbeitsordner erst mit dem Player weg
                d.destroyed.connect(lambda _=None, a=arbeit: self._weg(a))
            else:
                self._weg(arbeit)

    def _weg(self, ordner):
        if ordner:
            shutil.rmtree(ordner, ignore_errors=True)

    def alles_fertig(self):
        self.b_start.setEnabled(True); self.b_stop.setEnabled(False)

    def ansehen(self):
        it = self.liste.currentItem()
        if not it:
            return
        p = Path(self.aus.text()) / (it.text() + ".mp4")
        if p.is_file():
            self.abspielen(str(p), loeschen=False)
        else:
            self.info.setText(T("%s is not saved (check 'Save clips' + Start)") % it.text())

    def abspielen(self, datei, loeschen):
        d = self._player(datei)
        if d is None:
            if os.name == "nt": os.startfile(datei)      # Ersatz: System-Player; Datei bleibt dann liegen
            return
        d.setAttribute(Qt.WA_DeleteOnClose)
        if loeschen:
            d.destroyed.connect(lambda _=None, p=Path(datei): shutil.rmtree(p.parent, ignore_errors=True))      # temporaerer Ordner samt .ass/.srt
        d.show()

    def closeEvent(self, e):
        self.merken(); self.lauf.abbrechen(); super().closeEvent(e)


# --- schlichter Ersatz, falls das Skin-Paket fehlt (nur Bedienung, keine Spiel-Grafik) ---
from PySide6.QtWidgets import QCheckBox as _CB, QProgressBar as _PB, QPushButton as _PBtn


class _Schlicht(_PBtn):
    def __init__(self, text="", farbe="blau", parent=None):
        super().__init__(text, parent)


class _SchlichtHaken(_CB):
    pass


class _Leiste(_PB):
    pass


def main():
    app = QApplication(sys.argv); set_lang(QSettings("LegeClo", "WatchRender").value("lang", "en"))      # English by default; other languages via the language selection
    w = Fenster(); w.show(); sys.exit(app.exec())


if __name__ == "__main__":
    main()
