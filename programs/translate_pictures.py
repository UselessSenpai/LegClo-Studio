#!/usr/bin/env python3
"""LegeClo Translate - one still picture per line of a scene, drawn by the engine of Watch: stage, characters and text box as in the game, at the moment the line is complete. The text in the box is the one of the
translator (or the Japanese one, if wanted). No animation, no sound track: one picture is only calculated when it is asked for, the next ones in advance."""
__version__ = "0.1.2"
import os
import subprocess
import sys
import threading
import time
import traceback
from collections import OrderedDict
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage

import paths
import temp_folder

APP = Path(__file__).resolve().parent
W, H = 1280, 720      # the size in which the game lays out its text box


class _Box:
    """Stands in for text_window.TextWindow: always the whole line, with the text that is wanted now."""
    def __init__(self, window): self.w = window; self.name = self.text = ""; self.on = False
    def at(self, t): return (self.name, self.text, 10 ** 6, True, 0.0, 0.0) if self.on else None
    def draw(self, comp, state): return self.w.draw(comp, state)
    def __getattr__(self, k): return getattr(self.w, k)


def fit(text, player="the captain", key="text"):
    """(fits into the box, size of the letters in percent of the normal size, rows, letters the game's font does not have)."""
    sys.path.insert(0, str(APP / "story"))
    import text_window as tw
    C = tw._data(); tw._C["missing"].clear(); L = C["lay"]; cw, ch = L["canvas"]; box = tw._rect(L["window"], (-cw / 2.0, -ch / 2.0, cw, ch))
    r = tw._rect(L["text"], box) if key == "text" else tw._rect(L["name"], tw._rect(L["plate"], box))
    l = tw.Line(key, text.replace("<name></name>", player), r)
    return l.fits, int(round(100.0 * l.size / L[key]["size_max"])), l.rows, "".join(sorted(tw._C["missing"]))


