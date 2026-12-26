#!/usr/bin/env python3
"""Which way of drawing is right for this computer? Found out once by drawing, not assumed from a name (called by window_gl.attach).
A test picture made of invented shapes (figures, additive effect, camera zoom, fades - no game data) is drawn by the graphics card and by the processor (raster_soft). Both must show the same.
  - picture of the graphics card wrong (old or damaged driver)      -> the processor draws
  - graphics card too slow for 60 pictures per second and the processor clearly faster (old or built-in graphics) -> the processor draws
  - otherwise                                                                -> the graphics card draws
The picture on the screen is the same in all cases. The result is kept in Logs/drawing_check.json until graphics card, driver or processor change. LEGECLO_DRAW=opengl or processor skips the check."""
__version__ = "0.1.2"
import json
import os
import time
from pathlib import Path

import numpy as np

W, H = 1920, 1080
LIMIT = 13.0      # ms: below this the graphics card is fast enough (16.7 ms per picture, the rest is for text box, window and Windows itself)
CLEARLY = 0.7      # the processor must need less than this share of the graphics card's time: it also has sound and poses to do


def _figure(cx, cy, w, h, layers, blend, col):
    """A bent sheet of small triangles, as the parts of a Spine figure are."""
    n = 14; draw = []
    for k in range(layers):
        u, v = np.meshgrid(np.linspace(0, 1, n), np.linspace(0, 1, n)); x = cx + (u - 0.5) * w * (1 - 0.12 * k) + 14 * np.sin(v * 5 + k); y = cy + (v - 0.5) * h * (1 - 0.12 * k) + 10 * np.cos(u * 4 + k); t = []
        for j in range(n - 1):
            for i in range(n - 1): a = j * n + i; t += [a, a + 1, a + n, a + 1, a + n + 1, a + n]
        draw.append(dict(verts=np.stack([x, y], 2).reshape(-1), uvs=np.stack([2 + u * 507, 2 + v * 507], 2).reshape(-1), tris=np.array(t, np.int32), blend=blend, col=col))
    return dict(draw=draw)


def _texture(seed):
    """Soft colours, a round edge and half transparent parts; colour already multiplied by the opacity."""
    y, x = np.mgrid[0:512, 0:512].astype(np.float32); r = np.hypot(x - 256, y - 256); a = np.clip((250 - r) / 6, 0, 1) * (0.55 + 0.45 * (np.sin(x / 60 + seed) > 0)); c = np.stack([0.5 + 0.5 * np.sin((x * (k + 1) + y * (3 - k)) / 90 + seed + k) for k in range(3)], 2)
    return np.ascontiguousarray((np.dstack([c * a[..., None], a]) * 255 + 0.5).astype(np.uint8))


def _things():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32); bg = np.stack([(0.5 + 0.5 * np.sin(x / (150 + 40 * k) + y / 210 + k)) * 255 for k in range(3)], 2).astype(np.uint8)
    figs = [(_figure(cx, 560, 760, 1040, 2, 0, (1.0, 1.0, 1.0, 1.0)), _texture(k)) for k, cx in enumerate((480, 960, 1440))]; eff = (_figure(960, 540, 2300, 1300, 3, 1, (0.4, 0.4, 0.4, 0.4)), _texture(7))
    return bg, figs, eff


def _picture(c, things):
    bg, figs, (ed, et) = things; c.begin_u8("drawing_check", bg)
    for d, t in figs: c.sprite(d, t, 1.0, 0.0, 0.0, 1.0, 0.9)
    c.sprite(ed, et, 1.0, 0.0, 0.0, 1.0, 1.0, ("effekt",)); c.clamp01(); c.zoom(1.2, 980.0, 520.0); c.cover((0.0, 0.0, 0.0), 0.1)


def same(a, b):
    """Rounding may differ, wrong places or colours may not. Wider than the camera check in story_render, so that no good card is refused (a picture 1 point out of place: mean 2.0)."""
    d = np.abs(a.astype(np.int16) - b.astype(np.int16)); p = d.max(2); return bool(d.mean() <= 1.0 and (p > 24).mean() <= 0.002), "largest difference %d levels, mean %.3f" % (int(d.max()), float(d.mean()))


