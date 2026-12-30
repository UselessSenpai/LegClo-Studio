#!/usr/bin/env python3
"""LegeClo Watch - the slim version of the Studio: choose a scene, watch it in real time, save it as a video if wanted.
Save clips OFF = watch only. ON = clip + subtitles are also written to the export folder. Converted files and scene plans are kept only in a temporary
work folder per scene and deleted afterwards. No sync, no import, no bot. Same engine as the Studio (story\\story_build.py).
Interface in the game's look (watch_pages: Title -> Char Story -> Story Theater / Reprint Events), texts from the master tables (watch_texts),
pictures from the game files (watch_images), animated standing model (watch_figure), voices (watch_voice)."""
__version__ = "0.1.4"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import time, os, re, shutil, subprocess, sys, threading
import paths as _paths; _paths.migrate()      # data folders of versions before 0.1.0
import temp_folder; temp_folder.activate()      # temporary files in _Temp of the install folder, not in C:\\...\\Temp
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import QApplication, QFileDialog, QGraphicsScene, QGraphicsView, QLabel, QWidget
from ui_lang import T, LANGS, lang, set_lang, set_own

APP = Path(__file__).resolve().parent
import paths, version
PROJECT = paths.GAME_DATA      # 17.12.: root for the engine = GameData (the game folder is dropped there); converted files go to the work folder of each scene (--export)
SIZES = ["1920x1080", "2424x1080", "1280x720", "3840x2160"]
QUALITIES = ["large", "medium", "small", "lossless"]
SUBTITLE_MODES = [("sidecar", "file next to the video (.ass)"), ("burn", "burn into the picture"), ("embed", "embed into the video"), ("srt", "file next to the video (.srt)"), ("none", "none")]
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


def scenes_in(resource):
    """Scenes in resource\\adv\\scenario (Unity bundles <name>.evsc.bytes)."""
    d = Path(resource) / "adv" / "scenario"
    if not d.is_dir():
        return []
    return sorted(p.name[:-len(".evsc.bytes")] for p in d.iterdir() if p.is_file() and p.name.lower().endswith(".evsc.bytes"))


def provide_script(resource, work, name, translated=True, log=None):
    """Script text (TextAsset) from resource to <work>\\Export\\Text\\adv\\scenario\\<name>.evsc, written only if new or changed. Returns the path. Bundle missing: stop (no substitute).
    translated: a scene finished with LegeClo Translate is taken instead of the Japanese one."""
    from adv_text_english import text_von_buendel
    src = Path(resource) / "adv" / "scenario" / (name + ".evsc.bytes")
    if not src.is_file():
        raise FileNotFoundError("Script bundle missing: %s" % src)
    e, o, t, data = text_von_buendel(src)
    if o is None:
        raise RuntimeError("%s: no TextAsset in the bundle - no clip" % name)
    if translated:
        import translate_store; data = translate_store.finished_scene(name, data, log=log) or data
    target = Path(work) / "Export" / "Text" / "adv" / "scenario" / (name + ".evsc")
    target.parent.mkdir(parents=True, exist_ok=True)
    if not (target.is_file() and target.read_bytes() == data):
        tmp = target.with_suffix(".tmp"); tmp.write_bytes(data); os.replace(tmp, target)
    return target


def build_command(cfg, script_file, out_mp4, work, live=None):
    """Command line for story_build (as in the Studio); cfg = settings; live = folder for live playback."""
    c = [sys.executable, "-u", str(APP / "story" / "story_build.py"), str(script_file), str(out_mp4), "--root", str(PROJECT), "--export", str(Path(work) / "Export"), "--resource", str(cfg["resource"]),
         "--fps", str(cfg["fps"]), "--quality", cfg["quality"], "--size", cfg["size"], "--player", cfg["player"], "--subs", cfg["subs"], "--jobs", str(cfg["jobs"]),
         "--music-percent", str(cfg["music"]), "--voice-percent", str(cfg["voice"]), "--effects-percent", str(cfg["effects"])]
    if live:
        c += ["--live", str(live)]
    return c


