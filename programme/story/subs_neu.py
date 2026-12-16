#!/usr/bin/env python3
"""Untertitel (.ass / .srt) fertiger Story-Videos neu schreiben, aus den beim Rendern gespeicherten Zeiten (<video>.zeiten.json).

Die Zeilen bleiben exakt dort, wo das Video sie hat - das Skript wird NICHT neu gelesen, es entsteht keine neue Zeitleiste. Geaendert werden darf nur
Spielername und Format (sidecar = .ass, srt = .srt). Fehlt die Zeiten-Datei (Video vor 6.3.51 gerendert), wird nichts geschrieben: Abbruch statt Raten,
das Video muss neu produziert werden. embed/burn sind im Video selbst und nur durch Neu-Produzieren aenderbar.
Aufruf: subs_neu.py <video.mp4> [...] --player <Name> --subs sidecar|srt|none"""
__version__ = "1.0.0"
import argparse, json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import scene_audio as sa


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("videos", nargs="+")
    ap.add_argument("--player", default="the captain")
    ap.add_argument("--subs", default="sidecar")
    a = ap.parse_args(argv)
    fehler = 0
    for v in a.videos:
        v = Path(v)
        z = v.with_suffix(".zeiten.json")
        if not z.exists():
            print(f"{v.name}: keine gespeicherten Zeiten (Video aelter als 6.3.51) - Untertitel NICHT neu geschrieben, Video muss neu produziert werden", flush=True); fehler += 1; continue
        if a.subs in ("embed", "burn"):
            print(f"{v.name}: {a.subs} steckt im Video - nur durch Neu-Produzieren aenderbar, nichts geschrieben", flush=True); fehler += 1; continue
        if a.subs == "none":
            print(f"{v.name}: Untertitel 'keine' - nichts zu schreiben", flush=True); continue
        try:
            d = json.loads(z.read_text(encoding="utf-8"))
            evs = [dict(t0=e["t0"], t1=e["t1"], speaker=e["spk"].replace("the captain", a.player), text=e["text"].replace("the captain", a.player), kind="voiced" if e.get("voiced") else "text", wav=None) for e in d["zeilen"]]
            if a.subs == "srt":
                sa.write_srt(str(v.with_suffix(".srt")), evs, d["t0"]); print(f"{v.name}: .srt neu geschrieben ({len(evs)} Zeilen)", flush=True)
            else:
                sa.write_ass(str(v.with_suffix(".ass")), evs, d["t0"], W=d["W"], H=d["H"], k=d["H"] / 720.0); print(f"{v.name}: .ass neu geschrieben ({len(evs)} Zeilen)", flush=True)
        except (OSError, ValueError, KeyError) as ex:
            print(f"{v.name}: Zeiten-Datei unlesbar ({ex}) - nichts geschrieben", flush=True); fehler += 1
    return 1 if fehler else 0


if __name__ == "__main__":
    sys.exit(main())