def measure(RG):
    """dict(way, card, cpu, why); card / cpu = ms for the test picture."""
    import raster_soft
    things = _things(); comp = RG.get_comp(W, H); ctx = RG._ctx; card = []; tex = [t for _, t in things[1]] + [things[2][1]]
    try:
        _picture(comp, things); a = np.frombuffer(comp.finish(), np.uint8).reshape(H, W, 3).copy(); end = time.perf_counter() + 0.6
        while len(card) < 3 or len(card) < 12 and time.perf_counter() < end: q = time.perf_counter(); _picture(comp, things); ctx.finish(); card.append((time.perf_counter() - q) * 1e3)      # a card that was asleep gets time to wake up
    except Exception as ex:      # noqa: BLE001  (the card cannot even draw the test picture)
        if raster_soft.lib() is None: raise
        return dict(way="processor", card=None, cpu=None, why="the graphics card stopped during the test: %s: %s" % (type(ex).__name__, str(ex)[:120]), once=True)
    finally:
        for t in tex:
            g = RG._tex.pop(id(t), None)
            if g: g[0].release()
        g = comp.bgt.pop("drawing_check", None)
        if g is not None: g.release()
    r = dict(way="card", card=round(min(card), 2), cpu=None, why="")
    if raster_soft.lib() is None: r["why"] = "drawing core of the processor not usable here: " + raster_soft.why(); return r
    for d, _ in things[1] + [things[2]]: d.pop("_g", None); d.pop("_s", None)
    soft = raster_soft.SoftCompositor(W, H); out = np.empty((H, W, 4), np.uint8); cpu = []
    _picture(soft, things); b = soft.picture(out, False)[..., :3].copy()
    for _ in range(4): q = time.perf_counter(); _picture(soft, things); soft.picture(out, True); cpu.append((time.perf_counter() - q) * 1e3)
    raster_soft._BG.pop("drawing_check", None)
    for t in tex: raster_soft._TEX.pop(id(t), None)
    r["cpu"] = round(min(cpu), 2); ok, how = same(a, b); r["difference"] = how
    if not ok: r.update(way="processor", why="the graphics card draws the test picture wrong (%s)" % how)
    elif r["card"] > LIMIT and r["cpu"] < r["card"] * CLEARLY: r.update(way="processor", why="the processor is faster than this graphics card (test picture: %.0f ms, graphics card %.0f ms)" % (r["cpu"], r["card"]))
    return r


def processor_ms():
    """Time of the processor for the test picture (ms), where the graphics card is not asked at all; None = drawing core not usable."""
    import raster_soft
    if raster_soft.lib() is None: return None
    things = _things(); soft = raster_soft.SoftCompositor(W, H); out = np.empty((H, W, 4), np.uint8); t = []
    for _ in range(4): q = time.perf_counter(); _picture(soft, things); soft.picture(out, True); t.append((time.perf_counter() - q) * 1e3)
    raster_soft._BG.pop("drawing_check", None)
    for x in [x for _, x in things[1]] + [things[2][1]]: raster_soft._TEX.pop(id(x), None)
    return round(min(t[1:]), 2)      # the first one also prepares the pictures


def _key(RG):
    import hardware
    i = RG._ctx.info; h = hardware.detect(); return "|".join(str(x) for x in (__version__, i.get("GL_RENDERER", ""), i.get("GL_VERSION", ""), h["cpu"], h["threads"]))


def result(RG, file=None):
    """The kept result, or a new one (about half a second, only on the first start and after a change of the computer)."""
    if file is None: import paths; file = paths.INSTALL / "Logs" / "drawing_check.json"
    file = Path(file); k = _key(RG)
    try:
        d = json.loads(file.read_text(encoding="utf-8"))
        if d.get("computer") == k and d.get("way") in ("card", "processor"): return d
        if d.get("computer") == k and d.get("way") == "running":      # the program ended in the middle of the last test: a driver that takes everything down with it
            import raster_soft
            if raster_soft.lib() is not None: return dict(d, way="processor", why="the program was ended by the last test of the graphics card; delete Logs/drawing_check.json to test again")
    except (OSError, ValueError, AttributeError): pass

    def keep(d):
        try: file.parent.mkdir(exist_ok=True); file.write_text(json.dumps(d, indent=1), encoding="utf-8")
        except OSError: pass
    keep(dict(computer=k, way="running"))
    try: d = measure(RG)
    except Exception as ex: d = dict(once=True, way="card", why="check not possible: %s: %s" % (type(ex).__name__, ex), card=None, cpu=None)      # noqa: BLE001  (the check must never stop the program)
    if d.pop("once", False):      # may be different next time (memory full, driver just being updated): test again then
        try: file.unlink(missing_ok=True)
        except OSError: pass
        return d
    d["computer"] = k; keep(d)
    return d


def line(d):
    f = lambda x: "-" if x is None else "%.1f ms" % x
    return "Drawing check: graphics card %s, processor %s%s -> %s%s" % (f(d.get("card")), f(d.get("cpu")), ", " + d["difference"] if d.get("difference") else "", "graphics card" if d["way"] == "card" else "processor", " (%s)" % d["why"] if d.get("why") else "")
