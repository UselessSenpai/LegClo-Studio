"""Drawing by the processor (soft.c): both x64 versions, several cores and the short way for zoom and shift give the same picture. Prints times for one core."""
import json
import os
import subprocess
import sys
import time

import common
import numpy as np

W, H = 1920, 1080


def pictures(cpu, threads, slow_zoom):
    os.environ["LEGECLO_THREADS"] = threads; RS = common.core(cpu); s = common.engine(); import cv2
    if slow_zoom == "1": RS.lib().soft_lens = lambda *a: 1      # the former way: whole picture into the memory, then zoom
    rnd = np.random.RandomState(0); y, x = np.mgrid[0:2048, 0:2048]; tex = np.dstack([127 + 120 * np.sin(x / (9. + 3 * c) + y / (13. + c)) for c in range(3)] + [np.where((x // 200 + y // 200) % 4 == 0, 128., 255.)]); tex[..., :3] *= tex[..., 3:] / 255; tex = np.ascontiguousarray(tex.astype(np.uint8))
    P = [s.pose_daten([common.figure(*q), "c", "idle", "0.1"])[0] for q in ((40, 60, 25), (90, 120, 40))]; bg = cv2.GaussianBlur(rnd.randint(0, 255, (H, W, 3), np.uint8), (0, 0), 3); k = RS.SoftCompositor(W, H); R = {}; ms = {}
    def fig(i=0, x=.5, extra=None, a=1., t=1.): k.sprite(P[i], tex, 1.0, W * x, 1000.0, a, t, extra)
    cases = {"background": lambda: None, "figure": fig, "2 figures": lambda: (fig(0, .3), fig(0, .7)), "heavy figure": lambda: fig(1), "effect": lambda: (fig(0, .5, ("effekt",)), k.clamp01()), "grey": lambda: fig(0, .5, ("gray", .05, .7)), "see through": lambda: fig(0, .5, None, .5, .7),
             "zoom": lambda: (fig(), k.zoom(1.2, W / 2., H / 2.)), "zoom out": lambda: (fig(), k.zoom(.9, W / 2., H / 2.)), "corner": lambda: (fig(), k.zoom(2.7, W * .95, H * .02)), "shake": lambda: (fig(), k.shift(5.3, -2.1)), "shake and zoom": lambda: (fig(), k.shift(3.7, 8.2), k.zoom(1.1, W / 2., H / 2.)), "read": lambda: (fig(), k.begin_f(k.read_f())), "cover": lambda: (fig(), k.cover((.2, .4, .6), .5))}
    for n in (2, 1):
        k.samples(n)
        for name, f in cases.items():
            t = []
            for _ in range(5): a = time.perf_counter(); k.begin_u8("bg", bg); f(); o = k.picture(np.empty((H, W, 4), np.uint8), False); t.append(time.perf_counter() - a)
            R["%s, %d" % (name, n)] = o; ms["%s, %d" % (name, n)] = round(sorted(t)[2] * 1e3, 1)
    np.savez(common.WORK / ("core_%s_%s_%s.npz" % (cpu, threads, slow_zoom)), **R); print(json.dumps(ms))


def main():
    runs = [("avx2", "1", "0"), ("ssse3", "1", "0"), ("avx2", "4", "0"), ("avx2", "1", "1")]; ms = {}
    for r in runs:
        q = subprocess.run([sys.executable, __file__, *r], capture_output=True, text=True); assert q.returncode == 0, q.stderr[-2000:] + q.stdout[-500:]; ms[r] = json.loads(q.stdout.strip().splitlines()[-1])
    a = np.load(common.WORK / ("core_%s_%s_%s.npz" % runs[0])); same = lambda x, y: (a[x] == a[y]).all(); assert not same("figure, 2", "background, 2") and not same("figure, 2", "figure, 1") and not same("figure, 2", "zoom, 2") and not same("shake, 2", "shake and zoom, 2") and same("figure, 2", "read, 2")
    for r in runs[1:]:
        b = np.load(common.WORK / ("core_%s_%s_%s.npz" % r))
        for k in a.files: d = np.abs(a[k].astype(np.int16) - b[k]); assert d.max() <= 1 and (d > 0).mean() < 1e-3, (r, k, int(d.max()), float((d > 0).mean()))
    for k in a.files:
        if k.endswith(", 1"): d = np.abs(a[k].astype(np.int16) - a[k[:-1] + "2"]); assert d.mean() < 2.0, ("simple figures differ too much", k, float(d.mean()))
    print("  ms on one core at 1920x1080 (AVX2 / without AVX2):"); [print("    %-22s %5.1f / %5.1f" % (k, v, ms[runs[1]][k])) for k, v in ms[runs[0]].items()]


if __name__ == "__main__": pictures(*sys.argv[1:]) if len(sys.argv) > 1 else main()
