"""Liest SkeletonDataAsset.scale (und weitere kleine Felder) aller *skeletondata*-Dateien aus dem Spiel-Resource-Ordner (nur lesen).
Ergebnis: Skel_Scale.txt im Studio-Ordner. Grundlage fuer K/Y0 (Figuren) und die Effekt-Groesse aus den Spieldaten."""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
BER = HERE / "Berichte"; BER.mkdir(exist_ok=True)      # Berichte und Listen (nur zum Lesen fuer dich)
cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
res = Path(cfg["resource"])
import UnityPy
L = [f"resource: {res}", ""]
n = 0
for p in sorted(res.rglob("*")):
    if not p.is_file() or "skeletondata" not in p.name.lower():
        continue
    rel = p.relative_to(res).as_posix()
    try:
        env = UnityPy.load(str(p))
    except Exception as e:  # noqa: BLE001
        L.append(f"{rel} | FEHLER laden: {e}"); continue
    hit = False
    for o in env.objects:
        if o.type.name != "MonoBehaviour":
            continue
        try:
            tt = o.read_typetree()
        except Exception as e:  # noqa: BLE001
            L.append(f"{rel} | typetree FEHLER: {e}"); continue
        if "scale" not in tt:
            continue
        hit = True; n += 1
        small = {k: v for k, v in tt.items() if isinstance(v, (int, float, bool, str)) and k not in ("m_Name",) and len(str(v)) < 60}
        L.append(f"{rel} | scale={tt['scale']!r} | " + json.dumps(small, ensure_ascii=False))
    if not hit:
        L.append(f"{rel} | (kein MonoBehaviour mit 'scale')")
L.insert(1, f"{n} SkeletonDataAssets mit scale")
(BER / "Skel_Scale.txt").write_text("\n".join(L) + "\n", encoding="utf-8")
print("\n".join(L[:15])); print("... ->", BER / "Skel_Scale.txt")
