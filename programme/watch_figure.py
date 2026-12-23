"""Watch app: the character's standing Spine model, animated like on the game's character page.

Game data only: standing files resource/characters/<id>/avatar/standing/ (converted with game_extract into programme/watch_cache/figures),
decoration pattern 1 (AdvPattern01 = standard, FacialExpressionDataAsset), animation = face pattern 0 / face type 1
(AnimationAvatar: FacePatternIndexDefault = 0, faceType_Min = 1). While a voice plays, its FaceType (CharacterVoice.csv) is shown.
Poses come from the same Spine pose server as the scenes (story_render.pose_daten); drawing uses its own copy of raster_gl
(own OpenGL context in the preview thread, so it never shares the context of the real-time player).
"""
__version__ = "0.1.3"
import importlib.util
import os
import sys
import threading
import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP / "story"))
FIGURE_CACHE = APP / "watch_cache" / "figures"
FPS = 60.0
PART = 60      # poses per request: the figure appears after the first part, the rest follows in the background


def split_premultiplied(u8):
    """RGBA picture (additive effects make RGB brighter than alpha) -> (base, glow) for Qt: base = valid premultiplied picture drawn normally,
    glow = the light above alpha, added on top (CompositionMode_Plus). Drawn as one picture, Qt overflows: Furfur's orange flame turned blue."""
    a = u8[..., 3:4]; base = u8.copy(); base[..., :3] = np.minimum(u8[..., :3], a)
    glow = u8 - base; glow[..., 3] = 0
    return base, (glow if glow.any() else None)


def _find_model(cid):
    """Like story_render.find_char, but in the preview cache (story_render's export folder belongs to the scene being prepared)."""
    sub = "%09d" % cid
    d = FIGURE_CACHE / "Spine" / "characters" / sub / "avatar" / "standing" / "export"
    atl = sorted(d.glob("st_*.atlas")) if d.exists() else []
    if not atl and d.exists():
        atl = sorted(q for q in d.glob("*.atlas") if not q.name.startswith("sd_"))
    if not atl:
        return None
    stem = atl[0].stem
    tex = next(iter((FIGURE_CACHE / "Bild" / "characters" / sub / "avatar" / "standing" / "export").glob("*/" + stem + ".png")), None)
    return dict(dir=str(d), stem=stem, tex=str(tex)) if tex else None


