#!/usr/bin/env python3
"""LegeClo Watch/Render - die schlanke Fassung des Studios: Szene waehlen, Render-Einstellungen, Quellpfad (resource), Ausgabeordner, Haken 'Clips speichern'.
Haken AUS = Clip entsteht nur voruebergehend, wird im Player angesehen und danach geloescht. Haken AN = Clip + Untertitel bleiben im Ausgabeordner.
Ab 0.3.0: Ansehen schon waehrend des Renderns (Live-Wiedergabe ueber story_build --live); umgewandelte Dateien, Ablaufplaene und Live-Stuecke liegen je Szene nur in einem
temporaeren Arbeitsordner und werden danach geloescht. Bleiben darf nur die fertige Szene: gespeichert (Haken AN) oder bis sie angesehen ist.
Kein Sync, kein Import, kein Bot. Die Engine ist dieselbe wie im Studio (story\\story_build.py).
0.7.0 (17.12.): new interface in the game's look (watch_pages: Title -> Char Story -> Story Theater / Reprint Events), texts from the master tables
(watch_texts), pictures from the game files (watch_images), animated standing model (watch_figure), voices (watch_voice). Preparation/playback unchanged."""
__version__ = "0.7.0"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import os, re, shutil, subprocess, sys, tempfile, threading
import temp_ort; temp_ort.setze()      # Voruebergehendes auf das Projektlaufwerk (<Projekt>\\_Temp_LegeClo), nicht C:\\...\\Temp
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QApplication, QFileDialog, QGraphicsScene, QGraphicsView, QLabel, QWidget
from ui_lang import T, LANGS, lang, set_lang

APP = Path(__file__).resolve().parent
import paths
PROJEKT = paths.GAME_DATA      # 17.12.: root for the engine = GameData (the game folder is dropped there); converted files go to the work folder of each scene (--export)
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
            env["PATH"] = os.pathsep.join(paths.tool_dirs() + [env.get("PATH", "")])      # external programs only from Tools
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
            env["PATH"] = os.pathsep.join(paths.tool_dirs() + [env.get("PATH", "")])      # external programs only from Tools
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


