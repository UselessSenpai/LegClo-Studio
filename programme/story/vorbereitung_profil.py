"""NUR MESSEN: wohin die Vorbereitungszeit von story_build geht (Skript, Selbstextraktion, Ton mischen, Plan). story_build laeuft im selben Prozess unter cProfile
mit einem sehr kurzen Fenster (--t1 0.5). Bericht: Szene_Voll_Test\\vorbereitung_profil.txt. Aufruf: python vorbereitung_profil.py --root <Projekt> --resource <resource> [--szene cs_brunhild_03]"""
import sys, os, argparse, cProfile, pstats, io, tempfile, time, shutil
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import temp_ort; temp_ort.setze()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--root', required=True); ap.add_argument('--resource', default=''); ap.add_argument('--szene', default='cs_brunhild_03')
    a = ap.parse_args(); root = Path(a.root)
    f = next(iter(sorted((root / 'Skripte_Video').glob(a.szene + '.evsc*'))), None) or next(iter(sorted((root / 'Export/Text/adv/scenario').glob(a.szene + '.evsc'))), None)
    td = Path(tempfile.mkdtemp(prefix='legeclo_vp_')); out = td / 'o.mp4'
    sys.argv = ['story_build.py', str(f), str(out), '--root', str(root), '--resource', a.resource, '--t1', '0.5', '--fps', '60', '--size', '1920x1080', '--subs', 'sidecar', '--jobs', '1']
    import story_build
    pr = cProfile.Profile(); t0 = time.time(); pr.enable()
    try: story_build.main()
    except SystemExit: pass
    pr.disable(); du = time.time() - t0
    L = ['Vorbereitung-Profil %s %s: gesamt %.1f s (Fenster 0,5 s)' % (time.strftime('%Y-%m-%d %H:%M:%S'), a.szene, du)]
    for so, ti in (('cumtime', 'mit Unteraufrufen'), ('tottime', 'eigene Zeit')):
        b = io.StringIO(); pstats.Stats(pr, stream=b).sort_stats(so).print_stats(35); z = b.getvalue().splitlines()
        i = next((j for j, x in enumerate(z) if x.strip().startswith('ncalls')), 0); L.append('-- %s --' % ti); L += [x for x in z[i:i + 36] if x.strip()]
    shutil.rmtree(td, ignore_errors=True)
    (root / 'Szene_Voll_Test' / 'vorbereitung_profil.txt').write_text('\n'.join(L) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
