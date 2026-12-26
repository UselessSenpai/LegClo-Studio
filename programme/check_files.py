"""Check of the game files, runs on its own and writes Logs/File_check.txt.

1. Every file in the file list of the game (resource/fileInfo) against the folder: missing or empty files.
2. Every event picture Watch can show, every battle map and every weather is really loaded; what cannot be read is listed.
3. Length of every movie.
Nothing is changed or downloaded. Start: programme/Check_Files.bat"""
import collections
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "story")]
import paths  # noqa: E402


def names_in(o, out):
    if isinstance(o, dict):
        for k, v in o.items():
            if k in ("prefab", "bg") and isinstance(v, str) and v: out.add(v.lower())
            else: names_in(v, out)
    elif isinstance(o, list):
        for v in o: names_in(v, out)


def main(res=None, log=None):
    root = HERE.parent; log = Path(log or root / "Logs" / "File_check.txt"); log.parent.mkdir(exist_ok=True); f = open(log, "w", encoding="utf-8", buffering=1); t0 = time.time()
    def say(x): f.write(x + "\n")
    from version import STUDIO_VERSION
    say("LegeClo %s - check of the game files, %s" % (STUDIO_VERSION, time.strftime("%d %b %Y %H:%M")))
    cfg = {}
    try: cfg = json.loads((root / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): pass
    res = Path(res) if res else paths.resource_dir(next((v for k, v in cfg.items() if "resource" in k.lower() and isinstance(v, str) and v), None))
    if res is None: say("Game files (resource folder with fileInfo) not found."); return
    say("Folder: %s" % res)
    want = {x["Name"] for x in json.loads((Path(res) / "fileInfo").read_text(encoding="utf-8"))["List"]}; have = {}; base = str(res); low = {}
    for d, _s, fs in os.walk(base):
        r = os.path.relpath(d, base).replace(os.sep, "/"); r = "" if r == "." else r + "/"
        for n in fs: have[r + n] = os.path.join(d, n); low[(r + n).lower()] = r + n
    gone = sorted(n for n in want if n.lower() not in low); empty = sorted(n for n in want if n.lower() in low and os.path.getsize(have[low[n.lower()]]) == 0)
    say("\\n1. File list: %d files, missing %d, empty %d".replace("\\n", "\n") % (len(want), len(gone), len(empty)))
    for k, v in sorted(collections.Counter("/".join(n.split("/")[:2]) if not n.startswith("characters/") else "characters" for n in gone).items(), key=lambda x: -x[1]): say("   missing in %s: %d" % (k, v))
    for n in (gone + empty)[:400]: say("   " + n)

    import tempfile
    import event_prefab as EP, battle_map as BM, battle_weather as BW, story_render as s
    s.set_res(str(res)); s.ensure_node(); tmp = tempfile.TemporaryDirectory(prefix="legeclo_check_")
    used = set()
    for p in sorted((root / "Data" / "Watch_Texts").glob("*.json")): names_in(json.loads(p.read_text(encoding="utf-8")), used)
    bad = []
    for n in sorted(used):
        try:
            p = EP.EventPrefab(res, n, tmp.name, (1280.0, 720.0)); bad += ["%s: without one effect: %s" % (n, x) for x in p.left_out]
        except Exception as ex: bad.append("%s: %s: %s" % (n, type(ex).__name__, ex))  # noqa: BLE001
    say("\n2. Event pictures: %d, with a problem %d" % (len(used), len(bad)))
    for x in bad: say("   " + x)
    infos = {}
    for stem in BM.table()["scripts"]: i = BM.of_script(stem); infos.setdefault((i["map"], i["ending"]), i)
    bad = []
    for k, i in sorted(infos.items()):
        try: BM.Map(res, i)
        except Exception as ex: bad.append("map %s%s: %s: %s" % (*k, type(ex).__name__, ex))  # noqa: BLE001
    fx = sorted({BM.of_script(q)["effect"] for q in BM.table()["scripts"]} - {""})
    for n in fx:
        try: BW.Weather(res, n, "check", 1920, 1080)
        except Exception as ex: bad.append("weather %s: %s: %s" % (n, type(ex).__name__, ex))  # noqa: BLE001
    say("   Battle maps: %d, weathers: %d, with a problem %d" % (len(infos), len(fx), len(bad)))
    for x in bad: say("   " + x)

    mv = sorted({n.rsplit("/", 1)[1].split(".")[0] for n in want if n.startswith("adv/movie/")}); bad = []
    for n in mv:
        try: s.movie_len(n)
        except Exception as ex: bad.append("%s: %s" % (n, str(ex)[:160]))  # noqa: BLE001
    say("\n3. Movies: %d, length not readable %d" % (len(mv), len(bad)))
    for x in bad: say("   " + x)
    tmp.cleanup(); say("\nFinished after %d s." % (time.time() - t0))


if __name__ == "__main__":
    try: main()
    except Exception:  # noqa: BLE001
        import traceback
        with open(HERE.parent / "Logs" / "File_check.txt", "a", encoding="utf-8") as f_: f_.write("\n" + traceback.format_exc())
