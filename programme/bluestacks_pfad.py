# -*- coding: utf-8 -*-
"""BlueStacks_Pfad 0.1.0 - findet Installations-/Datenordner von BlueStacks (Registry) und zeigt nur die Root-/ADB-Zeilen der bluestacks.conf. Nur LESEN."""
import sys, os
from pathlib import Path
try:
    import winreg
except ImportError:
    sys.exit("Nur unter Windows.")

ROOT = Path(__file__).resolve().parent.parent
out = []

def p(s=""):
    print(s, flush=True); out.append(s)

pfade = set()
for hive, flag in ((winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY), (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY)):
    try:
        with winreg.OpenKey(hive, r"SOFTWARE", 0, winreg.KEY_READ | flag) as k:
            i = 0
            while True:
                try:
                    name = winreg.EnumKey(k, i)
                except OSError:
                    break
                i += 1
                if "bluestacks" in name.lower():
                    p(f"Registry: HKLM\\SOFTWARE\\{name}")
                    try:
                        with winreg.OpenKey(k, name, 0, winreg.KEY_READ | flag) as kk:
                            j = 0
                            while True:
                                try:
                                    vn, vv, _ = winreg.EnumValue(kk, j)
                                except OSError:
                                    break
                                j += 1
                                if isinstance(vv, str) and ("\\" in vv or ":" in vv) and len(vv) < 260:
                                    p(f"    {vn} = {vv}")
                                    if vn.lower() in ("userdefineddir", "datadir", "installdir"):
                                        pfade.add(vv)
                    except OSError as e:
                        p(f"    (nicht lesbar: {e})")
    except OSError:
        pass

for extra in (r"C:\ProgramData", r"C:\Program Files", r"D:\\", r"D:\ProgramData"):
    try:
        for d in Path(extra).iterdir():
            if "bluestacks" in d.name.lower() or "polar" in d.name.lower():
                p(f"Ordner: {d}"); pfade.add(str(d))
    except OSError:
        pass

# zusaetzlich: Ordner/Dateien mit bluestacks/polar im Namen auf D:\\ und unter C:\\Users (begrenzte Tiefe)
def suche(wurzel, tiefe):
    wurzel = str(wurzel)
    basis = wurzel.rstrip("\\").count("\\")
    for dp, dns, fns in os.walk(wurzel, onerror=lambda e: None):
        if dp.rstrip("\\").count("\\") - basis >= tiefe:
            dns[:] = []
        dns[:] = [d for d in dns if d.lower() not in ("windows", "$recycle.bin", "system volume information", "node_modules", ".git")]
        for n in dns + fns:
            l = n.lower()
            if "bluestacks" in l or "polar" in l or l == "hd-player.exe":
                full = os.path.join(dp, n)
                p(f"Fund: {full}")
                if n.lower() == "bluestacks.conf":
                    pfade.add(dp)
                elif os.path.isdir(full):
                    pfade.add(full)
for w, t in (("D:\\", 3), ("C:\\Users", 5)):
    if os.path.isdir(w):
        p(f"Suche in {w} (Tiefe {t}) ...")
        suche(w, t)

confs = []
for pf in sorted(pfade):
    for c in (Path(pf) / "bluestacks.conf", Path(pf).parent / "bluestacks.conf"):
        if c.exists() and c not in confs:
            confs.append(c)
if not confs:
    p("\nKeine bluestacks.conf in den gefundenen Ordnern.")
for c in confs:
    p(f"\nbluestacks.conf: {c}  ({c.stat().st_size} Byte)")
    try:
        for ln in c.read_text(encoding="utf-8", errors="replace").splitlines():
            l = ln.lower()
            if any(k in l for k in ("rooting", "enable_root_access", "adb_port", "enable_adb_access", "display_name", "bst.version", "status.adb_port")):
                p("   " + ln.strip())
    except OSError as e:
        p(f"   nicht lesbar: {e}")

try:
    (ROOT / "Berichte").mkdir(exist_ok=True)
    (ROOT / "Berichte" / "BlueStacks_Pfad.txt").write_text("\n".join(out), encoding="utf-8")
    print("\nBericht: Berichte\\BlueStacks_Pfad.txt")
except OSError:
    pass
