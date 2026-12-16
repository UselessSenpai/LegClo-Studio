"""Wo greift der GPU-Weg (Scene.frame8) NICHT und warum?  Prueft die ganze Szene im Abstand --schritt (Standard 0,1 s) und gibt zusammenhaengende Bereiche je Grund aus.
Aufruf:  python engine_gl_scan.py <szene oder Name> --root <LegeClo Project> [--resource <Ordner>] [--schritt 0.1]
Ergebnis auch in <root>\\Szene_Voll_Test\\engine_gl_scan.txt"""
import sys, argparse, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import story_render as s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scene"); ap.add_argument("--root", required=True); ap.add_argument("--resource", default=""); ap.add_argument("--schritt", type=float, default=0.1)
    a = ap.parse_args()
    if not Path(a.scene).is_file():
        nm = Path(a.scene).stem
        for sub in ('Skripte_Video', 'Skripte_JP', 'com.dmm.johren.ntk.legeclo', 'Export'):
            f_ = [x for x in (Path(a.root) / sub).rglob(nm + '.evsc*') if 'Sicherung' not in str(x)] if (Path(a.root) / sub).exists() else []
            if f_: a.scene = str(f_[0]); break
        else: sys.exit('Szene nicht gefunden')
    s.set_root(a.root); s.set_res(a.resource); s.ensure_node()
    s.P['SPR_FPS'] = 60.0
    sc = s.Scene(a.scene, 'ab_997_black', pruefen=True)
    n = int(sc.total / a.schritt); runs = []; cnt = {}; t0 = time.perf_counter()
    for i in range(n):
        t = i * a.schritt
        try: b = s.Scene.frame8(sc, t); g = 'GPU' if b is not None else (getattr(sc, '_gl_nein', None) or '?')
        except Exception as e: g = 'FEHLER ' + type(e).__name__ + ': ' + str(e)[:60]
        cnt[g] = cnt.get(g, 0) + 1
        if runs and runs[-1][0] == g: runs[-1][2] = t
        else: runs.append([g, t, t])
    out = ['Szene %s, %.1f s, Schritt %.2f s, %d Stichproben (%.0f s)' % (Path(a.scene).stem, sc.total, a.schritt, n, time.perf_counter() - t0), '', 'Anteil je Grund:']
    for g, c in sorted(cnt.items(), key=lambda x: -x[1]): out.append('  %-40s %5.1f %%  (%.1f s)' % (g, 100.0 * c / n, c * a.schritt))
    out += ['', 'Bereiche ohne GPU-Weg (von - bis, Grund):']
    for g, x0, x1 in runs:
        if g != 'GPU': out.append('  %8.2f - %8.2f s  %s' % (x0, x1 + a.schritt, g))
    txt = '\n'.join(out); print(txt)
    o = Path(a.root) / 'Szene_Voll_Test' / 'engine_gl_scan.txt'
    try: o.write_text(txt + '\n', encoding='utf8'); print('Gespeichert:', o)
    except OSError as e: print('Nicht gespeichert:', e)


if __name__ == '__main__':
    main()