class SaveRun(QObject):
    line = Signal(str); progress = Signal(int); done = Signal(int, str, str, str); finished = Signal(); live = Signal(str, str)      # done: code, name, output file, work folder; live: name, live.m3u8

    def __init__(self):
        super().__init__(); self.proc = None; self.stop = False; self.name = ""; self.waiting = []; self._lock = threading.Lock(); self._on = False

    def start(self, cfg, names, output, save):
        """Scenes are saved one after the other: a scene chosen while another one is being saved waits (two at the same time would only slow each other and the player down). Returns how many were added."""
        with self._lock:
            there = {self.name} | {n for _, n, _, _ in self.waiting}; new = [n for n in names if n not in there]
            self.waiting += [(dict(cfg), n, Path(output) if output else None, save) for n in new]
            if self._on or not new: return len(new)
            self._on = True; self.stop = False
        threading.Thread(target=self._work, daemon=True).start(); return len(new)

    def cancel(self):
        """Stop the scene that is being saved and forget the waiting ones."""
        with self._lock: self.stop = True; self.waiting = []
        p = self.proc
        if p and p.poll() is None:
            if os.name == "nt": subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))      # with the processes that draw and encode
            if p.poll() is None: p.terminate()

    def _work(self):
        while True:
            with self._lock:
                if not self.waiting: self._on = False; self.name = ""; break
                cfg, n, output, save = self.waiting.pop(0); self.name = n; self.stop = False
            self.progress.emit(0)
            try: self._run(cfg, [n], output, save)
            except Exception as ex: self.line.emit("%s: %s: %s" % (n, type(ex).__name__, ex)); self.done.emit(3, n, "", "")      # noqa: BLE001  (export drive missing, disk full ...: the next scenes go on, and saving stays possible)
        self.finished.emit()

    def _run(self, cfg, names, output, save):
        for i, n in enumerate(names):
            if self.stop:
                break
            work = Path(temp_folder.work_dir("legeclo_watch_work_"))      # per scene: converted files, scene plan - all temporary
            try:
                evsc = provide_script(cfg["resource"], work, n, log=self.line.emit)
            except Exception as ex:      # noqa: BLE001
                self.line.emit("%s: %s" % (n, ex)); self.done.emit(3, n, "", str(work)); continue
            if save:
                output.mkdir(parents=True, exist_ok=True); out = output / (n + ".mp4")
            else:
                out = Path(temp_folder.work_dir("legeclo_watch_")) / (n + ".mp4")
            env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
            (work / "tmp").mkdir(exist_ok=True); env["TEMP"] = env["TMP"] = str(work / "tmp")      # scene plan and other intermediate files of story_build go to the work folder
            env["PATH"] = os.pathsep.join(paths.tool_dirs() + [env.get("PATH", "")]); env["LEGECLO_FILE_CACHE"] = temp_folder.file_cache()      # external programs only from Tools; converted game files are used again
            self.line.emit(T("== %s: saving video ==") % n)      # no live parts (no --live): the main run itself is fast
            self.proc = subprocess.Popen(build_command(cfg, evsc, out, work), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=env,
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))      # saving a video runs next to the player: the player comes first (all processes started from here take over the class); without anything else to do the computer saves as fast as before
            for l in self.proc.stdout:
                m = PROG.match(l); ml = LIVE.match(l.strip())
                if m:
                    self.progress.emit(int(m.group(1)))
                elif ml:
                    self.live.emit(n, ml.group(1))
                elif l.startswith("@@LIVE_ENDE"):
                    pass
                else:
                    self.line.emit(l.rstrip())
            code = self.proc.wait()
            if code != 0 and not save:
                shutil.rmtree(out.parent, ignore_errors=True)      # leave nothing half-finished in the temp folder
            if self.stop and save and code != 0:      # stopped by the viewer: no half-finished files in the export folder
                temp_folder.remove(str(out.with_name(out.stem + "_parts")))
                for q in (Path(str(out) + ".wav"),):
                    try: q.unlink(missing_ok=True)
                    except OSError: pass
            self.done.emit(-1 if self.stop else code, n, str(out) if code == 0 and out.exists() else "", str(work))


