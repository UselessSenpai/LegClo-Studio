"""Stichproben-Pruefung (erzeugt KEINE bleibenden Videos): rechnet aus zufaellig gewaehlten Szenen kurze Fenster wirklich zu Video (Standard 3 Fenster je 2 s, 480x270, 15 Bilder/s),
prueft sie und loescht alles wieder (nur temporaere Dateien). Ergebnis: eine einzige kleine Textdatei  <root>\\Szene_Voll_Test\\engine_stichprobe.txt
Geprueft je Fenster: Rendern ohne Abbruch (Abbruch mit Beleg-Meldung wird getrennt gezaehlt), Bildzahl = erwartet, Dauer, Zeitstempel (LEGECLO_PRUEFEN), Bild nicht ganz schwarz, Bild nicht eingefroren.
Aufruf:  python engine_stichprobe.py --root <LegeClo Project> [--resource <Ordner>] [--ordner Skripte_Video] [--filter cs_] [--anzahl 6] [--punkte 3] [--dauer 2] [--seed N]
Ohne --seed wechselt die Auswahl jeden Tag (so werden mit der Zeit alle Szenen gestreift); gleicher Seed = gleiche Auswahl."""
import sys, os, argparse, random, subprocess, tempfile, time, json, datetime, shutil
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import numpy as np
import story_render as s


def _werkzeuge_in_pfad():
    """ffprobe/ffmpeg liegen bei den Studio-Werkzeugen, nicht im Windows-PATH: ihren Ordner vorn in PATH eintragen (gilt auch fuer alle Unterprozesse). Fehlt ffprobe ganz: klarer Abbruch."""
    fp = s._ffprobe()
    if not fp:
        raise SystemExit('ffprobe nicht gefunden (weder im PATH noch in den tools-Ordnern des Studios) - Pruefung abgebrochen')
    d = str(Path(fp).parent)
    if d not in os.environ.get('PATH', '').split(os.pathsep):
        os.environ['PATH'] = d + os.pathsep + os.environ.get('PATH', '')


_werkzeuge_in_pfad()


def _probe(f):
    r = subprocess.run(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0', '-show_entries', 'stream=nb_read_frames,r_frame_rate:format=duration', '-of', 'json', str(f)], capture_output=True, text=True)
    try:
        o = json.loads(r.stdout); st = o['streams'][0]; a, b = st['r_frame_rate'].split('/')
        return int(st['nb_read_frames']), float(a) / float(b), float(o['format']['duration'])
    except Exception:
        return None


def _grau(f, W, H):
    """Alle Bilder als 32x18-Graustufen (n,18,32) - nur zum Pruefen (schwarz/eingefroren)."""
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(f), '-vf', 'scale=32:18,format=gray', '-f', 'rawvideo', '-'], capture_output=True)
    a = np.frombuffer(r.stdout, np.uint8)
    return a.reshape(-1, 18, 32) if a.size % 576 == 0 and a.size else None


