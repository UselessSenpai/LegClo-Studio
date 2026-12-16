"""Wohin geht die Zeit im GPU-Weg (Scene.frame8)?  Misst je Zeitpunkt die Teilschritte (Median / 95 % / 99 % / max in ms):
state, Film lesen (cv2), Umrechnen auf 8 Bit (_cover8), Hochladen, Figuren (sprite), Blende, Auslesen (finish), gesamt.
Aufruf:  python engine_gl_profil.py <szene oder Name> --root <LegeClo Project> [--zeiten 200,300,500] [--bilder 120] [--resource <Ordner>]
Ergebnis: <root>\\Szene_Voll_Test\\engine_gl_profil.txt"""
import sys, argparse, time
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import story_render as s
import raster_gl as R


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scene"); ap.add_argument("--root", required=True); ap.add_argument("--resource", default="")
    ap.add_argument("--bilder", type=int, default=120); ap.add_argument("--zeiten", default="95,200,300,500")
    a = ap.parse_args()
    if not Path(a.scene).is_file():
        nm = Path(a.scene).stem
        for sub in ('Skripte_Video', 'Skripte_JP', 'com.dmm.johren.ntk.legeclo', 'Export'):
            f_ = [x for x in (Path(a.root) / sub).rglob(nm + '.evsc*') if 'Sicherung' not in str(x)] if (Path(a.root) / sub).exists() else []
            if f_: a.scene = str(f_[0]); break
        else: sys.exit('Szene nicht gefunden')
    s.set_root(a.root); s.set_res(a.resource); s.ensure_node(); s.P['SPR_FPS'] = 60.0
    sc = s.Scene(a.scene, 'ab_997_black', pruefen=True); W, H = s.P['W'], s.P['H']
    T = {}
    def wrap(obj, name, label):
        f = getattr(obj, name)
        def g(*x, **k):
            t0 = time.perf_counter()
            try: return f(*x, **k)
            finally: T.setdefault(label, []).append(1000 * (time.perf_counter() - t0))
        import inspect
        setattr(obj, name, staticmethod(g) if isinstance(inspect.getattr_static(obj, name), staticmethod) else g)
    wrap(s.Scene, 'state', 'state'); wrap(s.Scene, 'movie_frame', 'Film lesen+Umrechnen'); wrap(s.Scene, '_cover8', '  davon Umrechnen 8 Bit'); wrap(s.Scene, '_char_params', 'Figurenwerte')
    comp = R.get_comp(W, H)
    for n_, l_ in (('begin_u8', 'Grundbild hochladen'), ('begin', 'Hintergrund'), ('sprite', 'Figur zeichnen'), ('cover', 'Blende'), ('finish', 'Auslesen')): wrap(comp, n_, l_)
    out = ['Szene %s, %dx%d' % (Path(a.scene).stem, W, H)]
    for t_s in [float(x) for x in a.zeiten.split(',') if x.strip()]:
        for k in range(10): s.Scene.frame8(sc, t_s - 10 / 60.0 + k / 60.0)
        T.clear(); tot = []
        for k in range(a.bilder):
            t0 = time.perf_counter(); s.Scene.frame8(sc, t_s + k / 60.0); tot.append(1000 * (time.perf_counter() - t0))
        out.append('=== t=%.1f s, %d Bilder' % (t_s, a.bilder))
        rows = [('gesamt', tot)] + sorted(T.items(), key=lambda x: -sum(x[1]))
        for lab, v in rows:
            v = np.array(v); per = sum(v) / a.bilder
            out.append('  %-26s je Bild %6.2f ms | Median %6.2f  95%% %6.2f  99%% %6.2f  max %6.2f  (%d Aufrufe)' % (lab, per, np.median(v), np.percentile(v, 95), np.percentile(v, 99), v.max(), len(v)))
    txt = '\n'.join(out); print(txt)
    o = Path(a.root) / 'Szene_Voll_Test' / 'engine_gl_profil.txt'
    try: o.write_text(txt + '\n', encoding='utf8'); print('Gespeichert:', o)
    except OSError as e: print('Nicht gespeichert:', e)


if __name__ == '__main__':
    main()
