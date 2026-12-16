"""NUR MESSEN: wohin die Zeit je Bild beim GPU-Zusammensetzen (Scene.frame8) geht. Ein Prozess, wie ein Arbeitsprozess von story_build, ohne Kodieren.
cProfile ueber N Bilder ab Startzeit; Ausgabe: ms/Bild gesamt und die teuersten Funktionen (eigene Zeit und mit Unteraufrufen).
Bericht: Szene_Voll_Test\\engine_profil_bild.txt
Aufruf: python engine_profil_bild.py --root <Projekt> --resource <resource> [--szenen cs_brunhild_03,cs_clreopatra_01] [--von 5] [--bilder 600] [--size 1920x1080] [--fps 60]"""
import sys, os, argparse, time, cProfile, pstats, io
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import temp_ort; temp_ort.setze()
import story_render as s


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--root', required=True); ap.add_argument('--resource', default=''); ap.add_argument('--szenen', default='cs_brunhild_03,cs_clreopatra_01')
    ap.add_argument('--von', type=float, default=5.0); ap.add_argument('--bilder', type=int, default=600); ap.add_argument('--size', default='1920x1080'); ap.add_argument('--fps', type=int, default=60)
    a = ap.parse_args(); root = Path(a.root); W, H = map(int, a.size.split('x'))
    s.set_root(root); s.set_res(a.resource or str(root / 'com.dmm.johren.ntk.legeclo/files/resource')); s.set_size(W, H); s.ensure_node(); s.P['SPR_FPS'] = a.fps
    L = ['Profil Scene.frame8 %s  (%dx%d, %d fps, %d Bilder ab %.1f s, ein Prozess, ohne Kodieren)' % (time.strftime('%Y-%m-%d %H:%M:%S'), W, H, a.fps, a.bilder, a.von)]
    for n in [x.strip() for x in a.szenen.split(',') if x.strip()]:
        f = next(iter(sorted((root / 'Skripte_Video').glob(n + '.evsc*'))), None) or next(iter(sorted((root / 'Export/Text/adv/scenario').glob(n + '.evsc'))), None)
        L.append(''); L.append('== %s ==' % n)
        if f is None: L.append('Skript nicht gefunden'); continue
        try:
            t0 = time.perf_counter(); sc = s.Scene(str(f), pruefen=True); L.append('Scene anlegen: %.1f s' % (time.perf_counter() - t0))
            s.Scene.frame8(sc, a.von)      # Aufwaermen (GL-Kontext, Texturen)
            pr = cProfile.Profile(); t0 = time.perf_counter(); pr.enable()
            for k in range(a.bilder): s.Scene.frame8(sc, a.von + k / a.fps)
            pr.disable(); du = time.perf_counter() - t0
            L.append('gesamt: %.2f ms/Bild (%.0f Bilder/s) - mit Profiler-Aufschlag' % (du * 1000 / a.bilder, a.bilder / du))
            for sort, titel in (('tottime', 'eigene Zeit'), ('cumtime', 'mit Unteraufrufen')):
                b = io.StringIO(); pstats.Stats(pr, stream=b).sort_stats(sort).print_stats(22); z = b.getvalue().splitlines()
                i = next((j for j, x in enumerate(z) if x.strip().startswith('ncalls')), 0)
                L.append('-- teuerste Funktionen, %s --' % titel); L += [x for x in z[i:i + 23] if x.strip()]
            t0 = time.perf_counter()
            for k in range(a.bilder): s.Scene.frame8(sc, a.von + k / a.fps)
            du = time.perf_counter() - t0; L.append('ohne Profiler: %.2f ms/Bild (%.0f Bilder/s)' % (du * 1000 / a.bilder, a.bilder / du))
        except Exception:      # noqa: BLE001
            import traceback; L.append(traceback.format_exc())
    rep = root / 'Szene_Voll_Test' / 'engine_profil_bild.txt'; rep.write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L))


if __name__ == '__main__':
    main()
