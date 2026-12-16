# -*- coding: utf-8 -*-
"""Ruckel_Pruefen 1.1.0 - misst Bild fuer Bild, wie stark sich das Video aendert, und meldet Stillstand (Bild wiederholt) und Spruenge.
Aufruf: python ruckel_pruefen.py <video.mp4> [--zeiten datei.zeiten.json] [--fenster 0.3]
Schreibt neben das Video: <name>_Ruckel_Bericht.txt und <name>_Ruckel.csv (Aenderung je Bild). Es wird nichts am Video veraendert.
Erkennung nur relativ zur Umgebung (kein fester Schwellwert): Halt = Aenderung < 5 % des Mittelwerts der +-30 Nachbarbilder, Sprung = Aenderung > 4x dieses Mittelwerts.
NEU 1.1: Das Bild wird in ein Raster (12 x 6 Felder) geteilt; ein Sprung nur an der Figur (Pose springt) wird als 'Ruckelstelle' mit Zeit mm:ss.xx und Position gemeldet - das sind die Stellen, die man im Video nachpruefen kann.
Mit .zeiten.json (vom Studio neben dem Video) wird zusaetzlich geprueft, ob die Auffaelligkeiten um den Beginn der Textzeilen haeufiger sind."""
import sys, os, json, argparse, statistics
import numpy as np
import cv2

HALT, SPRUNG, NACH = 0.05, 4.0, 30


def lade_zeiten(video, pfad):
    kand = [pfad] if pfad else []
    b = os.path.splitext(video)[0]
    kand += [b + '.zeiten.json']
    if b.endswith('_kurz'): kand.append(b[:-5] + '.zeiten.json')
    for k in kand:
        if k and os.path.exists(k):
            try:
                j = json.load(open(k, encoding='utf-8'))
                t0 = float(j.get('t0', 0))
                return k, [(float(z['t0']) - t0, bool(z.get('voiced'))) for z in j['zeilen']]
            except Exception as e:
                print('Zeiten nicht lesbar:', k, e)
    return None, []