class Preparation(QObject):
    """Real-time playback: one temporary work folder per scene; story_build --audio-only fetches the game files, checks the evidence and mixes sound + subtitles."""
    line = Signal(str); done = Signal(str, object)      # name, dict(code, wav, work, export, script)

    def start(self, cfg, name, low=False):
        threading.Thread(target=self._run, args=(dict(cfg), name, low), daemon=True).start()

    @staticmethod
    def create_scene(cfg, work, evsc, wahl=None):
        """Create and warm up the scene in the Watch process (same calls as in the drawing thread) as soon as story_build has provided the files."""
        sys.path.insert(0, str(APP / "story"))
        import story_render as s
        W, H = [int(x) for x in cfg["size"].lower().split("x")]
        s.set_root(str(PROJECT)); s.set_export(str(Path(work) / "Export")); s.set_res(cfg["resource"]); s.set_size(W, H); s.ensure_node(); s.P["SPR_FPS"] = cfg["fps"]
        sc = s.Scene(str(evsc), "ab_997_black", pruefen=True, wahl=wahl); sc._vorausladen = True; sc.vorwaermen()
        return sc

    @staticmethod
    def variants(evsc):
        """Choice variants of the script (choice menus, skript_vm): [[]] without a menu, otherwise the list of choices per variant."""
        sys.path.insert(0, str(APP / "story"))
        try:
            import story_render as s, script_vm as V
            d_, h_, r_, p_ = s.parse(str(evsc))
            if not V.hat_vm(d_): return [[]]
            return [w for w, _ in V.varianten(d_, lambda v: s.S(d_, p_, v))] or [[]]
        except Exception:      # noqa: BLE001  (story_build reports VM errors itself with the reason)
            return [[]]

    def _run(self, cfg, n, low=False):
        begin = time.monotonic(); files = [0.0]; work = Path(temp_folder.work_dir("legeclo_realtime_")); result = dict(code=3, work=str(work))
        try:
            evsc = provide_script(cfg["resource"], work, n, log=self.line.emit); cfg["subs"] = "sidecar"
            env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8"); (work / "tmp").mkdir(exist_ok=True); env["TEMP"] = env["TMP"] = str(work / "tmp")
            env["PATH"] = os.pathsep.join(paths.tool_dirs() + [env.get("PATH", "")]); env["LEGECLO_FILE_CACHE"] = temp_folder.file_cache()      # external programs only from Tools; converted game files are used again
            self.line.emit(T("== %s: preparing real-time playback ==") % n)
            fl_ = getattr(subprocess, "CREATE_NO_WINDOW", 0) | (getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0) if low else 0)      # while a scene is playing: prepare the next one with low priority (no stutter)
            vars_ = Preparation.variants(evsc)      # choice menu (BRANCH_DISP) -> sound + subtitles per variant; the viewer chooses in real time
            if len(vars_) > 1: self.line.emit(T("%s: choice menu - preparing %d variants") % (n, len(vars_)))
            items = []
            for k_, w_ in enumerate(vars_):
                wav = work / ((n + ".wav") if not w_ else ("%s__choice_%s.wav" % (n, "_".join(str(x) for x in w_))))
                p = subprocess.Popen(build_command(cfg, evsc, wav, work) + ["--audio-only"] + (["--choice", ",".join(str(x) for x in w_)] if w_ else []), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     text=True, encoding="utf-8", errors="replace", env=env, creationflags=fl_)
                build_ = {}
                for l in p.stdout:
                    if not l.startswith("@@"): self.line.emit(l.rstrip())
                    if l.startswith("Scene plan (temporary)") and not files[0]: files[0] = time.monotonic() - begin
                    if not low and cfg.get("create", True) and not build_ and l.startswith("Scene plan (temporary)"):      # files are ready: create the scene now while the sound is being mixed
                        def _build(b_=build_, w2=w_):
                            try: b_["scene"] = Preparation.create_scene(cfg, work, evsc, w2 or None)
                            except Exception as ex_: b_["error"] = "%s: %s" % (type(ex_).__name__, ex_)  # noqa: BLE001
                        build_["thread"] = threading.Thread(target=_build, daemon=True); build_["thread"].start()
                code_ = p.wait()
                if build_.get("thread"): build_["thread"].join()
                if code_ == 0 and not wav.is_file(): code_ = 3
                if code_ != 0: result["code"] = code_; break
                items.append(dict(choice=list(w_), wav=str(wav), scene=build_.get("scene")))
            else:
                result.update(code=0, wav=items[0]["wav"], export=str(work / "Export"), script=str(evsc), scene=items[0]["scene"], variants=items, size=cfg["size"])
        except Exception as ex:      # noqa: BLE001
            self.line.emit("%s: %s" % (n, ex))
        self.line.emit("%s: prepared in %.1f s (game files after %.1f s)%s" % (n, time.monotonic() - begin, files[0], ", in advance" if low else "")); self.done.emit(n, result); temp_folder.trim(temp_folder.file_cache())


