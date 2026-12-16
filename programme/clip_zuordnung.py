#!/usr/bin/env python3
"""Welche Filme/Standbilder (adv/movie hs_*_mo_NNNN, adv/still hs_*_st_NNNN) gehoeren zu keinem Skript - und welche Skripte nennen Clips, die es nicht gibt?
Nur Lesen. Quellen: <resource>\\fileInfo (was das Spiel kennt) und alle Skripte in Export\\Text\\adv\\scenario\\*.evsc (Clip-Namen im Skript).
Aufruf : clip_zuordnung.py [Suchwort]     (Suchwort, z. B. richard: Gruppen/Skripte dazu werden ausfuehrlich gelistet; ohne Angabe: richard)
Ergebnis: Konsole + Berichte\\Clip_Zuordnung.txt"""
__version__ = "0.1.0"
import difflib, json, re, sys
from collections import defaultdict
from pathlib import Path

APP = Path(__file__).resolve().parent
HERE = APP.parent
RX_MO = re.compile(r"^adv/movie/(hs_.+)_mo_(\d{4})\.usm\.bytes$")
RX_ST = re.compile(r"^adv/still/(hs_.+)_st_(\d{4})\.(?:jpg|png)$")
RX_REF = re.compile(rb"(hs_[a-z0-9_]*?_(?:mo|st)_\d{4})")


def main():
    term = (sys.argv[1] if len(sys.argv) > 1 else "richard").lower()
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8-sig"))
    info = json.loads((Path(cfg["resource"]) / "fileInfo").read_text(encoding="utf-8-sig"))["List"]
    have = {}                                            # clip-name -> (art, gruppe)
    for e in info:
        n = e["Name"]
        m = RX_MO.match(n)
        if m:
            have[f"{m.group(1)}_mo_{m.group(2)}"] = ("Film", m.group(1))
            continue
        m = RX_ST.match(n)
        if m:
            have[f"{m.group(1)}_st_{m.group(2)}"] = ("Standbild", m.group(1))
    d = Path(cfg["export"]) / "Text" / "adv" / "scenario"
    scripts = sorted(d.glob("*.evsc"))
    if not scripts:
        sys.exit(f"Keine Skripte in {d}")
    ref = {}                                             # skript -> {clips}
    used = set()
    for f in scripts:
        c = {m.decode() for m in RX_REF.findall(f.read_bytes().lower())}
        if c:
            ref[f.stem] = c
            used |= c
    out = [f"Clip_Zuordnung {__version__}: {len(have)} Clips in der fileInfo, {len(scripts)} Skripte, {len(ref)} davon nennen Clips"]
    orphan = defaultdict(list)
    for c, (art, g) in sorted(have.items()):
        if c not in used:
            orphan[g].append(c)
    out.append("")
    out.append(f"A) Clips ohne Skript: {sum(len(v) for v in orphan.values())} in {len(orphan)} Gruppen")
    for g, cl in sorted(orphan.items()):
        out.append(f"  {g}: {len(cl)} Clips" + ("   <-- Suchwort" if term in g else ""))
        if term in g:
            for c in cl:
                out.append(f"      {c}")
    missing = {}
    for s, cs in ref.items():
        mi = sorted(c for c in cs if c not in have)
        if mi:
            missing[s] = mi
    out.append("")
    out.append(f"B) Skripte, die Clips nennen, die es nicht gibt: {len(missing)}")
    for s, mi in sorted(missing.items()):
        out.append(f"  {s}: " + ", ".join(mi[:8]) + (" ..." if len(mi) > 8 else ""))
    out.append("")
    out.append(f"C) Skripte mit '{term}' im Namen und ihre Clips")
    for s in sorted(ref):
        if term in s:
            out.append(f"  {s}: " + ", ".join(sorted(ref[s])))
    for s in scripts:
        if term in s.stem and s.stem not in ref:
            out.append(f"  {s.stem}: (nennt keine Clips)")
    out.append("")
    out.append("D) Naechste Verwandte der Gruppen ohne Skript (Namensaehnlichkeit mit Skripten, die Clips nennen, die fehlen)")
    for g in sorted(orphan):
        if term not in g:
            continue
        stem = g[3:] if g.startswith("hs_") else g
        sc = sorted(((difflib.SequenceMatcher(None, stem, s[3:] if s.startswith("cs_") else s).ratio(), s) for s in missing), reverse=True)[:5]
        out.append(f"  {g}: " + ", ".join(f"{s} ({r:.2f})" for r, s in sc))
    txt = "\n".join(out)
    print(txt)
    ber = HERE / "Berichte"
    ber.mkdir(exist_ok=True)
    (ber / "Clip_Zuordnung.txt").write_text(txt + "\n", encoding="utf-8")
    print(f"\nBericht: {ber / 'Clip_Zuordnung.txt'}")


if __name__ == "__main__":
    main()
