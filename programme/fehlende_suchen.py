#!/usr/bin/env python3
"""Sucht Namen aus der Bibliotheks-Liste "unvollstaendig" in den Skripten und im Export.

Fuer jeden Suchbegriff: (1) in welchen Skripten (Skripte_JP, Skripte_Video) er in welchem Befehl steht, (2) welche Dateien/Ordner im Export aehnlich heissen.
Nur Lesen und Berichten (Berichte\\Fehlende_Suche.txt), es wird nichts veraendert.
Aufruf: fehlende_suchen.py [BEGRIFF ...]   (ohne Begriff: die offenen Punkte vom 04.12.)"""
__version__ = "1.2.0"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import difflib, os, sys, unicodedata
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parent
HERE = APP.parent
ROOT = HERE.parent      # Projektordner (Skripte_JP, Skripte_Video, Export)
STANDARD = ["ab_085_resort_hiru_kumori", "汎用_校庭_昼", "ハロウィンイベント背景_昼", "ホーエンハイム（真）"]
MAXZEILEN = 4


def norm(s):
    """Kleinschreibung, Voll-/Halbbreite vereinheitlicht (Klammern, Ziffern), damit (真) und （真） gleich gelten"""
    return unicodedata.normalize("NFKC", str(s)).lower()


def lesen(pfad):
    import evsc
    d = Path(pfad).read_bytes()
    h, p, recs = evsc._records(d)
    return recs


def skripte():
    for ordner in ("Skripte_JP", "Skripte_Video"):
        for f in sorted((ROOT / ordner).glob("*.evsc")):
            yield ordner, f


def export_namen():
    namen = {}
    for sub in ("Spine", "Bild", "Sound"):
        for r, ds, fs in os.walk(ROOT / "Export" / sub):
            for n in ds + fs:
                namen.setdefault(Path(n).stem.lower(), str(Path(r) / n))
    return namen


def main():
    begriffe = [b for b in sys.argv[1:] if not b.startswith("-")] or STANDARD
    out = [f"Fehlende_Suche {datetime.now():%Y-%m-%d %H:%M}  Begriffe: {', '.join(begriffe)}", ""]
    treffer = {b: {} for b in begriffe}
    alle = set()      # alle Texte aller Skripte (fuer die Liste der nicht benutzten Hintergruende)
    fehler = 0
    n = 0
    for ordner, f in skripte():
        n += 1
        try:
            recs = lesen(f)
        except Exception:
            fehler += 1; continue
        for i, (op, a) in enumerate(recs):
            strs = [x[1] for x in a if x[0] == 3]
            alle.update(s_.lower() for s_ in strs)
            nstr = [norm(s) for s in strs]
            zahlen = [x[1] for x in a if x[0] != 3]
            for b in begriffe:
                if b.isdigit(): treffer_zahl = int(b) in zahlen
                else: treffer_zahl = False
                if treffer_zahl or any(norm(b) in s for s in nstr):
                    z = treffer[b].setdefault(f"{ordner}\\{f.name}", [])
                    z.append(f"Zeile {i} Befehl {op}: " + " | ".join(f"{x[0]}:{x[1]}" for x in a)[:240])
    print(f"{n} Skripte gelesen, {fehler} nicht lesbar", flush=True)
    namen = export_namen()
    print(f"{len(namen)} Namen im Export", flush=True)
    for b in begriffe:
        out.append("=" * 70)
        out.append(f"Begriff: {b}")
        t = treffer[b]
        out.append(f"  in {len(t)} Skript-Dateien")
        for k in list(t)[:25]:
            out.append(f"    {k}  ({len(t[k])}x)")
            for z in t[k][:MAXZEILEN]: out.append(f"        {z}")
        if len(t) > 25: out.append(f"    ... und {len(t) - 25} weitere")
        bl = b.lower()
        exakt = [namen[k] for k in namen if k == bl]
        teil = [namen[k] for k in namen if bl in k or (len(k) > 4 and k in bl)][:15]
        aehn = [namen[k] for k in difflib.get_close_matches(bl, list(namen), n=8, cutoff=0.7)]
        out.append(f"  Export exakt: {exakt if exakt else 'nichts'}")
        out.append(f"  Export enthaelt/enthalten in: {teil if teil else 'nichts'}")
        out.append(f"  Export aehnlich: {aehn if aehn else 'nichts'}")
        out.append("")
    back = ROOT / "Export" / "Bild" / "adv" / "back"
    if back.exists():
        waisen = sorted(d.name for d in back.iterdir() if d.name.lower() not in alle)
        out.append("=" * 70)
        out.append(f"Hintergruende im Export, die KEIN Skript nennt ({len(waisen)} von {sum(1 for _ in back.iterdir())}):")
        out += ["  " + w for w in waisen]
    (HERE / "Berichte").mkdir(exist_ok=True)
    (HERE / "Berichte" / "Fehlende_Suche.txt").write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out[:60]))


if __name__ == "__main__":
    main()
