#!/usr/bin/env python3
"""Watch-Lauf ohne Oberflaeche: je Szene genau das, was Watch/Render tut (Projektordner als --root, leerer temporaerer Export je Szene (--export),
Skript aus resource, Hilfsdateien in TEMP des Arbeitsordners). Danach dieselbe Szene als Vergleich mit dem dauerhaften Export des Projekts;
beide Videos werden Bild fuer Bild und der Ton per MD5 verglichen. Bericht: Berichte\\Watch_Lauf_Test.txt; alles Temporaere wird geloescht.
Aufruf: python watch_lauf_test.py --resource <resource> [--szenen cs_brunhild_03,sc_main1_2] [--bis 30]"""
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import argparse, os, shutil, subprocess, tempfile, time
from pathlib import Path
import watch_qt as W      # stellt dabei auch den Temp-Ort um (temp_ort)


def md5s(p, sel):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(p), '-map', '0:' + sel, '-f', 'framemd5', '-'], capture_output=True, text=True)
    return [z.split(',')[-1].strip() for z in r.stdout.splitlines() if z and not z.startswith('#')]


def lauf(cmd, env):
    t0 = time.time(); p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', env=env)
    return p.returncode, time.time() - t0, [z for z in p.stdout.splitlines() if not z.startswith('@@P')]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--resource', required=True); ap.add_argument('--szenen', default='cs_brunhild_03,sc_main1_2'); ap.add_argument('--bis', type=float, default=30.0)
    a = ap.parse_args()
    rep = W.APP.parent / 'Berichte' / 'Watch_Lauf_Test.txt'; rep.parent.mkdir(exist_ok=True)
    L = ['Watch-Lauf-Test %s  (0 - %.0f s je Szene)' % (time.strftime('%Y-%m-%d %H:%M:%S'), a.bis)]
    cfg = dict(resource=a.resource, fps=30, quality='small', size='1280x720', player='the captain', subs='sidecar', jobs=0, musik=100, stimme=100, effekt=100)
    for n in [x.strip() for x in a.szenen.split(',') if x.strip()]:
        L.append(''); L.append('== %s ==' % n)
        arbeit = Path(tempfile.mkdtemp(prefix='legeclo_watch_arbeit_')); outd = Path(tempfile.mkdtemp(prefix='legeclo_watch_'))
        try:
            evsc = W.skript_bereitstellen(a.resource, arbeit, n)
            env = dict(os.environ, PYTHONUNBUFFERED='1', PYTHONIOENCODING='utf-8'); (arbeit / 'tmp').mkdir(exist_ok=True); env['TEMP'] = env['TMP'] = str(arbeit / 'tmp')
            tools = [str(W.APP / 'tools')] + [str(p) for p in (W.APP / 'tools').glob('*') if p.is_dir()]; env['PATH'] = os.pathsep.join(tools) + os.pathsep + env.get('PATH', '')
            v1 = outd / (n + '.mp4'); v2 = outd / (n + '_ref.mp4')
            c1 = W.baue_befehl(cfg, evsc, v1, arbeit) + ['--t1', str(a.bis)]
            code, du, out = lauf(c1, env)
            for z in out:
                if z.startswith('ffmpeg gefunden:'): os.environ['PATH'] = str(Path(z.split(':', 1)[1].strip()).parent) + os.pathsep + os.environ.get('PATH', '')
            L.append('Watch-Weg (temporaerer Export): Code %s, %.1f s' % (code, du))
            L += ['  ' + z for z in out if z.startswith(('  Hole', 'Fehlt', 'Hinweis', '[Zeit] Vorbereitung', 'Traceback', 'belege.', 'story_render.', 'RuntimeError', 'FileNotFound', 'Kein Datenbeleg')) or 'Error' in z]
            if code != 0:
                L += ['  ' + z for z in out[-15:]]; L.append('ERGEBNIS: FEHLER'); continue
            c2 = [x for x in c1 if True]
            i = c2.index('--export'); del c2[i:i + 2]; c2[c2.index(str(v1))] = str(v2)
            code2, du2, out2 = lauf(c2, env)
            L.append('Vergleich (dauerhafter Export des Projekts): Code %s, %.1f s' % (code2, du2))
            if code2 != 0:
                L += ['  ' + z for z in out2[-10:]]; L.append('ERGEBNIS: nur Watch-Weg geprueft (Vergleich nicht baubar)'); continue
            bv1, bv2 = md5s(v1, 'v:0'), md5s(v2, 'v:0'); ba1, ba2 = md5s(v1, 'a:0'), md5s(v2, 'a:0')
            dv = sum(1 for x, y in zip(bv1, bv2) if x != y) + abs(len(bv1) - len(bv2)); da = sum(1 for x, y in zip(ba1, ba2) if x != y) + abs(len(ba1) - len(ba2))
            L.append('Bilder %d/%d, abweichend %d; Tonpakete %d/%d, abweichend %d' % (len(bv1), len(bv2), dv, len(ba1), len(ba2), da))
            if dv:
                ab = [i for i, (x, y) in enumerate(zip(bv1, bv2)) if x != y]; L.append('  abweichende Bilder: erstes %d, letztes %d (bei %s fps)' % (ab[0], ab[-1], cfg['fps']) if ab else '  (nur Bildzahl)')
            import hashlib
            def h_(f):
                with open(f, 'rb') as fh: return hashlib.md5(fh.read()).hexdigest()
            ex = arbeit / 'Export'; px = W.PROJEKT / 'Export'; gl_ = an_ = fe_ = 0; diff_ = []
            for f in sorted(q for q in ex.rglob('*') if q.is_file()):
                r = f.relative_to(ex); g = px / r
                if not g.exists(): fe_ += 1; diff_.append('nur temporaer: %s' % r)
                elif f.stat().st_size == g.stat().st_size and h_(f) == h_(g): gl_ += 1
                else: an_ += 1; diff_.append('ANDERS: %s (temporaer %d B, Projekt %d B)' % (r, f.stat().st_size, g.stat().st_size))
            L.append('  Dateien temporaerer Export gegen Projekt-Export: %d gleich, %d anders, %d nur temporaer' % (gl_, an_, fe_)); L += ['    ' + x for x in diff_[:60]]
            L.append('ERGEBNIS: ' + ('OK (gleich)' if dv == 0 and da == 0 and bv1 else 'ABWEICHUNG'))
        except Exception:      # noqa: BLE001
            import traceback; L.append('ERGEBNIS: FEHLER'); L.append(traceback.format_exc())
        finally:
            shutil.rmtree(arbeit, ignore_errors=True); shutil.rmtree(outd, ignore_errors=True)
    rep.write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L)); print('Bericht:', rep)


if __name__ == '__main__':
    main()
