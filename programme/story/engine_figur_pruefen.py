"""Nur Lesen: prueft die Figuren-Posen (Spine) einer Szene Bild fuer Bild auf Zucken - ohne Video.
Je Figur und Slot (z. B. Haarteile) werden die Eckpunkte der Mesh-Gitter von Bild zu Bild verglichen:
 - Gegenlauf-Anteil: Anteil der bewegten Punkte, die vor->zurueck springen (Zucken), statt gleichmaessig zu laufen
 - groesster Einzelsprung gegen den Median (Schleifen-Naht, Ausdruckwechsel, falsche Abtastung)
Aufruf:  python engine_figur_pruefen.py <szene oder Name> --root <LegeClo Project> [--resource <Ordner>] [--von 0] [--bis 20]
Ergebnis auch in <root>\\Szene_Voll_Test\\engine_figur_pruefen.txt"""
import sys, argparse, math
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))


def analyse(series, T=0.05):
    """series: {(cid, slot, att): [(bildnr, verts(np.array N x 2), schluessel), ...]} -> Liste von Ergebniszeilen"""
    res = []
    for k, lst in series.items():
        nmov = nflip = 0; amp = []; jumps = []
        for a, b, c in zip(lst, lst[1:], lst[2:]):
            if not (a[0] + 1 == b[0] and b[0] + 1 == c[0]) or not (a[2] == b[2] == c[2]) or not (a[1].shape == b[1].shape == c[1].shape): continue
            d1 = b[1] - a[1]; d2 = c[1] - b[1]
            m1 = np.hypot(d1[:, 0], d1[:, 1]); m2 = np.hypot(d2[:, 0], d2[:, 1])
            mov = (m1 > T) | (m2 > T)
            dot = (d1 * d2).sum(axis=1)
            flip = mov & (dot < 0) & (m1 > T) & (m2 > T)
            nmov += int(mov.sum()); nflip += int(flip.sum())
            amp.append(float(m1.max())); jumps.append((float(m1.max()), b[0]))
        if nmov < 100: continue
        med = float(np.median(amp)) if amp else 0.0
        mx, fr = max(jumps)
        res.append(dict(key=k, nmov=nmov, flip=nflip / nmov, med=med, mx=mx, frame=fr, ratio=(mx / med if med > 1e-6 else 0.0)))
    return res


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("scene"); ap.add_argument("--root", required=True); ap.add_argument("--resource", default="")
    ap.add_argument("--von", type=float, default=0.0); ap.add_argument("--bis", type=float, default=20.0)
    a = ap.parse_args()
    import story_render as s
    if not Path(a.scene).is_file():
        nm = Path(a.scene).stem
        for sub in ('Skripte_Video', 'Skripte_JP', 'com.dmm.johren.ntk.legeclo', 'Export'):
            f_ = [x for x in (Path(a.root) / sub).rglob(nm + '.evsc*') if 'Sicherung' not in str(x)] if (Path(a.root) / sub).exists() else []
            if f_: a.scene = str(f_[0]); break
        else: sys.exit('Szene nicht gefunden')
    s.set_root(a.root); s.set_res(a.resource); s.ensure_node(); s.P['SPR_FPS'] = 60.0
    sc = s.Scene(a.scene, 'ab_997_black', pruefen=True)
    t1 = min(a.bis, sc.total); n0 = int(a.von * 60); n1 = int(t1 * 60)
    series = {}; info = {}; fehler = {}
    for i in range(n0, n1):
        t = i / 60.0; st = sc.state(t)
        for cid, c in st['ch'].items():
            h = c.get('hide')
            if h and t >= h['t'] + h['dur']: continue
            mid = c.get('model', cid); att = st['att'].get(cid, 0)
            try:
                an = sc.anim_name(mid, c['expr'], c.get('fpat', 0))
                tt = c['ao'] + (t - c['a0'])
                d = sc.sprite(mid, c['expr'], tt, att, c.get('fpat', 0))
            except Exception as ex:
                fehler.setdefault((cid, type(ex).__name__ + ': ' + str(ex)[:120]), []).append(t); continue
            key = (an, att, c['a0'])      # neue Animation/neuer Auftritt = neue Kette (keine Spruenge ueber den Wechsel zaehlen)
            info.setdefault((cid, mid), set()).add(an)
            for dr in d['draw']:
                v = np.asarray(dr['verts'], dtype=np.float64).reshape(-1, 2)
                series.setdefault((cid, dr['slot'], dr['att']), []).append((i, v, key))
    res = analyse(series)
    out = ['Szene %s, geprueft %.2f - %.2f s (%d Bilder, 60/s)' % (Path(a.scene).stem, a.von, t1, n1 - n0), '']
    out.append('Figuren und Animationen:')
    for (cid, mid), ans in sorted(info.items()):
        try:
            c = sc.char(mid); du = s.anim_dauern(c['dir'], c['stem'])
            out.append('  Figur %s (Modell %s): %s' % (cid, mid, ', '.join('%s (%.2f s)' % (x, du.get(x, 0.0)) for x in sorted(ans))))
        except Exception as ex:
            out.append('  Figur %s (Modell %s): %s' % (cid, mid, ', '.join(sorted(ans))))
    if fehler:
        out += ['', 'Fehler beim Aufbau (Figur, Meldung -> Zeiten):']
        for (cid, m), ts in fehler.items(): out.append('  %s: %s  (%d Bilder, ab %.2f s)' % (cid, m, len(ts), min(ts)))
    res_f = sorted(res, key=lambda r: -r['flip'])
    out += ['', 'Gegenlauf-Anteil je Slot (Anteil der bewegten Gitterpunkte, die vor->zurueck springen; ruhige Bewegung ~0 %):',
            '  %-12s %-28s %9s %8s %10s' % ('Figur', 'Slot', 'bewegt', 'Gegenl.', 'mittl.Schritt')]
    for r in res_f[:25]: out.append('  %-12s %-28s %9d %7.1f %% %10.3f' % (r['key'][0], (r['key'][1] + '/' + r['key'][2])[:28], r['nmov'], 100 * r['flip'], r['med']))
    res_j = sorted(res, key=lambda r: -r['ratio'])
    out += ['', 'Groesster Einzelsprung gegen den Median je Slot (Schleifen-Naht o. Ae.):', '  %-12s %-28s %10s %9s %8s' % ('Figur', 'Slot', 'Sprung', 'Faktor', 'Zeit s')]
    for r in res_j[:15]: out.append('  %-12s %-28s %10.2f %8.1fx %8.3f' % (r['key'][0], (r['key'][1] + '/' + r['key'][2])[:28], r['mx'], r['ratio'], r['frame'] / 60.0))
    txt = '\n'.join(out); print(txt)
    o = Path(a.root) / 'Szene_Voll_Test' / 'engine_figur_pruefen.txt'
    try: o.parent.mkdir(exist_ok=True); o.write_text(txt + '\n', encoding='utf8'); print('Gespeichert:', o)
    except OSError as ex: print('Nicht gespeichert:', ex)


if __name__ == '__main__':
    main()