class WatchWindow(QGraphicsView):
    """Main window: one 1280x720 page at a time (game layout), scaled to the window like the game's CanvasScaler (aspect kept)."""
    def __init__(self, images, data):
        super().__init__()
        import watch_pages as wp
        self.setWindowTitle("LegeClo Watch %s" % __version__); self.resize(1600, 900)
        self.cfg = QSettings("LegeClo", "WatchRender"); self.lauf = Lauf(); self.vor = Vorbereitung()
        self.images = images; self.image_cache = wp_cache(); wp.G.b = images
        self.main, self.theater, self.reprint = data
        self.option_forms = []; self._figures = {}; self._scenes = None; self._player = None; self._voice = None
        self._waiting = []; self._ready = []; self._open = False; self._preparing = False; self._page = None
        self.setScene(QGraphicsScene(0, 0, wp.W, wp.H, self)); self.setBackgroundBrush(Qt.black)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.setFrameShape(QGraphicsView.NoFrame)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        self.pages = {}; self.proxies = {}
        for k, cls in (("title", wp.TitlePage), ("char", wp.CharStoryPage), ("theater", wp.TheaterPage), ("reprint", wp.ReprintPage)):
            pg = cls(self); self.pages[k] = pg; self.proxies[k] = self.scene().addWidget(pg); self.proxies[k].setVisible(False)
        self._log_file = paths.INSTALL / "Logs" / "Watch_log.txt"
        try:
            self._log_file.parent.mkdir(exist_ok=True); self._log_file.write_text("", encoding="utf-8")
        except OSError:
            self._log_file = None
        for sig in (self.lauf.zeile, self.vor.zeile):
            sig.connect(self._log)
        self.lauf.fertig.connect(self._saved); self.vor.fertig.connect(self._prepared)
        import kodierer; kodierer.starte_erkennung(self._log)      # video encoder detection (as before)
        self.show_page("title")

    # ---- layout ----
    def resizeEvent(self, e):
        super().resizeEvent(e); self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)

    def showEvent(self, e):
        super().showEvent(e); self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)

    def show_page(self, key):
        if self._page:
            self.pages[self._page].on_leave(); self.proxies[self._page].setVisible(False)
        for f in self._figures.values():
            f.pause(True)
        self._page = key; self.proxies[key].setVisible(True); self.pages[key].on_enter()

    def page(self):
        return self.pages[self._page]

    # ---- settings (QSettings keys of the earlier Watch versions kept) ----
    def opt_value(self, k, d=""):
        v = self.cfg.value(k, d)
        if k == "aus" and not v:      # 17.12.: default export folder = Export in the install folder (fresh install can play at once)
            v = str(paths.INSTALL / "Export"); Path(v).mkdir(exist_ok=True)
        return v

    def opt_bool(self, k):
        return str(self.cfg.value(k, "true" if k == "speichern" else "false")) == "true"

    def opt_res(self):
        """Game resource folder: GameData first (automatic), else the folder set in the options."""
        r = paths.resource_dir(self.cfg.value("res", "") or None)
        return str(r) if r else ""

    def opt_set(self, k, v):
        self.cfg.setValue(k, ("true" if v else "false") if isinstance(v, bool) else v)
        if k == "res":
            self._scenes = None
        for f in self.option_forms:
            f.reload()

    def choose_folder(self, k):
        d = QFileDialog.getExistingDirectory(self, T("Choose folder"), self.opt_value(k, ""))
        if d:
            self.opt_set(k, d)

    def open_export(self):
        p = self.opt_value("aus", "")
        if p and Path(p).is_dir() and os.name == "nt":
            os.startfile(p)
        elif p and Path(p).is_dir():
            subprocess.Popen(["xdg-open", p])
        else:
            self.page().show_status(T("Export folder not set or missing"))

    def settings(self):
        """Render settings for story_build (values of the earlier Watch window; quality from the options)."""
        g = self.cfg
        return dict(resource=self.opt_res(), fps=int(g.value("fps", 60)), quality=g.value("qual", "large"), size=g.value("groesse", GROESSEN[0]), player=g.value("name", "the captain") or "the captain",
                    subs=g.value("sub", "sidecar"), jobs=0, musik=int(g.value("vm", 50)), stimme=int(g.value("vs", 50)), effekt=int(g.value("ve", 50)))

    # ---- scenes ----
    def scene_available(self, name):
        if self._scenes is None:
            self._scenes = set(szenen_in(self.opt_res())) if self.opt_res() else set()
        return name in self._scenes

    def play_character(self, ci, ei):
        eps = [e["adv"] for e in self.main[ci]["episodes"]]
        follow = eps[ei + 1:] + [e["adv"] for c in self.main[ci + 1:] for e in c["episodes"]]
        self._play([eps[ei]], follow)

    def play_theater(self, key, i):
        l = self.theater.get(key, [])
        self._play(l[i]["scenes"], [s for e in l[i + 1:] for s in e["scenes"]])

    def play_reprint(self, year, i):
        ys = list(self.reprint.keys()); l = self.reprint[year]
        rest = [s for e in l[i + 1:] for s in e["scenes"]] + [s for y in ys[ys.index(year) + 1:] for e in self.reprint[y] for s in e["scenes"]]
        self._play(l[i]["scenes"], rest)

    def _play(self, names, follow):
        """Scenes of the chosen entry (in game order); with Auto play the following entries continue. Scenes missing in resource are skipped (log)."""
        if not self.opt_res():
            self.page().show_status(T("Set the import folder (resource) in the options")); return
        if self.opt_bool("speichern") and not self.opt_value("aus", ""):
            self.page().show_status(T("Please set an export folder to save videos")); return
        have = [n for n in names if self.scene_available(n)]
        for n in names:
            if n not in have:
                self._log(T("%s: not in resource\\adv\\scenario - skipped") % n)
        if not have:
            self.page().show_status(T("No scene of this entry is in the game data")); return
        self._waiting = list(have) + ([n for n in follow if self.scene_available(n)] if self.opt_bool("autoplay") else [])
        self._next()
        if self.opt_bool("speichern"):
            self.lauf.start(self.settings(), have, self.opt_value("aus", ""), True)

    def _next(self):
        if self._open:
            return
        if self._ready:
            n, r = self._ready.pop(0); self._show_scene(n, r); return
        if self._waiting and not self._preparing:
            n = self._waiting.pop(0); self._preparing = True; self.page().show_status(T("%s: preparing ...") % n); self.vor.start(self.settings(), n)

    def _prefetch(self):
        if self._waiting and not self._preparing and not self._ready:
            n = self._waiting.pop(0); self._preparing = True; self.vor.start(self.settings(), n, niedrig=True)

    def _prepared(self, name, r):
        self._preparing = False; self._ready.append((name, r)); self._next()

    def _show_scene(self, name, r):
        if r.get("code") != 0:
            self.page().show_status(T("%s: cannot play (code %s) - see log") % (name, r.get("code"))); self._remove(r.get("arbeit")); self._next(); return
        try:
            from echtzeit_player import EchtzeitDialog
        except ImportError as ex:
            self._log(T("Real-time player not available (%s) - start Start_Watch_Render.bat with PySide6-Addons") % ex); self._remove(r.get("arbeit")); return
        c = self.settings(); W, H = [int(x) for x in c["size"].lower().split("x")]
        cfg = dict(root=str(PROJEKT), export=r["export"], resource=c["resource"], W=W, H=H, fps=c["fps"], skript=r["skript"], szene=r.get("szene"), varianten=r.get("varianten"))
        d = EchtzeitDialog(name, cfg, r["wav"], self); d.setAttribute(Qt.WA_DeleteOnClose)
        self._open = True
        for f in self._figures.values():
            f.pause(True)
        d.destroyed.connect(lambda _=None, a=r["arbeit"]: self._closed(a))
        d.ende.connect(lambda d=d: QTimer.singleShot(1500, d.close) if self.opt_bool("autoplay") and (self._waiting or self._ready or self._preparing) else None)
        d.show(); self.page().show_status(""); self._prefetch()

    def _closed(self, arbeit):
        self._open = False; self._remove(arbeit); self.page().on_enter(); self._next()

    def _saved(self, code, name, datei, arbeit):
        self._remove(arbeit)
        self._log(T("Saved: %s") % datei if code == 0 and datei else T("%s: no clip (code %s) - see log") % (name, code))

    @staticmethod
    def _remove(folder):
        if folder:
            shutil.rmtree(folder, ignore_errors=True)

    def _log(self, z):
        if self._log_file:
            try:
                with open(self._log_file, "a", encoding="utf-8") as f:
                    f.write(z + "\n")
            except OSError:
                pass

    # ---- standing model + voices ----
    def show_figure(self, stand, view):
        """Animated standing model of a character in a FigureView (one preview worker per view, the others paused)."""
        import watch_figure
        if not stand or not self.opt_res():
            view.set_image(None); return
        f = self._figures.get(id(view))
        if f is None:
            k = 1.5      # drawn at 1.5x the logical size: sharp when the window is larger than 1280x720
            f = watch_figure.Figure(PROJEKT, self.opt_res(), int(view.width() * k), int(view.height() * k))
            f.frame_ready.connect(view.set_image); f.message.connect(self._log); self._figures[id(view)] = f
        for v, o in self._figures.items():
            o.pause(v != id(view) or self._open)
        f.show(stand)

    def play_voice(self, vo, view):
        """Voice like the game's voice list: parts 1..3 in order, face type of each part on the model, voice text in the balloon."""
        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        except ImportError as ex:
            self.page().show_status(T("Audio not available (%s)") % ex); return
        if self._player is None:
            self._player = QMediaPlayer(self); self._audio = QAudioOutput(self); self._player.setAudioOutput(self._audio)
            self._player.mediaStatusChanged.connect(self._voice_status)
        self._audio.setVolume(max(0.0, min(1.0, int(self.cfg.value("vs", 50)) / 100.0 * 2)))      # Watch voice slider 50 % = full volume (game standard 0.5 x 2)
        self._voice = dict(vo=vo, parts=list(vo["parts"]), sheet=vo["sheet"], view=view, f=self._figures.get(id(view)))
        self._player.stop(); self._voice_next(); self._refresh_voice_buttons()

    def voice_playing(self, vo):
        return bool(self._voice) and self._voice.get("vo") is vo

    def _refresh_voice_buttons(self):
        from PySide6.QtWidgets import QAbstractButton
        w = self.pages["char"].content.widget()
        for b in (w.findChildren(QAbstractButton) if w else []):
            b.update()

    def _voice_next(self):
        import watch_voice
        from PySide6.QtCore import QUrl as _U
        v = self._voice
        if not v or not v["parts"]:
            if v:
                v["view"].voice_text = ""; v["view"].update()
                if v["f"]:
                    v["f"].face(1)
            self._voice = None; self._refresh_voice_buttons(); return
        p = v["parts"].pop(0)
        try:
            w = watch_voice.wav(self.opt_res(), v["sheet"], p["cue"])
        except RuntimeError as ex:
            self.page().show_status(str(ex)); self._log(str(ex)); v["parts"] = []; self._voice_next(); return
        v["view"].voice_text = p["text"]; v["view"].update()
        if v["f"]:
            v["f"].face(p["face"] or 1)
        self._player.setSource(_U.fromLocalFile(str(w))); self._player.play()

    def _voice_status(self, st):
        from PySide6.QtMultimedia import QMediaPlayer
        if st == QMediaPlayer.EndOfMedia:
            self._voice_next()

    def closeEvent(self, e):
        for f in self._figures.values():
            f.stop()
        self.lauf.abbrechen(); super().closeEvent(e)


