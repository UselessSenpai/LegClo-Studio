"""Kodierer-Vergleich: dieselbe Szene (Fenster) einmal mit libx264 (wie bisher) und einmal mit dem erkannten Hardware-Kodierer rechnen.
Prueft Bildzahl, Ton gleich (MD5), Bild-Aehnlichkeit (SSIM/PSNR zwischen beiden) und misst die Zeit. Alles temporaer. Bericht: Szene_Voll_Test\\kodierer_vergleich.txt
Aufruf: python kodierer_vergleich.py --root <Projekt> --resource <resource> [--szenen cs_brunhild_03,cs_clreopatra_01] [--bis 60] [--size 1920x1080] [--fps 60]"""
import os, sys, argparse, subprocess, tempfile, time, shutil, re
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import temp_ort; temp_ort.setze()


def n_bilder(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-count_packets', '-show_entries', 'stream=nb_read_packets', '-of', 'csv=p=0', str(p)], capture_output=True, text=True)
    return int((r.stdout.split() or ['0'])[0].split(',')[0] or 0)


def ton(p):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(p), '-map', '0:a:0', '-f', 'md5', '-'], capture_output=True, text=True); return r.stdout.strip()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--root', required=True); ap.add_argument('--resource', default=''); ap.add_argument('--szenen', default='cs_brunhild_03,cs_clreopatra_01')
    ap.add_argument('--bis', type=float, default=60.0); ap.add_argument('--size', default='1920x1080'); ap.add_argument('--fps', default='60')
    a = ap.parse_args(); root = Path(a.root)
    L = ['Kodierer-Vergleich %s  (%s, %s fps, 0-%.0f s, Qualitaet large)' % (time.strftime('%Y-%m-%d %H:%M:%S'), a.size, a.fps, a.bis)]
    for n in [x.strip() for x in a.szenen.split(',') if x.strip()]:
        L.append(''); L.append('== %s ==' % n)
        f = next(iter(sorted((root / 'Skripte_Video').glob(n + '.evsc*'))), None) or next(iter(sorted((root / 'Export/Text/adv/scenario').glob(n + '.evsc'))), None)
        if f is None: L.append('Skript nicht gefunden'); continue
        td = Path(tempfile.mkdtemp(prefix='legeclo_kod_')); erg = {}
        for k in ('x264', 'auto'):
            out = td / ('%s.mp4' % k); env = dict(os.environ, PYTHONUNBUFFERED='1')
            env['LEGECLO_KODIERER'] = 'x264' if k == 'x264' else 'auto'
            t0 = time.time()
            p = subprocess.run([sys.executable, '-u', str(HERE / 'story_build.py'), str(f), str(out), '--root', str(root), '--resource', a.resource, '--t1', str(a.bis), '--fps', a.fps, '--size', a.size, '--subs', 'sidecar', '--jobs', '0'],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', env=env)
            du = time.time() - t0; zl = p.stdout.splitlines()
            for z in zl:
                if z.startswith('ffmpeg gefunden:'): os.environ['PATH'] = str(Path(z.split(':', 1)[1].strip()).parent) + os.pathsep + os.environ.get('PATH', '')
            kod = next((z for z in zl if z.startswith('Kodierer:')), '?'); zeit = [z for z in zl if z.startswith('[Zeit] Abschnitte gesamt') or z.startswith('[Zeit] Vorbereitung')]
            if p.returncode != 0 or not out.exists():
                L.append('%s: FEHLER Code %s' % (k, p.returncode)); L += ['  ' + z for z in zl if re.search(r'nvenc|NVENC|Encode|encoder|No space|Error|error', z)][:20]; L += ['  ' + z for z in zl[-12:]]; break
            nb = n_bilder(out); erg[k] = out
            L.append('%-5s %-18s %6.1f s gesamt, %d Bilder, %.2f ms/Bild, %.1f MB  %s' % (k, kod, du, nb, du * 1000 / max(nb, 1), out.stat().st_size / 1e6, ' | '.join(zeit)))
        if len(erg) == 2:
            r = subprocess.run(['ffmpeg', '-v', 'info', '-i', str(erg['auto']), '-i', str(erg['x264']), '-lavfi', '[0:v][1:v]ssim;[0:v][1:v]psnr', '-f', 'null', '-'], capture_output=True, text=True).stderr
            s_ = re.search(r'SSIM.*All:([0-9.]+)', r); p_ = re.search(r'PSNR.*average:([0-9.inf]+)', r)
            L.append('Aehnlichkeit Hardware gegen x264: SSIM %s, PSNR %s dB; Bildzahl gleich: %s; Ton gleich: %s' % (s_.group(1) if s_ else '?', p_.group(1) if p_ else '?', n_bilder(erg['auto']) == n_bilder(erg['x264']), ton(erg['auto']) == ton(erg['x264'])))
        shutil.rmtree(td, ignore_errors=True)
    rep = root / 'Szene_Voll_Test' / 'kodierer_vergleich.txt'; rep.write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L))


if __name__ == '__main__':
    main()