def migrate_settings(cfg):
    """Settings saved by earlier versions under German keys -> English keys (once)."""
    for old, new in (("aus", "export_folder"), ("speichern", "save_clips"), ("groesse", "size")):
        if cfg.contains(old):
            if not cfg.contains(new):
                cfg.setValue(new, cfg.value(old))
            cfg.remove(old)


class WatchWindow(QGraphicsView):
    """Main window: one 1280x720 page at a time (game layout), scaled to the window like the game's CanvasScaler (aspect kept)."""
    LOG = "Watch_log.txt"
    def __init__(self, images, data):
        super().__init__()
        import watch_pages as wp
        self.setWindowTitle("LegeClo Watch %s" % version.STUDIO_VERSION); self.resize(1600, 900)
        self.cfg = QSettings("LegeClo", "WatchRender"); migrate_settings(self.cfg); self.save_run = SaveRun(); self.preparation = Preparation()
        self.images = images; self.image_cache = wp_cache(); wp.G.b = images
        self.main, self.theater, self.reprint = data
        self._fit_timer = QTimer(self); self._fit_timer.setSingleShot(True); self._fit_timer.timeout.connect(self._figures_fit)
        self.option_forms = []; self._figures = {}; self._scenes = None; self._player = None; self._voice = None
        self._list = []; self._own = 0; self._at = 0; self._ready = {}; self._preparing = None; self._run_no = 0; self._player_window = None; self._work = None; self._shown = -1; self._open = False; self._page = None
        self.setScene(QGraphicsScene(0, 0, wp.W, wp.H, self)); self.setBackgroundBrush(Qt.black)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.setFrameShape(QGraphicsView.NoFrame)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        self.pages = {}; self.proxies = {}
        for k, cls in (("title", wp.TitlePage), ("char", wp.CharStoryPage), ("theater", wp.TheaterPage), ("reprint", wp.ReprintPage)):
            pg = cls(self); self.pages[k] = pg; self.proxies[k] = self.scene().addWidget(pg); self.proxies[k].setVisible(False)
        self._log_file = paths.INSTALL / "Logs" / self.LOG
        try:
            self._log_file.parent.mkdir(exist_ok=True); self._log_file.write_text("", encoding="utf-8")
        except OSError:
            self._log_file = None
        for sig in (self.save_run.line, self.preparation.line):
            sig.connect(self._log)
        self.save_run.done.connect(self._saved); self.save_run.progress.connect(self._save_status); self.save_run.finished.connect(self._save_end); self._save_text = ""; self._saved_n = self._save_bad = 0; self.preparation.done.connect(self._prepared)
        import video_encoder; video_encoder.start_detection(self._log)      # video encoder detection (as before)
        for k in ("F11", "Alt+Return", "Alt+Enter"): QShortcut(QKeySequence(k), self, activated=self.toggle_full)
        self.show_page("title")

    # ---- layout ----
    def resizeEvent(self, e):
        super().resizeEvent(e); self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)
        if hasattr(self, "pages"): self._fit_timer.start(200)      # figures in the new size once the window no longer changes

    def showEvent(self, e):
        super().showEvent(e); self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)

    def show_page(self, key):
        if key not in self.pages:
            self._log("Unknown page: %s" % key); return
        if self._page:
            self.pages[self._page].on_leave(); self.proxies[self._page].setVisible(False)
        for f in self._figures.values():
            f.pause(True)
        self._page = key; self.proxies[key].setVisible(True); self.pages[key].on_enter()

    def page(self):
        return self.pages[self._page]

    # ---- settings ----
    def opt_value(self, k, d=""):
        v = self.cfg.value(k, d)
        if k == "export_folder" and not v:      # 17.12.: default export folder = Export in the install folder (fresh install can play at once)
            v = str(paths.INSTALL / "Export"); Path(v).mkdir(exist_ok=True)
        return v

    def opt_bool(self, k):
        return str(self.cfg.value(k, "true" if k == "text_box" else "false")) == "true"

    def save_mode(self):
        """off = do not save; watch = save each scene that is played; only = save without playing. The switch of earlier versions (save_clips) counts if it was ever used."""
        m = str(self.cfg.value("save_mode", "")); return m if m in ("off", "watch", "only") else "watch" if self.opt_bool("save_clips") else "off"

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
        p = self.opt_value("export_folder", "")
        if p and Path(p).is_dir() and os.name == "nt":
            os.startfile(p)
        elif p and Path(p).is_dir():
            subprocess.Popen(["xdg-open", p])
        else:
            self.page().show_status(T("Export folder not set or missing"))

    def player_name(self):
        """What the characters call the viewer. Without the signs that are commands in scripts and subtitles."""
        return " ".join("".join(z for z in str(self.cfg.value("name", "") or "") if z not in "<>{}\\").split()) or "the captain"

    def toggle_full(self):
        """F11 or Alt+Enter: the pages in full screen and back; a maximized window stays maximized."""
        self.setWindowState(self.windowState() ^ Qt.WindowFullScreen)

    def settings(self):
        """Render settings for story_build (values of the earlier Watch window; quality from the options)."""
        g = self.cfg
        return dict(resource=self.opt_res(), fps=int(g.value("fps", 60)), quality=g.value("qual", "large"), size=g.value("size", SIZES[0]), player=self.player_name(),
                    subs=g.value("sub", "sidecar"), jobs=0, music=int(g.value("vm", 50)), voice=int(g.value("vs", 50)), effects=int(g.value("ve", 50)))

    # ---- size of the pictures while watching (live_size.py); saved videos keep the size of the settings ----
    def _live(self):
        import live_size, window_gl
        l = live_size.LiveSize(str(self.cfg.value("live_size", "") or "")); s = window_gl.speed()
        if s is not None: l.check(*s)
        return l

    def live_settings(self):
        """settings() with the size for the next scene in the player."""
        c = self.settings(); l = self._live(); c["size"] = "%dx%d" % l.size(c["size"], self.opt_value("live_rows", "auto")); self.cfg.setValue("live_size", l.text()); return c

    def _learn(self, d):
        """The scene in the player is over: its times decide about the size of the next one."""
        try: r = d.z.measured()
        except Exception as ex: self._log("Times of the scene not usable: %s: %s" % (type(ex).__name__, ex)); return      # noqa: BLE001  (must never stop the playback)
        if r is None or self.opt_value("live_rows", "auto") != "auto": return
        l = self._live(); t = l.learn(self.settings()["size"], r); self.cfg.setValue("live_size", l.text())
        if t: self._log(t)

    # ---- scenes ----
    def scene_file(self, name):
        """Name of the scene file in the game data (spelled like the file) or None."""
        if self._scenes is None:
            self._scenes = {n.lower(): n for n in scenes_in(self.opt_res())} if self.opt_res() else {}
        return self._scenes.get(name.lower())      # master tables and files differ in upper/lower case (cs_brunhild_China, cs_Ishikawagoemon)

    def scene_mark(self, names):
        """How far an entry is translated: only LegeClo Translate shows this."""
        return None

    def scene_available(self, name):
        return self.scene_file(name) is not None

    def play_character(self, ci, ei):
        eps = [e["adv"] for e in self.main[ci]["episodes"]]
        follow = [[x] for x in eps[ei + 1:]] + [[e["adv"]] for c in self.main[ci + 1:] for e in c["episodes"]]
        self._play([eps[ei]], follow)

    def play_theater(self, key, i, part=0):
        l = self.theater.get(key, [])
        self._play(l[i]["scenes"], [e["scenes"] for e in l[i + 1:]], part)

    def play_reprint(self, year, i, part=0):
        ys = list(self.reprint.keys()); l = self.reprint[year]
        rest = [e["scenes"] for e in l[i + 1:]] + [e["scenes"] for y in ys[ys.index(year) + 1:] for e in self.reprint[y]]
        self._play(l[i]["scenes"], rest, part)

    def _play(self, names, follow, part=0):
        """Scenes of the chosen entry from its scene number part on (in game order), all in one window; with Auto play the following entries continue. Scenes missing in resource are skipped (log)."""
        if self._open: return
        if not self.opt_res():
            self.page().show_status(T("Set the import folder (resource) in the options")); return
        mode = self.save_mode()
        if mode != "off" and not self.opt_value("export_folder", ""):
            self.page().show_status(T("Please set an export folder to save videos")); return
        have = [self.scene_file(n) for n in names if self.scene_file(n)]
        for n in names:
            if not self.scene_file(n):
                self._log(T("%s: not in resource\\adv\\scenario - skipped") % n)
        if not have:
            self.page().show_status(T("No scene of this entry is in the game data")); return
        start = sum(1 for n in names[:part] if self.scene_file(n))
        if start >= len(have): start = 0
        if mode == "only":      # the chosen episode, chapter or event goes to the export folder, nothing is played
            n = self.save_run.start(self.settings(), have[start:], self.opt_value("export_folder", ""), True); self._save_status()
            if not n: self._save_text = T("Already being saved"); self.page().show_status(self._save_text)
            return
        self._stop(); entries = [have] + ([[self.scene_file(n) for n in l if self.scene_file(n)] for l in follow] if self.opt_bool("autoplay") else [])
        self._list = [n for l in entries for n in l]; self._marks = [m for l in entries for m in self._part_marks(l)]
        self._own = len(have); self._shown = -1; self._go(start)
        if mode == "watch":
            self.save_run.start(self.settings(), have[start:], self.opt_value("export_folder", ""), True)

    def _part_marks(self, scenes):
        """For every scene of an entry (part, number of parts, scene, number of scenes of this part). Events: a part = an episode of the game. A chapter of the Story Theater is one part and plays through like in the game's album."""
        e = next((e for l in self.reprint.values() for e in l if e.get("parts") and any(n.lower() == scenes[0].lower() for n in e["scenes"])), None) if scenes else None
        if e is None: return [(1, 1, k + 1, len(scenes)) for k in range(len(scenes))]
        import watch_pages
        low = [n.lower() for n in scenes]; rows = [[n.lower() for n in l if n.lower() in low] for _, _, l in watch_pages.episodes(e["scenes"], e["parts"])]; rows = [l for l in rows if l]
        at = {n: (p + 1, len(rows), k + 1, len(l)) for p, l in enumerate(rows) for k, n in enumerate(l)}
        return [at[n] for n in low]

    # The list of a run: _list = scenes, _own = how many of them belong to the chosen entry, _at = scene to be shown, _ready = prepared scenes by number, _preparing = (run, number) that is being worked on.
    def _stop(self):
        """End of a run: nothing more is opened, what is prepared is thrown away (also a scene that is still being worked on, see _prepared)."""
        self._run_no += 1; self._list = []; self._own = 0
        for r in self._ready.values(): self._remove(r.get("work"))
        self._ready = {}

    def _go(self, i):
        """Show scene i of the list, as soon as it is prepared."""
        if not 0 <= i < len(self._list): return
        self._at = i
        for k in [k for k in self._ready if k not in (i, i + 1)]: self._remove(self._ready.pop(k).get("work"))
        if i in self._ready: self._show_scene(i, self._ready.pop(i)); return
        text = T("%s: preparing ...") % self._list[i]
        if self._player_window is not None: self._player_window.hold(text)
        self.page().show_status(text); self._prepare(i)

    def _prepare(self, i, low=False):
        if self._preparing is None and 0 <= i < len(self._list) and i not in self._ready:
            self._preparing = (self._run_no, i); c = self.live_settings(); d = self._player_window
            c["create"] = d is None or (d.z.cfg["W"], d.z.cfg["H"]) == tuple(int(x) for x in c["size"].split("x"))      # the engine knows one size at a time: not while a scene of another size is still shown
            self.preparation.start(c, self._list[i], low)

    def _prepared(self, name, r):
        run, i = self._preparing or (-1, -1); self._preparing = None
        if run != self._run_no or i not in (self._at, self._at + 1): self._remove(r.get("work"))
        else: self._ready[i] = r
        if self._list and self._shown != self._at: self._go(self._at)
        elif self._player_window is not None: self._prepare(self._at + 1, True)

    def _show_scene(self, i, r):
        name = self._list[i]
        if r.get("code") != 0:
            text = T("%s: cannot play (code %s) - see log") % (name, r.get("code")); self._log(text); self._remove(r.get("work"))
            if i + 1 < len(self._list): self._go(i + 1); return
            self.page().show_status(text); self._shown = i
            if self._player_window is not None: self._player_window.hold(text)
            return
        try:
            from realtime_player import RealtimeDialog
        except ImportError as ex:
            self._log(T("Real-time player not available (%s) - start Start_Watch_Render.bat with PySide6-Addons") % ex); self._remove(r.get("work")); self._stop(); return
        if self._player_window is not None: self._learn(self._player_window)
        c = self.live_settings(); made = any(v.get("scene") is not None for v in r.get("variants") or []); W, H = [int(x) for x in (r["size"] if made else c["size"]).lower().split("x")]      # a scene that is already created keeps its size
        cfg = dict(root=str(PROJECT), export=r["export"], resource=c["resource"], W=W, H=H, fps=c["fps"], script=r["script"], scene=r.get("scene"), variants=r.get("variants"),
                   player=c["player"], text_box=self.opt_bool("text_box"), text_opacity=float(self.cfg.value("text_opacity", 1.0)), volume=int(self.cfg.value("volume", 80)))
        old, self._work, self._shown = self._work, r["work"], i; d = self._player_window; self.page().show_status("")
        if d is not None: d.load(name, cfg, r["wav"]); self._remove(old)
        else:
            self._open = True
            for f in self._figures.values():
                f.pause(True)
            d = self._player_window = RealtimeDialog(name, cfg, r["wav"], self); d.setAttribute(Qt.WA_DeleteOnClose)
            d.finished.connect(lambda _=0: self._closed()); d.played.connect(self._played); d.step.connect(lambda k: self._go(self._at + k))
            d.box_setting.connect(lambda on, op: (self.cfg.setValue("text_box", "true" if on else "false"), self.cfg.setValue("text_opacity", op)))
            d.volume_setting.connect(lambda v: self.cfg.setValue("volume", v)); d.show()
        d.set_part(*self._marks[i], i > 0, i + 1 < len(self._list)); self._prepare(i + 1, True)

    def _played(self):
        """A part has played to its end: the next one follows by itself; behind the last part of the entry only with Auto play (then the list goes on)."""
        run, i = self._run_no, self._at
        QTimer.singleShot(0, lambda: self._go(i + 1) if self._player_window is not None and (run, i) == (self._run_no, self._at) and self._shown == i else None)

    def _closed(self):
        """The viewer has closed the window: that is the end, nothing more opens."""
        if self._player_window is not None: self._learn(self._player_window)
        self._stop(); self._player_window = None; self._open = False; w, self._work = self._work, None; self._remove(w); self.page().show_status(""); self.page().on_enter()

    def _save_status(self, percent=0):
        """Line at the bottom of the page while videos are saved; a click on it stops the saving."""
        if not self.save_run.name and not self.save_run.waiting: return
        n = len(self.save_run.waiting); t = T("Saving %s: %d %%") % (self.save_run.name or self.save_run.waiting[0][1], percent) + (" - " + T("%d waiting") % n if n else "") + "  (" + T("click to stop") + ")"; pg = self.page()
        if not pg.status.isVisible() or pg.status.text() in ("", self._save_text): pg.show_status(t, self.stop_saving)
        self._save_text = t

    def stop_saving(self): self.save_run.cancel()

    def _save_end(self):
        pg = self.page(); a, b = self._saved_n, self._save_bad; self._saved_n = self._save_bad = 0
        if pg.status.text() == self._save_text: pg.show_status("")
        self._save_text = ""
        if a + b and not self._open:
            t = T("Videos saved: %d") % a + (" - " + T("%d not possible, see log") % b if b else ""); pg.show_status(t); self._save_text = t; QTimer.singleShot(8000, lambda: pg.show_status("") if pg.status.text() == t else None)

    def _saved(self, code, name, file, work):
        self._remove(work)
        if code == -1: self._log(T("%s: saving stopped") % name); return
        if code == 0 and file: self._saved_n += 1
        else: self._save_bad += 1
        self._log(T("Saved: %s") % file if code == 0 and file else T("%s: no clip (code %s) - see log") % (name, code))

    @staticmethod
    def _remove(folder):
        temp_folder.remove(folder)

    def _log(self, z):
        if self._log_file:
            try:
                with open(self._log_file, "a", encoding="utf-8") as f:
                    f.write(z + "\n")
            except OSError:
                pass

    # ---- standing model + voices ----
    def _figure_size(self, view):
        """Size of a FigureView on the screen in points (logical page size x zoom of the window x display scaling)."""
        k = self.transform().m11() * self.devicePixelRatioF()
        return max(16, int(round(view.width() * k))), max(16, int(round(view.height() * k)))

    def _figures_fit(self):
        for pg in self.pages.values():
            v = getattr(pg, "figure", None); f = self._figures.get(id(v)) if v is not None else None
            if f is not None: f.resize(*self._figure_size(v))

    def show_figure(self, stand, view):
        """Animated standing model of a character in a FigureView (one preview worker per view, the others paused)."""
        import watch_figure
        self._show(watch_figure.Figure, stand, stand, view)

    def show_event(self, e, view):
        """Moving event picture of the page Reprint Events (watch_event)."""
        import watch_event
        self._show(watch_event.EventPicture, e["id"], e if e.get("prefab") or e.get("bg") or e.get("chara") else None, view)

    def _show(self, worker, key, what, view):
        if view.stand != key:
            view.stand = key; view.set_image(None)
        if not what or not self.opt_res():
            view.set_image(None); return
        f = self._figures.get(id(view))
        if f is None:
            f = worker(PROJECT, self.opt_res(), *self._figure_size(view), view.spec)
            f.frame_ready.connect(view.set_frame); f.message.connect(self._log); self._figures[id(view)] = f
        for v, o in self._figures.items():
            o.pause(v != id(view) or self._open)
        f.show(what)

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
        except Exception as ex:      # noqa: BLE001  (RuntimeError: missing or damaged; others: disk full, file blocked - the button must not stay on "playing")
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
        self._stop()      # scenes prepared but not played
        self.save_run.cancel(); super().closeEvent(e); temp_folder.remove(temp_folder.file_cache(), 5.0)


