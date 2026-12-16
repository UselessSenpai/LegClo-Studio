"""Messung (erzeugt kein Video): WO im Bild geht die Zeit hin? An mehreren Szenenzeiten (--zeiten, Sekunden) je N Bilder:
 1) ohne Profiler: Zeit je Bild (Median, 95 %, 99 %, Maximum) -> Vergleich mit der Messlatte 16,7 ms (60 fps),
 2) mit cProfile: die teuersten Funktionen.
Aufruf:  python engine_profil_detail.py <szene.evsc> --root <LegeClo Project> --resource <resource-Ordner> [--zeiten 5,20,40,60,80,100,300] [--bilder 60]
Ausgabe: Konsole + <root>\\Szene_Voll_Test\\engine_profil_detail.txt (nur Messung, nichts davon geht in die Produktion)"""
import sys, io, time, cProfile, pstats, argparse
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import story_render as s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scene"); ap.add_argument("--root", required=True); ap.add_argument("--resource", default="")
    ap.add_argument("--bilder", type=int, default=60)
    ap.add_argument("--zeiten", default="", help="Szenenzeiten in Sekunden, durch Komma (Standard: 25 %% und 50 %% der Szene)")
    a = ap.parse_args()
    s.set_root(a.root); s.set_res(a.resource); s.ensure_node()
    FPS = 60.0; s.P['SPR_FPS'] = FPS
    sc = s.Scene(a.scene, 'ab_997_black', pruefen=True)
    tot = sc.total; out = []
    pos = [float(x) for x in a.zeiten.split(',') if x.strip()] if a.zeiten else [tot * 0.25, tot * 0.5]
    out.append('Szene %s, Laenge %.1f s, Messlatte 16,7 ms je Bild' % (Path(a.scene).stem, tot))
    for t_s in pos:
        if t_s >= tot: continue
        for k in range(10): s.Scene.frame(sc, max(0.0, t_s - 10 / FPS + k / FPS))      # warmlaufen (Zwischenspeicher, GL-Programme)
        d = []
        for k in range(a.bilder):
            t0 = time.perf_counter(); s.Scene.frame(sc, t_s + k / FPS); d.append(1000 * (time.perf_counter() - t0))
        d = np.array(d)
        out.append('=== t=%.1f s: %d Bilder ohne Profiler: Median %.1f ms, 95%% %.1f, 99%% %.1f, max %.1f -> %s ===' % (
            t_s, a.bilder, np.median(d), np.percentile(d, 95), np.percentile(d, 99), d.max(), 'UNTER der Messlatte' if np.percentile(d, 99) <= 16.7 else 'UEBER der Messlatte (%.1fx)' % (np.percentile(d, 99) / 16.7)))
        for k in range(10): s.Scene.frame(sc, t_s - 10 / FPS + k / FPS)
        pr = cProfile.Profile(); pr.enable()
        for k in range(a.bilder): s.Scene.frame(sc, t_s + k / FPS)
        pr.disable()
        for sort in ('tottime',):
            sio = io.StringIO(); st = pstats.Stats(pr, stream=sio); st.sort_stats(sort).print_stats(12)
            txt = sio.getvalue().split('\n'); out.append('--- teuerste Funktionen (mit Profiler-Aufschlag), sortiert nach %s ---' % sort); out += [l[:190] for l in txt if l.strip()][2:]
        print('\n'.join(out[-16:]), flush=True)
    txt = '\n'.join(out)
    o = Path(a.root) / 'Szene_Voll_Test' / 'engine_profil_detail.txt'
    try: o.parent.mkdir(exist_ok=True); o.write_text(txt + '\n', encoding='utf8'); print('Gespeichert:', o)
    except OSError as e: print('Nicht gespeichert:', e)


if __name__ == '__main__':
    main()
