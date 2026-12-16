#!/usr/bin/env python3
"""NUR LESEN: freier Platz auf den Laufwerken und LegeClo-Reste im Temp-Ordner (legeclo_*, LegeClo_*, _teile). Bericht: Berichte\\Temp_Speicher.txt"""
import os, shutil, tempfile, time
from pathlib import Path
HERE = Path(__file__).resolve().parent


def groesse(p):
    s = 0
    for r, _, fs in os.walk(p):
        for f in fs:
            try: s += os.path.getsize(os.path.join(r, f))
            except OSError: pass
    return s


def main():
    L = ['Temp-Speicher %s' % time.strftime('%Y-%m-%d %H:%M:%S')]
    for d in ('C:\\', 'D:\\'):
        try: u = shutil.disk_usage(d); L.append('%s frei %.1f GB von %.1f GB' % (d, u.free / 1e9, u.total / 1e9))
        except OSError as ex: L.append('%s ? (%s)' % (d, ex))
    t = Path(tempfile.gettempdir()); L.append('Temp: %s' % t); ges = 0; zeilen = []
    for p in t.iterdir():
        if p.name.lower().startswith('legeclo'):
            g = groesse(p) if p.is_dir() else p.stat().st_size; ges += g
            zeilen.append((g, '%8.2f GB  %s  (%s)' % (g / 1e9, p.name, time.strftime('%Y-%m-%d %H:%M', time.localtime(p.stat().st_mtime)))))
    L += [z for _, z in sorted(zeilen, reverse=True)]; L.append('LegeClo-Reste gesamt: %.2f GB in %d Eintraegen' % (ges / 1e9, len(zeilen)))
    tops = []
    for p in t.iterdir():
        if not p.name.lower().startswith('legeclo'):
            try: tops.append((groesse(p) if p.is_dir() else p.stat().st_size, p.name))
            except OSError: pass
    L.append('Groesste andere Eintraege im Temp:'); L += ['%8.2f GB  %s' % (g / 1e9, n) for g, n in sorted(tops, reverse=True)[:10]]
    rep = HERE.parent / 'Berichte' / 'Temp_Speicher.txt'; rep.write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L))


if __name__ == '__main__':
    main()
