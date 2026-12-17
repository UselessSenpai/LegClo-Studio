#!/usr/bin/env python3
"""Handy per USB (adb) pruefen: liegen dort die Spieldateien (adv\\scenario) und in welcher Sprache ist ihr Text?
Nur LESEN am Handy. Die Skripte werden nach <Studio>\\Handy_Text\\scenario kopiert (adb pull) und mit derselben Spracherkennung wie
adv_text_englisch.py ausgewertet; Bericht: Handy_Text_Bericht.txt. resource und Export bleiben unveraendert.
Aufruf: handy_text_pruefen.py [--serial <adb-Seriennummer>]"""
__version__ = "1.0.1"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent))
import utf8fix  # noqa
import argparse, json, subprocess, sys
from collections import Counter
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); import paths      # 17.12.: Tools/GameData of the install folder
import adv_text_englisch as T

APP = Path(__file__).resolve().parent
HERE = APP.parent
BER = HERE / "Berichte"; BER.mkdir(exist_ok=True)      # Berichte und Listen (nur zum Lesen fuer dich)
DAT = HERE / "Daten"; DAT.mkdir(exist_ok=True)          # Daten des Studios (Merker, Bot-Listen, Handy-Kopie)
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
    sys.exit("adb nicht gefunden. Starte einmal den StoryBot (er laedt platform-tools) oder lege platform-tools in <Studio>\\tools.")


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
    print("Geraete:", dev or "keine", ("(nicht freigegeben: %s - am Handy USB-Debugging erlauben)" % unauth) if unauth else "")
    ser = a.serial
    if not ser:
        emu = cfg.get("adb_serial") or ""
        echt = [d for d in dev if d != emu]
        if len(echt) == 1: ser = echt[0]
        elif len(dev) == 1: ser = dev[0]
        else: sys.exit("Kein eindeutiges Handy gefunden (USB-Debugging an, Kabel, 'Zugriff erlauben' am Handy). Mit --serial <Nr> waehlen.")
    print("Handy:", ser)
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
        sys.exit(f"Auf dem Handy liegen keine Skripte (gesucht: {cand[0]} und Suche nach cs_aera_01). Spiel installiert? Android 11+ verbietet manchen Wegen den Zugriff auf Android/data.")
    print("Gefunden:", pfad)
    n = run(adb, ser, "shell", "ls", pfad).stdout.split()
    print(len(n), "Dateien auf dem Handy")
    ziel = _d("Handy_Text"); ziel.mkdir(exist_ok=True)
    r = subprocess.run([adb] + ["-s", ser, "pull", pfad, str(ziel)], capture_output=True, text=True, errors="replace")
    print((r.stdout.strip().splitlines() or [""])[-1])
    d = ziel / pfad.rsplit("/", 1)[1]
    files = sorted(d.glob("*.evsc*"))
    zaehl = Counter(); li = {"en": [], "zh": [], "ja": [], "gemischt": [], "leer": [], "fehler": []}
    for f in files:
        try:
            e, o, t, b = T.text_von_buendel(f) if f.name.lower().endswith(".bytes") else (None, None, None, f.read_bytes())
            if b is None: li["fehler"].append(f.name + " (kein TextAsset)"); continue
            s, lat, cjk = T.sprache(b); zaehl[s] += 1; li[s].append(f.name)
        except Exception as ex:  # noqa: BLE001
            li["fehler"].append(f"{f.name}: {type(ex).__name__}: {ex}")
    rep = BER / "Handy_Text_Bericht.txt"
    with open(rep, "w", encoding="utf-8") as fh:
        fh.write(f"Handy_Text {__version__}  {datetime.now():%Y-%m-%d %H:%M:%S}\nHandy {ser}: {pfad}\nKopie: {d}\n\nSprache: {dict(zaehl)}\n")
        for k, v in li.items():
            fh.write(f"\n=== {k}: {len(v)} ===\n"); fh.writelines(x + "\n" for x in v)
    print("Sprache der Skripte auf dem Handy:", dict(zaehl)); print("Bericht:", rep)


if __name__ == "__main__":
    main()
