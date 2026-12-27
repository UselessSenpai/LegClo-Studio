"""Drawing by the graphics card (raster_gl) against the drawing by the processor (raster_soft): the same orders have to give nearly the same picture. Uses whatever OpenGL 3.3 there is, also a software one; without any it is left out."""
import sys

import common
import numpy as np

W, H = 1280, 720


def main():
    import raster_gl as G
    try: G._init()
    except Exception as ex: print("  left out, no OpenGL 3.3 here: %s" % str(ex)[:120]); return
    RS = common.core(); s = common.engine(); import cv2
    import event_particles as EVP
    rnd = np.random.RandomState(0); y, x = np.mgrid[0:1024, 0:1024]; tex = np.dstack([127 + 120 * np.sin(x / (9. + 3 * c) + y / (13. + c)) for c in range(3)] + [np.where((x // 200 + y // 200) % 4 == 0, 128., 255.)]); tex = np.ascontiguousarray(tex.astype(np.uint8)); poses = s.pose_daten([common.figure(40, 60, 25), "c", "idle", "0.1,0.6"]); [p.update(pw=1024, ph=1024) for p in poses]
    for p in poses: p.pop("_g", None); p.pop("_v", None); [e.update(uvs=np.asarray(e["uvs"]) / 2) for e in p["draw"]]
    bg = cv2.GaussianBlur(rnd.randint(0, 255, (H, W, 3), np.uint8), (0, 0), 3); film = cv2.GaussianBlur(rnd.randint(0, 255, (H, W, 3), np.uint8), (0, 0), 5); light = np.zeros((H, W, 4), np.float32); light[200:400, 300:700, :3] = 1.4; dot = np.zeros((32, 32, 4), np.uint8); dot[..., :3] = 255; dot[..., 3] = np.clip(255 - 16 * np.hypot(*np.mgrid[-15.5:16.5, -15.5:16.5]), 0, 255); mip = [dot, dot[::2, ::2].copy()]
    par = np.zeros((60, 23)); level = np.arange(60) % 2
    for i in range(60):
        cx, cy, r, n = rnd.uniform(0, W), rnd.uniform(0, H), 20 + i, mip[level[i]].shape[0]; par[i, :6] = max(0, int(cy - r)), min(H, int(cy + r) + 1), max(0, int(cx - r)), min(W, int(cx + r) + 1), n, n; uv = np.array([[.5 / r, 0, (r - cx + .5) / (2 * r)], [0, .5 / r, (r - cy + .5) / (2 * r)]]); m = uv * n; m[:, 2] -= .5; par[i, 6:12] = m.reshape(-1); par[i, 12:18] = uv.reshape(-1); par[i, 18:22] = .7 / 255, .8 / 255, 1 / 255, .8 / 255; par[i, 22] = i % 3 == 0
    todo = EVP.Todo(par, [mip[j] for j in level], {id(t): (mip, j) for j, t in enumerate(mip)}); card, cpu = G.Compositor(W, H), RS.SoftCompositor(W, H)
    def fig(k, i=0, px=.5, extra=None, a=1., t=1.): k.sprite(poses[i], tex, .7, W * px, 660., a, t, extra)
    cases = {"background": lambda k: None, "film": lambda k: k.begin_u8(None, film), "same film picture again": lambda k: k.begin_u8(None, film), "figure": fig, "2 figures": lambda k: (fig(k, 0, .3), fig(k, 1, .7, None, .6, .8)), "effect": lambda k: (fig(k, 1, .5, ("effekt",)), k.clamp01()), "effect below a cover": lambda k: (fig(k, 1, .5, ("effekt",)), k.clamp01(), k.cover((0., 0., 0.), .4)), "light, then zoom": lambda k: (k.overlay_pm(light), k.clamp01(), k.zoom(1.3, W / 2., H / 2.)), "light, then a figure": lambda k: (k.overlay_pm(light), k.clamp01(), k.clamp01(), fig(k)),
             "light, then a new background": lambda k: (k.overlay_pm(light), k.clamp01(), k.begin_u8("bg", bg)), "grey": lambda k: fig(k, 0, .5, ("gray", .05, .7)), "zoom": lambda k: (fig(k), k.zoom(1.2, W / 2., H / 2.)), "shake and zoom": lambda k: (fig(k), k.shift(3.7, 8.2), k.zoom(1.1, W / 2., H / 2.)), "grey background": lambda k: k.gray(.05, .6), "particles": lambda k: k.quads(todo), "particles on a sheet": lambda k: (k.quads(todo, 1), k.quads(todo, 2)), "wipe": lambda k: k.cover_lines((.1, .2, .3), np.linspace(-.2, 1, W).clip(0, 1), 0)}
    bad = []
    for n in (2, 1):
        card.samples(n); cpu.samples(n)
        for name, f in cases.items():
            r = []
            for k in (card, cpu): k.begin_u8("bg", bg); f(k); r.append(np.frombuffer(k.finish(), np.uint8).reshape(H, W, 3).astype(np.int16))
            assert G._ctx.error == "GL_NO_ERROR", name; d = np.abs(r[0] - r[1]); far = float((d.max(2) > 24).mean())
            if d.mean() > 1.0 or far > .012: bad.append((name, n, round(float(d.mean()), 3), round(far, 4)))
    G.release_textures(); print("  %d pictures with %s" % (2 * len(cases), G._ctx.info["GL_RENDERER"])); assert not bad, "card and processor differ (case, samples, mean difference, share of points above 24 levels): %s" % bad


if __name__ == "__main__": sys.exit(main())
