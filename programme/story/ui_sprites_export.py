"""Schreibt alle Sprites der Spiel-Atlanten (ui/atlas/*.spriteatlas) einzeln als PNG + Namensliste.
Nur lesen; Ausgabe nach <root>\\Engine_Test\\Viewer_Assets\\atlas\\ (Name = Spritename). Aufruf:
  python ui_sprites_export.py --root "D:\\Download\\LegeClo Project"
Danach: Namensliste atlas_namen.txt (Name, Groesse) - daraus waehle ich Panel, Zeilen, Reiter, Knoepfe fuer den Viewer."""
import argparse, re, sys
from pathlib import Path


def sicher(n):
    return re.sub(r'[\\/:*?"<>|]', "_", n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    a = ap.parse_args()
    root = Path(a.root)
    res = root / "com.dmm.johren.ntk.legeclo" / "files" / "resource"
    quellen = sorted((res / "ui" / "atlas").glob("*")) if (res / "ui" / "atlas").exists() else []
    if not quellen:
        sys.exit(f"Keine Atlanten gefunden in {res / 'ui' / 'atlas'}")
    import UnityPy
    out = root / "Engine_Test" / "Viewer_Assets" / "atlas"
    out.mkdir(parents=True, exist_ok=True)
    zeilen = []
    n = fehl = 0
    for q in quellen:
        if not q.is_file():
            continue
        env = UnityPy.load(str(q))
        for o in env.objects:
            if o.type.name != "Sprite":
                continue
            try:
                s = o.read()
                im = s.image
                name = s.m_Name
            except Exception as e:  # noqa: BLE001
                fehl += 1
                zeilen.append(f"FEHLER {q.name} pfad {o.path_id}: {e}")
                continue
            f = out / (sicher(name) + ".png")
            k = 1
            while f.exists():
                k += 1
                f = out / (sicher(name) + f"__{k}.png")
            im.save(f)
            n += 1
            zeilen.append(f"{name}\t{im.size[0]}x{im.size[1]}\t{q.name}")
    (out.parent / "atlas_namen.txt").write_text("\n".join(sorted(zeilen)) + "\n", encoding="utf-8")
    print(f"{n} Sprites geschrieben, {fehl} Fehler -> {out}")
    print("Namensliste:", out.parent / "atlas_namen.txt")


if __name__ == "__main__":
    main()
