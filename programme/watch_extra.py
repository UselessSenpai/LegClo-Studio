"""Watch: scenes that are in the game data but not in the master tables (they were never released in the global version): Main Story from chapter 151 on, events, characters.
Found by the file names in resource/adv/scenario, so every resource folder shows exactly what it contains. Evidence for the order: in all 150 released chapters of
part 2 the chapter is the file number - 100 and the scenes run in the order of the file names. Titles, summaries, dates, pictures and voices come from the Japanese master
tables (Data/Watch_Texts/watch_jp.json, see watch_texts.extract_jp); what is not there either stays empty. Scenes of released chapters that no table mentions (left-over files) are not shown, only counted in the log."""
__version__ = "0.1.10"
import json
import re
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent
CACHE = APP / "watch_cache" / "script_info.json"
TEXTS = APP.parent / "Data" / "Watch_Texts" / "watch_jp.json"


def _key(name): return [int(x) for x in re.findall(r"\d+", name)]


def _read(path):
    """(English text?, registered character ids) of one script."""
    if str(APP / "story") not in sys.path: sys.path.insert(0, str(APP / "story"))
    import evsc
    from adv_text_english import text_von_buendel
    r = evsc._records(text_von_buendel(path)[3])[2]
    return bool(evsc._englisch(r)), [int(a[1][1]) for op, a in r if op == 38 and len(a) > 1 and a[0][1] == 0 and str(a[1][1]).isdigit()]


class Scripts:
    """Language and characters of scripts, remembered in watch_cache while the file does not change."""
    def __init__(self, folder):
        self.d = folder; self.new = False
        try: self.c = json.loads(CACHE.read_text(encoding="utf-8"))
        except (OSError, ValueError): self.c = {}

    def __call__(self, name):
        p = self.d / (name + ".evsc.bytes"); s = p.stat(); k = [s.st_size, int(s.st_mtime)]; e = self.c.get(name)
        if not e or e[0] != k: e = self.c[name] = [k, *_read(p)]; self.new = True
        return e[1], e[2]

    def save(self):
        if self.new: CACHE.parent.mkdir(parents=True, exist_ok=True); CACHE.write_text(json.dumps(self.c), encoding="utf-8")


def _figure(resource, base, ids):
    """Std id of the character the scene is named after: a character of the script whose standing model carries the same name."""
    want = base[3:].lower()
    for i in dict.fromkeys(ids):
        d = Path(resource) / "characters" / ("%09d" % i) / "avatar" / "standing" / "export"
        if d.is_dir() and any(re.sub(r"^st_", "", f.name.lower().split(".")[0]) == want and ".skel" in f.name.lower() for f in d.iterdir()): return "Std%09d" % i
    return ""


