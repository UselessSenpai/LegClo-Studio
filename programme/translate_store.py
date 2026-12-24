#!/usr/bin/env python3
"""LegeClo Translate - the data behind the window, without any interface.

Inputs : 1. the game folder (resource: scripts, pictures, voices; is only read), 2. a folder with suggestions (Translate/Suggestions, texts made in advance).
Output : a separate folder. A scene is written as <output>/adv/scenario/<scene>.evsc as soon as all its lines are ticked, titles and profiles go to <output>/texts.json, every change to <output>/Changelog.txt.
Save   : one JSON file with every edited line, its tick, its time, the name of the translator and the list of changes. It can be opened again, and the save files of several translators can be put together.

A line is named by the number of its command in the script; next to it stands a short check value of the Japanese text. If the script of the game folder has another text there, the entry is not used (never the
wrong text in the wrong place). The save file and the suggestions contain no Japanese text. Only the commands READ_MESSAGE (name, text) and BRANCH_DISP (choices) are translated: other Japanese words in a script are
names of files and effects.

Safety copies: every time the save file is written, a copy goes to a folder outside the program (Documents/LegeClo Translate). A new version of LegeClo is unpacked into a new folder and starts with an empty save file; it offers
the newest copy. Every save file has its own number (id) and its own copies: Translation_<id>.json is the present state, Translation_<id>_<date>.json the last state of the former days."""
__version__ = "0.2.0"
import calendar
import hashlib
import json
import os
import re
import struct
import sys
import time
import uuid
from pathlib import Path

APP = Path(__file__).resolve().parent
if str(APP / "story") not in sys.path: sys.path.insert(0, str(APP / "story"))
import evsc      # noqa: E402

BRANCH_DISP = 55
CJK = re.compile(r"[\u3001-\u3011\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uff01-\uff9f]")      # letters and Japanese punctuation
PLAYER = "<name></name>"
LOCAL = "Local suggestions"      # folder next to the safety copies
KEEP_DAYS = 7      # number of former days kept as safety copies of one save file
FORMAT = 1


def check(s): return hashlib.sha1(s.encode("utf-8")).hexdigest()[:12]
def japanese(s): return bool(CJK.search(s or ""))
def shown(s): return s.replace("$n", "\n")
def stored(s): return re.sub(r"[ \t]*\r?\n[ \t]*", "$n", s.strip())


def stamp():
    """Time of a change in UTC ("... Z"): translators live in different time zones, and the newer line has to win everywhere."""
    return time.strftime("%Y-%m-%d %H:%M:%SZ", time.gmtime())


def local(t):
    """The same time as shown on the clock of this computer. Times of older save files have no Z and are shown as they are."""
    if not t.endswith("Z"): return t
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(calendar.timegm(time.strptime(t, "%Y-%m-%d %H:%M:%SZ"))))


def lines_of(data):
    """All texts of a script in the order of the file: dicts with key, kind (line/choice), name, text, sheet, cue."""
    _, _, recs = evsc._records(data); op_ = evsc._rm_op(recs); out = []
    for i, (op, a) in enumerate(recs):
        if op == op_ and len(a) >= 2 and a[0][0] == 3 and a[1][0] == 3:
            sheet, cue = (a[4][1], a[5][1]) if len(a) > 5 and a[4][0] == 3 and a[5][0] == 3 else ("", "")
            out.append(dict(key=str(i), rec=i, arg=1, kind="line", name=a[0][1], text=a[1][1], sheet=sheet, cue=cue))
        elif op == BRANCH_DISP:
            for k, (t, v) in enumerate(a):
                if t == 3 and v: out.append(dict(key="%d.%d" % (i, k), rec=i, arg=k, kind="choice", name="", text=v, sheet="", cue=""))
    return out


