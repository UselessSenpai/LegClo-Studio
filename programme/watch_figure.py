"""Watch app: the character's standing Spine model, animated like on the game's character page.

Game data only: standing files resource/characters/<id>/avatar/standing/ (converted with game_extract into programme/watch_cache/figures),
decoration pattern 1 (AdvPattern01 = standard, FacialExpressionDataAsset), animation = face pattern 0 / face type 1
(AnimationAvatar: FacePatternIndexDefault = 0, faceType_Min = 1). While a voice plays, its FaceType (CharacterVoice.csv) is shown.
Poses come from the same Spine pose server as the scenes (story_render.pose_daten); drawing uses its own copy of raster_gl
(own OpenGL context in the preview thread, so it never shares the context of the real-time player).
"""
__version__ = "0.2.0"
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


UNIT = 0.72        # canvas units per point of a skeleton: 0.01 (scale of every SkeletonDataAsset) x 72. AlterRenderTextureController.SetRenderTextureSize (0x2ab21c8): orthographic size = height / 720 x 5,
                   # so the camera shows 72 points per unit at every size, and the pages show the 1920 x 1080 texture as 1920 x 1080 canvas units (RawImage)
# bone placed in the middle of the texture (ChangeStartPoint 0, CharacterPivotEnum.Center), scale of the RawImage, place of its middle on the page (1280 x 720, y down)
EVENT = ("center_face", 1.35, 460.0, 198.0)       # ReEventIndexPage: RawImage 2880 x 1620 at (-200, 180) below an anchor with scale 0.9
CHARACTER = ("center_mypage", 1.0)                # CharacterPageBase: RawImage 1920 x 1080, middle of the space beside the list (CharacterGroup x = -290 with the panel open)


def place(d, spec, k):
    """(scale, x, y) for drawing pose d so that the bone lies at the point of the page; k = screen points per canvas unit. The same for every character, like in the game."""
    bone, f, x, y = spec; bx, by = d["bones"][bone]; sc = UNIT * f * k
    return sc, x * k - bx * sc, y * k - by * sc


def bounds(d, sc, ox, oy, W, H):
    """Part of the page a pose covers (points of the screen, cut at its edges): x0, y0, x1, y1."""
    if "_bounds" not in d:
        v = np.concatenate([np.asarray(e["verts"], np.float32).reshape(-1, 2) for e in d["draw"]] or [np.zeros((1, 2), np.float32)]); d["_bounds"] = tuple(v.min(0)) + tuple(v.max(0))
    a, b, c, e = d["_bounds"]
    return max(0, int(a * sc + ox) - 2), max(0, int(b * sc + oy) - 2), min(W, int(c * sc + ox) + 3), min(H, int(e * sc + oy) + 3)


def model(s, o, c, cid):
    """Everything needed to calculate the poses of a standing model (decoration pattern 1 = standard)."""
    import cv2
    names = s.anim_names(c["dir"], c["stem"])
    if not names: raise RuntimeError("no animation in the standing model (%s)" % c["stem"])
    return dict(id=cid, c=c, hide=o.hidden_slots(cid, 1), show=o.shown_attachments(cid, 1), names=names, pat=s.face_gruppen(names), durations=s.anim_dauern(c["dir"], c["stem"]),
                tex=cv2.cvtColor(cv2.imread(c["tex"], cv2.IMREAD_UNCHANGED), cv2.COLOR_BGRA2RGBA))


def animation(m, face):
    """Animation of a face type (1 = default), pattern 0."""
    pat = m["pat"]; return (pat[0][face - 1] if pat and pat[0][face - 1] else None) or (pat[0][0] if pat and pat[0][0] else m["names"][0])


