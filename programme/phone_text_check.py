#!/usr/bin/env python3
"""Handy per USB (adb) pruefen: liegen dort die Spieldateien (adv\\scenario) und in welcher Sprache ist ihr Text?
Nur LESEN am Handy. Die Skripte werden nach <Studio>\\Handy_Text\\scenario kopiert (adb pull) und mit derselben Spracherkennung wie
adv_text_english.py ausgewertet; Bericht: Handy_Text_Bericht.txt. resource und Export bleiben unveraendert.
Aufruf: phone_text_check.py [--serial <adb-Seriennummer>]"""
__version__ = "0.1.0"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent))
import utf8fix  # noqa
import argparse, json, subprocess, sys
from collections import Counter
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); import paths      # 17.12.: Tools/GameData of the install folder
import adv_text_english as T

APP = Path(__file__).resolve().parent
HERE = APP.parent
BER = HERE / "Reports"; BER.mkdir(exist_ok=True)      # Berichte und Listen (nur zum Lesen fuer dich)
DAT = HERE / "Data"; DAT.mkdir(exist_ok=True)          # Daten des Studios (Merker, Bot-Listen, Handy-Kopie)
def _d(n):
    """Daten\\<n>; liegt sie nur noch am alten Platz (Hauptordner), wird die benutzt (bis aufraeumen.py sie verschoben hat)."""
    return HERE / n if (not (DAT / n).exists() and (HERE / n).exists()) else DAT / n
PKG = "com.dmm.johren.ntk.legeclo"


def adb_exe():
    import shutil
    p = shutil.which("adb")
    if p: return p
    for c in (paths.TOOLS / "adb" / "platform-tools" / "adb.exe", paths.TOOLS / "adb" / "platform-tools" / "adb.exe", paths.TOOLS / "adb" / "platform-tools" / "adb.exe"):
        if c.exists(): return str(c)
    sys.exit("adb not found. Start the StoryBot once (it downloads platform-tools) or put platform-tools into <Studio>\\tools.")


def run(adb, ser, *args, text=True):
    cmd = [adb] + (["-s", ser] if ser else []) + list(args)
    return subprocess.run(cmd, capture_output=True, text=text, errors="replace" if text else None)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--serial")
    a = ap.parse_args()
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    adb = adb_exe()
    out = subprocess.run([adb, "devices"], capture_output=True, text=True).stdout
    dev = [l.split()[0] for l in out.splitlines()[1:] if l.strip() and l.split()[1] == "device"]
    unauth = [l.split()[0] for l in out.splitlines()[1:] if l.strip() and l.split()[1] == "unauthorized"]
    print("Devices:", dev or "none", ("(not authorised: %s - allow USB debugging on the phone)" % unauth) if unauth else "")
    ser = a.serial
    if not ser:
        emu = cfg.get("adb_serial") or ""
        echt = [d for d in dev if d != emu]
        if len(echt) == 1: ser = echt[0]
        elif len(dev) == 1: ser = dev[0]
        else: sys.exit("No single phone found (USB debugging on, cable, allow access on the phone). Choose with --serial <no>.")
    print("Phone:", ser)
    cand = [f"/sdcard/Android/data/{PKG}/files/resource/adv/scenario", f"/storage/emulated/0/Android/data/{PKG}/files/resource/adv/scenario"]
    pfad = None
    for c in cand:
        r = run(adb, ser, "shell", "ls", c)
        if r.returncode == 0 and ".evsc" in r.stdout: pfad = c; break
    if pfad is None:
        r = run(adb, ser, "shell", "find", "/sdcard", "-maxdepth", "8", "-name", "cs_aera_01.evsc*")
        hits = [l.strip() for l in r.stdout.splitlines() if l.strip().startswith("/")]
        if hits: pfad = hits[0].rsplit("/", 1)[0]
    if pfad is None:
        sys.exit(f"There are no scripts on the phone (searched: {cand[0]} and search for cs_aera_01). Is the game installed? Android 11+ forbids some ways to access Android/data.")
    print("Found:", pfad)
    n = run(adb, ser, "shell", "ls", pfad).stdout.split()
    print(len(n), "Files on the phone")
    ziel = _d("Phone_Text"); ziel.mkdir(exist_ok=True)
    r = subprocess.run([adb] + ["-s", ser, "pull", pfad, str(ziel)], capture_output=True, text=True, errors="replace")
    print((r.stdout.strip().splitlines() or [""])[-1])
    d = ziel / pfad.rsplit("/", 1)[1]
    files = sorted(d.glob("*.evsc*"))
    zaehl = Counter(); li = {"en": [], "zh": [], "ja": [], "gemischt": [], "empty": [], "fehler": []}
    for f in files:
        try:
            e, o, t, b = T.text_von_buendel(f) if f.name.lower().endswith(".bytes") else (None, None, None, f.read_bytes())
            if b is None: li["fehler"].append(f.name + " (no TextAsset)"); continue
            s, lat, cjk = T.sprache(b); zaehl[s] += 1; li[s].append(f.name)
        except Exception as ex:  # noqa: BLE001
            li["fehler"].append(f"{f.name}: {type(ex).__name__}: {ex}")
    rep = BER / "Phone_Text_Report.txt"
    with open(rep, "w", encoding="utf-8") as fh:
        fh.write(f"Handy_Text {__version__}  {datetime.now():%Y-%m-%d %H:%M:%S}\nPhone {ser}: {pfad}\nKopie: {d}\n\nLanguage: {dict(zaehl)}\n")
        for k, v in li.items():
            fh.write(f"\n=== {k}: {len(v)} ===\n"); fh.writelines(x + "\n" for x in v)
    print("Language of the scripts on the phone:", dict(zaehl)); print("Report:", rep)


if __name__ == "__main__":
    main()
