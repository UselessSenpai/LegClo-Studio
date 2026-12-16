#!/usr/bin/env python3
"""Skript-VM pruefen: alle Skripte (Export\\Text\\adv\\scenario\\*.evsc) - welche brauchen die VM (Systembefehle/Werte), laufen ihre Varianten durch,
und liefert die VM bei allen anderen genau die Datei-Reihenfolge (keine Aenderung). Bericht: Berichte\\VM_Pruefung.txt"""
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import struct, time
from collections import Counter
from pathlib import Path
import skript_vm as V

APP = Path(__file__).resolve().parent
ORDNER = APP.parent.parent / 'Export' / 'Text' / 'adv' / 'scenario'


def main():
    L = ['VM-Pruefung %s, Ordner %s' % (time.strftime('%Y-%m-%d %H:%M:%S'), ORDNER)]; c = Counter(); vm = []
    for f in sorted(ORDNER.glob('*.evsc')):
        try:
            d = f.read_bytes(); pool = struct.unpack_from('<8I', d, 12)[1]
            tv = lambda v, d=d, pool=pool: d[pool + v:d.find(b'\0', pool + v)].decode('utf8', 'replace')
            if not V.hat_vm(d):
                R = V.datensaetze(d); aus, men, _ = V.ablauf(d, None, tv)
                erwartet = [i for i, r in enumerate(R) if r[1] == 0 and r[2] >= 29]
                c['ohne VM'] += 1
                if aus != erwartet: c['ohne VM, ABWEICHUNG'] += 1; L.append('ABWEICHUNG ohne VM: %s' % f.name)
                continue
            var = V.varianten(d, tv); c['mit VM'] += 1
            vm.append('%s: %d Varianten %s' % (f.name, len(var), '; '.join('%s=%s' % (w, '/'.join(m_['texte'][m_['wahl']] for m_ in m)) for w, m in var)))
        except Exception as ex:      # noqa: BLE001
            c['FEHLER'] += 1; L.append('FEHLER %s: %s: %s' % (f.name, type(ex).__name__, ex))
    L.append('Zaehlung: %s' % dict(c)); L += vm
    rep = APP.parent / 'Berichte' / 'VM_Pruefung.txt'; rep.write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L))


if __name__ == '__main__':
    main()
