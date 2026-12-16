# -*- coding: utf-8 -*-
"""Kampfeffekte_Pruefen 0.1.0 - prueft per fileInfo des Spiels, ob alle Kampf-/Effekt-Dateien (effectspine, battle, particleeffect, adv/effect...) im resource-Ordner vorhanden sind (Existenz + Groesse). Nur LESEN."""
import json, sys, collections
from pathlib import Path

__version__ = "0.1.0"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PREFIXE = ("effectspine/", "battle/", "particleeffect/", "adv/effect", "effect")

def main():
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8-sig"))
    res = Path(cfg.get("resource") or "")
    fi = res / "fileInfo"
    if not fi.exists():
        sys.exit(f"fileInfo nicht gefunden: {fi}")
    liste = json.loads(fi.read_text(encoding="utf-8-sig", errors="replace"))["List"]
    gruppen = collections.defaultdict(lambda: [0, 0, 0, []])  # gesamt, fehlt, groesse_abw, beispiele
    zeilen = [f"Kampfeffekte_Pruefen {__version__}", f"resource: {res}", f"fileInfo-Eintraege: {len(liste)}", ""]
    for e in liste:
        n = e["Name"]
        if not n.startswith(PREFIXE):
            continue
        teile = n.split("/")
        g = "/".join(teile[:2]) if teile[0] in ("battle",) else (teile[0] + ("/" + teile[1] if len(teile) > 2 and teile[0] == "effectspine" and teile[1] in ("battleeffect", "adventure", "common") else ""))
        pfad = res / n
        gr = gruppen[g]
        gr[0] += 1
        if not pfad.exists():
            gr[1] += 1
            gr[3].append("FEHLT   " + n)
        else:
            try:
                if pfad.stat().st_size != int(e.get("Size", -1)):
                    gr[2] += 1
                    gr[3].append(f"GROESSE {n} (lokal {pfad.stat().st_size}, fileInfo {e.get('Size')})")
            except OSError:
                pass
    zeilen.append(f"{'Gruppe':34} {'gesamt':>7} {'fehlt':>7} {'Groesse!=':>9}")
    for g, (t, f, a, _) in sorted(gruppen.items()):
        zeilen.append(f"{g:34} {t:7d} {f:7d} {a:9d}")
    zeilen.append("")
    for g, (t, f, a, bsp) in sorted(gruppen.items()):
        if bsp:
            zeilen.append(f"== {g}: {len(bsp)} Auffaelligkeiten (max. 200 gezeigt)")
            zeilen += ["   " + b for b in bsp[:200]]
            zeilen.append("")
    ber = ROOT / "Berichte"
    ber.mkdir(exist_ok=True)
    (ber / "Kampfeffekte_Pruefung.txt").write_text("\n".join(zeilen), encoding="utf-8")
    print("\n".join(zeilen[:60]))
    print(f"\nBericht: {ber / 'Kampfeffekte_Pruefung.txt'}")

main()
