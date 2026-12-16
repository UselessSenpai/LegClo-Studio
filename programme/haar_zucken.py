# -*- coding: utf-8 -*-
"""haar_zucken.py - misst Zucken/Flackern in einem gerenderten Video (nur Zahlen, keine Bildausgabe).
Pro Bild wird gezaehlt, wie viele Pixel gegenlaeufig springen (vor->zurueck: Differenz zum Vorbild und zum
Folgebild haben entgegengesetztes Vorzeichen und beide >= Schwelle). Ruhige Bewegung ergibt kaum Treffer,
Zucken (Haare, Fransen) viele. Dazu: doppelte Bilder (Takt-Fehler), Verteilung ueber das Bild in Bloecken.
Benutzung: python haar_zucken.py VIDEO [--von 0] [--bis 40] [--schwelle 12] [--block 60]
Ergebnis: <video>_Zucken.txt, _Zucken.csv und _Zucken_Karte.png/.csv (Waermebild der Zaehlwerte) neben dem Video."""
import sys, os, argparse
import numpy as np, cv2

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('video'); ap.add_argument('--von', type=float, default=0.0); ap.add_argument('--bis', type=float, default=40.0)
    ap.add_argument('--schwelle', type=int, default=12); ap.add_argument('--block', type=int, default=60)
    a = ap.parse_args()
    cap = cv2.VideoCapture(a.video)
    if not cap.isOpened(): print('Video nicht lesbar:', a.video); return 1
    fps = cap.get(cv2.CAP_PROP_FPS) or 60.0; W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)); H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    n0 = max(int(round(a.von * fps)) - 1, 0); n1 = int(round(a.bis * fps)) + 1
    cap.set(cv2.CAP_PROP_POS_FRAMES, n0)
    bs = a.block; bw = (W + bs - 1) // bs; bh = (H + bs - 1) // bs
    acc = np.zeros((bh, bw), np.int64); rows = []
    prev = cur = None; idx = n0 - 1
    def blocksum(m):
        pad = np.zeros((bh * bs, bw * bs), np.uint8); pad[:H, :W] = m
        return pad.reshape(bh, bs, bw, bs).sum(axis=(1, 3), dtype=np.int64)
    T = a.schwelle
    while idx < n1:
        ok, fr = cap.read()
        if not ok: break
        idx += 1
        g = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY).astype(np.int16)
        if prev is None: prev = g; continue
        if cur is None: cur = g; continue
        d1 = cur - prev; d2 = g - cur
        osc = (d1 * d2 < 0) & (np.abs(d1) >= T) & (np.abs(d2) >= T)
        n = int(osc.sum()); mad = float(np.abs(d1).mean())
        acc += blocksum(osc.astype(np.uint8))
        rows.append((idx - 1, (idx - 1) / fps, n, mad))     # Bild "cur" = idx-1
        prev, cur = cur, g
    cap.release()
    if not rows: print('keine Bilder gelesen'); return 1
    base = os.path.splitext(a.video)[0]
    with open(base + '_Zucken.csv', 'w', encoding='utf-8') as f:
        f.write('bild;sekunde;gegenlaeufige_pixel;mittlere_aenderung\n')
        for r in rows: f.write('%d;%.3f;%d;%.4f\n' % r)
    cnt = np.array([r[2] for r in rows]); mad = np.array([r[3] for r in rows]); sec = np.array([r[1] for r in rows])
    dup = mad < 0.02
    L = []
    L.append('Zucken-Messung: %s' % os.path.basename(a.video))
    L.append('Bereich %.1f-%.1f s, %d Bilder, %dx%d, %.2f Bilder/s, Schwelle %d' % (a.von, a.bis, len(rows), W, H, fps, T))
    L.append('Gegenlaeufige Pixel je Bild: Median %d, Mittel %.0f, Max %d' % (np.median(cnt), cnt.mean(), cnt.max()))
    L.append('Doppelte Bilder (kaum Aenderung zum Vorbild): %d von %d (%.1f %%)' % (dup.sum(), len(rows), 100.0 * dup.mean()))
    # Takt: Laenge der Folgen aus Aenderung/Stillstand
    runs = []; k = 0
    for v in dup:
        if v: k += 1
        elif k: runs.append(k); k = 0
    if k: runs.append(k)
    if runs: L.append('Laengen der Stillstands-Folgen (Bilder): %s' % dict(zip(*[x.tolist() for x in np.unique(runs, return_counts=True)])))
    L.append('')
    L.append('Je Sekunde (gegenlaeufige Pixel gesamt / Mittel je Bild / doppelte Bilder):')
    for s in range(int(np.floor(sec.min())), int(np.floor(sec.max())) + 1):
        m = (sec >= s) & (sec < s + 1)
        if m.any(): L.append('  %3d s: %9d / %8.0f / %2d' % (s, cnt[m].sum(), cnt[m].mean(), dup[m].sum()))
    L.append('')
    tot = acc.sum()
    L.append('Verteilung im Bild (Blockgroesse %d px, Anteil an allen gegenlaeufigen Pixeln):' % bs)
    order = np.dstack(np.unravel_index(np.argsort(-acc, axis=None), acc.shape))[0][:15]
    for y, x in order:
        if acc[y, x] <= 0: break
        L.append('  Block x %4d-%4d, y %4d-%4d: %5.1f %%' % (x * bs, min((x + 1) * bs, W), y * bs, min((y + 1) * bs, H), 100.0 * acc[y, x] / max(tot, 1)))
    top = np.argsort(-cnt)[:10]
    L.append('')
    L.append('Auffaelligste Bilder (Bild / Sekunde / gegenlaeufige Pixel):')
    for i in sorted(top, key=lambda i: -cnt[i]): L.append('  %6d / %7.3f s / %d' % (rows[i][0], rows[i][1], cnt[i]))
    # Karte: reine Zaehlwerte je Block als Waermebild (zeigt KEINE Videobilder), dazu CSV
    np.savetxt(base + '_Zucken_Karte.csv', acc, fmt='%d', delimiter=';')
    sc = 16; hm = np.clip(acc.astype(np.float64) / max(acc.max(), 1), 0, 1) ** 0.5
    img = cv2.applyColorMap((hm * 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
    img = cv2.resize(img, (bw * sc, bh * sc), interpolation=cv2.INTER_NEAREST)
    for gx in range(0, bw * sc, sc * 4): cv2.line(img, (gx, 0), (gx, bh * sc - 1), (90, 90, 90), 1)
    for gy in range(0, bh * sc, sc * 4): cv2.line(img, (0, gy), (bw * sc - 1, gy), (90, 90, 90), 1)
    cv2.imwrite(base + '_Zucken_Karte.png', img)
    open(base + '_Zucken.txt', 'w', encoding='utf-8').write('\n'.join(L) + '\n')
    print('\n'.join(L[:12])); print('...\nBericht:', base + '_Zucken.txt')
    return 0

if __name__ == '__main__':
    sys.exit(main())