class Pictures(QObject):
    """open(scene, script) -> prepared() or failed(reason); want(...) -> picture(number of the wish, QImage). Everything is drawn in the program's one drawing thread (realtime_player)."""
    picture = Signal(int, QImage); prepared = Signal(); failed = Signal(str); line = Signal(str)

    def __init__(self, root, resource, player="the captain"):
        super().__init__(); self.root = str(root); self.resource = str(resource); self.player = player; self._cond = threading.Condition(); self._wish = None; self._ahead = []; self._n = 0; self._halt = threading.Event(); self._stop = None

    def open(self, scene, data, lines):
        """data = the script of the game folder, lines = translate_store.lines_of(data)."""
        self.close(); self._halt = threading.Event(); self._wish = None; self._ahead = []
        threading.Thread(target=self._prepare, args=(scene, data, list(lines), self._halt), daemon=True).start()

    def close(self):
        self._halt.set()
        with self._cond: self._cond.notify_all()

    def want(self, key, name, text, ahead=()):
        """key = line; ahead = [(key, name, text)] of the lines that will probably come next. Returns the number of the wish: older wishes that are not drawn yet are dropped."""
        with self._cond: self._n += 1; self._wish = (self._n, key, name, text); self._ahead = list(ahead); self._cond.notify_all(); return self._n

    def _prepare(self, scene, data, lines, halt):
        begin = time.monotonic(); work = Path(temp_folder.work_dir("legeclo_translate_")); evsc = work / "Export" / "Text" / "adv" / "scenario" / (scene + ".evsc")
        try:
            evsc.parent.mkdir(parents=True, exist_ok=True); evsc.write_bytes(data); (work / "tmp").mkdir(exist_ok=True)
            env = dict(paths.tool_env(), PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", TEMP=str(work / "tmp"), TMP=str(work / "tmp"), LEGECLO_SCRIPT_JP="0")
            p = subprocess.Popen([sys.executable, "-u", str(APP / "story" / "scene_files.py"), str(evsc), self.root, str(work / "Export"), self.resource, str(W), str(H)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, encoding="utf-8", errors="replace", env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)); bad = []
            for l in p.stdout:
                l = l.rstrip(); self.line.emit("%s: %s" % (scene, l))
                if l.startswith(("Missing:", "Stopped:")): bad.append(l)
                if halt.is_set(): p.kill()
            code = p.wait(); self.line.emit("%s: game files ready after %.1f s" % (scene, time.monotonic() - begin))
            if halt.is_set(): temp_folder.remove(str(work)); return
            if code or bad: self.failed.emit("; ".join(bad)[:400] or "code %d" % code)
            if code: temp_folder.remove(str(work)); return
        except Exception as ex:      # noqa: BLE001
            self.failed.emit("%s: %s" % (type(ex).__name__, ex)); temp_folder.remove(str(work)); return
        import realtime_player
        realtime_player._gl_queue().put(lambda: self._draw_all(evsc, data, lines, work, halt))

    def _scene_of(self, s, evsc, data, key, lines, made):
        """Scene and time in which the line is shown. Scripts with a choice have several courses: the first one in which the line occurs."""
        import script_vm as V
        if "ways" not in made:
            d, _, _, p = s.parse(str(evsc)); made["ways"] = [w for w, _ in V.varianten(d, lambda v: s.S(d, p, v))] if V.hat_vm(d) else [None]; made["times"] = {}
        for i, way in enumerate(made["ways"]):
            if i not in made["times"]:
                sc = s.Scene(str(evsc), "ab_997_black", pruefen=False, wahl=way); run = s.skript_ablauf(str(evsc), way); done = set(run[0]) if run is not None else None; times = {}
                todo = [l for l in lines if done is None or l["rec"] in done]; plain = lambda t: t.replace("<name></name>", "the captain")
                it = iter([l for l in todo if l["kind"] == "line"]); l = next(it, None)
                for e in sc.ev:
                    if e["k"] == "text":
                        while l is not None and plain(l["text"]) != e["text"]: l = next(it, None)
                        if l is None: break
                        times[l["key"]] = max(e["t"], e["t"] + e["dur"] - 1.0 / 60); l = next(it, None)
                menus = [e for e in sc.ev if e["k"] == "branch"]; recs = list(dict.fromkeys(l["rec"] for l in todo if l["kind"] == "choice"))
                for e, r in zip(menus, recs):
                    for l in todo:
                        if l["rec"] == r: times[l["key"]] = e["t"]
                import text_window
                box = _Box(text_window.TextWindow(sc.ev, s.CHAR_FRAMES, s.UPDATE_FPS, self.player)); sc._text_window = box; made["times"][i] = (sc, box, times)
            sc, box, times = made["times"][i]
            if key in times: return sc, box, times[key]
        return None

    def _draw_all(self, evsc, data, lines, work, halt):
        try:
            if halt.is_set(): return
            sys.path.insert(0, str(APP / "story"))
            import numpy as np
            import raster_gl as RG
            import story_render as s
            import window_gl
            way = window_gl.attach(RG); soft = way == "processor" and RG.soft is not None
            if way == "processor" and not soft: s._gl_ok[0] = False
            s.set_root(self.root); s.set_export(str(work / "Export")); s.set_res(self.resource); s.set_size(W, H); s.ensure_node(); s.P["SPR_FPS"] = 60
            import scene_files; scene_files.still_pictures_only(s)
            os.environ["LEGECLO_SCRIPT_JP"] = "0"; made = {}; kinds = {l["key"]: l["kind"] for l in lines}; ready = OrderedDict(); self.prepared.emit()

            def draw(key, name, text):
                if "why" in made: raise made["why"]      # the scene itself cannot be drawn: not tried again for every line
                try: q = self._scene_of(s, evsc, data, key, lines, made)
                except Exception as ex: made["why"] = ex; self.line.emit(traceback.format_exc()); raise      # noqa: BLE001
                if q is None: raise ValueError("line %s is not reached in the script" % key)
                sc, box, t = q; box.name = name.replace("<name></name>", "the captain"); box.text = text.replace("<name></name>", "the captain"); box.on = kinds.get(key) != "choice"; sc._ruhe = (None, None); sc._direct = soft; b = s.Scene.frame8(sc, t)
                if b is None and s._gl_ok[0]: b = s.Scene.cpu_picture(sc, RG.get_comp(W, H), t); b = b if soft else b.finish()
                if b is None: b = np.clip(s.Scene.frame(sc, t)[0] * 255, 0, 255).astype(np.uint8).tobytes()
                elif soft: full = np.empty((H, W, 4), np.uint8); RG.get_comp(W, H).picture(full, True); return QImage(full.data, W, H, W * 4, QImage.Format_RGB32).copy()
                elif hasattr(b, "holen"): b = b.holen()
                return QImage(b, W, H, W * 3, QImage.Format_RGB888).copy()
            while not halt.is_set():
                with self._cond:
                    while not halt.is_set() and self._wish is None and not any(a not in ready for a in self._ahead): self._cond.wait(0.5)
                    if halt.is_set(): break
                    wish, self._wish = self._wish, None; job = wish[1:] if wish else next(a for a in self._ahead if a not in ready)
                try:
                    if job not in ready: ready[job] = draw(*job)
                    ready.move_to_end(job)
                    while len(ready) > 24: ready.popitem(last=False)
                    if wish: self.picture.emit(wish[0], ready[job])
                except Exception as ex:      # noqa: BLE001  (translating goes on without the picture)
                    ready[job] = QImage()
                    if ex is not made.get("why"): self.line.emit(traceback.format_exc())
                    if wish: self.picture.emit(wish[0], QImage()); self.failed.emit("%s: %s" % (type(ex).__name__, ex))
            RG.release_textures() if RG._ctx is not None or RG.soft is not None else None
        except Exception as ex:      # noqa: BLE001
            self.line.emit(traceback.format_exc()); self.failed.emit("%s: %s" % (type(ex).__name__, ex))
        finally:
            for sc, _, _ in locals().get("made", {}).get("times", {}).values():      # Windows does not delete the work folder while a film of it is open
                try: sc.vorausschauen_ende()
                except Exception: pass  # noqa: BLE001
            window_gl_release(); temp_folder.remove(str(work))


def window_gl_release():
    import window_gl
    window_gl.release()
