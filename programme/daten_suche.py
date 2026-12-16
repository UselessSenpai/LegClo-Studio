#!/usr/bin/env python3
"""Sucht einen Namen in den Daten der Bundles im resource-Ordner (Unity-Objekte: Tabellen, Skripte, Prefabs, ScriptableObjects). Nur Lesen.
Bilder, Ton, Meshes, Shader und Videos werden uebersprungen (dort stehen keine Tabellen). Dateien, die kein Bundle sind, werden roh durchsucht.
Aufruf : daten_suche.py [Suchtext ...] [--ordner adv,ui,...] [--alles]
         Suchtext: Standard richard_i1 (Teilstring, Gross/klein egal)
         --ordner: nur diese Unterordner von resource (Standard: alle ausser sound, movie, characters, effectspine, particleeffect, background, battle)
         --alles : wirklich alle Ordner
Ergebnis: laufend auf der Konsole + Berichte\\Daten_Suche.txt"""
__version__ = "0.1.0"
import json, sys, time
from pathlib import Path

APP = Path(__file__).resolve().parent
HERE = APP.parent
SKIP_TYPES = {"Texture2D", "AudioClip", "Mesh", "Shader", "VideoClip", "Cubemap", "Texture3D", "Font", "Material", "AnimationClip"}
SKIP_DIRS = {"sound", "movie", "characters", "effectspine", "particleeffect", "background", "battle"}


def main():
    args = sys.argv[1:]
    alles = "--alles" in args
    ordner = None
    if "--ordner" in args:
        i = args.index("--ordner")
        ordner = {x.strip().lower() for x in args[i + 1].split(",")}
        del args[i:i + 2]
    terms = [a.lower().encode("utf-8") for a in args if not a.startswith("--")] or [b"richard_i1"]
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8-sig"))
    res = Path(cfg["resource"])
    import UnityPy
    files = []
    for p in res.rglob("*"):
        if not p.is_file() or p.suffix == ".tmp":
            continue
        top = p.relative_to(res).parts[0].lower()
        if ordner and top not in ordner:
            continue
        if not ordner and not alles and top in SKIP_DIRS:
            continue
        files.append(p)
    ber = HERE / "Berichte"
    ber.mkdir(exist_ok=True)
    out = [f"Daten_Suche {__version__}: {len(files)} Dateien, Suche nach {[t.decode() for t in terms]}"]
    print(out[0], flush=True)
    t0 = time.time()
    hits = 0
    for i, p in enumerate(files, 1):
        rel = p.relative_to(res).as_posix()
        try:
            data = p.read_bytes()
        except OSError:
            continue
        found = []
        try:
            env = UnityPy.load(data)
            n_obj = 0
            for o in env.objects:
                n_obj += 1
                if o.type.name in SKIP_TYPES:
                    continue
                try:
                    raw = o.get_raw_data().lower()
                except Exception:  # noqa: BLE001
                    continue
                for t in terms:
                    if t in raw:
                        found.append(f"{o.type.name} #{o.path_id}: {t.decode()}")
            if not n_obj:
                raise ValueError("kein Bundle")
        except Exception:  # noqa: BLE001
            low = data.lower()
            for t in terms:
                if t in low:
                    found.append(f"roh: {t.decode()}")
        if found:
            hits += 1
            line = f"TREFFER {rel}: " + "; ".join(found[:6])
            out.append(line)
            print(line, flush=True)
        if i % 2000 == 0:
            print(f"  {i}/{len(files)}  ({time.time() - t0:.0f} s, {hits} Treffer)", flush=True)
    out.append(f"fertig: {hits} Datei(en) mit Treffer, {time.time() - t0:.0f} s")
    print(out[-1], flush=True)
    (ber / "Daten_Suche.txt").write_text("\n".join(out) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
