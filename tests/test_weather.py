"""Pixel programs of weather and battle maps without a graphics card: the shorter ways (shader_short.py) give exactly the picture of the whole program. Invented rain and an invented ground with a glowing mask."""
import os
import subprocess
import sys
import time

import common
import numpy as np

W, H = 1920, 1080


def program(RS):
    import shader_soft as SS
    r = lambda i, c: dict(ty="r", idx=[i], swz=[c] * 4, abs=False, neg=False); n = lambda x: dict(ty="imm", imm=[np.float32(x).view(np.uint32)] * 4, swz=[0] * 4, abs=False, neg=False); uv = lambda c: dict(ty="v", idx=[2], swz=[c] * 4, abs=False, neg=False)
    to = lambda c, i=0: dict(ty="r", idx=[i], mask=[c]); out = lambda *c: dict(ty="o", idx=[0], mask=list(c)); now = dict(ty="cb", idx=[0, 0], swz=[1] * 4, abs=False, neg=False); tx = lambda i: dict(ty="t", idx=[i], swz=[0, 1, 2, 3])
    rain = [("add", 0, [to(0), uv(0), uv(1)]), ("mul", 0, [to(0), r(0, 0), n(480.3)]), ("round_ni", 0, [to(0), r(0, 0)]), ("mul", 0, [to(1), r(0, 0), n(95.43)]), ("sincos", 0, [to(1), dict(ty="null"), r(0, 1)]), ("mul", 0, [to(1), r(0, 1), n(43758.5)]), ("frc", 0, [to(1), r(0, 1)]), ("mad", 0, [to(1), r(0, 1), n(57.3), n(1.7)]), ("sincos", 0, [to(1), dict(ty="null"), r(0, 1)]), ("mul", 0, [to(1), r(0, 1), n(917.1)]), ("frc", 0, [to(1), r(0, 1)]),
            ("mad", 0, [to(2), uv(1), n(3.7), r(0, 1)]), ("add", 0, [to(2), r(0, 2), now]), ("frc", 0, [to(2), r(0, 2)]), ("lt", 0, [to(3), r(0, 1), n(0.2)]), ("and", 0, [to(3), r(0, 3), n(1.0)]), ("mul", 0, [to(2), r(0, 2), r(0, 3)]), ("mov", 0, [out(0, 1, 2), r(0, 2)]), ("mov", 0, [out(3), n(0.6)])]
    at = dict(ty="v", idx=[2], swz=[0, 1, 1, 1], abs=False, neg=False); g = lambda i, c: dict(ty="r", idx=[i], swz=[c] * 4, abs=False, neg=False)
    glow = [("sample", 0, [dict(ty="r", idx=[0], mask=[0, 1, 2]), at, tx(0)]), ("sample", 0, [to(0, 1), at, tx(1)]), ("add", 0, [to(1, 1), uv(0), now]), ("sincos", 0, [to(1, 1), to(2, 1), g(1, 1)]), ("log", 0, [to(3, 1), uv(1)]), ("mul", 0, [to(3, 1), g(1, 3), g(1, 2)]), ("exp", 0, [to(3, 1), g(1, 3)]), ("mul", 0, [to(1, 1), g(1, 1), g(1, 3)]), ("sincos", 0, [to(1, 1), to(2, 1), g(1, 1)]),
            ("mul", 0, [to(0, 1), g(1, 0), g(1, 1)]), *[("add", 0, [out(c), g(0, c), g(1, 0)]) for c in range(3)], ("mov", 0, [out(3), n(1.0)])]
    class Tex: wrapu = wrapv = 1; filt = 1
    a, b = Tex(), Tex(); y, x = np.mgrid[0:512, 0:512]; a.a = np.dstack([(x * 7 + y * 3) % 200 / 255., (x + y) % 190 / 255., y % 180 / 255., x * 0 + 1.]); b.a = np.zeros((512, 512, 4)); b.a[200:260, 220:300] = 0.4; b.a[..., 3] = 1
    make = lambda ins, tex: SS.Program(dict(ins=ins, temps=2), {}, (0, 0), tex, (1., 1., 1., 1.))
    return SS, dict(rain=(make(rain, {}), (5, 1)), glow=(make(glow, {0: a, 1: b}), (1, 0)))


def pictures(cpu, threads):
    os.environ["LEGECLO_THREADS"] = threads; RS = common.core(cpu); SS, P = program(RS); k = RS.SoftCompositor(W, H); bg = np.full((H, W, 3), (49, 77, 121), np.uint8); R = {}
    for name, (p, blend) in P.items():
        for what, rect, st in (("whole", (-40., -30., W + 80., H + 60.), (1., 1., 0., 0.)), ("part", (300.3, 200.7, 777.7, 500.1), (1., 1., 0., 0.))):
            pics = []
            for SS.LONG in (True, False):
                ms = []
                for i in range(6): a = time.perf_counter(); k.begin_u8("bg", bg); SS.draw(k, p, 3.3 + i / 60, rect, blend, st=st); o = k.picture(np.empty((H, W, 4), np.uint8), False); ms.append((time.perf_counter() - a) * 1e3)
                pics.append(o); ms_ = sorted(ms)[1]; R["%s %s %s" % (name, what, SS.LONG)] = o
                if what == "whole" and threads == "1": print("  %-5s %s: %5.1f ms on one core" % (name, "every step for every point" if SS.LONG else "the shorter way           ", ms_))
            assert (pics[0] == pics[1]).all(), (name, what, int(np.abs(pics[0].astype(int) - pics[1]).max())); assert (pics[0][..., :3] != (49, 77, 121)).any(), name
        s = p._short; assert s.useful and (s.cells and s.gate and s.gate["known"][1] is not None if name == "rain" else s.mask), name
    np.savez(common.WORK / ("weather_%s_%s.npz" % (cpu, threads)), **R)


def main():
    runs = (("avx2", "1"), ("ssse3", "1"), ("avx2", "4"))
    for r in runs:
        q = subprocess.run([sys.executable, __file__, *r], capture_output=True, text=True); assert q.returncode == 0, q.stderr[-2000:] + q.stdout[-500:]
        if q.stdout: print("  " + r[0] + "\n" + q.stdout.rstrip())
    a, *b = [np.load(common.WORK / ("weather_%s_%s.npz" % r)) for r in runs]
    for c in b:
        for k in a.files: d = np.abs(a[k].astype(np.int16) - c[k]); assert (d > 2).mean() < 2e-3, (k, int(d.max()), float((d > 2).mean()))


if __name__ == "__main__": pictures(*sys.argv[1:]) if len(sys.argv) > 1 else main()
