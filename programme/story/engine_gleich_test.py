"""Gleichheit + Tempo: dieselbe Szene (Fenster) mit dem bisherigen Weg (LEGECLO_POSE_SERVER=0, LEGECLO_GL_EINZELN=1) und mit dem neuen schnellen Weg
(dauerhafter Pose-Prozess, ein GL-Puffer je Figur) rechnen, beides libx264. Vergleich Bild fuer Bild (framemd5) und Ton (MD5), dazu die Zeit.
Bericht: Szene_Voll_Test\\engine_gleich_test.txt. Aufruf: python engine_gleich_test.py --root <Projekt> --resource <resource> [--szenen ...] [--bis 30]"""
import os, sys, argparse, subprocess, tempfile, time, shutil
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import temp_ort; temp_ort.setze()


def fmd5(p, sel):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(p), '-map', '0:' + sel, '-f', 'framemd5', '-'], capture_output=True, text=True)
    return [z.split(',')[-1].strip() for z in r.stdout.splitlines() if z and not z.startswith('#')]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--root', required=True); ap.add_argument('--resource', default=''); ap.add_argument('--szenen', default='cs_brunhild_03,cs_clreopatra_01,cs_baphomet_01')
    ap.add_argument('--bis', type=float, default=30.0); ap.add_argument('--size', default='1920x1080'); ap.add_argument('--fps', default='60'); ap.add_argument('--vergleich', default='alt', help='alt = bisheriger Weg (kein Pose-Server, GL je Teil) gegen neu; binaer = Posen als JSON gegen binaer')
    a = ap.parse_args(); root = Path(a.root)
    L = ['Engine gleich + Tempo %s  (%s, %s fps, 0-%.0f s, libx264, Vergleich %s)' % (time.strftime('%Y-%m-%d %H:%M:%S'), a.size, a.fps, a.bis, a.vergleich)]
    for n in [x.strip() for x in a.szenen.split(',') if x.strip()]:
        L.append(''); L.append('== %s ==' % n)
        f = next(iter(sorted((root / 'Skripte_Video').glob(n + '.evsc*'))), None) or next(iter(sorted((root / 'Export/Text/adv/scenario').glob(n + '.evsc'))), None)
        if f is None: L.append('Skript nicht gefunden'); continue
        td = Path(tempfile.mkdtemp(prefix='legeclo_gleich_')); erg = {}
        wege = (('bisher', dict(LEGECLO_POSE_SERVER='0', LEGECLO_GL_EINZELN='1')), ('neu', dict(LEGECLO_POSE_SERVER='1', LEGECLO_GL_EINZELN='0'))) if a.vergleich == 'alt' else ((('json', dict(LEGECLO_POSE_BINAER='0')), ('binaer', dict(LEGECLO_POSE_BINAER='1'))) if a.vergleich == 'binaer' else ((('sync', dict(LEGECLO_AUSLESEN_ASYNC='0')), ('async', dict(LEGECLO_AUSLESEN_ASYNC='1'))) if a.vergleich == 'async' else ((('ton_seriell', dict(LEGECLO_TON_PARALLEL='0')), ('ton_parallel', dict(LEGECLO_TON_PARALLEL='1'))) if a.vergleich == 'ton' else ((('pose_alt', dict(LEGECLO_POSE_ALT='1')), ('pose_neu', dict(LEGECLO_POSE_ALT='0'))) if a.vergleich == 'pose' else (('bg_ohne', dict(LEGECLO_BGOFF_CACHE='0')), ('bg_merken', dict(LEGECLO_BGOFF_CACHE='1')))))))
        for k, env_ in wege:
            out = td / (k + '.mp4'); env = dict(os.environ, PYTHONUNBUFFERED='1', LEGECLO_KODIERER='x264', **env_)
            t0 = time.time()
            p = subprocess.run([sys.executable, '-u', str(HERE / 'story_build.py'), str(f), str(out), '--root', str(root), '--resource', a.resource, '--t1', str(a.bis), '--fps', a.fps, '--size', a.size, '--subs', 'sidecar', '--jobs', '0'],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', env=env)
            du = time.time() - t0; zl = p.stdout.splitlines()
            for z in zl:
                if z.startswith('ffmpeg gefunden:'): os.environ['PATH'] = str(Path(z.split(':', 1)[1].strip()).parent) + os.pathsep + os.environ.get('PATH', '')
            if p.returncode != 0 or not out.exists(): L.append('%s: FEHLER Code %s' % (k, p.returncode)); L += ['  ' + z for z in zl[-12:]]; break
            st = [z for z in zl if z.startswith('[Zeit] Vorbereitung')] + [z for z in zl if z.startswith('[Zeit] Stueck') or z.startswith('[Zeit] Abschnitt')]
            L.append('%-6s %6.1f s gesamt  %s' % (k, du, ' | '.join(z.replace('[Zeit] ', '') for z in st[:3])))
            erg[k] = out
        if len(erg) == 2:
            k1, k2 = [w_[0] for w_ in wege]; v1, v2 = fmd5(erg[k1], 'v:0'), fmd5(erg[k2], 'v:0'); a1, a2 = fmd5(erg[k1], 'a:0'), fmd5(erg[k2], 'a:0')
            dv = sum(1 for x, y in zip(v1, v2) if x != y) + abs(len(v1) - len(v2)); da = sum(1 for x, y in zip(a1, a2) if x != y) + abs(len(a1) - len(a2))
            L.append('Bilder %d/%d abweichend %d; Tonpakete %d abweichend %d -> %s' % (len(v1), len(v2), dv, len(a1), da, 'GLEICH' if dv == 0 and da == 0 and v1 else 'ABWEICHUNG'))
        shutil.rmtree(td, ignore_errors=True)
    rep = root / 'Szene_Voll_Test' / 'engine_gleich_test.txt'; rep.write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L))


if __name__ == '__main__':
    main()
