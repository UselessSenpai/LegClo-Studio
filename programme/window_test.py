#!/usr/bin/env python3
"""Window test: builds a short real video window of each given scene (default: the first --seconds of the scene) with story_build,
reports success/abort and saves the middle frame to Berichte\\Window_<scene>.png. Report: Berichte\\Window_Test.txt
Call: python window_test.py --resource <resource> --scenes a,b,c [--t0 0] [--seconds 6]"""
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import argparse, os, shutil, subprocess, tempfile, time
from pathlib import Path
import numpy as np, cv2
import watch_qt as W


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--resource', required=True); ap.add_argument('--scenes', required=True)
    ap.add_argument('--t0', type=float, default=0.0); ap.add_argument('--seconds', type=float, default=6.0); ap.add_argument('--size', default='1280x720'); ap.add_argument('--fps', type=int, default=30)
    a = ap.parse_args(); Wd, Hd = [int(x) for x in a.size.split('x')]
    rep = W.APP.parent / 'Berichte' / 'Window_Test.txt'; L = ['Window test %s (%s, %d fps, %.1f s from %.1f s)' % (time.strftime('%Y-%m-%d %H:%M:%S'), a.size, a.fps, a.seconds, a.t0)]; ok_all = True
    for n in [x.strip() for x in a.scenes.split(',') if x.strip()]:
        work = Path(tempfile.mkdtemp(prefix='legeclo_window_'))
        try:
            evsc = W.skript_bereitstellen(a.resource, work, n)
            cfg = dict(resource=a.resource, fps=a.fps, quality='large', size=a.size, player='the captain', subs='none', jobs=0, musik=50, stimme=50, effekt=50)
            env = dict(os.environ, PYTHONUNBUFFERED='1'); (work / 'tmp').mkdir(exist_ok=True); env['TEMP'] = env['TMP'] = str(work / 'tmp')
            tools = [str(W.APP / 'tools')] + [str(p) for p in (W.APP / 'tools').glob('*') if p.is_dir()]; env['PATH'] = os.pathsep.join(tools) + os.pathsep + env.get('PATH', '')
            mp4 = work / (n + '.mp4'); t_b = time.time()
            r = subprocess.run(W.baue_befehl(cfg, evsc, mp4, work) + ['--t0', '%.3f' % a.t0, '--t1', '%.3f' % (a.t0 + a.seconds)], capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
            hints = [z for z in (r.stdout or '').splitlines() if 'Hinweis' in z][:5] + [z for z in (r.stdout or '').splitlines() if 'Kamera-Probe' in z][:4]
            if r.returncode != 0 or not mp4.is_file():
                L.append('%s: FAILED (code %s)' % (n, r.returncode)); L += ['    ' + z for z in (r.stdout or '').splitlines()[-8:]]; ok_all = False; continue
            ffx = next((z.split(':', 1)[1].strip() for z in (r.stdout or '').splitlines() if z.startswith('ffmpeg gefunden:')), None) or shutil.which('ffmpeg', path=env['PATH']) or 'ffmpeg'
            ff = subprocess.run([ffx, '-v', 'error', '-ss', '%.3f' % (a.seconds / 2), '-i', str(mp4), '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, env=env)
            if len(ff.stdout) == Hd * Wd * 3: cv2.imwrite(str(W.APP.parent / 'Berichte' / ('Window_%s.png' % n)), cv2.cvtColor(np.frombuffer(ff.stdout, np.uint8).reshape(Hd, Wd, 3), cv2.COLOR_RGB2BGR))
            L.append('%s: ok in %.1f s' % (n, time.time() - t_b)); L += ['    ' + z for z in hints]
        except Exception:      # noqa: BLE001
            import traceback; L.append('%s: ERROR' % n); L.append(traceback.format_exc()[-1200:]); ok_all = False
        finally:
            shutil.rmtree(work, ignore_errors=True); rep.write_text('\n'.join(L) + '\n', encoding='utf-8')
    L.append('RESULT: %s' % ('ALL OK' if ok_all else 'ERRORS')); rep.write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L))


if __name__ == '__main__':
    main()
