"""Zusaetzlich ["@rm", datei, ...]: loescht voruebergehende Teilvideos (samt .ass/.srt). Fuehrt mehrere Schritte nacheinander aus (JSON-Liste): story_build-Kommandos oder ["@concat", ziel, teil1, teil2, ...] (verlustfrei zusammenfuegen)."""
import sys, json, subprocess, os, tempfile
steps = json.loads(sys.argv[1]); N = max(len(steps), 1); bad = 0
for i, c in enumerate(steps):
    name = "Cleaning up" if c[0] == "@rm" else os.path.basename(c[3] if (c[0] != "@concat" and len(c) > 3) else (c[1] if c[0] == "@concat" else "Check"))
    print(f"@@P {int(100 * i / N)} Schritt {i + 1}/{N}: {name}", flush=True)
    if c[0] == "@rm":
        for p_ in c[1:]:
            for ext in ("", ".ass", ".srt"):
                try: os.remove(os.path.splitext(p_)[0] + ext if ext else p_)
                except OSError: pass
        continue
    if c[0] == "@concat":
        lst = c[1] + ".liste.txt"
        with open(lst, "w", encoding="utf-8") as f:
            f.write("".join("file '%s'\n" % os.path.abspath(p).replace("\\", "/") for p in c[2:]))
        r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", c[1]])
        try: os.remove(lst)
        except OSError: pass
    else:
        r = subprocess.run(c)
    if r.returncode: bad += 1; print(f"ERROR {name} (Code {r.returncode})", flush=True)
print("@@P 100 Done" if not bad else f"@@P 100 Done with {bad} error(s)", flush=True)
sys.exit(1 if bad else 0)
