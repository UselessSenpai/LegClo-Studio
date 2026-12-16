"""NUR MESSEN: Gesamtzeit von story_build je Einstellung (Arbeitsprozesse --jobs, gleichzeitige ffmpeg-Teile --parallel), dieselbe Szene, gleiches Ergebnis wird geprueft (framemd5).
Bericht: Szene_Voll_Test\\tempo_test.txt. Aufruf: python tempo_test.py --root <Projekt> --resource <resource> [--szene cs_brunhild_03] [--bis 60] [--jobs 2,4,6,8]"""
import os, sys, argparse, subprocess, tempfile, time, shutil
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import temp_ort; temp_ort.setze()


def fmd5(p):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(p), '-map', '0:v:0', '-f', 'framemd5', '-'], capture_output=True, text=True)
    return [z.split(',')[-1].strip() for z in r.stdout.splitlines() if z and not z.startswith('#')]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--root', required=True); ap.add_argument('--resource', default=''); ap.add_argument('--szene', default='cs_brunhild_03')
    ap.add_argument('--bis', type=float, default=60.0); ap.add_argument('--varianten', default='x264:1,x264:2,x264:4,nvenc:4', help='Kodierer:Arbeitsprozesse (0 = automatisch)'); ap.add_argument('--size', default='1920x1080'); ap.add_argument('--fps', default='60')
    a = ap.parse_args(); root = Path(a.root)
    f = next(iter(sorted((root / 'Skripte_Video').glob(a.szene + '.evsc*'))), None) or next(iter(sorted((root / 'Export/Text/adv/scenario').glob(a.szene + '.evsc'))), None)
    L = ['Tempo-Test %s  %s  (%s, %s fps, 0-%.0f s, Posen binaer)' % (time.strftime('%Y-%m-%d %H:%M:%S'), a.szene, a.size, a.fps, a.bis)]; ref = None
    for v_ in [x.strip() for x in a.varianten.split(',') if x.strip()]:
        kod, j = v_.split(':'); j = int(j)
        td = Path(tempfile.mkdtemp(prefix='legeclo_tempo_')); out = td / 'o.mp4'; env = dict(os.environ, PYTHONUNBUFFERED='1', LEGECLO_KODIERER=kod, LEGECLO_POSE_BINAER='1')
        t0 = time.time()
        p = subprocess.run([sys.executable, '-u', str(HERE / 'story_build.py'), str(f), str(out), '--root', str(root), '--resource', a.resource, '--t1', str(a.bis), '--fps', a.fps, '--size', a.size, '--subs', 'sidecar', '--jobs', str(j)],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', env=env)
        du = time.time() - t0; zl = p.stdout.splitlines()
        for z in zl:
            if z.startswith('ffmpeg gefunden:'): os.environ['PATH'] = str(Path(z.split(':', 1)[1].strip()).parent) + os.pathsep + os.environ.get('PATH', '')
        if p.returncode or not out.exists(): L.append('%s jobs %d: FEHLER %s' % (kod, j, p.returncode)); L += ['  ' + z for z in zl[-8:]]; shutil.rmtree(td, ignore_errors=True); continue
        m = fmd5(out); ref = ref or (m if kod == 'x264' else None)
        vor = next((z for z in zl if 'Vorbereitung' in z), '')
        kod_ = next((z for z in zl if z.startswith('Kodierer:')), '?'); L.append('%s jobs %d (%s): %.1f s gesamt = %.2f ms/Bild (%d Bilder), Bild gleich wie erster Lauf: %s | %s' % (kod, j, kod_, du, du * 1000 / max(len(m), 1), len(m), m == ref, vor.replace('[Zeit] ', '')))
        L += ['    ' + z.replace('[Zeit] ', '') for z in zl if z.startswith('[Zeit]') and not z.startswith('[Zeit] Stueck')][:30]
        shutil.rmtree(td, ignore_errors=True)
    rep = root / 'Szene_Voll_Test' / 'tempo_test.txt'; rep.write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L))


if __name__ == '__main__':
    main()
