#!/usr/bin/env python3
"""Holt die Diagnosebilder des StoryBots (Pictures/StoryBot im BlueStacks) automatisch nach ..\\StoryBot_Diag\\StoryBot.
Laeuft in einer Schleife: alle N Sekunden nachsehen, nur NEUE oder GEAENDERTE Bilder holen (Name + Groesse + Zeit).
Nur lesen auf dem Geraet (adb pull), es wird dort nichts geloescht.
Aufruf: storybot_bilder.py [--einmal] [--alle 30] [--serial 127.0.0.1:6610] [--ziel ORDNER] [--quelle /sdcard/Pictures/StoryBot]"""
__version__ = "0.1.0"
import argparse, json, shutil, subprocess, sys, time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                      # Studio-Ordner
BASE = ROOT.parent                      # Projektordner (LegeClo Project)


def log(s):
    print(f"[{datetime.now():%H:%M:%S}] {s}", flush=True)


def find_adb():
    p = shutil.which("adb")
    if p:
        return p
    for r in (ROOT / "tools", BASE / "Export-Tool" / "tools", BASE / "Export-Tool" / "StoryBot" / "tools"):
        if r.exists():
            hit = next(iter(r.rglob("adb.exe")), None)
            if hit:
                return str(hit)
    return None


def run(adb, *args, timeout=60):
    return subprocess.run([adb, *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def serial_aus_config():
    try:
        return json.loads((ROOT / "config.json").read_text(encoding="utf-8")).get("adb_serial") or ""
    except (OSError, ValueError):
        return ""


def remote_liste(adb, serial, quelle):
    """-> {name: (groesse, zeit)} der Dateien in quelle (nur Dateien direkt darin)"""
    r = run(adb, "-s", serial, "shell", f'stat -c "%s|%Y|%n" {quelle}/* 2>/dev/null')
    out = {}
    for ln in r.stdout.splitlines():
        p = ln.strip().split("|", 2)
        if len(p) == 3 and p[0].isdigit():
            out[p[2].rsplit("/", 1)[-1]] = (int(p[0]), int(p[1]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--einmal", "-einmal", action="store_true", help="nur einmal nachsehen und beenden")
    ap.add_argument("--alle", type=int, default=30, help="Sekunden zwischen den Pruefungen")
    ap.add_argument("--serial", default="")
    ap.add_argument("--ziel", default=str(BASE / "StoryBot_Diag" / "StoryBot"))
    ap.add_argument("--quelle", default="/sdcard/Pictures/StoryBot")
    a = ap.parse_args()
    adb = find_adb()
    if not adb:
        sys.exit("adb.exe nicht gefunden (PATH, Studio\\tools, Export-Tool\\tools).")
    serial = a.serial or serial_aus_config() or "127.0.0.1:6610"
    ziel = Path(a.ziel)
    ziel.mkdir(parents=True, exist_ok=True)
    merk = ziel.parent / "_geholt.json"
    try:
        geholt = json.loads(merk.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        geholt = {}
    log(f"adb: {adb} | Geraet {serial} | Quelle {a.quelle} | Ziel {ziel} | alle {a.alle} s" + (" (einmal)" if a.einmal else " (Strg+C beendet)"))
    while True:
        try:
            if ":" in serial:
                run(adb, "connect", serial, timeout=15)
            liste = remote_liste(adb, serial, a.quelle)
            neu = [n for n, v in liste.items() if geholt.get(n) != list(v)]
            for n in sorted(neu):
                r = run(adb, "-s", serial, "pull", f"{a.quelle}/{n}", str(ziel / n))
                if r.returncode == 0 and (ziel / n).is_file() and (ziel / n).stat().st_size == liste[n][0]:
                    geholt[n] = list(liste[n])
                    log(f"geholt: {n} ({liste[n][0]} B)")
                else:
                    log(f"FEHLER bei {n}: {(r.stderr or r.stdout).strip()[:200]}")
            if neu:
                merk.write_text(json.dumps(geholt, indent=1), encoding="utf-8")
            elif a.einmal:
                log(f"nichts Neues ({len(liste)} Dateien auf dem Geraet)")
        except subprocess.TimeoutExpired:
            log("adb antwortet nicht (Zeitueberschreitung) - naechster Versuch")
        except OSError as e:
            log(f"Fehler: {e}")
        if a.einmal:
            break
        time.sleep(max(5, a.alle))


if __name__ == "__main__":
    main()
