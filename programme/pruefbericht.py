"""Pruefbericht: Wird eine Szene zu Recht als 'nicht ausgepackt' (hol) oder 'fehlt' gemeldet? Ergebnis: Pruefbericht.txt im Studio-Ordner.
Nutzt dieselbe Checkliste wie das Studio (story_need.checklist) und sucht zu jedem nicht-OK-Teil zusaetzlich UNABHAENGIG im Export (lockere Namenssuche),
damit eine Fehlbeurteilung (Datei ist da, wird aber nicht erkannt) sichtbar wird. Aufruf: pruefbericht.py [Teil des Skriptnamens]"""
import json, os, sys, collections
from pathlib import Path
APP = Path(__file__).resolve().parent; HERE = APP.parent
BER = HERE / "Berichte"; BER.mkdir(exist_ok=True)      # Berichte und Listen (nur zum Lesen fuer dich)
sys.path.insert(0, str(APP)); sys.path.insert(0, str(APP / "story"))
import story_need

cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
if os.environ.get("LEGECLO_PB_ROOT"):
    cfg["export"] = os.environ["LEGECLO_PB_ROOT"]
ex = Path(cfg["export"]); res = cfg.get("resource")
flt = sys.argv[1].lower() if len(sys.argv) > 1 else ""
scr = ex / "Text/adv/scenario"
stems = sorted(p.stem for p in scr.glob("cs_*.evsc") if flt in p.stem.lower())

DIRS = {"Stimme": ex / "Sound/sound/native/adv", "Effektton": ex / "Sound/sound/native/adv", "Musik": ex / "Sound/sound/native/bgm",
        "Hintergrund": ex / "Bild/adv/back", "Standbild": ex / "Bild/adv/still", "Film": ex / "Video", "Figur": ex / "Spine/characters"}
_idx = {}


def names(d):
    if d not in _idx:
        out = []
        try:
            for r, ds, fs in os.walk(d):
                out.extend(ds); out.extend(fs)
        except OSError:
            pass
        _idx[d] = out
    return _idx[d]


def loose(group, name):
    d = DIRS.get(group)
    if d is None:
        return None
    n = name.lower()
    hits = [x for x in names(d) if n in x.lower()]
    return hits


tot = collections.Counter(); lines = []; schein = []
for i, stem in enumerate(stems, 1):
    print(f"[{i}/{len(stems)}] {stem}", flush=True)
    try:
        rows = story_need.checklist(ex, stem, res)
    except Exception as e:  # noqa: BLE001
        lines.append(f"{stem}: Pruefung fehlgeschlagen: {e}"); tot["Pruefung fehlgeschlagen"] += 1; continue
    bad = [(g, n, z) for g, n, z in rows if z != "ok"]
    for g, n, z in rows:
        tot[(g, z)] += 1
    if not bad:
        continue
    lines.append(stem + ":")
    for g, n, z in bad:
        h = loose(g, n)
        extra = ""
        if h is not None:
            extra = f"  | Export enthaelt {len(h)} passende Namen" + (": " + ", ".join(h[:3]) + (" ..." if len(h) > 3 else "") if h else "")
            if h and z != "ok":
                schein.append(f"{stem}: {g} {n} ({z}) - im Export gefunden: {h[0]}")
        lines.append(f"   {z:5} {g} {n}{extra}")

out = BER / "Pruefbericht.txt"
txt = ["PRUEFBERICHT (Skripte: %d)" % len(stems), "", "Summe je Gruppe/Zustand:"]
for k, v in sorted(tot.items(), key=lambda kv: str(kv[0])):
    txt.append(f"   {k}: {v}")
txt += ["", "VERDAECHTIG (Studio meldet hol/fehlt, im Export gibt es aber einen passenden Namen):"] + (schein or ["   keine"]) + ["", "DETAILS (nur nicht-OK-Teile):"] + lines
out.write_text("\n".join(txt) + "\n", encoding="utf-8")
print(f"Fertig: {len(schein)} verdaechtige Teile -> {out}", flush=True)
