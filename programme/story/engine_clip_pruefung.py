"""Alle-Clips-Pruefung: rechnet JEDE baubare Szene komplett (Bild + Ton, kleine Groesse, 15 Bilder/s) zu einem TEMPORAEREN Video, prueft es und loescht es sofort wieder.
Alles, was nicht glatt durchlaeuft, kommt gesammelt in EINE Datei:  <root>\\Szene_Voll_Test\\engine_fehler.txt  (nach Fehlerart gruppiert, je Art ein Beispiel-Protokoll) - zum Analysieren und Beheben.
Fortsetzbar: Stand in <root>\\Szene_Voll_Test\\engine_clips_stand.json (je Szene ok/Fehler + Engine-Stand). Reihenfolge: nie geprueft -> Fehler (nach Korrektur erneut) -> ok mit aelterem Engine-Stand.
Aufruf:  python engine_clip_pruefung.py --root <LegeClo Project> [--resource <Ordner>] [--ordner Skripte_Video] [--filter cs_] [--zeit 120] [--max N] [--neu] [--size 480x270] [--fps 15]
  --zeit   Minuten pro Lauf (dann sauber beenden, naechster Lauf macht weiter); 0 = bis alle durch sind
  --neu    Stand vergessen, alles von vorn
Fehlende Quelldateien werden (wie in der echten Produktion) aus resource in den Export-Zwischenspeicher geholt; sonst entstehen keine bleibenden Dateien."""
import sys, os, argparse, subprocess, tempfile, time, json, re, hashlib, datetime
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import numpy as np
import story_render as s
import temp_ort; temp_ort.setze()      # Testvideos/Ablaufplaene auf das Projektlaufwerk statt C:\\...\\Temp
import belege
from engine_stichprobe import _probe, _grau


def engine_stand():
    h = hashlib.sha1()
    for p in sorted(list(HERE.glob('*.py')) + list(HERE.glob('*.json')) + [HERE.parent / 'scene_audio.py', HERE.parent / 'acbcues.py']):
        try: st = p.stat(); h.update(('%s:%d:%d' % (p.name, st.st_size, int(st.st_mtime))).encode())
        except OSError: pass
    return h.hexdigest()[:10]


def _dauer_audio(f):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a:0', '-show_entries', 'stream=duration', '-of', 'csv=p=0', str(f)], capture_output=True, text=True)
    try: return float(r.stdout.strip().split(',')[0])
    except ValueError: return None


def _kontext(ev, t):
    """Was laut Skript zur Zeit t (s) im Bild ist: letzte Ereignisse Film/Standbild/Hintergrund/Blende vor t (nur Namen, kein Bildinhalt)."""
    out = []
    for e in ev or []:
        if e.get('t', 0) <= t and e.get('k') in ('movie', 'still', 'stillout', 'bg', 'movie_stop'):
            out.append('%s %s @%.1f' % (e['k'], e.get('name', e.get('slot', '')), e['t']))
    return '; '.join(out[-3:])


def pruefe_clip(mp4, fps, total, ev=None):
    """Befunde (leer = in Ordnung)."""
    bf = []
    if not Path(mp4).exists() or Path(mp4).stat().st_size == 0: return ['keine Videodatei erzeugt']
    p = _probe(mp4)
    if p is None: return ['Video nicht lesbar (ffprobe)']
    n, fr, d = p
    if abs(fr - fps) > 0.01: bf.append('Bildrate %.3f statt %.3f' % (fr, fps))
    if abs(n - d * fps) > 1.5: bf.append('Bildzahl %d passt nicht zur Dauer %.3f s' % (n, d))
    if abs(n - total * fps) > 3: bf.append('Bildzahl %d, Szene laut Skript %.2f s = %.0f Bilder' % (n, total, total * fps))
    ad = _dauer_audio(mp4)
    if ad is None: bf.append('keine Tonspur')
    elif abs(ad - d) > 0.15: bf.append('Ton %.3f s, Bild %.3f s' % (ad, d))
    g = _grau(mp4, 32, 18)
    if g is None or len(g) != n: bf.append('Bilder nicht lesbar')
    else:
        m = g.reshape(len(g), -1).mean(1)
        if m.max() < 6: bf.append('alle Bilder schwarz')
        else:
            dunkel = m < 6; lauf = best = ende = 0
            for i, x in enumerate(dunkel):
                lauf = lauf + 1 if x else 0
                if lauf > best: best = lauf; ende = i
            if best > 10 * fps:
                t0s = (ende - best + 1) / fps; bf.append('Hinweis: %.1f s am Stueck schwarz, ab %.1f s (laut Skript: %s)' % (best / fps, t0s, _kontext(ev, t0s) or '-'))
        if len(g) > 4 and int(np.abs(g.astype(np.int16) - g[0].astype(np.int16)).max()) == 0: bf.append('Hinweis: Bild die ganze Zeit eingefroren')
    return bf


