#!/usr/bin/env python3
"""Sucht im BlueStacks, wo das Spiel seine Stammdaten (Master-Tabellen, u. a. die Voice-Texte) lokal ablegt. Nur LESEN (adb shell ls/find, kein Pull, nichts wird geaendert).
Listet fuer jedes Spielpaket (legeclo/johren/clover) alle Dateien ausserhalb von resource/ (Pfad, Groesse, Zeit) in Berichte\\Master_Dateien.txt.
Geprueft: /data/data/<paket> (mit su, falls BlueStacks Root hat), /sdcard/Android/data/<paket>, /sdcard/Android/obb/<paket>.
Aufruf: master_suche.py [--serial 127.0.0.1:6610]"""
__version__ = "0.1.1"
import argparse, json, shutil, subprocess, sys, time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BASE = ROOT.parent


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


def run(adb, serial, cmd, timeout=180):
    r = subprocess.run([adb, "-s", serial, "shell", cmd], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return (r.stdout or "") + (("\n[stderr] " + r.stderr.strip()) if r.stderr.strip() else "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--serial", default="")
    a = ap.parse_args()
    adb = find_adb()
    if not adb:
        sys.exit("adb.exe nicht gefunden (PATH, Studio\\tools, Export-Tool\\tools).")
    serial = a.serial
    if not serial:
        try:
            serial = json.loads((ROOT / "config.json").read_text(encoding="utf-8-sig")).get("adb_serial") or ""
        except (OSError, ValueError):
            serial = ""
    serial = serial or "127.0.0.1:6610"
    if ":" in serial:
        subprocess.run([adb, "connect", serial], capture_output=True, timeout=15)
    out = [f"Master_Suche {__version__}  {datetime.now():%d.%m.%Y %H:%M}  Geraet {serial}"]
    # adbd als root neu starten (nur wenn BlueStacks das zulaesst), danach neu verbinden
    try:
        r = subprocess.run([adb, "-s", serial, "root"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        out.append("adb root: " + ((r.stdout or "") + (r.stderr or "")).strip())
        for _ in range(6):
            time.sleep(2)
            if ":" in serial:
                subprocess.run([adb, "connect", serial], capture_output=True, timeout=15)
            wer = run(adb, serial, "id").strip()
            if wer.startswith("uid="):
                break
        out.append("Nutzer jetzt: " + wer[:60])
    except Exception as e:
        out.append(f"adb root fehlgeschlagen: {e}")
    print("\n".join(out), flush=True)
    pk = run(adb, serial, "pm list packages")
    pakete = sorted({ln.split(":", 1)[-1].strip() for ln in pk.splitlines() if any(k in ln.lower() for k in ("legeclo", "johren", "clover", "legend"))})
    out.append(f"Spielpakete: {pakete}")
    print(out[-1], flush=True)
    if not pakete:
        out.append("Kein Spielpaket gefunden (pm list packages).")
    for pkg in pakete:
        for wurzel in (f"/data/data/{pkg}", f"/sdcard/Android/data/{pkg}", f"/sdcard/Android/obb/{pkg}", f"/data/user/0/{pkg}"):
            for pre in ("", "su -c "):
                # alle Dateien ausser resource/ (zu gross), mit Groesse|Zeit|Pfad
                cmd = f'{pre}\'find {wurzel} -type f -not -path "*/resource/*" -exec stat -c "%s|%Y|%n" {{}} +\' 2>&1' if pre else f'find {wurzel} -type f -not -path "*/resource/*" -exec stat -c "%s|%Y|%n" {{}} + 2>&1'
                txt = run(adb, serial, cmd)
                zeilen = [z for z in txt.splitlines() if "|" in z and z.split("|", 1)[0].strip().isdigit()]
                if zeilen:
                    out.append(f"\n== {wurzel}  ({'mit su' if pre else 'ohne su'}): {len(zeilen)} Dateien (ohne resource/)")
                    for z in sorted(zeilen, key=lambda s: -int(s.split('|', 1)[0])):
                        sz, tm, nm = z.split("|", 2)
                        out.append(f"  {int(sz):>12,}  {datetime.fromtimestamp(int(tm)):%d.%m.%Y %H:%M}  {nm}".replace(",", "."))
                    break
                elif pre and ("No such file" not in txt or "denied" in txt.lower() or "not found" in txt.lower()):
                    out.append(f"\n== {wurzel}: nicht lesbar / leer ({txt.strip()[:120]})")
    ber = ROOT / "Berichte"
    ber.mkdir(exist_ok=True)
    (ber / "Master_Dateien.txt").write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out[:80]))
    print(f"\nBericht: {ber / 'Master_Dateien.txt'}")


if __name__ == "__main__":
    main()
