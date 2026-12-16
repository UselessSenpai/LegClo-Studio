#!/usr/bin/env python3
"""Studio-Weg (story_temp_lauf.py) gegen Watch-Weg: dieselbe Szene, dieselben Einstellungen, beide mit temporaerem Export frisch aus resource.
Bild fuer Bild + Ton. Bericht: Berichte\\Studio_Weg_Test.txt. Aufruf: python studio_weg_test.py --resource <resource> [--szenen cs_brunhild_03] [--bis 30]"""
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import argparse, os, shutil, subprocess, tempfile, time
from pathlib import Path
import watch_qt as W


def md5s(p, sel):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(p), '-map', '0:' + sel, '-f', 'framemd5', '-'], capture_output=True, text=True)
    return [z.split(',')[-1].strip() for z in r.stdout.splitlines() if z and not z.startswith('#')]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--resource', required=True); ap.add_argument('--szenen', default='cs_brunhild_03'); ap.add_argument('--bis', type=float, default=30.0)
    a = ap.parse_args(); rep = W.APP.parent / 'Berichte' / 'Studio_Weg_Test.txt'
    L = ['Studio-Weg-Test %s (0 - %.0f s)' % (time.strftime('%Y-%m-%d %H:%M:%S'), a.bis)]
    cfg = dict(resource=a.resource, fps=30, quality='small', size='1280x720', player='the captain', subs='sidecar', jobs=0, musik=100, stimme=100, effekt=100)
    for n in [x.strip() for x in a.szenen.split(',') if x.strip()]:
        L.append(''); L.append('== %s ==' % n); arbeit = Path(tempfile.mkdtemp(prefix='legeclo_watch_arbeit_')); outd = Path(tempfile.mkdtemp(prefix='legeclo_sw_'))
        try:
            env = dict(os.environ, PYTHONUNBUFFERED='1', PYTHONIOENCODING='utf-8'); tools = [str(W.APP / 'tools')] + [str(p) for p in (W.APP / 'tools').glob('*') if p.is_dir()]
            env['PATH'] = os.pathsep.join(tools) + os.pathsep + env.get('PATH', '')
            evsc = W.skript_bereitstellen(a.resource, arbeit, n); v1 = outd / 'watch.mp4'; v2 = outd / 'studio.mp4'
            e1 = dict(env); (arbeit / 'tmp').mkdir(exist_ok=True); e1['TEMP'] = e1['TMP'] = str(arbeit / 'tmp')
            c1 = W.baue_befehl(cfg, evsc, v1, arbeit) + ['--t1', str(a.bis)]
            p1 = subprocess.run(c1, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', env=e1)
            for z in p1.stdout.splitlines():
                if z.startswith('ffmpeg gefunden:'): os.environ['PATH'] = str(Path(z.split(':', 1)[1].strip()).parent) + os.pathsep + os.environ.get('PATH', '')
            c2 = list(c1); c2[2] = str(W.APP / 'story' / 'story_temp_lauf.py'); c2[3] = str(W.PROJEKT / 'Export' / 'Text' / 'adv' / 'scenario' / (n + '.evsc')); c2[4] = str(v2)
            i = c2.index('--export'); del c2[i:i + 2]
            p2 = subprocess.run(c2, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', env=env)
            L.append('Watch Code %s, Studio Code %s; Studio: %s' % (p1.returncode, p2.returncode, next((z for z in p2.stdout.splitlines() if z.startswith(('Skript aus', 'Hinweis: kein Skript'))), '?')))
            if p1.returncode or p2.returncode: L += ['  ' + z for z in (p1.stdout if p1.returncode else p2.stdout).splitlines()[-12:]]; L.append('ERGEBNIS: FEHLER'); continue
            a1, a2 = md5s(v1, 'v:0'), md5s(v2, 'v:0'); t1, t2 = md5s(v1, 'a:0'), md5s(v2, 'a:0')
            dv = sum(x != y for x, y in zip(a1, a2)) + abs(len(a1) - len(a2)); da = sum(x != y for x, y in zip(t1, t2)) + abs(len(t1) - len(t2))
            rest_ = [q.name for q in (W.PROJEKT / '_Temp_LegeClo').glob('legeclo_studio_*')]
            L.append('Bilder %d/%d abweichend %d; Ton abweichend %d; Reste legeclo_studio_*: %d -> %s' % (len(a1), len(a2), dv, da, len(rest_), 'GLEICH' if dv == 0 and da == 0 and a1 else 'ABWEICHUNG'))
        except Exception:      # noqa: BLE001
            import traceback; L.append('ERGEBNIS: FEHLER'); L.append(traceback.format_exc())
        finally:
            shutil.rmtree(arbeit, ignore_errors=True); shutil.rmtree(outd, ignore_errors=True)
    rep.write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L))


if __name__ == '__main__':
    main()
