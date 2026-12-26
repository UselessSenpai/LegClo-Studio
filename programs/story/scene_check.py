"""Universelle Pruefung fuer JEDE Story-Szene / jeden "Von Anfang An"-Schnipsel (Skript cs_*.evsc / sc_*.evsc).
Eine Engine (story_render.Scene), Ausgabe-Aufwand nach den Anforderungen der Szene (Stufe 1..4 aus commands.py).
Die Pruefung kennt keine Sonderfaelle einer bestimmten Szene; sie leitet alles aus dem Skript ab:
  1. Befehle      jeder Skriptbefehl muss im Register (commands.py) stehen und Status B haben - sonst gesperrt
  2. Belege       jeder dafuer noetige Wert muss in evidence.py B sein (sonst Abbruch statt Schaetzung)
  3. Dateien      alle gebrauchten Teile (Stimmen-Cues, Figuren, Hintergruende, Standbilder, Filme, Effekte, Musik, Kampfkarte)
  4. Zeitachse    Skriptzeit laeuft vorwaerts, jede Stimme hat eine Laenge (ACB-Cue), Layout-Konflikte (LayoutNichtBelegt) = gesperrt
  5. Abgleich     (nur auf Wunsch) Aufnahme gegen Zeitachse ueber die Stimmzeilen - NUR Kontrolle, nie Produktionswert
Aufruf:   python scene_check.py <szene|alle> [--aufnahme video.mp4] [--bericht ordner]
"""
import os, sys, json, re
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))

STUFEN = {1: 'Stage 1 - text/sound/fades', 2: 'Stage 2 - with characters/stills/movie', 3: 'Stage 3 - with effects/camera/movement', 4: 'Stage 4 - with battle card'}


def _sr(export):
    os.environ['LEGECLO_ROOT'] = str(Path(export).parent)
    import story_render as s
    s.set_root(Path(export).parent)
    return s


def pruefe(export, stem, resource=None):
    """Pruefung einer Szene. Ergebnis: dict(stem, bereit, gruende[], stufe, befehle, nicht_behandelt, offen, dateien, dauer, zeilen)."""
    export = Path(export); s = _sr(export)
    sp = export / 'Text/adv/scenario' / (stem + '.evsc')
    r = dict(stem=stem, bereit=False, gruende=[], stufe=0, befehle=[], nicht_behandelt=[], offen=[], dateien=[], dauer=0.0, zeilen=0)
    if not sp.exists():
        r['gruende'].append('Script missing'); return r
    try:
        sc = s.Scene(str(sp))
    except s.LayoutNichtBelegt as e:
        r['gruende'].append('Layout without evidence: %s' % e); return r
    except Exception as e:  # noqa: BLE001
        r['gruende'].append('Script cannot be evaluated: %s: %s' % (type(e).__name__, e)); return r
    r.update(stufe=sc.stufe, befehle=sc.befehle, nicht_behandelt=sc.nicht_behandelt, offen=sc.offen, dauer=sc.total, zeilen=sum(1 for e in sc.ev if e['k'] == 'text'))
    if sc.nicht_behandelt: r['gruende'].append('Commands not implemented: ' + ', '.join(sc.nicht_behandelt))
    import evidence
    for n in sc.offen: r['gruende'].append('Evidence open: %s' % n)
    # Zeitachse: monoton, Stimmenlaengen
    last = -1.0
    for e in sc.ev:
        if e['t'] < last - 1e-9: r['gruende'].append('Timeline runs backwards at %.2f s (%s)' % (e['t'], e['k'])); break
        last = e['t']
    try:
        s.compile_script(str(sp), lengths=True)
    except s.LayoutNichtBelegt as e:
        r['gruende'].append('Voice/layout length without evidence: %s' % e)
    # Dateien (Spieldaten)
    import story_need
    try:
        for g, n, z in story_need.checklist(export, stem, resource):
            r['dateien'].append((g, n, z))
            if z == 'missing': r['gruende'].append('File missing: %s %s' % (g, n))
    except Exception as e:  # noqa: BLE001
        r['gruende'].append('File check failed: %s' % e)
    r['ready'] = not r['gruende']
    return r


