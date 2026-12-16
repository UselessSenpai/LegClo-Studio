#!/usr/bin/env python3
"""Beleg: Dateien holen (story_assets.ensure) nacheinander = gleichzeitig (LEGECLO_HOLEN_PARALLEL=1).
Je Szene zwei frische temporaere Export-Ordner, danach Datei fuer Datei (Name + Inhalt) verglichen. Bericht: Berichte\\Holen_Gleich_Test.txt.
Aufruf: python holen_gleich_test.py --resource <resource> [--szenen a,b,c]"""
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import argparse, filecmp, os, shutil, tempfile, time
from pathlib import Path
import watch_qt as W


def baum(d):
    d = Path(d); return {p.relative_to(d).as_posix(): p for p in d.rglob('*') if p.is_file()}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--resource', required=True)
    ap.add_argument('--szenen', default='cs_brunhild_03,cs_clreopatra_01,cs_aera_01')
    a = ap.parse_args()
    import story_render as s, story_assets as A
    tools = [str(W.APP / 'tools')] + [str(p) for p in (W.APP / 'tools').rglob('*') if p.is_dir()]; os.environ['PATH'] = os.pathsep.join(tools) + os.pathsep + os.environ.get('PATH', '')
    L = ['Holen-Gleich-Test %s (nacheinander gegen gleichzeitig)' % time.strftime('%Y-%m-%d %H:%M:%S')]; alle = True
    rep = W.APP.parent / 'Berichte' / 'Holen_Gleich_Test.txt'
    for n in [x.strip() for x in a.szenen.split(',') if x.strip()]:
        ar = Path(tempfile.mkdtemp(prefix='legeclo_holen_'))
        try:
            evsc = W.skript_bereitstellen(a.resource, ar, n); erg = {}
            for art in ('nacheinander', 'gleichzeitig'):
                ex = ar / art / 'Export'; ex.mkdir(parents=True)
                os.environ['LEGECLO_HOLEN_PARALLEL'] = '1' if art == 'gleichzeitig' else '0'
                s.set_root(W.PROJEKT); s.set_export(ex); s.set_res(a.resource)
                t0 = time.time(); miss = A.ensure(str(evsc), s.ROOT, a.resource, lambda x: None); erg[art] = (time.time() - t0, miss, baum(ex))
            (t1, m1, b1), (t2, m2, b2) = erg['nacheinander'], erg['gleichzeitig']
            nur1 = sorted(set(b1) - set(b2)); nur2 = sorted(set(b2) - set(b1))
            anders = [k for k in sorted(set(b1) & set(b2)) if not filecmp.cmp(b1[k], b2[k], shallow=False)]
            nur_folge = []      # Merk-Dateien (JSON-Woerterbuch, per Schluessel gelesen): gleicher Inhalt in anderer Schluessel-Reihenfolge zaehlt als gleich, wird aber genannt
            for k in list(anders):
                if k.endswith('.json'):
                    import json
                    try: j1, j2 = json.loads(b1[k].read_text(encoding='utf-8')), json.loads(b2[k].read_text(encoding='utf-8'))
                    except Exception: continue  # noqa: BLE001
                    if j1 == j2: anders.remove(k); nur_folge.append(k)
                    else: L.append('   %s: Schluessel nur nacheinander %s, nur gleichzeitig %s, Werte anders %s' % (k, sorted(set(j1) - set(j2))[:5], sorted(set(j2) - set(j1))[:5], [x for x in set(j1) & set(j2) if j1[x] != j2[x]][:5]))
            for k in nur_folge: L.append('   %s: gleicher Inhalt, nur andere Reihenfolge der Eintraege' % k)
            ok = not nur1 and not nur2 and not anders and m1 == m2
            alle = alle and ok
            L.append('%s: %d Dateien; nacheinander %.1f s, gleichzeitig %.1f s; fehlend %s / %s -> %s' % (n, len(b1), t1, t2, m1 or '-', m2 or '-', 'GLEICH' if ok else 'UNTERSCHIED'))
            for k in (nur1[:5] + nur2[:5] + anders[:10]): L.append('   %s %s' % ('nur nacheinander' if k in nur1 else 'nur gleichzeitig' if k in nur2 else 'Inhalt anders', k))
        except Exception:      # noqa: BLE001
            import traceback; L.append('%s: FEHLER' % n); L.append(traceback.format_exc()[-1200:]); alle = False
        finally:
            shutil.rmtree(ar, ignore_errors=True)
        rep.write_text('\n'.join(L) + '\n', encoding='utf-8')
    L.append('ERGEBNIS: %s' % ('ALLES GLEICH' if alle else 'UNTERSCHIEDE/FEHLER'))
    rep.write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L))


if __name__ == '__main__':
    main()