def with_texts(data, new):
    """The script with other texts: new = {(number of the command, number of the argument): text}. Commands, times and names of files stay as they are."""
    head, pool0, recs = evsc._records(data); out = bytearray(data[:pool0]); pool = bytearray(); q = 44; left = dict(new)
    for i, (_, a) in enumerate(recs):
        q += 8
        for k, (t, v) in enumerate(a):
            if t == 3:
                b = left.pop((i, k), v).encode("utf-8") + b"\0"; b += b"\0" * (-len(b) % 4); struct.pack_into("<i", out, q + 4, len(pool)); pool += b
            q += 8
    if left: raise ValueError("no text in the script at %s" % sorted(left))
    if q != pool0: raise ValueError("the script has commands that cannot be read (%d of %d bytes)" % (q, pool0))
    head = list(head); head[2] = len(pool); head[3] = head[5] = pool0 + len(pool); struct.pack_into("<8I", out, 12, *head)
    return bytes(out + pool)


def write(path, data):
    """Complete or not at all."""
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8")); os.replace(tmp, path)


class Suggestions:
    """Folder with one <scene>.json per scene ({"lines": {key: [check value, English text]}}) and texts.json ({check value: English text} for names, titles, summaries, profiles)."""
    def __init__(self, folder, log=print, local=None):
        """local = second folder, with the suggestions of a model on this computer (translate_local.py): only used where the first one has nothing."""
        self.folder = Path(folder); self.local = Path(local) if local else None; self.log = log; self.scenes = {}; self.texts = self._read("texts.json")

    def forget(self, scene): self.scenes.pop(scene.lower(), None)

    def _read(self, name, folder=None):
        p = (folder or self.folder) / name
        if not p.is_file(): return {}
        try: return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as ex: self.log("%s cannot be read: %s" % (p, ex)); return {}

    def line(self, scene, l):
        s = scene.lower()
        both = self.scenes.get(s)
        if both is None: both = self.scenes[s] = [self._read(s + ".json", f).get("lines", {}) for f in (self.folder, self.local) if f]
        for d in both:
            e = d.get(l["key"])
            if e and e[0] == check(l["text"]) and e[1]: return e[1]
        return ""

    def text(self, jp): return self.texts.get(check(jp), "")


def better(new, old):
    """Two entries for the same line: a ticked one wins against an open one, otherwise the newer one."""
    return old is None or (bool(new.get("ok")), new["t"]) > (bool(old.get("ok")), old["t"])


