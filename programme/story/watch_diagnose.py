"""Diagnose Watch/Render: was fehlt einer Szene im Arbeits-Export (Watch Test\\_Arbeit) und wo liegt es laut fileInfo im resource-Ordner.
Erzeugt kein Video. Bericht: <arbeit>\\watch_diagnose.txt
Aufruf: python watch_diagnose.py --arbeit <..\\_Arbeit> --resource <resource> [--szenen a,b]"""
import sys, argparse, traceback, json
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import story_render as s


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--arbeit', required=True); ap.add_argument('--resource', required=True); ap.add_argument('--szenen', default='')
    a = ap.parse_args(); arbeit = Path(a.arbeit); res = Path(a.resource)
    s.set_root(arbeit); s.set_res(str(res)); s.ensure_node()
    fi = {}
    try:
        for x in json.load(open(res / 'fileInfo', encoding='utf-8'))['List']:
            p = str(x.get('Name') or '')
            if p: fi.setdefault(Path(p).name.split('.')[0].lower(), []).append(p)
    except Exception as ex:
        fi = None; fehler_fi = '%s: %s' % (type(ex).__name__, ex)
    sz = [x for x in a.szenen.split(',') if x.strip()] or sorted(p.name[:-5] for p in (arbeit / 'Export/Text/adv/scenario').glob('*.evsc'))
    L = ['Watch-Diagnose: Arbeit %s, resource %s, fileInfo %s' % (arbeit, res, ('%d Namen' % len(fi)) if fi is not None else ('FEHLT: ' + fehler_fi)), '']
    import story_plan, story_assets
    for nm in sz:
        f = arbeit / 'Export/Text/adv/scenario' / (nm + '.evsc')
        L.append('== %s ==' % nm)
        try:
            fe = story_assets.ensure(str(f), arbeit / 'Export', str(res), lambda x: L.append('  ' + x))
            if fe: L.append('  ensure fehlt: ' + '; '.join(fe))
            sc = s.Scene(str(f), 'ab_997_black', pruefen=False)
            VL = s.cue_len(nm)
            plan, miss = story_plan.make(sc, s, nm, lambda v: VL.wav(v) if v else None, VL, 'the captain')
            (arbeit / ('watch_diagnose_%s_ablaufplan.md' % nm)).write_text(plan, encoding='utf8')
            L.append('  Plan fehlt: ' + ('; '.join(miss) if miss else '(nichts)'))
            for m in miss:
                key = m.split()[-1].lower()
                if fi is not None: L.append('    %s -> fileInfo: %s' % (m, ', '.join(fi.get(key, [])[:4]) or 'kein Eintrag'))
        except Exception as ex:
            L.append('  %s: %s' % (type(ex).__name__, str(ex)[:400]))
            L += ['    ' + x for x in traceback.format_exc().splitlines()[-6:]]
        L.append('')
    (arbeit / 'watch_diagnose.txt').write_text('\n'.join(L) + '\n', encoding='utf8')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