def alle(export, resource=None):
    export = Path(export)
    return [pruefe(export, p.stem, resource) for p in sorted((export / 'Text/adv/scenario').glob('*.evsc'))]


def bericht_md(res):
    L = ['# Check report %s' % res['stem'], '', '- Result: **%s**' % ('READY' if res['ready'] else 'BLOCKED (no clip)'),
         '- Effort: %s' % STUFEN.get(res['stufe'], '-'), '- Length according to the script: %.1f s, %d text lines' % (res['dauer'], res['zeilen']),
         '- Commands: %s' % ', '.join(res['befehle'])]
    if res['gruende']:
        L += ['', '## Reasons', ''] + ['- ' + g for g in res['gruende']]
    if res['dateien']:
        L += ['', '## Files', ''] + ['- %s %s: %s' % x for x in res['dateien']]
    return '\n'.join(L) + '\n'


# ---------------------------------------------------------------------------------- Abgleich mit einer Aufnahme (nur Kontrolle)
def abgleich(export, stem, aufnahme, suche=(0.0, 180.0), min_korr=0.9, schwelle=0.15, sprache_fs=16000):
    """Vergleicht die Zeitachse der Szene mit einer Aufnahme: jede Stimmzeile wird (ueber ihre WAV aus den Spieldaten) im Ton der Aufnahme gesucht.
    Gibt je Zeile den Versatz (Aufnahme - Modell) und die Spruenge zwischen aufeinanderfolgenden Zeilen samt Befehlen dazwischen.
    Keine Rueckwirkung auf die Produktion: das Ergebnis dient nur der Kontrolle (Regel: Aufnahmen nur zum Annaehern/Pruefen)."""
    import subprocess, tempfile, wave, numpy as np
    from math import gcd
    from scipy.signal import resample_poly, stft
    export = Path(export); s = _sr(export)
    sp = export / 'Text/adv/scenario' / (stem + '.evsc')
    ev, total = s.compile_script(str(sp))
    CL = s.cue_len(stem)
    FS = sprache_fs
    tmp = Path(tempfile.mkdtemp()) / 'rec.wav'
    dur = total + suche[1] + 30
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(aufnahme), '-t', str(dur), '-ac', '1', '-ar', str(FS), str(tmp)], check=True)

    def rd(p):
        w = wave.open(str(p)); r = w.getframerate(); c = w.getnchannels(); a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32).reshape(-1, c).mean(1); w.close()
        if r != FS: g = gcd(r, FS); a = resample_poly(a, FS // g, r // g)
        return a

    def feat(a):
        f, t, Z = stft(a, FS, nperseg=400, noverlap=240)
        P = np.abs(Z) ** 2; ed = np.geomspace(200, 6000, 25)
        return np.log(np.array([P[(f >= ed[i]) & (f < ed[i + 1])].sum(0) for i in range(24)]) + 1e-3).T      # Frames (10 ms) x 24 Baender
    R = feat(rd(tmp))
    cs = np.vstack([np.zeros((1, 24)), np.cumsum(R, 0)]); cs2 = np.vstack([np.zeros((1, 24)), np.cumsum(R ** 2, 0)])
    from scipy.signal import fftconvolve
    rows = []
    for e in ev:
        if e['k'] != 'text' or not e['voice']: continue
        f = CL.wav(e['voice'])
        if not f: continue
        V = feat(rd(f)); en = V.mean(1); act = np.where(en > en.max() - 3.0)[0]
        a0 = max(act[0] - 5, 0); Vt = V[a0:act[-1] + 5]; Vt = Vt - Vt.mean(0); n = len(Vt)
        lo = max(int((e['t'] + suche[0]) * 100), 0); hi = min(int((e['t'] + suche[1]) * 100), len(R) - n)
        if hi <= lo: continue
        num = np.zeros(hi - lo)
        for b in range(24): num += fftconvolve(R[lo:hi + n - 1, b], Vt[::-1, b], mode='valid')
        idx = np.arange(lo, hi)
        mu = (cs[idx + n] - cs[idx]) / n; ss = (cs2[idx + n] - cs2[idx]).sum(1) - n * (mu ** 2).sum(1)
        c = np.clip(num / np.sqrt(np.maximum(ss, 0.5 * n) * (Vt ** 2).sum() + 1e-9), -1.0, 1.0); i = int(np.argmax(c))      # ss-Boden gegen fast stille Fenster
        rows.append(dict(t=e['t'], voice=e['voice'], rec=(lo + i - a0) / 100.0, korr=float(c[i]), dauer=e['dur']))
    ok = [r for r in rows if r['korr'] >= min_korr]
    for r in rows: r['off'] = r['rec'] - r['t']
    spr = []
    for a, b in zip(ok, ok[1:]):
        d = b['off'] - a['off']
        if abs(d) >= schwelle:
            dazw = sorted({x['k'] for x in ev if a['t'] < x['t'] <= b['t'] and x['k'] not in ('text', 'speaker', 'win')})
            spr.append(dict(von=a['t'], bis=b['t'], delta=d, dazwischen=dazw))
    return dict(stem=stem, zeilen=rows, sicher=len(ok), sprunge=spr, versatz_start=ok[0]['off'] if ok else None, versatz_ende=ok[-1]['off'] if ok else None)


def abgleich_md(a):
    L = ['# Comparison %s (control only)' % a['stem'], '', '- Voice lines found with certainty: %d of %d' % (a['sicher'], len(a['zeilen'])),
         '- Offset recording-model: start %s s, end %s s' % (('%.2f' % a['versatz_start']) if a['versatz_start'] is not None else '-', ('%.2f' % a['versatz_ende']) if a['versatz_ende'] is not None else '-'), '',
         '## Jumps >= threshold between consecutive lines', '']
    for x in a['sprunge']:
        L.append('- %.2f s -> %.2f s: %+.2f s   in between: %s' % (x['from'], x['to'], x['delta'], ', '.join(x['dazwischen']) or '-'))
    L += ['', '## Lines', '', 'Model time | Recording | Offset | Corr. | Voice']
    for r in a['zeilen']: L.append('%.2f | %.2f | %+.2f | %.2f | %s' % (r['t'], r['rec'], r['off'], r['korr'], r['voice']))
    return '\n'.join(L) + '\n'


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('szene'); ap.add_argument('--export', default=None); ap.add_argument('--recording', '--aufnahme', dest='aufnahme', metavar="RECORDING"); ap.add_argument('--report', '--bericht', dest='bericht', metavar="REPORT")
    a = ap.parse_args()
    exp = Path(a.export) if a.export else Path(os.environ.get('LEGECLO_ROOT', '/mnt/user-data/uploads/LegeClo Project')) / 'Export'
    res = alle(exp) if a.szene == 'alle' else [pruefe(exp, a.szene)]
    for r in res:
        print('%-28s %-8s %s  %s' % (r['stem'], 'READY' if r['ready'] else 'BLOCKED', STUFEN.get(r['stufe'], '-')[:8], '; '.join(r['gruende'])[:150]))
        if a.bericht:
            Path(a.bericht).mkdir(parents=True, exist_ok=True); (Path(a.bericht) / (r['stem'] + '_check.md')).write_text(bericht_md(r), encoding='utf-8')
    if a.aufnahme and a.szene != 'alle':
        ab = abgleich(exp, a.szene, a.aufnahme); md = abgleich_md(ab)
        print(md[:1500])
        if a.bericht: (Path(a.bericht) / (a.szene + '_abgleich.md')).write_text(md, encoding='utf-8')
