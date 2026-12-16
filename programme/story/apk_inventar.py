"""Inventar des entpackten APK (nur lesen): je Datei die Objektarten, alle TextAsset-Namen mit Groesse und die groessten MonoBehaviour-/ScriptableObject-Objekte.
  python apk_inventar.py --root "D:\\Download\\LegeClo Project"
Ausgabe: Engine_Test\\Viewer_Assets\\apk_inventar.txt"""
import argparse, collections, os, sys
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    a = ap.parse_args()
    root = Path(a.root)
    apk = root / "legeclo-x_95"
    if not apk.exists():
        sys.exit(f"nicht gefunden: {apk}")
    import UnityPy
    zeilen = []
    for dp, dn, fn in os.walk(apk):
        for f in fn:
            p = Path(dp) / f
            try:
                sz = p.stat().st_size
                with open(p, "rb") as fh:
                    kopf = fh.read(16)
            except OSError:
                continue
            if sz < 500:
                continue
            ist = kopf[:7] == b"UnityFS" or kopf[:4] == b"Unit" or f.endswith((".assets", ".resource")) or f.startswith(("sharedassets", "level", "globalgamemanagers", "unity default"))
            if not ist or f.endswith(".resS") or f.endswith(".resource"):
                continue
            try:
                env = UnityPy.load(str(p))
            except Exception as e:  # noqa: BLE001
                zeilen.append(f"## {p.relative_to(apk)}  ({sz} B)  FEHLER {e}")
                continue
            c = collections.Counter(o.type.name for o in env.objects)
            zeilen.append(f"## {p.relative_to(apk)}  ({sz} B)  Objekte: {dict(c.most_common(12))}")
            gross = []
            for o in env.objects:
                t = o.type.name
                if t == "TextAsset":
                    try:
                        d = o.read()
                        zeilen.append(f"   TextAsset {d.m_Name!r} {o.byte_size} B")
                    except Exception:
                        pass
                elif t in ("MonoBehaviour", "ScriptableObject") and o.byte_size > 20000:
                    try:
                        nm = o.read().m_Name
                    except Exception:
                        nm = "?"
                    gross.append((o.byte_size, nm))
            for s, nm in sorted(gross, reverse=True)[:15]:
                zeilen.append(f"   MonoBehaviour gross {nm!r} {s} B")
    out = root / "Engine_Test" / "Viewer_Assets" / "apk_inventar.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    print(f"{len(zeilen)} Zeilen -> {out}")


if __name__ == "__main__":
    main()