class Store:
    def __init__(self, save, output, suggestions, log=print, user="", copies=None):
        self.copies = Path(copies) if copies else None; self.user = user; self.log = log; self.path = Path(save); self.output = Path(output); self.sug = Suggestions(suggestions, log, self.copies / LOCAL if self.copies else None); self.changed = False; self.d = self._empty(); self.written = {}
        if self.path.is_file(): self.d = self.read(self.path)

    @staticmethod
    def _empty(): return dict(format=FORMAT, scenes={}, texts={}, log=[])

    @classmethod
    def read(cls, path):
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(d, dict) or d.get("format") != FORMAT: raise ValueError("%s is not a save file of LegeClo Translate" % path)
        return dict(cls._empty(), **d)

    def save(self):
        if not self.changed: return
        self.d.setdefault("id", uuid.uuid4().hex[:8]); s = json.dumps(self.d, ensure_ascii=False, indent=1); write(self.path, s); self.changed = False; self._copy(s); self.write_credits()

    # ---- safety copies ----
    @staticmethod
    def entries(d): return sum(len(l) for l in d["scenes"].values()) + len(d["texts"])

    def _copy(self, s):
        """Copy of the save file in the folder of the copies. A copy that cannot be written is only noted: the save file itself is already written."""
        if not self.copies or not self.entries(self.d): return
        try:
            p = self.copies / ("Translation_%s.json" % self.d["id"])
            if p.is_file():
                day = time.strftime("%Y-%m-%d", time.localtime(p.stat().st_mtime))
                if day != time.strftime("%Y-%m-%d"): os.replace(p, p.with_name("%s_%s.json" % (p.stem, day)))
            write(p, s)
            for old in sorted(self.copies.glob("Translation_%s_*.json" % self.d["id"]))[:-KEEP_DAYS]: old.unlink()
        except OSError as ex: self.log("Safety copy: %s" % ex)

    @classmethod
    def newest_copy(cls, folder):
        """(path, data, time of the last change) of the copy with the latest change, or None."""
        best = None
        for p in Path(folder).glob("Translation_*.json"):
            try: d = cls.read(p)
            except (OSError, ValueError): continue
            t = max([e["t"] for l in d["scenes"].values() for e in l.values()] + [e["t"] for e in d["texts"].values()], default="")
            if t and (best is None or t > best[2]): best = (p, d, t)
        return best and (best[0], best[1], local(best[2]))

    def restore(self, path):
        """The state of another save file becomes the state of this one. The save file here gets a new id, so the copies of the former state and of the other file stay as they are. Returns the number of entries."""
        d = self.read(path); self.save(); d["id"] = uuid.uuid4().hex[:8]; self.d = d; self.changed = True; self.write_texts(); self.write_changelog(); return self.entries(d)

    def write_changelog(self):
        write(self.output / "Changelog.txt", "".join(self._change(*x) for x in self.d["log"]))

    @staticmethod
    def _change(now, where, old, new, user="", *_): return "%s  %s  %s\n  before: %s\n  now:    %s\n" % (local(now), user or "-", where, old or "-", new)

    # ---- lines of the scenes ----
    def _entry(self, scene, l):
        e = self.d["scenes"].get(scene.lower(), {}).get(l["key"]); return e if e and e["src"] == check(l["text"]) else None

    def line(self, scene, l):
        """-> (English text, ticked, where it comes from: 'own', 'suggestion', 'game' (the script is already English) or '')."""
        e = self._entry(scene, l)
        if e: return e["en"], bool(e.get("ok")), "own"
        if not japanese(l["text"]): return l["text"], True, "game"
        t = self.sug.line(scene, l); return t, False, "suggestion" if t else ""

    def set_line(self, scene, l, en, ok):
        old, was, _ = self.line(scene, l)
        if en == old and ok == was: return False
        if ok and not en.strip(): return False
        now = stamp(); self.d["scenes"].setdefault(scene.lower(), {})[l["key"]] = dict(src=check(l["text"]), en=en, ok=bool(ok), t=now, by=self.user); self.changed = True
        if en != old: self._note(now, "%s, line %s" % (scene, l["key"]), old, en)
        return True

    def who(self, scene, l):
        """(translator, time) of a line, ('', '') if nobody has worked on it."""
        e = self._entry(scene, l); return (e.get("by", ""), local(e["t"])) if e else ("", "")

    def credits(self):
        """{translator: (saved lines, saved names and page texts, scenes)}"""
        r = {}
        for s, l in self.d["scenes"].items():
            for e in l.values():
                if e.get("ok"): x = r.setdefault(e.get("by") or "unknown", [0, 0, set()]); x[0] += 1; x[2].add(s)
        for e in self.d["texts"].values():
            if e.get("ok"): r.setdefault(e.get("by") or "unknown", [0, 0, set()])[1] += 1
        return r

    def write_credits(self):
        r = self.credits(); o = []
        for n, (a, b, s) in sorted(r.items(), key=lambda x: (-x[1][0], x[0])): o.append("%s: %d lines, %d names and page texts\n    %s\n" % (n, a, b, ", ".join(sorted(s)) or "-"))
        write(self.output / "Credits.txt", "".join(o))

    # ---- names, titles, summaries, profiles: the same Japanese text has the same translation everywhere ----
    def text(self, jp):
        e = self.d["texts"].get(check(jp))
        if e: return e["en"], bool(e.get("ok")), "own"
        if not japanese(jp): return jp, True, "game"
        t = self.sug.text(jp); return t, False, "suggestion" if t else ""

    def set_text(self, jp, en, ok, where):
        old, was, _ = self.text(jp)
        if (en == old and ok == was) or (ok and not en.strip()): return False
        now = stamp(); self.d["texts"][check(jp)] = dict(en=en, ok=bool(ok), t=now, by=self.user); self.changed = True
        if en != old: self._note(now, where, old, en)
        self.write_texts(); return True

    def _note(self, now, where, old, new):
        self.d["log"].append([now, where, old, new, self.user])
        try:
            self.output.mkdir(parents=True, exist_ok=True)
            with open(self.output / "Changelog.txt", "a", encoding="utf-8") as f: f.write(self._change(now, where, old, new, self.user))
        except OSError as ex: self.log("Changelog.txt: %s" % ex)

    # ---- result ----
    def progress(self, scene, lines):
        """(ticked, all) of the lines that have to be translated; English lines of the game count as soon as somebody has changed them."""
        todo = [l for l in lines if japanese(l["text"]) or self._entry(scene, l)]; return sum(self.line(scene, l)[1] for l in todo), len(todo)

    def names_missing(self, lines):
        return sorted({l["name"] for l in lines if japanese(l["name"]) and not self.text(l["name"])[0]})

    def translated(self, scene, data, lines):
        new = {}
        for l in lines:
            en = self.line(scene, l)[0]
            if en and en != l["text"]: new[l["rec"], l["arg"]] = en
            if l["kind"] == "line" and japanese(l["name"]): new[l["rec"], 0] = self.text(l["name"])[0]
        return with_texts(data, new)

    def target(self, scene): return self.output / "adv" / "scenario" / (scene + ".evsc")

    def finish(self, scene, data, lines):
        """Write the scene when every line is ticked. Returns the path, or the reason why not. A scene that was finished before and has an open line again is taken out of the output."""
        a, b = self.progress(scene, lines); p = self.target(scene)
        if not b: return None, "nothing changed"
        reason = "%d of %d lines ticked" % (a, b) if a < b else "no translation for the names: " + ", ".join(self.names_missing(lines)) if self.names_missing(lines) else ""
        if reason:
            if p.is_file(): p.unlink()
            return None, reason
        new = self.translated(scene, data, lines)
        if not p.is_file() or p.read_bytes() != new: write(p, new)
        return p, ""

    def write_texts(self):
        """texts.json of the output: everything that is ticked."""
        write(self.output / "texts.json", json.dumps({k: e["en"] for k, e in sorted(self.d["texts"].items()) if e.get("ok")}, ensure_ascii=False, indent=1))

    # ---- several translators ----
    def merge(self, path):
        """Take over the entries of another save file: a ticked line wins against an open one, otherwise the newer one. Returns the number of entries taken over."""
        o = self.read(path); n = 0
        for s, l in o["scenes"].items():
            for k, e in l.items():
                if better(e, self.d["scenes"].get(s, {}).get(k)): self.d["scenes"].setdefault(s, {})[k] = e; n += 1
        for k, e in o["texts"].items():
            if better(e, self.d["texts"].get(k)): self.d["texts"][k] = e; n += 1
        have = {tuple(x) for x in self.d["log"]}; self.d["log"] = sorted(self.d["log"] + [x for x in o["log"] if tuple(x) not in have], key=lambda x: x[0]); self.changed = self.changed or n > 0
        if n: self.write_texts(); self.write_changelog()
        return n


