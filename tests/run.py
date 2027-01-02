#!/usr/bin/env python3
"""All tests: python tests/run.py [quick]. quick = every 20th script. Needs numpy, opencv, moderngl, PySide6, UnityPy, Node.js, outside Windows also ziglang. No game files, no graphics card."""
import importlib
import subprocess
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE)); bad = []


def report(name, ok, t, text=""): print("%s  %-55s %6.1f s%s" % ("ok    " if ok else "FAILED", name, t, "\n" + text if text else ""), flush=True); bad.extend([] if ok else [name])


for mod in ("test_poses", "test_playback", "test_translate"):      # functions
    try: m = importlib.import_module(mod)
    except Exception: report(mod, False, 0, traceback.format_exc()); continue
    for n in [n for n in vars(m) if n.startswith("test_")]:
        a = time.time()
        try: getattr(m, n)(); report(mod + "." + n, True, time.time() - a)
        except Exception: report(mod + "." + n, False, time.time() - a, traceback.format_exc())
for prog, *args in (("test_core.py",), ("test_weather.py",), ("test_card.py",), ("test_film_card.py",), ("test_repeat.py",), ("test_player.py",), ("test_watch.py",), ("speed_one_core.py",), ("test_scripts.py", "20" if "quick" in sys.argv else "1")):      # programs of their own
    a = time.time(); q = subprocess.run([sys.executable, str(HERE / prog), *args], capture_output=True, text=True, errors="replace"); out = "\n".join(l for l in q.stdout.splitlines() if l.startswith("  "))
    report(prog, q.returncode == 0, time.time() - a, out if q.returncode == 0 else out + "\n" + q.stderr[-3000:])
print("\n%s" % ("All tests passed." if not bad else "%d FAILED: %s" % (len(bad), ", ".join(bad)))); sys.exit(bool(bad))