ROOT_STR = ['']


def klasse(txt, nm):
    t = txt.replace(nm, '<Szene>')
    for r_ in ROOT_STR:
        if r_: t = t.replace(r_, '<root>').replace(r_.replace('\\', '/'), '<root>')
    t = re.sub(r'[A-Za-z]:\\[^ ]+|/[^ ]*/[^ ]+', '<Pfad>', t)
    t = re.sub(r'\d+(\.\d+)?', 'N', t)
    return re.sub(r'\s+', ' ', t)[:170]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', required=True); ap.add_argument('--resource', default=''); ap.add_argument('--ordner', action='append'); ap.add_argument('--filter', default='')
    ap.add_argument('--zeit', type=float, default=0.0); ap.add_argument('--max', type=int, default=0); ap.add_argument('--neu', action='store_true')
    ap.add_argument('--size', default='480x270'); ap.add_argument('--fps', type=float, default=15.0); ap.add_argument('--zeitgrenze', type=int, default=3600, help='Sekunden je Szene')
    ap.add_argument('--fenster', default='', help='nur zum Testen: A,B = nur dieses Zeitfenster rendern')
    a = ap.parse_args(); root = Path(a.root); ROOT_STR[0] = str(root)
    s.set_root(a.root); s.set_res(a.resource); s.ensure_node(); s.P['SPR_FPS'] = a.fps
    files = []
    for sub in (a.ordner or ['Skripte_Video']):
        files += sorted(x for x in (root / sub).rglob('*.evsc*') if 'Sicherung' not in str(x) and a.filter in x.name)
    seen = set(); fl = []
    for f in files:
        k = f.name.split('.evsc')[0]
        if k not in seen: seen.add(k); fl.append(f)
    ST = root / 'Szene_Voll_Test' / 'engine_clips_stand.json'; ST.parent.mkdir(exist_ok=True)
    stand = {} if a.neu or not ST.exists() else json.loads(ST.read_text(encoding='utf8'))
    es = engine_stand()
    def rang(f):
        e = stand.get(f.name.split('.evsc')[0])
        return 0 if not e else (1 if e['status'] != 'ok' else (2 if e['engine'] != es else 3))
    todo = sorted(fl, key=lambda f: (rang(f), f.name)); todo = [f for f in todo if rang(f) < 3]
    if a.max: todo = todo[:a.max]
    print('%d Szenen, davon %d zu pruefen (Engine-Stand %s)' % (len(fl), len(todo), es), flush=True)
    t_start = time.time(); env = dict(os.environ, LEGECLO_PRUEFEN='1'); tmpplan = Path(tempfile.gettempdir()) / 'LegeClo_Ablaufplaene'; beispiele = {}

    def schreibe():
        ST.write_text(json.dumps(stand, ensure_ascii=False, indent=0, sort_keys=True), encoding='utf8')
        kl = {}
        for nm, e in stand.items():
            if e['status'] != 'ok': kl.setdefault(e['klasse'], []).append((nm, e))
        ok = sum(1 for e in stand.values() if e['status'] == 'ok')
        L = ['Alle-Clips-Pruefung %s - Engine-Stand %s: %d Szenen im Stand, %d ok, %d mit Meldung (%d Arten)' % (datetime.datetime.now().strftime('%d.%m.%Y %H:%M'), es, len(stand), ok, len(stand) - ok, len(kl)),
             'Art: BEFUND/FEHLER = Engine/Pruefung muss untersucht werden; ABBRUCH = Datenbeleg fehlt (Meldung der Engine, kein Clip).', '']
        for k, v in sorted(kl.items(), key=lambda x: -len(x[1])):
            art = v[0][1]['status']
            L.append('[%s] %d Szene(n): %s' % (art, len(v), k)); L.append('   Szenen: ' + ', '.join(n for n, _ in sorted(v)[:25]) + (' ...' if len(v) > 25 else ''))
            ex = sorted(v)[0]; L.append('   Beispiel %s (Fenster %s):' % (ex[0], ex[1].get('fenster', 'ganz')))
            L += ['      ' + l for l in ex[1].get('log', [])]; L.append('')
        hw = sorted((nm, e) for nm, e in stand.items() if e['status'] == 'ok' and e.get('log'))
        if hw:
            L.append('[HINWEIS] %d Szene(n) ok, aber auffaellig (zum Gegenpruefen, kein Fehler):' % len(hw))
            for nm, e in hw[:60]:
                L.append('   %s: %s' % (nm, ' | '.join(e['log'])[:300]))
            L.append('')
        (root / 'Szene_Voll_Test' / 'engine_fehler.txt').write_text('\n'.join(L) + '\n', encoding='utf8')

    for i, f in enumerate(todo):
        if a.zeit and (time.time() - t_start) > a.zeit * 60: print('Zeit fuer diesen Lauf um - Rest beim naechsten Lauf'); break
        nm = f.name.split('.evsc')[0]; t_a = time.time(); rec = dict(engine=es, datum=datetime.datetime.now().strftime('%Y-%m-%d %H:%M'))
        try: sc = s.Scene(str(f), 'ab_997_black', pruefen=True); total = float(sc.total)
        except (s.LayoutNichtBelegt, belege.NichtBelegt) as ex:      # fehlender Datenbeleg (auch belege.NichtBelegt, z. B. nicht umgesetzter Befehl) = ABBRUCH, kein Engine-Fehler
            m = str(ex); rec.update(status='ABBRUCH', klasse=klasse(m, nm), log=[m[:400]], fenster='Aufbau'); stand[nm] = rec; continue
        except Exception as ex:
            m = '%s: %s' % (type(ex).__name__, ex); rec.update(status='FEHLER', klasse=klasse(m, nm), log=[m[:400]], fenster='Aufbau'); stand[nm] = rec; continue
        with tempfile.TemporaryDirectory(prefix='legeclo_cp_') as td:
            out = Path(td) / 'c.mp4'
            cmd = [sys.executable, str(HERE / 'story_build.py'), str(f), str(out), '--root', a.root, '--resource', a.resource, '--fps', str(a.fps), '--size', a.size, '--subs', 'none']
            t0 = 0.0; tt = total
            if a.fenster: t0, tt = [float(x) for x in a.fenster.split(',')]; cmd += ['--t0', str(t0), '--t1', str(tt)]; rec['fenster'] = a.fenster
            try: r = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=a.zeitgrenze, cwd=td); rc = r.returncode; txt = (r.stdout or '') + (r.stderr or '')
            except subprocess.TimeoutExpired: rc = -9; txt = 'Zeitgrenze %d s ueberschritten' % a.zeitgrenze
            zeilen = [l for l in txt.splitlines() if l.strip() and not l.startswith('Hinweis') and not l.startswith('@@')]
            if rc != 0:
                letzte = zeilen[-1] if zeilen else '(keine Meldung)'
                art = 'ABBRUCH' if ('kein Clip' in txt or 'Abbruch' in txt or rc == 3) and 'Traceback' not in letzte else 'FEHLER'
                if art == 'ABBRUCH' and 'Traceback' in txt and 'RuntimeError' not in letzte and 'LayoutNichtBelegt' not in letzte and 'NichtBelegt' not in letzte: art = 'FEHLER'
                rec.update(status=art, klasse=klasse(letzte, nm), log=[l[:300] for l in zeilen[-14:]])
            else:
                bf = pruefe_clip(out, a.fps, (tt - t0), getattr(sc, 'ev', None))
                bf_hart = [b for b in bf if not b.startswith('Hinweis')]
                if bf_hart: rec.update(status='BEFUND', klasse=klasse('; '.join(bf_hart), nm), log=bf)
                else: rec.update(status='ok', klasse='', log=bf)
        rec['sekunden'] = int(time.time() - t_a); stand[nm] = rec
        print('%d/%d %-40s %s (%d s)' % (i + 1, len(todo), nm, rec['status'], rec['sekunden']), flush=True)
        if (i + 1) % 5 == 0: schreibe()
    try:
        for q in tmpplan.glob('*_ablaufplan.md'):
            if q.stat().st_mtime >= t_start - 1: q.unlink()
    except OSError: pass
    schreibe()
    n_ok = sum(1 for e in stand.values() if e['status'] == 'ok'); print('Fertig: %d von %d Szenen im Stand ok. Meldungen: %s' % (n_ok, len(stand), root / 'Szene_Voll_Test' / 'engine_fehler.txt'))


if __name__ == '__main__':
    main()
