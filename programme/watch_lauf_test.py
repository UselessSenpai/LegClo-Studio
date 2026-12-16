#!/usr/bin/env python3
"""Watch-Lauf ohne Oberflaeche: macht fuer eine Szene genau das, was Watch/Render tut (leerer temporaerer Arbeitsordner, Skript aus resource,
story_build mit --live, Hilfsdateien in TEMP des Arbeitsordners). Schreibt die volle Ausgabe nach Berichte\\Watch_Lauf_Test.txt und raeumt danach auf.
Aufruf: python watch_lauf_test.py --resource <resource> [--szene cs_brunhild_03] [--bis 30]"""
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import argparse, os, shutil, subprocess, tempfile, time
from pathlib import Path
import watch_qt as W


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--resource', required=True); ap.add_argument('--szene', default='cs_brunhild_03'); ap.add_argument('--bis', type=float, default=30.0)
    a = ap.parse_args()
    rep = W.APP.parent / 'Berichte' / 'Watch_Lauf_Test.txt'; rep.parent.mkdir(exist_ok=True)
    L = ['Watch-Lauf-Test %s  %s  (0 - %.0f s)' % (a.szene, time.strftime('%Y-%m-%d %H:%M:%S'), a.bis)]
    arbeit = Path(tempfile.mkdtemp(prefix='legeclo_watch_arbeit_')); outd = Path(tempfile.mkdtemp(prefix='legeclo_watch_'))
    try:
        evsc = W.skript_bereitstellen(a.resource, arbeit, a.szene); L.append('Skript: ok')
        cfg = dict(resource=a.resource, fps=30, quality='small', size='1280x720', player='the captain', subs='sidecar', jobs=0, musik=100, stimme=100, effekt=100)
        env = dict(os.environ, PYTHONUNBUFFERED='1', PYTHONIOENCODING='utf-8'); (arbeit / 'tmp').mkdir(exist_ok=True); env['TEMP'] = env['TMP'] = str(arbeit / 'tmp')
        tools = [str(W.APP / 'tools')] + [str(p) for p in (W.APP / 'tools').glob('*') if p.is_dir()]; env['PATH'] = os.pathsep.join(tools) + os.pathsep + env.get('PATH', '')
        cmd = W.baue_befehl(cfg, evsc, outd / (a.szene + '.mp4'), arbeit, arbeit / 'live') + ['--t1', str(a.bis)]
        L.append('Befehl: ' + ' '.join(cmd)); t0 = time.time()
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', env=env)
        L.append('Code %s nach %.1f s' % (p.returncode, time.time() - t0)); L += [z for z in p.stdout.splitlines() if not z.startswith('@@P')]
        L.append('Video da: %s; live.m3u8 da: %s' % ((outd / (a.szene + '.mp4')).exists(), (arbeit / 'live' / 'live.m3u8').exists()))
        L.append('ERGEBNIS: ' + ('OK' if p.returncode == 0 else 'FEHLER'))
    except Exception as ex:      # noqa: BLE001
        import traceback; L.append('ERGEBNIS: FEHLER'); L.append(traceback.format_exc())
    shutil.rmtree(arbeit, ignore_errors=True); shutil.rmtree(outd, ignore_errors=True)
    rep.write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L[-40:])); print('Bericht:', rep)


if __name__ == '__main__':
    main()
