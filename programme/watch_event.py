"""Watch app: moving picture of an event on the page Reprint Events, put together like the game does it (ReEventIndexPageBehaviour.UpdateBackground, 0x2aa5ad0).

- Event with PrefabPath (Event.csv): the event's own illustration background/prefabs/<PrefabPath>.prefab (pictures, Spine figures, particles), moved to the side by backPrefabPadding (-250 units).
- Otherwise: background/prefabs/<BgResourceId>.prefab, and in front of it the standing model of CharacterId, its bone center_face at a fixed point with a fixed scale (watch_figure.EVENT).
Everything comes from the game files; what cannot be read is reported and not replaced by a guess. Drawing: own copy of raster_gl (or the processor), like watch_figure.
"""
__version__ = "0.1.0"
import cv2
import numpy as np
from PySide6.QtGui import QImage

import watch_figure as wf

PAGE = (1280.0, 720.0)      # canvas of the page = root size of the prefabs there
PREFAB_X = -250.0           # ReEventIndexPageBehaviour.backPrefabPadding


class EventPicture(wf.Worker):
    """show(dict(id, bg, chara, prefab)); pictures arrive by frame_ready(id, (QImage, None)). The picture is the whole page (16:9)."""

    def _load(self, e):
        import event_prefab as EP
        import story_render as s
        s.set_root(self.project); s.set_res(self.resource); s.ensure_node()
        o = s.Scene.__new__(s.Scene); o.chars = {}; o.cache = {}; o._voraus = {}; o._vorausladen = True; o.pose_fps = wf.FPS; o.name = "event_" + str(e["id"])
        cur = dict(id=e["id"], scene=o, prefab=None, model=None, moving=True)

        def prefab(name):
            p = EP.EventPrefab(self.resource, name.lower(), wf.FIGURE_CACHE / "event_prefab", PAGE)
            for x in p.left_out: self.message.emit("Event picture %s: shown without one effect that is not implemented yet: %s" % (name, x))
            for l in p.layers:
                if l["kind"] == "spine" and l["anim"] not in s.anim_names(l["dir"], l["stem"]): l["anim"] = ""      # as in the scenes (story_render.event_prefab)
            return p
        if e.get("prefab"):
            cur["prefab"] = prefab(e["prefab"]); return self._moving(cur)
        if e.get("bg"): cur["prefab"] = prefab(e["bg"])
        if e.get("chara"):
            cid = int(e["chara"][2:]); c = self._prepare(cid)
            if c:
                m = wf.model(s, o, c, cid); m["anim"] = wf.animation(m, 1); cur["model"] = m
        return self._moving(cur)

    @staticmethod
    def _moving(cur):
        """A picture without anything that moves is only drawn now and then (other size of the window)."""
        p = cur["prefab"]; cur["moving"] = bool(cur["model"]) or bool(p and any(l["kind"] != "image" or l["flow"] or l["moved"] for l in p.layers)); return cur

    def _draw(self, cur, t, W, H):
        o, p, m, gl = cur["scene"], cur["prefab"], cur["model"], self._surface()
        if gl.soft is None: comp = gl.get_comp(W, H)
        else:      # own drawing surface, the shared one belongs to the player
            if getattr(self, "comp", None) is None or (self.comp.W, self.comp.H) != (W, H): self.comp = gl.soft.SoftCompositor(W, H)
            comp = self.comp
        if p is None: comp.begin_u8(None, np.zeros((H, W, 3), np.uint8))
        else:
            for l in o._prefab_layers(dict(name=p.name, t=0.0), t, W, H, p):
                if l[0] == "base": comp.begin_u8("base:%s:%d:%d" % (p.name, W, H) if l[2] else None, l[1])
                elif l[0] == "picture": comp.overlay_pm(l[1], l[2] and "%s:%d:%d" % (l[2], W, H))
                elif l[0] == "shader": l[1].shader_draw(l[2], l[3], comp)
                else: comp.sprite(l[1], l[2], l[3], l[4], l[5], 1.0, 1.0)
                if l[0] != "base": comp.clamp01()
        if m:
            d = o._pose_at(m["c"], m["id"], m["anim"], 0, t, m["hide"], m["show"]); sc, ox, oy = wf.place(d, wf.EVENT, W / PAGE[0])
            comp.sprite(d, m["tex"], sc, ox, oy, 1.0, 1.0)
        o.trim_poses()
        if gl.soft is not None: b = comp.picture(np.empty((H, W, 4), np.uint8), True)
        else: b = cv2.cvtColor(np.frombuffer(comp.finish(), np.uint8).reshape(H, W, 3), cv2.COLOR_RGB2BGRA)
        return QImage(b.data, W, H, W * 4, QImage.Format_RGB32).copy(), None

    def _release(self, cur):
        import ui_shader_gl
        for l in cur["prefab"].layers if cur["prefab"] else ():
            if l["kind"] == "shader": ui_shader_gl.forget(l["pf"])
        if self.gl is not None: self.gl.release_textures()
