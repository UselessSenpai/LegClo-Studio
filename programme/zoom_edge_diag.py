#!/usr/bin/env python3
"""Zoom-edge diagnosis: for each scene, find the frames where the camera zoom shows an area beyond the computed stage (Scene.zoom_rand) and
report why the stage-offset path (Scene._versatz) does not cover them (scale < 1, still/movie, battle card, transition type, kind-2 effect, episode image),
plus the needed area in canvas units against the full background (1500x845 units). Report: Berichte\\Zoom_Edge_Diag.txt"""
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import argparse, os, shutil, tempfile, time
from pathlib import Path
import watch_qt as W


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--resource', required=True); ap.add_argument('--scenes', required=True)
    a = ap.parse_args()
    rep = W.APP.parent / 'Berichte' / 'Zoom_Edge_Diag.txt'; L = ['Zoom edge diagnosis %s' % time.strftime('%Y-%m-%d %H:%M:%S')]
    import story_render as s, story_assets as SA
    tools = [str(W.APP / 'tools')] + [str(p) for p in (W.APP / 'tools').rglob('*') if p.is_dir()]; os.environ['PATH'] = os.pathsep.join(tools) + os.pathsep + os.environ.get('PATH', '')
    for n in [x.strip() for x in a.scenes.split(',') if x.strip()]:
        L.append(''); L.append('== %s ==' % n); work = Path(tempfile.mkdtemp(prefix='legeclo_zdiag_'))
        try:
            evsc = W.skript_bereitstellen(a.resource, work, n)
            s.set_root(W.PROJEKT); s.set_export(work / 'Export'); s.set_res(a.resource)
            SA.ensure(str(evsc), s.ROOT, a.resource, lambda x: None)
            ev, total = s.compile_script(str(evsc)); sc = s.Scene(str(evsc), 'ab_997_black')
            Wp, Hp = s.P['W'], s.P['H']; PXU = min(Wp / 1280.0, Hp / 720.0)
            L.append('canvas %dx%d px, total %.2f s, BG full %sx%s units' % (Wp, Hp, total, s.P.get('BGW'), s.P.get('BGH')))
            for z in [e for e in ev if e['k'] == 'czoom']:
                L.append('  czoom at %.2f s: %d steps, end (x, y, scale) %s' % (z['t'], len(z['track']), tuple(round(v, 3) for v in z['track'][-1]) if z['track'] else None))
            segs = []; cur = None; t = 0.0; dt = 1.0 / 30
            while t < total:
                if sc.zoom_rand(t, Wp, Hp):
                    st = sc.state(t); zk, zx, zy = sc.camera(t); V = sc._versatz(st, t, Wp, Hp)
                    hw, hh = 640.0 / zk, 360.0 / zk      # half view in canvas units
                    why = []
                    cxp = Wp / 2 + zx * PXU; cyp = Hp / 2 - zy * PXU
                    if (cxp - Wp / (2 * zk) < -1e-6 and cxp + Wp / (2 * zk) > Wp + 1e-6) or (cyp - Hp / (2 * zk) < -1e-6 and cyp + Hp / (2 * zk) > Hp + 1e-6): why.append('scale<1 (view wider than stage)')
                    if st['ov']: why.append('overlay %s' % (st['ov'],))
                    if sc.kg is not None and sc.kg.active(t): why.append('battle card')
                    if st['bgx']: why.append('bg transition type %s' % st['bgx'][2])
                    if str(st['bg']).startswith('ab_ep_'): why.append('episode image %s' % st['bg'])
                    for e in sc.ev:
                        if e['k'] == 'effect' and len(e['args']) > 3 and e['t'] <= t < e.get('stop', 1e9) and s._kind2(str(e['args'][1])): why.append('kind-2 effect %s' % e['args'][1])
                    key = (tuple(why), st['bg'])
                    need = (abs(zx) + hw, abs(zy) + hh)
                    if cur and cur['key'] == key: cur['t1'] = t; cur['zk'] = (min(cur['zk'][0], zk), max(cur['zk'][1], zk)); cur['need'] = (max(cur['need'][0], need[0]), max(cur['need'][1], need[1]))
                    else:
                        cur = dict(key=key, t0=t, t1=t, zk=(zk, zk), need=need, cam=(zk, zx, zy), V=V); segs.append(cur)
                else: cur = None
                t += dt
            for g in segs:
                L.append('  edge %.2f-%.2f s: bg %s, camera at start %s, scale range %.3f-%.3f, needed half-size %.1fx%.1f units (BG half %.1fx%.1f), reasons: %s, versatz %s'
                         % (g['t0'], g['t1'], g['key'][1], tuple(round(v, 3) for v in g['cam']), g['zk'][0], g['zk'][1], g['need'][0], g['need'][1], s.P.get('BGW', 0) / 2.0, s.P.get('BGH', 0) / 2.0,
                            ', '.join(g['key'][0]) or 'none found', {k: g['V'][k] for k in ('ob', 'om', 'alt')}))
            if not segs: L.append('  no edge frames')
        except Exception:      # noqa: BLE001
            import traceback; L.append('ERROR'); L.append(traceback.format_exc()[-1500:])
        finally:
            shutil.rmtree(work, ignore_errors=True); rep.write_text('\n'.join(L) + '\n', encoding='utf-8')
    L.append(''); L.append('DONE'); rep.write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L))


if __name__ == '__main__':
    main()
