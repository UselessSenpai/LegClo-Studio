"""Alle Skripte, die im Studio (Story-Reiter) ORANGE ('unvollstaendig') waeren: nicht produziert und nicht bereit.
Gleiche Pruefung wie das Studio (story_need.info). Ergebnis: Orange_Liste.txt im Studio-Ordner (nur Pruefen, extrahiert nichts)."""
import json, sys
from pathlib import Path
APP = Path(__file__).resolve().parent; HERE = APP.parent
BER = HERE / "Berichte"; BER.mkdir(exist_ok=True)      # Berichte und Listen (nur zum Lesen fuer dich)
sys.path.insert(0, str(APP)); sys.path.insert(0, str(APP / "story"))
import story_need
import os, shutil
try:
    import studio_core as _core   # gleiche Werkzeug-Ordner wie das Studio (vgmstream-cli, ffmpeg ...)
    os.environ["PATH"] = os.pathsep.join(_core.tool_dirs()) + os.pathsep + os.environ.get("PATH", "")
except Exception as _e:  # noqa: BLE001
    print("studio_core nicht ladbar:", _e)
_vg = shutil.which("vgmstream-cli") or shutil.which("vgmstream-cli.exe")
print("vgmstream-cli:", _vg or "NICHT GEFUNDEN")
cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
ex = Path(cfg["export"]); res = cfg.get("resource")
scr = ex / "Text/adv/scenario"
NR = {"01": "Episode", "02": "Szene 1", "03": "Szene 2"}
rows = []
for mode, pre, out in (("H-Szenen", "cs_", ex / "Video_H_Szenen"), ("Story", "sc_", ex / "Video_Story")):
    names = sorted(p.stem for p in scr.glob("*.evsc") if p.stem.startswith(pre))
    for i, n in enumerate(names, 1):
        print(f"[{mode} {i}/{len(names)}] {n}", flush=True)
        try:
            inf = story_need.info(ex, n, res); miss = list(inf["missing"])
        except Exception as e:  # noqa: BLE001
            miss = ["nicht lesbar: " + str(e)[:60]]
        if (out / (n + ".mp4")).exists() or not miss:
            continue
        if pre == "cs_":
            c, _, nr = n[3:].rpartition("_"); lab = f"{c} / {NR.get(nr, nr)}"; base = c.split("_")[0]
        else:
            c = n; lab = n; base = n.rsplit("_", 1)[0]
        rows.append((mode, base, c, lab, miss))
rows.sort(key=lambda r: (-len(r[4]), r[3]))
L = [f"ORANGE (unvollstaendig): {len(rows)} Skripte", f"vgmstream-cli: {_vg or 'NICHT GEFUNDEN'} | resource: {res}", ""]
L += [f"{len(m):3d} fehlt | {mode} | {lab}: " + "; ".join(m) for mode, base, c, lab, m in rows]
L += ["", "== NACH FIGUR (alle Versionen/Varianten zusammen) =="]
grp = {}
for mode, base, c, lab, m in rows:
    grp.setdefault(base, {}).setdefault(c, []).append((lab, len(m)))
for b, vs in sorted(grp.items(), key=lambda kv: -sum(n for v in kv[1].values() for _, n in v)):
    L.append(f"{b}: " + " | ".join(f"{c} [" + ", ".join(f"{l.split(' / ')[-1]} -{n}" for l, n in v) + "]" for c, v in sorted(vs.items())))
L += ["", "== HAEUFIGSTE FEHLTEILE =="]
cnt = {}
for *_, m in rows:
    for x in m:
        cnt[x] = cnt.get(x, 0) + 1
L += [f"{n:4d}x {x}" for x, n in sorted(cnt.items(), key=lambda kv: -kv[1])]
o = BER / "Orange_Liste.txt"
o.write_text("\n".join(L) + "\n", encoding="utf-8")
print(f"Fertig: {len(rows)} orange -> {o}", flush=True)