# ---- the lists of Watch (characters, chapters, events) ----
FIELDS = ("name", "title", "summary", "text")


class Labels:
    """Japanese texts of the pages. The lists of Watch are changed in place; source() still knows the Japanese text of every place."""
    def __init__(self, lookup): self.lookup = lookup; self.places = {}; self.keep = []

    def add(self, o):
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(v, str):
                    if k in FIELDS and japanese(v): self._place(o, k, v)
                elif k == "records":
                    for i, x in enumerate(v or []):
                        if isinstance(x, str) and japanese(x): self._place(v, i, x)
                else: self.add(v)
        elif isinstance(o, (list, tuple)):
            for x in o: self.add(x)

    def _place(self, o, k, jp):
        if (id(o), k) in self.places: return
        self.places[id(o), k] = jp; self.keep.append(o); o[k] = self.lookup(jp) or jp

    def source(self, o, k): return self.places.get((id(o), k), "")

    def refresh(self):
        for o in {id(x): x for x in self.keep}.values():
            for k in (list(o) if isinstance(o, dict) else range(len(o))):
                jp = self.places.get((id(o), k))
                if jp: o[k] = self.lookup(jp) or jp


DEFAULTS = {"output": "Output", "suggestions": "Suggestions"}


def chosen_folder(cfg, key):
    """Folder chosen in LegeClo Translate. A folder that is gone, or the standard folder of another (older) LegeClo, does not count: then it is the one of this LegeClo."""
    import paths
    own = paths.INSTALL / "Translate" / DEFAULTS[key]; v = cfg.value(key, "") if cfg is not None else ""
    if not v: return own
    p = Path(v); return own if not p.is_dir() or (p.name == DEFAULTS[key] and p.parent.name == "Translate") else p


