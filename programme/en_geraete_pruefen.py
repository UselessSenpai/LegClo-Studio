#!/usr/bin/env python3
"""EN-Pruefung (NUR LESEN): Welche Skripte (adv/scenario) sind im lokalen resource-Ordner noch nicht englisch, und liegen sie auf den
verbundenen Geraeten (Handy per USB, BlueStacks per adb) in englischer Fassung vor?
- resource wird nicht veraendert. Von den Geraeten werden nur die lokal nicht-englischen Skripte gelesen (adb pull) nach Daten\\EN_Pruefung\\<Geraet>\\.
- Spracherkennung wie adv_text_englisch.py (dieselbe wie im Studio).
Bericht: Berichte\\EN_Pruefung_Bericht.txt
Aufruf: en_geraete_pruefen.py [--resource <resource>] [--max N]"""
__version__ = "1.0.0"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent))
import utf8fix  # noqa
import argparse, json, subprocess, sys
from collections import Counter
from datetime import datetime
from pathlib import Path
import adv_text_englisch as T
from handy_text_pruefen import adb_exe

APP = Path(__file__).resolve().parent
HERE = APP.parent
PKG = "com.dmm.johren.ntk.legeclo"
PFADE = [f"/sdcard/Android/data/{PKG}/files/resource/adv/scenario", f"/storage/emulated/0/Android/data/{PKG}/files/resource/adv/scenario"]


def sprache_datei(f):
    f = Path(f)
    if f.name.lower().endswith(".bytes"):
        e, o, t, b = T.text_von_buendel(f)
    else:
        b = f.read_bytes()
    if b is None:
        return "fehler"
    return T.sprache(b)[0]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--resource"); ap.add_argument("--max", type=int, default=0)
    a = ap.parse_args()
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    res = Path(a.resource or cfg["resource"]); sc = res / "adv" / "scenario"
    L = [f"EN-Pruefung {__version__}  {datetime.now():%Y-%m-%d %H:%M:%S}  (nur lesen)", f"resource: {res}", ""]
    files = sorted(sc.glob("*.evsc*"))
    zaehl = Counter(); nicht_en = []
    for i, f in enumerate(files):
        try: s = sprache_datei(f)
        except Exception as ex: s = "fehler"; L.append(f"  Fehler {f.name}: {type(ex).__name__}: {ex}")
        zaehl[s] += 1
        if s != "en": nicht_en.append((f.name, s))
        if i % 500 == 0: print(f"lokal {i}/{len(files)}", flush=True)
    L.append(f"Lokal (resource\\adv\\scenario): {len(files)} Skripte, Sprache: {dict(zaehl)}")
    L.append(f"Nicht englisch: {len(nicht_en)}"); L.append("")
    print(L[-3], flush=True)
    adb = adb_exe()
    emu = cfg.get("adb_serial") or ""
    if emu: subprocess.run([adb, "connect", emu], capture_output=True, text=True, timeout=30)
    out = subprocess.run([adb, "devices"], capture_output=True, text=True, timeout=30).stdout
    devs = [l.split()[0] for l in out.splitlines()[1:] if l.strip() and l.split()[1] == "device"]
    L.append("Geraete: " + (", ".join(devs) or "keine")); print(L[-1], flush=True)
    liste = nicht_en[:a.max] if a.max else nicht_en
    gesamt = {}
    for d in devs:
        pfad = None
        for c in PFADE:
            r = subprocess.run([adb, "-s", d, "shell", "ls", c], capture_output=True, text=True, errors="replace", timeout=120)
            if r.returncode == 0 and ".evsc" in r.stdout: pfad = c; namen = set(r.stdout.split()); break
        name_d = "BlueStacks" if d == emu else "Handy"
        if pfad is None:
            L.append(f"\n== {name_d} {d}: Spielordner adv/scenario nicht lesbar ==") ; continue
        ziel = HERE / "Daten" / "EN_Pruefung" / d.replace(":", "_"); ziel.mkdir(parents=True, exist_ok=True)
        z = Counter(); en = []; fehlt = []
        for k, (n, s0) in enumerate(liste):
            if n not in namen: z["auf Geraet nicht vorhanden"] += 1; fehlt.append(n); continue
            r = subprocess.run([adb, "-s", d, "pull", f"{pfad}/{n}", str(ziel / n)], capture_output=True, text=True, errors="replace", timeout=120)
            if r.returncode != 0 or not (ziel / n).exists(): z["Lesen fehlgeschlagen"] += 1; continue
            try: s = sprache_datei(ziel / n)
            except Exception: s = "fehler"
            z[s] += 1
            if s == "en": en.append(n); gesamt.setdefault(n, []).append(name_d)
            if k % 50 == 0: print(f"{name_d}: {k}/{len(liste)}", flush=True)
        L.append(f"\n== {name_d} {d} ({pfad}, {len(namen)} Dateien) ==")
        L.append(f"  von den {len(liste)} lokal nicht-englischen Skripten: {dict(z)}")
        L.append(f"  englisch auf dem Geraet: {len(en)}")
        L += ["    " + x for x in en]
        if fehlt: L.append(f"  auf dem Geraet nicht vorhanden: {len(fehlt)}"); L += ["    " + x for x in fehlt]
    L.append(f"\nERGEBNIS: lokal nicht englisch {len(nicht_en)}; davon auf mindestens einem Geraet englisch: {len(gesamt)}; ohne englische Quelle: {len(liste) - len(gesamt)}")
    L.append("\nLokal nicht englisch (Name, Sprache):"); L += [f"  {n} ({s})" for n, s in nicht_en]
    rep = HERE / "Berichte" / "EN_Pruefung_Bericht.txt"; rep.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(L[-len(nicht_en) - 2] if nicht_en else L[-1]); print("Bericht:", rep)


if __name__ == "__main__":
    main()
