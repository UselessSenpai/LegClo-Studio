"""Film pictures enlarged by the graphics card (raster_gl.begin_film) against the enlarging by the processor (Scene._cover8): at most 1 of 255 levels apart. Any OpenGL 3.3, also a software one; without it left out."""
import os
import sys
import time

import common
import numpy as np


def main():
    import raster_gl as G
    try: G._init()
    except Exception as ex: print("  left out, no OpenGL 3.3 here: %s" % str(ex)[:120]); return
    s = common.engine(); import cv2; rnd = np.random.RandomState(0); worst = 0
    for W, H in ((1920, 1080), (1600, 900), (1280, 720), (2560, 1440)):
        s.set_size(W, H); c = G.get_comp(W, H)
        for w, h in ((1334, 750), (1280, 720), (1136, 640), (960, 640), (1000, 500), (1919, 1079), (641, 361), (W, H)):
            if w > W or h > H: continue
            for im in (rnd.randint(0, 256, (h, w, 3), np.uint8), cv2.GaussianBlur(rnd.randint(0, 256, (h, w, 3), np.uint8), (0, 0), 4)):
                c.begin_film(im); a = np.frombuffer(c.finish(), np.uint8).reshape(H, W, 3).astype(np.int16); d = np.abs(a - s.Scene._cover8(im)); worst = max(worst, d.max()); assert G._ctx.error == "GL_NO_ERROR" and d.max() <= 1, "%dx%d in %dx%d: %d levels at %s" % (w, h, W, H, d.max(), np.argwhere(d == d.max())[0])
    # the whole way (Scene.frame8) with film thread, fades and loops: enlarged by the card and by the processor
    s.set_size(1920, 1080); film = common.WORK / "film_card.mp4"; S = s.Scene
    if not film.exists(): v = cv2.VideoWriter(str(film), cv2.VideoWriter_fourcc(*"mp4v"), 60, (1334, 750)); b = cv2.GaussianBlur(rnd.randint(0, 255, (900, 1500, 3), np.uint8), (0, 0), 3); [v.write(np.ascontiguousarray(b[i:i + 750, i:i + 1334])) for i in range(110)]; v.release()
    zero = np.zeros((1080, 1920, 3), np.float32); S.bg = lambda o, n: zero; S.still8 = lambda o, n: np.zeros((1080, 1920, 3), np.uint8); s.movie_timing = lambda n: (60., 100); S.movie_path = lambda o, n: str(film); S.char = lambda o, i: dict(dir="", stem="x", names=["a"] * 60, pat=[], tex_img=np.zeros((1, 1, 4), np.uint8), tex="")
    def scene(): p = common.script("cs_asaka_ushio_02"); sc = S.__new__(S); sc.name = "x"; sc.bg0 = "ab_997_black"; sc.wahl = None; sc.ev, sc.total = s.compile_script(p, lengths=False); sc.chars = {}; sc.cache = {}; sc.bgc = {}; sc._voraus = {}; sc._stapel_ab = {}; sc.battle = False; sc.kg = None; sc._direct = True; return sc
    out = {}; ms = {}
    for way in ("0", "1"):
        os.environ["LEGECLO_FILM_CARD"] = way; sc = scene(); sc.gpu_vorwaermen(); c = G.get_comp(1920, 1080); time.sleep(.2); l = []; e = [e["t"] for e in sc.ev if e["k"] == "movie"]; a = time.process_time(); n = 0
        for t0 in (e[0] - .05, e[0] + 1.6, e[1] - .1, e[2] + 7):
            for i in range(24): assert S.frame8(sc, t0 + i / 60) is not None, sc._gl_nein; l.append(np.frombuffer(c.finish(), np.uint8).copy()); n += 1
        ms[way] = (time.process_time() - a) * 1000 / n; out[way] = l; kinds = {type(m["last8"]).__name__ for k, m in sc.bgc.items() if str(k).startswith("mv:") and m["last8"] is not None}; assert kinds == ({"FilmBild"} if way == "1" else {"ndarray"}), kinds
    d = max(int(np.abs(x.astype(np.int16) - y).max()) for x, y in zip(out["0"], out["1"])); assert d <= 1 and any(x.any() for x in out["1"]), d; print("  %d pictures of a scene: at most %d level(s) apart" % (len(out["0"]), d))
    print("  largest difference %d level(s) with %s" % (worst, G._ctx.info["GL_RENDERER"]))


if __name__ == "__main__": main(); os._exit(0)
