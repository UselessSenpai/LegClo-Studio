# Prueft alle Szenen und zeigt den Fortschritt laufend an; schreibt Sperren.txt Zeile fuer Zeile.
import sys, os, time, collections, re
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pruefung import pruefe, STUFEN

exp = Path(sys.argv[1])
out = Path(sys.argv[2])
dateien = sorted((exp / 'Text/adv/scenario').glob('*.evsc'))
n = len(dateien); t0 = time.time()
print('%d Szenen' % n, flush=True)
gruende = collections.Counter(); gesperrt = 0
with open(out, 'w', encoding='utf-8') as f:
    for i, p in enumerate(dateien, 1):
        try:
            r = pruefe(exp, p.stem, None)
            ok = r['bereit']; gr = list(r['gruende'])
        except Exception as e:
            ok = False; gr = ['FEHLER %s: %s' % (type(e).__name__, e)]
        if not ok:
            gesperrt += 1
            for g in gr:
                gruende[re.sub(r'\d+', '#', g)[:140]] += 1
        f.write('%-28s %-8s %s\n' % (p.stem, 'BEREIT' if ok else 'GESPERRT', '; '.join(gr)[:400])); f.flush()
        if i % 25 == 0 or i == n:
            print('%d/%d  gesperrt: %d  (%.0f s)' % (i, n, gesperrt, time.time() - t0), flush=True)
    f.write('\n=== Gruende nach Haeufigkeit ===\n')
    for g, c in gruende.most_common():
        f.write('%5d  %s\n' % (c, g))
print('fertig: %d von %d gesperrt' % (gesperrt, n), flush=True)