def _texts(log):
    """Entries of the Japanese tables by scene group (sc_main251, sc_event97) and character (cs_kirin)."""
    try: d = json.loads(TEXTS.read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex: log("Japanese texts not readable: %s" % ex); return {}
    o = {c["base"].lower(): c for c in d["characters"]}
    for e in d["chapters"] + d["events"]:
        for s in e["scenes"]:
            m = re.match(r"(sc_(?:main|event)\d+)_", s.lower())
            if m: o.setdefault(m.group(1), e)
    return o


def _with(entry, texts, scenes):
    """entry (from the file names) with the texts of the tables; scenes in the order of the tables, scenes that no table mentions behind them."""
    if not texts: return entry
    here = {s.lower(): s for s in scenes}; first = [here[s.lower()] for s in texts["scenes"] if s.lower() in here]
    return dict(texts, scenes=first + [s for s in scenes if s not in first], jp=entry["jp"])


def add(main, theater, reprint, resource, names, log=print):
    """Adds the scenes to the three lists of watch_texts (in place). Returns the numbers (chapters, events, characters)."""
    if not names: return 0, 0, 0
    known = {s.lower() for l in theater.values() for e in l for s in e["scenes"]} | {s.lower() for l in reprint.values() for e in l for s in e["scenes"]} | {e["adv"].lower() for c in main for e in c["episodes"]}
    groups = {}; per = {}
    for n in names:
        m = re.match(r"(sc_main\d+|sc_event\d+|cs_.+)_", n + "_") if n.startswith("sc_") else re.match(r"(cs_.+)_\d+$", n)
        if not m: continue
        g = re.match(r"(sc_(?:main|event)\d+)", n).group(1) if n.startswith("sc_") else m.group(1).lower(); per[g.lower()] = per.get(g.lower(), False) or n.lower() in known
        groups.setdefault(g.lower(), []).append(n)
    left = sum(n.lower() not in known for g, l in groups.items() if per[g] for n in l); info = Scripts(Path(resource) / "adv" / "scenario"); bases = {c["base"].lower(): c["name"] for c in main}; versions = {c["version"] for c in main}
    chapters, events, chars = [], [], []; texts = _texts(log); used = 0
    for g, l in groups.items():
        if per[g]: continue
        l.sort(key=lambda s: (_key(s), s))
        try: english, ids = info(l[0])
        except Exception as ex:  # noqa: BLE001
            log("%s: script not readable (%s)" % (l[0], ex)); continue
        jp = not english; num = _key(g); x = texts.get(g); used += x is not None
        if g.startswith("sc_main"):
            if num[0] > 100: chapters.append((num[0], _with({"no": "Ch.%d" % (num[0] - 100), "title": "", "summary": "", "thumb": "", "screen": "", "quest": "", "scenes": l, "jp": jp}, x, l)))
        elif g.startswith("sc_event"):
            events.append((num[0], _with({"id": g, "name": "Event %d" % num[0], "release": "", "summary": "", "group": "", "logo": "", "bg": "", "chara": "", "scenes": l, "jp": jp}, x, l)))
        elif x:
            here = {s.lower(): s for s in l}; eps = [dict(e, adv=here[e["adv"].lower()]) for e in x["episodes"] if e["adv"].lower() in here]; chars.append(dict(x, base=g, jp=jp, episodes=eps or x["episodes"]))
        else:
            t = g[3:].split("_"); name, version = " ".join(x.capitalize() for x in t), "base"
            for k in range(len(t) - 1, 0, -1):      # known character in a new version (cs_anastasia_valentine)
                b = "cs_" + "_".join(t[:k])
                if b in bases and "_".join(t[k:]) in versions: name, version = bases[b], "_".join(t[k:]); break
            chars.append({"base": g, "cid": "", "name": name, "stand": _figure(resource, g, ids), "version": version, "voices": [], "records": [], "jp": jp,
                          "episodes": [{"adv": s, "title": "Episode %d" % _key(s)[-1], "button": min(i + 1, 3)} for i, s in enumerate(l)]})
    theater.setdefault("main2", []).extend(e for _, e in sorted(chapters, key=lambda x: x[0]))
    if events:      # behind the last year in the order of their numbers, together with the undated ones of the tables: their dates are those of the Japanese version, which was ahead of the global one
        last = list(reprint)[-1] if reprint else ""; l = reprint.setdefault(last, []); num = lambda e: next((_key(s)[0] for s in e["scenes"] if s.lower().startswith("sc_event")), 0)
        own = {id(e) for _, e in events}; tail = [e for e in l if not e["release"]] + [e for _, e in events]; l[:] = [e for e in l if e["release"] and id(e) not in own] + sorted(tail, key=num)
    try: more = {k.lower(): v for k, v in json.loads(TEXTS.read_text(encoding="utf-8")).get("voices", {}).items()}
    except (OSError, ValueError): more = {}
    for c in main:      # voice lines of a known character that only the Japanese version has
        c["voices"] = c["voices"] + [v for v in more.get(c["base"].lower(), []) if not any(q["cue"] == w["cue"] for q in v["parts"] for o in c["voices"] for w in o["parts"])]
    if chars: main.extend(chars); main.sort(key=lambda r: (r["name"].lower(), r["version"]))
    try: info.save()
    except OSError as ex: log("watch_cache: %s" % ex)
    log("Scenes that are not in the global tables: %d main story chapters, %d events, %d characters added (%d with Japanese texts); %d left-over scenes of known chapters not shown" % (len(chapters), len(events), len(chars), used, left))
    return len(chapters), len(events), len(chars)
