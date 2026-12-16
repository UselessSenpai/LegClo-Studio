"""Test Live-Wiedergabe (story_build --live): rendert ein kurzes Fenster einer Szene, misst, wann das erste Live-Stueck da war, und vergleicht die Live-Liste
(live.m3u8) Bild fuer Bild-Zahl und Dauer mit dem fertigen Video. Alles temporaer (wird am Ende geloescht). Bericht: <root>\\Szene_Voll_Test\\live_test.txt
Aufruf: python live_test.py --root <LegeClo Project> --resource <resource> [--szene cs_brunhild_03] [--bis 40]"""
import os, sys, argparse, subprocess, tempfile, time, shutil, re
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent)); import temp_ort; temp_ort.setze()


def frames(p, sel):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', sel, '-count_packets', '-show_entries', 'stream=nb_read_packets', '-of', 'csv=p=0', str(p)], capture_output=True, text=True)
    return int((r.stdout.split() or ['0'])[0].split(',')[0] or 0)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--root', required=True); ap.add_argument('--resource', default=''); ap.add_argument('--szene', default='cs_brunhild_03'); ap.add_argument('--bis', type=float, default=40.0)
    a = ap.parse_args(); root = Path(a.root)
    f = next(iter(sorted((root / 'Skripte_Video').glob(a.szene + '.evsc*'))), None)
    L = ['Live-Test %s (0 - %.0f s)' % (a.szene, a.bis)]
    if f is None: L.append('Skript nicht gefunden')
    else:
        td = Path(tempfile.mkdtemp(prefix='legeclo_livetest_')); out = td / (a.szene + '.mp4'); live = td / 'live'
        cmd = [sys.executable, '-u', str(HERE / 'story_build.py'), str(f), str(out), '--root', str(root), '--resource', a.resource, '--t1', str(a.bis), '--fps', '30', '--size', '960x540', '--subs', 'sidecar', '--live', str(live), '--jobs', '0']
        t0 = time.time(); t_live = None; letzte = []
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
        for l in p.stdout:
            if l.startswith('@@LIVE ') and t_live is None: t_live = time.time() - t0
            if l.startswith('ffmpeg gefunden:'):      # story_build fand ffmpeg in einem Tool-Ordner: denselben Ordner fuer ffprobe hier benutzen
                os.environ['PATH'] = str(Path(l.split(':', 1)[1].strip()).parent) + os.pathsep + os.environ.get('PATH', '')
            if not l.startswith('@@P'): letzte.append(l.rstrip()); letzte = letzte[-25:]
        code = p.wait(); t_all = time.time() - t0
        L.append('story_build Code %s, Dauer %.1f s, erstes Live-Stueck nach %s s' % (code, t_all, ('%.1f' % t_live) if t_live else 'NIE'))
        m3u = live / 'live.m3u8'
        if code == 0 and out.exists() and m3u.exists():
            txt = m3u.read_text(encoding='utf8'); seg = re.findall(r'#EXTINF:([0-9.]+),', txt)
            fv, fa = frames(out, 'v:0'), frames(out, 'a:0'); lv = frames(m3u, 'v:0')
            L.append('fertiges Video: %d Bilder; Live-Liste: %d Bilder in %d Stuecken (Summe EXTINF %.3f s), ENDLIST %s, live.ass %s' % (fv, lv, len(seg), sum(map(float, seg)), 'ja' if '#EXT-X-ENDLIST' in txt else 'NEIN', 'ja' if (live / 'live.ass').exists() else 'nein'))
            L.append('ERGEBNIS: %s' % ('OK' if (fv == lv and '#EXT-X-ENDLIST' in txt and t_live) else 'ABWEICHUNG'))
        else:
            L.append('ERGEBNIS: FEHLER'); L += ['  ' + x for x in letzte]
        shutil.rmtree(td, ignore_errors=True)
    (root / 'Szene_Voll_Test' / 'live_test.txt').write_text('\n'.join(L) + '\n', encoding='utf8'); print('\n'.join(L))


if __name__ == '__main__':
    main()