def output_folder():
    """Output folder of LegeClo Translate (Watch plays the finished scenes from there)."""
    try: from PySide6.QtCore import QSettings
    except ImportError: return chosen_folder(None, "output")
    return chosen_folder(QSettings("LegeClo", "Translate"), "output")


# ---- approved translations, delivered with the program ----
SCHOOL = re.compile(r"cs_(.*_gakuen|.*_teacher|kasukabe_kanon|asaka_ushio|sildra|snegurochka|littley)", re.I)      # character stories set at the school or with figures shown as school students or children: not delivered


class Approved:
    """All save files (*.json) of the folder Translate/Approved together. Only ticked entries count; for the same line the newest one. A file that cannot be read is noted and left out."""
    def __init__(self, folder, log=print):
        self.scenes = {}; self.texts = {}; self.files = []
        for p in sorted(Path(folder).glob("*.json")):
            try:
                d = Store.read(p); new = [(self.scenes.setdefault(s.lower(), {}), l) for s, l in d["scenes"].items() if not SCHOOL.match(s)] + [(self.texts, d["texts"])]
                for have, entries in new:
                    for k, e in entries.items():
                        if e.get("ok") and e["en"].strip() and better(e, have.get(k)): have[k] = e
                self.files.append(p.name)
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as ex: log("Approved translation %s cannot be used: %s" % (p.name, ex))

    def text(self, jp): return self.texts.get(check(jp), {}).get("en", "")

    def scene(self, name, original):
        """The script with the approved text, or None: every Japanese line and every Japanese name needs an approved text that belongs to exactly this Japanese text."""
        have = self.scenes.get(name.lower())
        if not have: return None
        new = {}
        for l in lines_of(original):
            e = have.get(l["key"])
            if e and e["src"] == check(l["text"]): new[l["rec"], l["arg"]] = e["en"]
            elif japanese(l["text"]): return None
            if l["kind"] == "line" and japanese(l["name"]):
                if not self.text(l["name"]): return None
                new[l["rec"], 0] = self.text(l["name"])
        return with_texts(original, new) if new else None


_approved = {}


def approved(folder=None):
    """The approved translations; read again only when a file of the folder has changed."""
    import paths
    f = Path(folder or paths.INSTALL / "Translate" / "Approved"); state = sorted((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in f.glob("*.json"))
    if _approved.get("key") != (str(f), state): _approved.update(key=(str(f), state), value=Approved(f))
    return _approved["value"]


def finished_texts(folder=None, approved_folder=None):
    """Japanese text -> English text ('' = none): texts.json of the output folder first, then the approved translations."""
    try: d = json.loads((Path(folder or output_folder()) / "texts.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): d = {}
    a = approved(approved_folder); return lambda jp: d.get(check(jp), "") or a.text(jp)


def finished_scene(name, original, folder=None, approved_folder=None):
    """Finished translation of a scene for Watch, or None: the own output folder first, then the approved translations. The own one only counts when it has the same commands as the script of the game folder."""
    p = Path(folder or output_folder()) / "adv" / "scenario" / (name + ".evsc"); same = lambda x: [(op, [(t, v if t != 3 else None) for t, v in a]) for op, a in evsc._records(x)[2]]
    if p.is_file():
        d = p.read_bytes()
        if same(d) == same(original): return d
    return approved(approved_folder).scene(name, original)