def mmss(t):
    return '%d:%05.2f' % (int(t // 60), t - 60 * int(t // 60))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('video'); ap.add_argument('--zeiten', default=''); ap.add_argument('--fenster', type=float, default=0.3); ap.add_argument('--min', type=float, default=3.0); ap.add_argument('--verhaeltnis', type=float, default=4.0)
    a = ap.parse_args()
    cap = cv2.VideoCapture(a.video)
    if not cap.isOpened():
        print('Video nicht lesbar:', a.video); return 1
    fps = cap.get(cv2.CAP_PROP_FPS) or 60.0
    d = []; gd = []; prev = None; n = 0
    while True:
        ok, fr = cap.read()
        if not ok: break
        g = cv2.cvtColor(cv2.resize(fr, (256, 114), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY).astype(np.float32)
        if prev is None:
            d.append(0.0); gd.append(np.zeros((6, 12), np.float32))
        else:
            ad = np.abs(g - prev)
            d.append(float(ad.mean()))
            gd.append(cv2.resize(ad, (12, 6), interpolation=cv2.INTER_AREA))
        prev = g; n += 1
        if n % 600 == 0: print('  %d Bilder ...' % n, flush=True)
    cap.release()
    d = np.array(d); N = len(d); G = np.array(gd, np.float32)
    if N < 3:
        print('Zu wenige Bilder.'); return 1
    # Umgebungsmittel (ohne das Bild selbst)
    ev = []   # (index, art, d, umgebung)
    for i in range(1, N):
        lo, hi = max(1, i - NACH), min(N, i + NACH + 1)
        nb = np.concatenate([d[lo:i], d[i + 1:hi]])
        if len(nb) < 5: continue
        m = float(np.mean(nb))
        if m <= 0: continue
        if d[i] < HALT * m: ev.append((i, 'Halt', float(d[i]), m))
        elif d[i] > SPRUNG * m: ev.append((i, 'Sprung', float(d[i]), m))
    # Haltefolgen
    folgen = []; cur = []
    for i, art, dv, m in ev:
        if art == 'Halt' and cur and i == cur[-1] + 1: cur.append(i)
        elif art == 'Halt': 
            if cur: folgen.append(cur)
            cur = [i]
        else:
            if cur: folgen.append(cur); cur = []
    if cur: folgen.append(cur)
    dauer = N / fps
    # --- Ruckelstellen: lokale Spruenge im Raster (Figur springt) ---
    W_ = NACH
    cs = np.concatenate([np.zeros((1, 6, 12), np.float64), np.cumsum(G.astype(np.float64), axis=0)], axis=0)
    idx = np.arange(N); lo = np.clip(idx - W_, 0, N); hi = np.clip(idx + W_ + 1, 0, N)
    cnt = (hi - lo - 1).astype(np.float64)[:, None, None]
    mnb = (cs[hi] - cs[lo] - G) / np.maximum(cnt, 1)
    mask = (G >= a.min) & (G >= a.verhaeltnis * np.maximum(mnb, 1e-6)); mask[0] = False
    fr_hit = np.where(mask.any(axis=(1, 2)))[0]
    stellen = []; grp = []
    for i in fr_hit:
        if grp and i - grp[-1] <= 2: grp.append(i)
        else:
            if grp: stellen.append(grp)
            grp = [i]
    if grp: stellen.append(grp)
    rs = []
    for gp in stellen:
        sc_ = [(float(np.max(np.where(mask[i], G[i], 0))), i) for i in gp]
        pk, pi_ = max(sc_)
        cy, cx = np.unravel_index(int(np.argmax(np.where(mask[pi_], G[pi_], 0))), (6, 12))
        rs.append((pi_ / fps, pk, int(mask[pi_].sum()), (cx + 0.5) / 12, (cy + 0.5) / 6, float(G[pi_, cy, cx] / max(mnb[pi_, cy, cx], 1e-6))))
    base = os.path.splitext(a.video)[0]
    out = []
    out.append('Ruckel_Pruefen 1.1.0   Datei: %s' % os.path.basename(a.video))
    out.append('%d Bilder, %.3f Bilder/s laut Datei, %.2f s' % (N, fps, dauer))
    out.append('Mittlere Aenderung je Bild: %.3f   Median: %.3f' % (float(d[1:].mean()), float(np.median(d[1:]))))
    nh = sum(1 for e in ev if e[1] == 'Halt'); ns = sum(1 for e in ev if e[1] == 'Sprung')
    out.append('Auffaelligkeiten: %d Halt-Bilder (Bild wiederholt/steht), %d Spruenge   (%.2f pro Sekunde)' % (nh, ns, len(ev) / dauer))
    out.append('Erkennung relativ zur Umgebung: Halt < %d %% der Nachbarn, Sprung > %gx der Nachbarn (+-%d Bilder)' % (HALT * 100, SPRUNG, NACH))
    out.append('')
    out.append('=== RUCKELSTELLEN (lokaler Sprung im Raster; hier im Video nachpruefen) ===')
    out.append('Kriterium: Aenderung in einem Feld >= %g (Grauwerte) UND >= %gx der Umgebung desselben Feldes (+-%d Bilder). Anzahl: %d' % (a.min, a.verhaeltnis, NACH, len(rs)))
    zf, zl = lade_zeiten(a.video, a.zeiten)
    starts = [t for t, v in zl]
    def nzl(t):
        if starts:
            b = min(starts, key=lambda x: abs(x - t))
            if abs(b - t) <= a.fenster: return 'Zeilenbeginn %+.2f s' % (t - b)
        return ''
    if rs:
        out.append('Die 20 staerksten (zuerst pruefen): ' + ',  '.join('%s (%.0f)' % (mmss(r[0]), r[1]) for r in sorted(rs, key=lambda r: -r[1])[:20]))
    out.append('Alle der Zeit nach:')
    out.append('Zeit        Staerke  Felder  Ort im Bild (x/y in %)   Naechster Zeilenbeginn')
    for t, pk, nc, px, py, rt in rs:
        nz = ''
        if starts:
            b = min(starts, key=lambda x: abs(x - t))
            if abs(b - t) <= a.fenster: nz = 'Zeilenbeginn %+.2f s' % (t - b)
        out.append('%s   %6.1f   %4d    %3d / %3d                %s' % (mmss(t), pk, nc, int(px * 100), int(py * 100), nz))
    if starts:
        mit = sum(1 for t, *_ in rs if min(abs(x - t) for x in starts) <= a.fenster)
        out.append('Davon nahe (+-%.2f s) an einem Zeilenbeginn: %d von %d' % (a.fenster, mit, len(rs)))
    out.append('')
    if folgen:
        import collections
        c = collections.Counter(len(f) for f in folgen)
        out.append('Haltefolgen (aufeinanderfolgende wiederholte Bilder): ' + ', '.join('%d Bild(er) x %d' % (k, v) for k, v in sorted(c.items())))
        # Takt: Abstand der Folgen
        st = [f[0] for f in folgen]
        ab = [b - a_ for a_, b in zip(st, st[1:])]
        if ab:
            cc = collections.Counter(ab).most_common(3)
            out.append('Abstand zwischen Haltefolgen (in Bildern), haeufigste: ' + ', '.join('%d (%dx)' % (k, v) for k, v in cc))
        out.append('')
    # Gesamt je Sekunde
    out.append('=== Auffaelligkeiten je Sekunde (nur Sekunden mit Ereignissen) ===')
    bys = {}
    for i, art, dv, m in ev: bys.setdefault(int(i / fps), []).append(art)
    for s in sorted(bys):
        h = bys[s].count('Halt'); sp = bys[s].count('Sprung')
        out.append('%s   Halt %d   Sprung %d' % (mmss(s), h, sp))
    if zl:
        out.append('')
        out.append('=== Textzeilen (%s) ===' % os.path.basename(zf))
        w = a.fenster
        zs = [t for t, v in zl if 0 <= t < dauer]
        idx = [e[0] / fps for e in ev]
        inn = 0; zeitsumme = 0.0
        zeilen = []
        for t in zs:
            k = [x for x in idx if t - w <= x <= t + w]
            inn += len(k); zeitsumme += 2 * w
            zeilen.append((t, len(k)))
        rate_in = inn / zeitsumme if zeitsumme else 0
        rate_all = len(ev) / dauer
        out.append('%d Zeilenbeginne im Video. Auffaelligkeiten im Fenster +-%.2f s um den Beginn: %.2f pro Sekunde, im ganzen Video: %.2f pro Sekunde.' % (len(zs), w, rate_in, rate_all))
        out.append('Zeilenbeginne mit mindestens einer Auffaelligkeit: %d von %d' % (sum(1 for _, k in zeilen if k), len(zs)))
        out.append('')
        for t, k in zeilen: out.append('%s   %d' % (mmss(t), k))
    else:
        out.append('')
        out.append('Keine .zeiten.json gefunden - Vergleich mit den Textzeilen nicht moeglich (Video neu rendern, dann liegt sie daneben).')
    open(base + '_Ruckel_Bericht.txt', 'w', encoding='utf-8').write('\n'.join(out) + '\n')
    with open(base + '_Ruckel.csv', 'w', encoding='utf-8') as f:
        f.write('Bild;Zeit_s;Aenderung\n')
        for i, v in enumerate(d): f.write('%d;%.4f;%.4f\n' % (i, i / fps, v))
    print('\n'.join(out[:6]))
    print('Bericht:', base + '_Ruckel_Bericht.txt')
    return 0


if __name__ == '__main__':
    sys.exit(main())