def wp_cache():
    import watch_images
    return watch_images.CACHE


def _prepare_data(log, translated=True):
    """Game pictures + master texts before the window opens (first start: sprites from the APK, texts from the master tables)."""
    import json as _json
    import watch_images, watch_texts
    q = QSettings("LegeClo", "WatchRender")
    r = paths.resource_dir(q.value("res", "") or None)
    images = watch_images.Images(PROJECT, str(r) if r else None)
    missing = images.build_sprites()
    if missing:
        log("UI sprites missing in %s: %s" % (images.du, ", ".join(missing)))
    out = watch_texts.ensure()
    if out is None:
        log("Master texts missing: %s" % watch_texts.ZIP_DEFAULT)
        return images, ([], {}, {})
    rd = lambda n: _json.loads((out / n).read_text(encoding="utf-8"))
    data = rd("watch_main.json"), rd("watch_theater.json"), rd("watch_reprint.json")
    if r:
        try:
            import watch_extra; watch_extra.add(*data, r, scenes_in(r), log)
        except Exception as ex:  # noqa: BLE001  (without the additional scenes Watch works as before)
            log("Additional scenes not listed: %s: %s" % (type(ex).__name__, ex))
    if translated:
        import translate_store; translate_store.Labels(translate_store.finished_texts()).add(list(data))
    return images, data


def main():
    app = QApplication(sys.argv); set_lang(QSettings("LegeClo", "WatchRender").value("lang", "en"))      # English by default
    try: import translate_store; set_own(translate_store.menu_own(translate_store.finished_texts()))      # menu texts changed in LegeClo Translate
    except Exception as ex: print("Changed menu texts not used: %s: %s" % (type(ex).__name__, ex))      # noqa: BLE001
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

    def _clean():
        n_, b_ = temp_folder.clean_old()
        if n_: w._log("Removed %d old temporary folders (%.0f MB)" % (n_, b_ / 1e6))
    try:
        import realtime_player; realtime_player.detect_hardware(w._log)      # which graphics card, which way of drawing
    except ImportError as ex:
        w._log("Hardware detection not possible: %s" % ex)
    threading.Thread(target=_clean, daemon=True).start()      # left behind by a Watch that ended during a scene
    if not w.opt_res():      # 17.12.: no game folder found -> tell where it belongs
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.information(w, "LegeClo Watch", T("No game data found.\n\nCopy your folder com.dmm.johren.ntk.legeclo (with files\\resource inside) into\n%s\nand start Watch again (or choose the resource folder in the options).") % paths.GAME_DATA)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
