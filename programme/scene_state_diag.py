#!/usr/bin/env python3
"""Scene state dump: for each 'scene@t0-t1' prints, every 1/15 s, camera (scale, x, y), shake offset, overlay (still/movie), background, visible
characters (negative id = registered but not visible), active effects, cover/dark/black-frame. For analysing blocker cases. Report: Berichte\\Scene_State_Diag.txt"""
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import argparse, os, shutil, tempfile, time
from pathlib import Path
import watch_qt as W


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--resource', required=True); ap.add_argument('--items', required=True, help='scene@t0-t1,...')
    a = ap.parse_args(); rep = W.APP.parent / 'Berichte' / 'Scene_State_Diag.txt'; L = ['Scene state diagnosis %s' % time.strftime('%Y-%m-%d %H:%M:%S')]
    import story_render as s, story_assets as SA
    tools = [str(W.APP / 'tools')] + [str(p) for p in (W.APP / 'tools').rglob('*') if p.is_dir()]; os.environ['PATH'] = os.pathsep.join(tools) + os.pathsep + os.environ.get('PATH', '')
    for it in [x.strip() for x in a.items.split(',') if x.strip()]:
        n, rg = it.split('@'); t0, t1 = [float(v) for v in rg.split('-')]
        L.append(''); L.append('== %s %.2f-%.2f s ==' % (n, t0, t1)); work = Path(tempfile.mkdtemp(prefix='legeclo_sdiag_'))
        try:
            evsc = W.skript_bereitstellen(a.resource, work, n)
            s.set_root(W.PROJEKT); s.set_export(work / 'Export'); s.set_res(a.resource)
            SA.ensure(str(evsc), s.ROOT, a.resource, lambda x: None)
            ev, total = s.compile_script(str(evsc)); sc = s.Scene(str(evsc), 'ab_997_black'); Wp, Hp = s.P['W'], s.P['H']
            for e in ev:
                if e['k'] == 'show' and not (0 < int(e['expr']) <= 13):
                    c_ = sc.char(e.get('model', e['id'])); L.append('  show with undefined face type: %.2f id %s model %s expr %s fpat %s, model face patterns %s' % (e['t'], e['id'], e.get('model'), e['expr'], e.get('fpat'), len((c_ or {}).get('pat') or [])))
            for e in ev:
                if t0 - 3 <= e['t'] <= t1: L.append('  ev %.2f %s %s' % (e['t'], e['k'], {k: (v if not isinstance(v, (list, tuple)) or len(v) < 6 else '%s[%d]' % (type(v).__name__, len(v))) for k, v in e.items() if k not in ('t', 'k')}))
            prev = None; t = t0
            while t <= t1 + 1e-9:
                st = sc.state(t); cam = tuple(round(v, 3) for v in sc.camera(t)); sh = tuple(round(v, 1) for v in sc.schuettel_px(t, Wp, Hp))
                effs = [str(e['args'][1]) for e in sc.ev if e['k'] == 'effect' and len(e['args']) > 3 and e['t'] <= t < e.get('stop', 1e9)]
                cv = st['cover']; cvs = None if cv is None else (cv.get('dir'), round(min(1.0, (t - cv['t']) / max(0.001, cv['dur'])), 2), 'wipe' if cv.get('wipe') else ('fv' if cv.get('fv') else ''))
                vis = []
                for cid in sorted(st['ch']):
                    try: vis.append(cid if sc._char_params(st, cid, t, False, Wp, Hp) is not None else -cid)
                    except Exception as ex: vis.append('%s:%s' % (cid, type(ex).__name__))      # noqa: BLE001
                row = (cam, sh, (st['ov'][0], st['ov'][1] if st['ov'][0] == 'still' else st['ov'][1]['name']) if st['ov'] else None, st['bg'], vis, effs, cvs, round(s.dark_factor(st['dark'], t), 2), bool(st['bf']))
                if row != prev: L.append('  %.3f cam %s shake %s ov %s bg %s ch %s eff %s cover %s dark %s bf %s' % ((t,) + row)); prev = row
                t += 1.0 / 15
        except Exception:      # noqa: BLE001
            import traceback; L.append('ERROR'); L.append(traceback.format_exc()[-1500:])
        finally:
            shutil.rmtree(work, ignore_errors=True); rep.write_text('\n'.join(L) + '\n', encoding='utf-8')
    L.append(''); L.append('DONE'); rep.write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L))


if __name__ == '__main__':
    main()
