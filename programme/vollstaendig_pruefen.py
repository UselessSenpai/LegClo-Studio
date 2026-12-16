"""Welche Figuren haben ALLE Dateien fuer die Episode (cs_<f>_01) UND fuer mindestens eine Szene von Anfang an (cs_<f>_02/_03)?
Nutzt die Pruefung des Studios (story_need.missing, inkl. 'holbar' aus dem Spielordner). Ergebnis: Vollstaendig.txt im Studio-Ordner."""
import json, sys
from pathlib import Path
APP = Path(__file__).resolve().parent; HERE = APP.parent
BER = HERE / "Berichte"; BER.mkdir(exist_ok=True)      # Berichte und Listen (nur zum Lesen fuer dich)
sys.path.insert(0, str(APP)); sys.path.insert(0, str(APP / "story"))
import story_need
cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
ex = Path(cfg["export"]); res = cfg.get("resource")
scr = ex / "Text/adv/scenario"
figs = sorted({p.stem[3:].rsplit("_", 1)[0] for p in scr.glob("cs_*_01.evsc")})
ok, teil = [], []
for i, f in enumerate(figs, 1):
    print(f"[{i}/{len(figs)}] {f}", flush=True)
    ep = story_need.missing(ex, f"cs_{f}_01", res)
    sz = {n: story_need.missing(ex, f"cs_{f}_{n}", res) for n in ("02", "03") if (scr / f"cs_{f}_{n}.evsc").exists()}
    good = [n for n, m in sz.items() if not m]
    if not ep and good:
        ok.append(f"{f}: Episode + Szene " + ", ".join(str(int(n) - 1) for n in good))
    else:
        teil.append(f"{f}: Episode {'OK' if not ep else 'fehlt ' + str(len(ep))}; " + "; ".join(f"Szene {int(n) - 1} {'OK' if not m else 'fehlt ' + str(len(m)) + ' (' + ', '.join(m[:3]) + ')'}" for n, m in sz.items()))
out = BER / "Vollstaendig.txt"
out.write_text("VOLLSTAENDIG (Episode und mindestens eine Szene von Anfang an):\n" + "\n".join(ok) + "\n\nTEILWEISE:\n" + "\n".join(teil) + "\n", encoding="utf-8")
print(f"Fertig: {len(ok)} vollstaendig, {len(teil)} teilweise -> {out}", flush=True)