def pruefe(mp4, n_soll, fps, dauer):
    """Liste von Befunden (leer = in Ordnung)."""
    bf = []
    if not Path(mp4).exists() or Path(mp4).stat().st_size == 0: return ['keine Videodatei erzeugt']
    p = _probe(mp4)
    if p is None: return ['Video nicht lesbar (ffprobe)']
    n, fr, d = p
    if n != n_soll: bf.append('Bildzahl %d statt %d' % (n, n_soll))
    if abs(fr - fps) > 0.01: bf.append('Bildrate %.3f statt %.3f' % (fr, fps))
    if abs(d - dauer) > 1.5 / fps: bf.append('Dauer %.3f s statt %.3f s' % (d, dauer))
    g = _grau(mp4, 32, 18)
    if g is None or len(g) != n: bf.append('Bilder nicht lesbar')
    else:
        if g.mean() < 6: bf.append('alle Bilder schwarz (Hinweis: kann gewollt sein, z. B. BLACK_FRAME)')
        elif len(g) > 4 and int(np.abs(g.astype(np.int16) - g[0].astype(np.int16)).max()) == 0: bf.append('Bild eingefroren (alle Bilder gleich; Hinweis: Standbild-Szene kann gewollt sein)')
    return bf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', required=True); ap.add_argument('--resource', default=''); ap.add_argument('--ordner', action='append'); ap.add_argument('--filter', default='')
    ap.add_argument('--anzahl', type=int, default=6); ap.add_argument('--punkte', type=int, default=3); ap.add_argument('--dauer', type=float, default=2.0)
    ap.add_argument('--size', default='480x270'); ap.add_argument('--fps', type=float, default=15.0); ap.add_argument('--seed', type=int, default=-1)
    ap.add_argument('--zeitgrenze', type=int, default=600, help='Sekunden je Fenster')
    a = ap.parse_args(); root = Path(a.root)
    seed = a.seed if a.seed >= 0 else datetime.date.today().toordinal()
    rnd = random.Random(seed)
    s.set_root(a.root); s.set_res(a.resource); s.ensure_node(); s.P['SPR_FPS'] = a.fps
    files = []
    for sub in (a.ordner or ['Skripte_Video']):
        files += sorted(x for x in (root / sub).rglob('*.evsc*') if 'Sicherung' not in str(x) and a.filter in x.name)
    seen = set(); fl = []
    for f in files:
        k = f.name.split('.evsc')[0]
        if k not in seen: seen.add(k); fl.append(f)
    print('%d Szenen zur Auswahl, Seed %d' % (len(fl), seed), flush=True)
    rnd.shuffle(fl)
    t_start = time.time(); tmpplan = Path(tempfile.gettempdir()) / 'LegeClo_Ablaufplaene'
    ok = bel = bad = 0; zeilen = []; gepruft = 0
    env = dict(os.environ, LEGECLO_PRUEFEN='1')
    for f in fl:
        if gepruft >= a.anzahl: break
        nm = f.name.split('.evsc')[0]
        try: sc = s.Scene(str(f), 'ab_997_black', pruefen=True)
        except s.LayoutNichtBelegt as ex:
            zeilen.append('  Aufbau-Abbruch (Beleg fehlt, zaehlt nicht als Stichprobe)  %-40s %s' % (nm, str(ex)[:200])); continue
        except Exception as ex:
            bad += 1; gepruft += 1; zeilen.append('  FEHLER beim Aufbau  %-40s %s: %s' % (nm, type(ex).__name__, str(ex)[:200])); continue
        gepruft += 1
        total = float(sc.total); dau = min(a.dauer, max(0.5, total))
        pts = [max(0.0, min(total - dau, total * (i + 0.5) / a.punkte - dau / 2)) for i in range(a.punkte)]
        ev = [e['t'] for e in sc.ev if e.get('k') not in ('text', 'bg', 'bgm', 'se', 'voice') and 0 <= e['t'] <= total - dau]
        if ev: pts.append(rnd.choice(ev))      # ein Fenster direkt an einem Ereignis (Effekt, Zoom, Wackeln ...)
        for t0 in pts:
            n_soll = int(round(dau * a.fps)); t1 = t0 + n_soll / a.fps
            with tempfile.TemporaryDirectory(prefix='legeclo_sp_') as td:
                out = Path(td) / 'f.mp4'
                cmd = [sys.executable, str(HERE / 'story_build.py'), str(f), str(out), '--root', a.root, '--resource', a.resource, '--t0', '%.4f' % t0, '--t1', '%.4f' % t1, '--fps', str(a.fps), '--size', a.size, '--subs', 'none']
                try: r = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=a.zeitgrenze, cwd=td); rc = r.returncode; txt = (r.stdout or '') + (r.stderr or '')
                except subprocess.TimeoutExpired: rc = -9; txt = 'Zeitgrenze %d s ueberschritten' % a.zeitgrenze
                kopf = '%-40s %7.2f-%7.2f s' % (nm, t0, t1)
                if rc != 0:
                    letzte = [l for l in txt.splitlines() if l.strip() and not l.startswith('Hinweis')][-1:] or ['(keine Meldung)']
                    if 'kein Clip' in txt or 'Abbruch' in txt or rc == 3: bel += 1; zeilen.append('  Abbruch mit Meldung  %s  %s' % (kopf, letzte[0][:230]))
                    else: bad += 1; zeilen.append('  FEHLER  %s  rc=%s  %s' % (kopf, rc, letzte[0][:230]))
                    continue
                bf = pruefe(out, n_soll, a.fps, n_soll / a.fps)
                if bf: bad += 1; zeilen.append('  BEFUND  %s  %s' % (kopf, '; '.join(bf)))
                else: ok += 1; zeilen.append('  ok  %s' % kopf)
        print('%s fertig (%d/%d)' % (nm, gepruft, a.anzahl), flush=True)
    # aufraeumen: voruebergehende Ablaufplaene dieser Stichprobe (nur Dateien, die waehrend des Laufs entstanden sind)
    try:
        for q in tmpplan.glob('*_ablaufplan.md'):
            if q.stat().st_mtime >= t_start - 1: q.unlink()
    except OSError: pass
    L = ['Stichproben-Pruefung %s, Seed %d: %d Szenen, %.0f s' % (datetime.datetime.now().strftime('%d.%m.%Y %H:%M'), seed, gepruft, time.time() - t_start),
         'Fenster ok: %d | Abbruch mit Beleg-Meldung: %d | Fehler/Befund: %d' % (ok, bel, bad), ''] + zeilen
    outp = root / 'Szene_Voll_Test' / 'engine_stichprobe.txt'
    try: outp.parent.mkdir(exist_ok=True); outp.write_text('\n'.join(L) + '\n', encoding='utf8')
    except OSError as ex: print('Bericht nicht geschrieben:', ex)
    print('\n'.join(L)); print('Gespeichert:', outp)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
