#!/usr/bin/env python3
"""Particle-loop test: renders a short real video window around the concentration-line effect (ae_shuutyuusen_*) in scenes that used to abort
("loop on particle effect not evidenced"), checks the build succeeds, the lines are still visible after one emission cycle (looping like the game),
and saves frames to Berichte\\Particle_Loop_<scene>_<n>.png. Report: Berichte\\Particle_Loop_Test.txt"""
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import argparse, os, shutil, subprocess, tempfile, time
from pathlib import Path
import numpy as np, cv2
import watch_qt as W


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--resource', required=True)
    ap.add_argument('--scenes', default='cs_jeanne_shogatsu_01,cs_isis_01'); ap.add_argument('--size', default='1280x720'); ap.add_argument('--fps', type=int, default=30)
    a = ap.parse_args(); Wd, Hd = [int(x) for x in a.size.split('x')]
    rep = W.APP.parent / 'Berichte' / 'Particle_Loop_Test.txt'; L = ['Particle loop test %s (%s, %d fps)' % (time.strftime('%Y-%m-%d %H:%M:%S'), a.size, a.fps)]; all_ok = True
    import story_render as s
    for n in [x.strip() for x in a.scenes.split(',') if x.strip()]:
        L.append(''); L.append('== %s ==' % n); work = Path(tempfile.mkdtemp(prefix='legeclo_ploop_'))
        try:
            evsc = W.skript_bereitstellen(a.resource, work, n)
            tools = [str(W.APP / 'tools')] + [str(p) for p in (W.APP / 'tools').rglob('*') if p.is_dir()]; os.environ['PATH'] = os.pathsep.join(tools) + os.pathsep + os.environ.get('PATH', '')
            import story_assets as SA
            s.set_root(W.PROJEKT); s.set_export(work / 'Export'); s.set_res(a.resource)
            miss = SA.ensure(str(evsc), s.ROOT, a.resource, lambda x: None)      # same files as the build, so the timeline uses the real voice lengths
            if miss: L.append('missing after extraction: %s' % miss)
            ev, total = s.compile_script(str(evsc))
            ef = [e for e in ev if e['k'] == 'effect' and str(e['args'][1]) in s._LINIEN]
            if not ef: L.append('no concentration-line effect in script'); continue
            e = ef[0]; stop = e.get('stop')
            L.append('effect %s at %.2f s, script loop flag %s, stop %s' % (e['args'][1], e['t'], e['loop'], '%.2f s' % stop if stop else 'none (scene end)'))
            # window: effect start .. start + 4 s (beyond one cycle of the prefab), or until stop
            t0 = max(0.0, e['t'] - 0.5); t1 = min(e['t'] + 4.0, stop if stop else e['t'] + 4.0, total)
            cfg = dict(resource=a.resource, fps=a.fps, quality='large', size=a.size, player='the captain', subs='none', jobs=0, musik=50, stimme=50, effekt=50)
            env = dict(os.environ, PYTHONUNBUFFERED='1'); (work / 'tmp').mkdir(exist_ok=True); env['TEMP'] = env['TMP'] = str(work / 'tmp')
            tools = [str(W.APP / 'tools')] + [str(p) for p in (W.APP / 'tools').glob('*') if p.is_dir()]; env['PATH'] = os.pathsep.join(tools) + os.pathsep + env.get('PATH', '')
            mp4 = work / (n + '.mp4'); t_b = time.time()
            r = subprocess.run(W.baue_befehl(cfg, evsc, mp4, work) + ['--t0', '%.3f' % t0, '--t1', '%.3f' % t1], capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
            if r.returncode != 0 or not mp4.is_file():
                L.append('build FAILED (code %s):' % r.returncode); L += ['  ' + z for z in (r.stdout or '').splitlines()[-10:]]; all_ok = False; continue
            L.append('build ok in %.1f s (window %.2f-%.2f s)' % (time.time() - t_b, t0, t1))
            ffx = next((z.split(':', 1)[1].strip() for z in (r.stdout or '').splitlines() if z.startswith('ffmpeg gefunden:')), None) or shutil.which('ffmpeg', path=env['PATH']) or 'ffmpeg'
            def frame(sec):
                ff = subprocess.run([ffx, '-v', 'error', '-ss', '%.3f' % sec, '-i', str(mp4), '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, env=env)
                return np.frombuffer(ff.stdout, np.uint8).reshape(Hd, Wd, 3) if len(ff.stdout) == Hd * Wd * 3 else None
            lin = s.linien_effekt(str(e['args'][1])); cyc = lin.dur; sc_ = s.Scene(str(evsc), 'ab_997_black')
            before = frame(max(0.0, e['t'] - t0 - 0.3))
            for k, dt in enumerate((0.5, cyc + lin.life + 0.5, min(t1 - e['t'] - 0.2, 3.8))):
                if e['t'] + dt >= t1: continue
                f = frame(e['t'] - t0 + dt)
                if f is None: L.append('  frame +%.2f s: not readable' % dt); all_ok = False; continue
                cv2.imwrite(str(W.APP.parent / 'Berichte' / ('Particle_Loop_%s_%d.png' % (n, k))), cv2.cvtColor(f, cv2.COLOR_RGB2BGR))
                d = float(np.abs(f.astype(np.int16) - before.astype(np.int16)).mean()) if before is not None else -1
                st = sc_.state(e['t'] + dt); cv_ = st.get('cover')
                L.append('  frame +%.2f s after start (cycle %.2f s, life %.2f s): mean level %.1f, mean difference to frame before the effect %.2f levels; bg %s, cover %s' % (dt, cyc, lin.life, float(f.mean()), d, st.get('bg'), {k: cv_.get(k) for k in ('t', 'dir', 'dur')} if cv_ else None))
        except Exception:      # noqa: BLE001
            import traceback; L.append('ERROR'); L.append(traceback.format_exc()[-1500:]); all_ok = False
        finally:
            shutil.rmtree(work, ignore_errors=True); rep.write_text('\n'.join(L) + '\n', encoding='utf-8')
    L.append(''); L.append('RESULT: %s' % ('ALL BUILT' if all_ok else 'ERRORS')); rep.write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L))


if __name__ == '__main__':
    main()
