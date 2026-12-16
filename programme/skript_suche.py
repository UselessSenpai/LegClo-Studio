#!/usr/bin/env python3
"""Sucht in allen umgewandelten Skripten (Export\\Text\\adv\\scenario\\*.evsc) nach einem Text (Clip-, Still-, Stimmen-Name o. ae.) und nennt, welche Skripte ihn enthalten.
Nur Lesen, nichts wird veraendert. Der Suchtext darf ein Teil eines Namens sein (z. B. richard_i1 findet hs_richard_i1_mo_0201).
Aufruf : skript_suche.py [Suchtext ...]      (ohne Angabe: richard_i1)
Ergebnis: Konsole + Berichte\\Skript_Suche.txt"""
__version__ = "0.1.0"
import json, sys
from pathlib import Path

APP = Path(__file__).resolve().parent
HERE = APP.parent


def main():
    terms = [t.lower() for t in sys.argv[1:]] or ["richard_i1"]
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8-sig"))
    d = Path(cfg["export"]) / "Text" / "adv" / "scenario"
    files = sorted(d.glob("*.evsc"))
    if not files:
        sys.exit(f"Keine Skripte gefunden in {d}")
    out = [f"Skript_Suche {__version__}  {len(files)} Skripte in {d}"]
    for t in terms:
        tb = t.encode("utf-8")
        hits = []
        for f in files:
            b = f.read_bytes().lower()
            n = b.count(tb)
            if n:
                hits.append((f.stem, n))
        out.append("")
        out.append(f"'{t}': {len(hits)} Skript(e)")
        for s, n in hits:
            out.append(f"  {s}  ({n}x)")
    txt = "\n".join(out)
    print(txt)
    ber = HERE / "Berichte"
    ber.mkdir(exist_ok=True)
    (ber / "Skript_Suche.txt").write_text(txt + "\n", encoding="utf-8")
    print(f"\nBericht: {ber / 'Skript_Suche.txt'}")


if __name__ == "__main__":
    main()
