#!/usr/bin/env python3
"""Prefab offset test: a UI-prefab effect (kind 2) drawn with a stage offset (PrefabEffekt.draw / ui_shader_gl.draw, off=(dx, dy)) must equal the same effect
drawn without offset on a larger canvas and cut out shifted (integer offsets), on the CPU and on the GPU; offset (0, 0) must be bit-identical to the old call.
Report: Berichte\\Prefab_Offset_Test.txt"""
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import argparse, time
import numpy as np
import watch_qt as W


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--resource', required=True); ap.add_argument('--effects', default='ae_kiri_all')
    a = ap.parse_args(); rep = W.APP.parent / 'Berichte' / 'Prefab_Offset_Test.txt'; L = ['Prefab offset test %s' % time.strftime('%Y-%m-%d %H:%M:%S')]; ok = True
    import story_render as s, raster_gl as RG, ui_shader_gl as UG
    s.set_root(W.PROJEKT); s.set_res(a.resource)
    Wd, Hd = 640, 360; s.set_size(Wd, Hd); sc = s.P['BGZ'] * Wd / s.P['W']
    rng = np.random.default_rng(5)
    for nm in [x.strip() for x in a.effects.split(',') if x.strip()]:
        try:
            pf = s.prefab_effekt(nm, True)
            for tt in (0.4, 2.3):
                base = rng.random((Hd, Wd, 3), dtype=np.float32) * 0.5
                f0 = base.copy(); pf.draw(tt, f0, sc); f1 = base.copy(); pf.draw(tt, f1, sc, (0.0, 0.0))
                L.append('%s t=%.1f: CPU off (0,0) vs old call: %s' % (nm, tt, 'bit-identical' if np.array_equal(f0, f1) else 'DIFFERENT')); ok &= np.array_equal(f0, f1)
                for dx, dy in ((37, 0), (0, -23), (-41, 19)):
                    m = 64; big = np.zeros((Hd + 2 * m, Wd + 2 * m, 3), np.float32); big[m - dy:m - dy + Hd, m - dx:m - dx + Wd] = base
                    pf.draw(tt, big, sc); ref = big[m - dy:m - dy + Hd, m - dx:m - dx + Wd]      # effect centred on the big canvas = centre shifted by (dx, dy) relative to the cut-out
                    f2 = base.copy(); pf.draw(tt, f2, sc, (float(dx), float(dy)))
                    d = np.abs(f2 - ref); L.append('  CPU off (%d,%d): max diff %.6f, mean %.7f' % (dx, dy, float(d.max()), float(d.mean()))); ok &= float(d.max()) <= 1.0 / 255
                    comp = RG.get_comp(Wd, Hd); comp.begin_f(np.ascontiguousarray(base)); UG.draw(pf, tt, comp, sc, (float(dx), float(dy)))
                    g = comp.read_f(); d2 = np.abs(g - f2); L.append('  GPU off (%d,%d) vs CPU: max diff %.4f, mean %.5f' % (dx, dy, float(d2.max()), float(d2.mean()))); ok &= float(d2.max()) <= 3.0 / 255 and float(d2.mean()) <= 0.6 / 255
        except Exception:      # noqa: BLE001
            import traceback; L.append('%s: ERROR' % nm); L.append(traceback.format_exc()[-1500:]); ok = False
        rep.write_text('\n'.join(L) + '\n', encoding='utf-8')
    L.append('RESULT: %s' % ('ALL OK' if ok else 'ERRORS')); rep.write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L))


if __name__ == '__main__':
    main()
