#!/usr/bin/env python3
"""NUR LESEN: Hauptstory (sc_main*) auf BlueStacks (und Handy): welche Kapitel liegen dort, in welcher Sprache, mit welchem Dateidatum (= wann geladen).
Kopien nach Daten\\Main_Pruefung\\<Geraet>\\. Bericht: Berichte\\Main_Story_Bericht.txt"""
__version__ = "1.0.1"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent))
import utf8fix  # noqa
import json, re, subprocess
from collections import defaultdict
from datetime import datetime
from pathlib import Path
import adv_text_englisch as T
from handy_text_pruefen import adb_exe

HERE = Path(__file__).resolve().parent.parent
PKG = "com.dmm.johren.ntk.legeclo"
PF = f"/sdcard/Android/data/{PKG}/files/resource/adv/scenario"


def sprache(f):
    e, o, t, b = T.text_von_buendel(f)
    return "fehler" if b is None else T.sprache(b)[0]


def main():
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    adb = adb_exe(); emu = cfg.get("adb_serial") or ""
    if emu: subprocess.run([adb, "connect", emu], capture_output=True, text=True, timeout=30)
    out = subprocess.run([adb, "devices"], capture_output=True, text=True, timeout=30).stdout
    devs = [l.split()[0] for l in out.splitlines()[1:] if l.strip() and l.split()[1] == "device"]
    devs.sort(key=lambda d: d != emu)      # BlueStacks zuerst
    res = Path(cfg["resource"]) / "adv" / "scenario"
    L = [f"Main_Story {__version__}  {datetime.now():%Y-%m-%d %H:%M:%S}", ""]
    for d in devs:
        nm = "BlueStacks" if d == emu else "Handy"
        r = subprocess.run([adb, "-s", d, "shell", f"ls -l {PF}/sc_main*"], capture_output=True, text=True, errors="replace", timeout=300)
        zeilen = [z.split() for z in r.stdout.splitlines() if "sc_main" in z]
        ziel = HERE / "Daten" / "Main_Pruefung" / d.replace(":", "_"); ziel.mkdir(parents=True, exist_ok=True)
        kap = defaultdict(list)
        for z in zeilen:
            pfad = z[-1]; datum = (z[-3] + ' ' + z[-2]) if len(z) >= 3 else '?'; name = pfad.rsplit("/", 1)[-1]
            m = re.match(r"sc_main(\d+)", name)
            if not m: continue
            lok = ziel / name
            subprocess.run([adb, "-s", d, "pull", pfad, str(lok)], capture_output=True, text=True, errors="replace", timeout=120)
            try: s = sprache(lok)
            except Exception: s = "fehler"
            try: sl = sprache(res / name) if (res / name).exists() else "-"
            except Exception: sl = "fehler"
            kap[int(m.group(1))].append((name, s, datum, sl))
        L.append(f"== {nm} {d}: {len(zeilen)} sc_main-Dateien ==")
        L.append("  Kapitel | Teile | Sprache Geraet | Dateidatum (Geraet) | Sprache lokal")
        for k in sorted(kap):
            v = kap[k]; sp = sorted({x[1] for x in v}); da = sorted({x[2] for x in v}); spl = sorted({x[3] for x in v})
            L.append(f"  {k:4d} | {len(v):3d} | {','.join(sp):10s} | {da[0]}{(' .. ' + da[-1]) if len(da) > 1 else ''} | {','.join(spl)}")
        en = [k for k in kap if all(x[1] == "en" for x in kap[k])]
        nen = sorted(k for k in kap if k not in en)
        L.append(f"  -> {len(en)} Kapitel englisch, {len(nen)} nicht englisch: {', '.join(map(str, nen)) or '-'}")
        L.append("     Teil 1 = Kapitel 1-93, Teil 2 = ab 101 (Teil-2-Kapitel n = Datei sc_main(100+n)); Dateidatum = Zeitpunkt des Herunterladens (Sammel-Download), nicht des Ansehens")
        L.append("")
    rep = HERE / "Berichte" / "Main_Story_Bericht.txt"; rep.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L)); print("Bericht:", rep)


if __name__ == "__main__":
    main()