def wp_cache():
    import watch_images
    return watch_images.CACHE


def _prepare_data(log):
    """Game pictures + master texts before the window opens (first start: sprites from the APK, texts from the master tables)."""
    import json as _json
    import watch_images, watch_texts
    q = QSettings("LegeClo", "WatchRender")
    r = paths.resource_dir(q.value("res", "") or None)
    images = watch_images.Images(PROJEKT, str(r) if r else None)
    missing = images.build_sprites()
    if missing:
        log("UI sprites missing in %s: %s" % (images.du, ", ".join(missing)))
    out = watch_texts.ensure()
    if out is None:
        log("Master texts missing: %s" % watch_texts.ZIP_DEFAULT)
        return images, ([], {}, {})
    rd = lambda n: _json.loads((out / n).read_text(encoding="utf-8"))
    return images, (rd("watch_main.json"), rd("watch_theater.json"), rd("watch_reprint.json"))


def main():
    app = QApplication(sys.argv); set_lang(QSettings("LegeClo", "WatchRender").value("lang", "en"))      # English by default
    import setup_tools      # 17.12.: first-start setup (external programs into Tools), then only Tools is used
    if setup_tools.missing() and not setup_tools.gui():
        sys.exit("LegeClo Watch: required programs missing (setup cancelled)")
    os.environ["PATH"] = os.pathsep.join(paths.tool_dirs() + [os.environ.get("PATH", "")])
    msg = QLabel(T("Preparing game graphics and texts ...")); msg.setAlignment(Qt.AlignCenter); msg.resize(420, 120); msg.setWindowTitle("LegeClo Watch"); msg.show(); app.processEvents()
    notes = []
    res = {}
    th = threading.Thread(target=lambda: res.update(v=_prepare_data(notes.append)), daemon=True); th.start()
    while th.is_alive():
        app.processEvents(); th.join(0.05)
    msg.close()
    if "v" not in res:
        sys.exit("Watch: game data could not be prepared")
    images, data = res["v"]
    w = WatchWindow(images, data)
    for n in notes:
        w._log(n)
    w.show()
    if not w.opt_res():      # 17.12.: no game folder found -> tell where it belongs
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.information(w, "LegeClo Watch", T("No game data found.\n\nCopy your folder com.dmm.johren.ntk.legeclo (with files\\resource inside) into\n%s\nand start Watch again (or choose the resource folder in the options).") % paths.GAME_DATA)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