class Worker(QObject):
    """Drawing thread of a preview: show(what) loads, pictures arrive by frame_ready(id of what is shown, (picture, glow or None) or None)."""
    frame_ready = Signal(object, object)
    message = Signal(str)

    def __init__(self, project, resource, w, h, spec=None):
        super().__init__()
        self.project, self.resource, self.w, self.h = str(project), str(resource or ""), int(w), int(h); self._size = (self.w, self.h); self.spec = spec; self.gl = None
        self._target = None; self._face = 1; self._paused = False; self._stopped = False
        self._ev = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def show(self, what):
        self._target = what; self._face = 1; self._ev.set()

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
        """Give up what cannot be shown - unless another one has been chosen in the meantime."""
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

    def _surface(self):
        """Own copy of the drawing module for this thread: graphics card, or the processor if there is none or it is only imitated."""
        gl = self.gl
        if gl is None: gl = self.gl = _gl()
        if gl.soft is None:
            try: gl._init()
            except Exception:      # noqa: BLE001  (no OpenGL)
                if not gl.use_processor(): raise
        if gl.soft is None and (os.environ.get("LEGECLO_DRAW") == "processor" or os.environ.get("LEGECLO_DRAW") != "opengl" and gl.software()): gl.use_processor()
        return gl

    def _wait(self, until):
        while not self._ev.is_set() and time.perf_counter() < until: time.sleep(min(0.004, max(0.0005, until - time.perf_counter())))      # short sleeps: waiting for an event is only exact to 16 ms on Windows
        self._ev.clear()

    def _run(self):
        """Loop of the event pictures (Figure has its own, because its pictures are transparent and it changes faces)."""
        cur = None; key = None; t0 = 0.0; clock = time.perf_counter
        while not self._stopped:
            if self._paused or self._target is None and cur is None:
                self._ev.wait(0.2); self._ev.clear(); continue
            e = self._target
            if e is not None and e["id"] != key:
                if cur is not None: self._release(cur)
                key = e["id"]; cur = None
                try: cur = self._load(e); t0 = clock()
                except Exception as ex:      # noqa: BLE001
                    self.message.emit("Event picture %s: %s" % (key, ex)); self.frame_ready.emit(key, None)
            if cur is None:
                self._ev.wait(0.2); self._ev.clear(); continue
            self.w, self.h = self._size; t = clock() - t0; no = int(t * FPS + 1e-6)
            try: pic = self._draw(cur, no / FPS, self.w, self.h)
            except Exception as ex:      # noqa: BLE001
                self.message.emit("Event picture %s: %s" % (key, ex)); self.frame_ready.emit(key, None); cur = None; continue
            if self._target is e: self.frame_ready.emit(key, pic)
            self._wait(t0 + (max(no, int((clock() - t0) * FPS)) + 1) / FPS if cur["moving"] else clock() + 0.25)

    def _release(self, cur): pass


class Figure(Worker):
    """The character's standing model on a transparent ground: show(stand id); face(n) switches the face type, 0 = default. Pictures: (base, glow) QImages."""

    def _run(self):
        import story_render as s
        clock = time.perf_counter; gl = None; view = None; cur = None; poses = {}; tex = None; t0 = clock(); scale = None; box = None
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
                    cur = dict(model(s, o, c, cid), id=sid); tex = cur["tex"]
                except Exception as ex:      # noqa: BLE001
                    self.message.emit("%s: %s" % (sid, ex)); self.frame_ready.emit(sid, None); self._drop(sid); continue
            face = self._face
            anim = animation(cur, face)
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
            if scale is None:
                scale, cur["ox"], cur["oy"] = place(ps[0], self.spec, self.w / 1280.0); box = None
            no = int((clock() - t0) * FPS + 1e-6); fi = no % len(ps)
            if ps[fi] is None:      # not calculated yet: the last finished pose stays a moment
                time.sleep(0.004); continue
            try:
                x0, y0, x1, y1 = bounds(ps[fi], scale, cur["ox"], cur["oy"], self.w, self.h)
                if box is None or x0 < box[0] or y0 < box[1] or x1 > box[2] or y1 > box[3]:      # only the part the figure needs; grows when it moves out of it
                    if box: x0, y0, x1, y1 = min(x0, box[0]), min(y0, box[1]), max(x1, box[2]), max(y1, box[3])
                    x0, y0 = min(x0 // 48 * 48, self.w - 48), min(y0 // 48 * 48, self.h - 48); box = (x0, y0, min(self.w, max(-(-x1 // 48) * 48, x0 + 48)), min(self.h, max(-(-y1 // 48) * 48, y0 + 48)))
                    if view is not None: view.release()
                    view = None
                bw, bh = box[2] - box[0], box[3] - box[1]
                if view is None: gl = self._surface(); view = (gl.soft or gl).Preview(bw, bh)
                pics = view.draw(ps[fi], tex, scale, cur["ox"] - box[0], cur["oy"] - box[1])
            except Exception:      # noqa: BLE001  (no OpenGL: CPU raster, same result)
                import raster
                box = (0, 0, self.w, self.h); bw, bh = self.w, self.h; im = raster.draw(s._uv_auf_atlasseite((ps[fi], tex))[0], tex, self.h, self.w, scale, cur["ox"], cur["oy"])      # atlas page size differs from the texture (Yato, Hades ...): same correction as in scenes
                pics = split_premultiplied(np.ascontiguousarray((np.clip(im[..., [2, 1, 0, 3]], 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)))
            q = lambda b: None if b is None else QImage(b if isinstance(b, bytes) else b.tobytes(), bw, bh, bw * 4, QImage.Format_ARGB32_Premultiplied).copy()
            self.frame_ready.emit(cur["id"], tuple(q(b) for b in pics) + ((box[0], box[1], self.w, self.h),))
            self._wait(t0 + (no + 1) / FPS)
