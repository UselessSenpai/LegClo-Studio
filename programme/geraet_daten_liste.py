#!/usr/bin/env python3
"""NUR LESEN: listet auf Handy und BlueStacks den Spiel-Datenordner AUSSERHALB von resource (Stammdaten/Cache des Global-Spiels),
um zu finden, wo das Spiel die Liste der veroeffentlichten Figuren/Szenen ablegt. Kleine Dateien (< 20 MB) ausserhalb von resource werden
nach Daten\\Geraet_Daten\\<Geraet>\\ kopiert. Bericht: Berichte\\Geraet_Daten_Liste.txt"""
__version__ = "1.0.0"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent))
import utf8fix  # noqa
import json, subprocess
from datetime import datetime
from pathlib import Path
from handy_text_pruefen import adb_exe

HERE = Path(__file__).resolve().parent.parent
PKG = "com.dmm.johren.ntk.legeclo"
BASIS = [f"/sdcard/Android/data/{PKG}", f"/sdcard/Android/obb/{PKG}", f"/sdcard/Android/media/{PKG}"]


def main():
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    adb = adb_exe(); emu = cfg.get("adb_serial") or ""
    if emu: subprocess.run([adb, "connect", emu], capture_output=True, text=True, timeout=30)
    out = subprocess.run([adb, "devices"], capture_output=True, text=True, timeout=30).stdout
    devs = [l.split()[0] for l in out.splitlines()[1:] if l.strip() and l.split()[1] == "device"]
    L = [f"Geraet_Daten_Liste {__version__}  {datetime.now():%Y-%m-%d %H:%M:%S}", "Geraete: " + ", ".join(devs), ""]
    for d in devs:
        nm = "BlueStacks" if d == emu else "Handy"
        L.append(f"== {nm} {d} ==")
        for b in BASIS:
            r = subprocess.run([adb, "-s", d, "shell", f"find {b} -type f -not -path '*/files/resource/*' -exec ls -l {{}} \\; 2>/dev/null | head -400"],
                               capture_output=True, text=True, errors="replace", timeout=300)
            zeilen = [z for z in r.stdout.splitlines() if z.strip()]
            L.append(f"  {b}: {len(zeilen)} Dateien (ohne resource)")
            ziel = HERE / "Daten" / "Geraet_Daten" / d.replace(":", "_")
            for z in zeilen:
                L.append("    " + z)
                teile = z.split(None, 7)
                if len(teile) >= 8:
                    try: gr = int(teile[4])
                    except ValueError: continue
                    pfad = teile[7]
                    if gr < 20 * 1024 * 1024:
                        lok = ziel / pfad.lstrip("/").replace("/", "\\" if False else "/")
                        lok.parent.mkdir(parents=True, exist_ok=True)
                        subprocess.run([adb, "-s", d, "pull", pfad, str(lok)], capture_output=True, text=True, errors="replace", timeout=120)
        r = subprocess.run([adb, "-s", d, "shell", "dumpsys package " + PKG + " | grep -i -E 'versionName|lastUpdateTime|firstInstallTime'"], capture_output=True, text=True, errors="replace", timeout=60)
        L.append("  Paket: " + " | ".join(x.strip() for x in r.stdout.splitlines()))
        L.append("")
    rep = HERE / "Berichte" / "Geraet_Daten_Liste.txt"; rep.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:80])); print("Bericht:", rep)


if __name__ == "__main__":
    main()
