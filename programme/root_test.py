# -*- coding: utf-8 -*-
"""Root_Test 0.1.0 - prueft nur, ob adb im BlueStacks Root hat (adb root, shell id, su). Aendert nichts am Spiel."""
import json, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import master_suche as ms

def main():
    adb = ms.find_adb()
    if not adb:
        sys.exit("adb.exe nicht gefunden.")
    print("adb:", adb)
    serial = "127.0.0.1:6610"
    try:
        serial = json.loads((ms.ROOT / "config.json").read_text(encoding="utf-8-sig")).get("adb_serial") or serial
    except Exception:
        pass
    print("Geraet:", serial)
    def run(*a):
        r = subprocess.run([adb] + list(a), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        return ((r.stdout or "") + (r.stderr or "")).strip()
    print("connect:", run("connect", serial))
    print("adb root:", run("-s", serial, "root"))
    import time
    wer = ""
    for _ in range(6):
        time.sleep(2)
        run("connect", serial)
        wer = run("-s", serial, "shell", "id")
        if wer.startswith("uid="):
            break
    print("shell id (nach Neustart von adbd):", wer)
    print("su -c id:", run("-s", serial, "shell", "su -c id"))
    print("which su:", run("-s", serial, "shell", "which su; ls -l /system/xbin/su /system/bin/su 2>&1"))

main()
