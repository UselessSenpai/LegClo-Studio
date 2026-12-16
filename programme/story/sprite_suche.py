"""Listet Sprite-/Texture2D-Namen (nur lesen), die zu den Suchbegriffen passen - im entpackten APK und in den ui-Buendeln des Spiels.
  python sprite_suche.py --root "D:\\Download\\LegeClo Project" [--muster "episode|secret|story|legend|record|tab|gift|voice"]
Ausgabe: Engine_Test\\Viewer_Assets\\sprite_suche.txt (Name, Typ, Groesse, Datei)."""
import argparse, os, re, sys, time
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--muster", default=r"episode|secret|story|legend|record|gift|voice|claimed|parchment|paper|scroll|note|chara.?story|record_")
    a = ap.parse_args()
    root = Path(a.root)
    rx = re.compile(a.muster, re.I)
    import UnityPy
    quellen = []
    apk = root / "legeclo-x_95"
    if apk.exists():
        for dp, dn, fn in os.walk(apk):
            for f in fn:
                p = Path(dp) / f
                low = f.lower()
                if low.endswith((".assets", ".resS", ".bundle", ".unity3d")) or low.startswith(("sharedassets", "resources", "globalgamemanagers", "level")) or p.suffix == "":
                    try:
                        if p.stat().st_size > 1000:
                            quellen.append(p)
                    except OSError:
                        pass
    ui = root / "com.dmm.johren.ntk.legeclo" / "files" / "resource" / "ui"
    if ui.exists():
        for dp, dn, fn in os.walk(ui):
            for f in fn:
                if not f.lower().endswith((".png", ".jpg", ".mat", ".controller", ".prefab", ".fbx", ".json", ".txt")):
                    quellen.append(Path(dp) / f)
    out = root / "Engine_Test" / "Viewer_Assets" / "sprite_suche.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    zeilen = []
    t0 = time.time()
    n = 0
    for q in quellen:
        n += 1
        try:
            with open(q, "rb") as fh:
                kopf = fh.read(8)
            if not (kopf[:7] == b"UnityFS" or kopf[:5] == b"Unity" or q.suffix in ("", ".assets") or q.name.lower().startswith(("sharedassets", "resources", "level", "globalgamemanagers"))):
                continue
            env = UnityPy.load(str(q))
        except Exception:
            continue
        for o in env.objects:
            if o.type.name not in ("Sprite", "Texture2D", "SpriteAtlas"):
                continue
            try:
                d = o.read()
                nm = d.m_Name
            except Exception:
                continue
            if rx.search(nm or ""):
                sz = ""
                try:
                    sz = f"{d.m_Width}x{d.m_Height}"
                except Exception:
                    try:
                        sz = f"{int(d.m_Rect.width)}x{int(d.m_Rect.height)}"
                    except Exception:
                        pass
                zeilen.append(f"{nm}\t{o.type.name}\t{sz}\t{q}")
        if time.time() - t0 > 1:
            print(f"\r{n}/{len(quellen)} Dateien, {len(zeilen)} Treffer", end="", flush=True)
            t0 = time.time()
    print()
    out.write_text("\n".join(sorted(set(zeilen))) + "\n", encoding="utf-8")
    print(f"{len(set(zeilen))} Treffer -> {out}")


if __name__ == "__main__":
    main()