def _gl():
    spec = importlib.util.spec_from_file_location("raster_gl_preview", str(APP / "story" / "raster_gl.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


class Figure(QObject):
    """Worker thread: show(stand_id) loads + animates; frames arrive via frame_ready(stand_id, (base, glow) QImages or None). face(n) switches the face type, 0 = default."""
    frame_ready = Signal(object, object)      # stand_id the picture belongs to, (base, glow) or None
    message = Signal(str)

    def __init__(self, project, resource, w, h):
        super().__init__()
        self.project, self.resource, self.w, self.h = str(project), str(resource or ""), int(w), int(h); self._size = (self.w, self.h)
        self._target = None; self._face = 1; self._paused = False; self._stopped = False
        self._ev = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def show(self, stand_id):
        self._target = stand_id; self._face = 1; self._ev.set()

    def face(self, face):
        self._face = int(face) if str(face).isdigit() and 1 <= int(face) <= 13 else 1; self._ev.set()

    def resize(self, w, h):
        """Size in screen points: drawn exactly as large as shown, so that the window need not scale every picture."""
        self._size = (max(16, int(w)), max(16, int(h)))

    def pause(self, on):
        self._paused = bool(on); self._ev.set()

    def stop(self):
        self._stopped = True; self._ev.set()

    # ---- worker ----
    def _drop(self, sid):
        """Give up a figure that cannot be shown - unless another one has been chosen in the meantime."""
        if self._target == sid:
            self._target = None

    def _prepare(self, cid):
        """Standing files converted into the cache (once per character). Returns story_render.find_char dict or None."""
        import game_extract as g
        c = _find_model(cid)
        if c:
            return c
        src = Path(self.resource) / "characters" / ("%09d" % cid) / "avatar" / "standing"
        if not src.is_dir():
            self.message.emit("Standing model missing in resource: %s" % src); return None
        for p in src.rglob("*"):
            if p.is_file():
                g.process(str(p), self.resource, str(FIGURE_CACHE), 0, None, str(Path(self.resource) / "fileInfo"))
        return _find_model(cid)

    def _run(self):
        import cv2
        import story_render as s
        clock = time.perf_counter; gl = None; view = None; cur = None; poses = {}; tex = None; t0 = clock(); scale = None
        while not self._stopped:
            if self._paused or cur is None and self._target is None:
                self._ev.wait(0.2); self._ev.clear(); continue
            if self._target != (cur or {}).get("id"):
                sid = self._target; poses = {}; cur = None; scale = None
                if gl is not None:
                    gl.release_textures()      # texture of the figure before
                try:
                    cid = int(str(sid)[3:]) if str(sid).lower().startswith("std") else int(sid)
                    s.set_root(self.project); s.set_res(self.resource); s.ensure_node()      # same project folder as the scenes (FacialExpressionDataAsset path)
                    c = self._prepare(cid)
                    if not c:
                        self.frame_ready.emit(sid, None); self._drop(sid); continue
                    o = s.Scene.__new__(s.Scene); o.chars = {}
                    hide = o.hidden_slots(cid, 1); show = o.shown_attachments(cid, 1)
                    names = s.anim_names(c["dir"], c["stem"]); pat = s.face_gruppen(names); durations = s.anim_dauern(c["dir"], c["stem"])
                    tex = cv2.cvtColor(cv2.imread(c["tex"], cv2.IMREAD_UNCHANGED), cv2.COLOR_BGRA2RGBA)
                    cur = dict(id=sid, c=c, hide=hide, show=show, names=names, pat=pat, durations=durations)
                except Exception as ex:      # noqa: BLE001
                    self.message.emit("%s: %s" % (sid, ex)); self.frame_ready.emit(sid, None); self._drop(sid); continue
            face = self._face
            pat = cur["pat"]
            anim = (pat[0][face - 1] if pat and pat[0][face - 1] else None) or (pat[0][0] if pat and pat[0][0] else cur["names"][0])
            if anim not in poses:
                d = cur["durations"].get(anim, 0.0) or 1.0; n = max(1, int(round(d * FPS))); ps = [None] * n; me = cur

                def part(i, ps=ps, n=n, anim=anim, c=cur):
                    env = dict(os.environ, STORY_HIDE=",".join(c["hide"]), STORY_SHOW=",".join(c["show"])); j = range(i, min(n, i + PART))
                    for k, p in zip(j, s.pose_daten([c["c"]["dir"], c["c"]["stem"], anim, ",".join("%.5f" % (x / FPS) for x in j)], env)): ps[k] = p

                def rest(ps=ps, n=n, me=me):
                    for i in range(PART, n, PART):
                        if self._stopped or cur is not me: return
                        try: part(i)
                        except Exception as ex: self.message.emit("%s: %s" % (me["id"], ex)); return      # noqa: BLE001  (the finished part keeps playing)
                try:
                    part(0); poses[anim] = ps
                except Exception as ex:      # noqa: BLE001
                    self.message.emit("%s: %s" % (cur["id"], ex)); self._drop(cur["id"]); cur = None; continue
                if n > PART: threading.Thread(target=rest, daemon=True).start()
                t0 = clock()
            ps = poses[anim]
            if self._size != (self.w, self.h):
                self.w, self.h = self._size; scale = None
                if view is not None: view.release(); view = None
            if scale is None:      # fit the first pose of the default animation into the area (same scale for every frame and face)
                v = np.concatenate([np.asarray(e["verts"], np.float32).reshape(-1, 2) for e in ps[0]["draw"]])
                bw, bh = float(v[:, 0].max() - v[:, 0].min()), float(v[:, 1].max() - v[:, 1].min())
                scale = min(self.w * 0.98 / max(bw, 1.0), self.h * 0.98 / max(bh, 1.0))
                ox = self.w / 2.0 - (v[:, 0].max() + v[:, 0].min()) / 2.0 * scale; oy = self.h * 0.99 - v[:, 1].max() * scale
                cur["ox"], cur["oy"] = ox, oy
            no = int((clock() - t0) * FPS + 1e-6); fi = no % len(ps)
            if ps[fi] is None:      # not calculated yet: the last finished pose stays a moment
                time.sleep(0.004); continue
            try:
                if gl is None: gl = _gl()
                if view is None:
                    if gl.soft is None:
                        try: gl._init()
                        except Exception:      # noqa: BLE001  (no OpenGL)
                            if not gl.use_processor(): raise
                    if gl.soft is None and (os.environ.get("LEGECLO_DRAW") == "processor" or os.environ.get("LEGECLO_DRAW") != "opengl" and gl.software()): gl.use_processor()
                    view = (gl.soft or gl).Preview(self.w, self.h)
                pics = view.draw(ps[fi], tex, scale, cur["ox"], cur["oy"])
            except Exception:      # noqa: BLE001  (no OpenGL: CPU raster, same result)
                import raster
                im = raster.draw(s._uv_auf_atlasseite((ps[fi], tex))[0], tex, self.h, self.w, scale, cur["ox"], cur["oy"])      # atlas page size differs from the texture (Yato, Hades ...): same correction as in scenes
                pics = split_premultiplied(np.ascontiguousarray((np.clip(im[..., [2, 1, 0, 3]], 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)))
            q = lambda b: None if b is None else QImage(b if isinstance(b, bytes) else b.tobytes(), self.w, self.h, self.w * 4, QImage.Format_ARGB32_Premultiplied).copy()
            self.frame_ready.emit(cur["id"], tuple(q(b) for b in pics))
            nxt = t0 + (no + 1) / FPS      # short sleeps: waiting for an event is only exact to 16 ms on Windows, too coarse for 60 pictures per second
            while not self._ev.is_set() and clock() < nxt: time.sleep(min(0.004, max(0.0005, nxt - clock())))
            self._ev.clear()
