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
__version__ = "0.2.6"
import calendar
import hashlib
import json
import os
import re
import struct
import sys
import time
import unicodedata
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


VERSIONS = "Scenes.json"; IMPORTED = "texts_imported.json"


LETTERS = re.compile(r"[\u3005-\u3007\u3041-\u3096\u309d-\u309f\u30a1-\u30fa\u30fc-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uff66-\uff9d]")      # without punctuation


def sha(b): return hashlib.sha1(b).hexdigest()[:16]
def check(s): return hashlib.sha1(s.encode("utf-8")).hexdigest()[:12]
def japanese(s):
    """Japanese letters, or only signs in the Japanese form ("！？"). An English text may contain such a sign (～ is even on a button of Translate) and stays English."""
    return bool(LETTERS.search(s or "")) or bool(CJK.search(s or "")) and not re.search("[A-Za-z]", s)
def shown(s): return s.replace("$n", "\n")
def stored(s): return re.sub(r"[ \t]*\r?\n[ \t]*", "$n", s.strip())
def typed(s):
    """What a stored text becomes in the text field: spaces at the end of a row go, hard spaces become normal ones. 1218 official English lines have such a space: looking at them must not count as a change."""
    return stored(shown(s).replace("\u00a0", " ").replace("\u2028", "\n").replace("\u2029", "\n"))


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


CHOICE_SIGNS = {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-", "\u2015": "-"}


def choice_text(s):
    """The game's font for the choices has neither curly quotation marks nor long dashes nor letters with accents: they would simply be missing in the picture (don't -> dont). The plain signs are in it."""
    return "".join(CHOICE_SIGNS.get(c) or (unicodedata.normalize("NFD", c)[0] if "\u00c0" <= c <= "\u017f" else c) for c in s)


def with_texts(data, new):
    """The script with other texts: new = {(number of the command, number of the argument): text}. Commands, times and names of files stay as they are."""
    head, pool0, recs = evsc._records(data); out = bytearray(data[:pool0]); pool = bytearray(); q = 44; left = dict(new)
    for i, (op, a) in enumerate(recs):
        q += 8
        for k, (t, v) in enumerate(a):
            if t == 3:
                if op == BRANCH_DISP and (i, k) in left: left[i, k] = choice_text(left[i, k])
                b = left.pop((i, k), v).encode("utf-8") + b"\0"; b += b"\0" * (-len(b) % 4); struct.pack_into("<i", out, q + 4, len(pool)); pool += b
            q += 8
    if left: raise ValueError("no text in the script at %s" % sorted(left))
    if q != pool0: raise ValueError("the script has commands that cannot be read (%d of %d bytes)" % (q, pool0))
    head = list(head); head[2] = len(pool); head[3] = head[5] = pool0 + len(pool); struct.pack_into("<8I", out, 12, *head)
    return bytes(out + pool)


SYMBOLS = "♪☆★♡♥…―～“”"      # special characters of the game's own texts and their relatives; the game's font has all of them


def originals(data, jp):
    """Japanese texts for an official English script: {key: (name, text)}. jp = the Japanese script of the same scene. The lines are matched one after another when both scripts have the same lines with the same
    voices; otherwise only lines with a voice of their own, which occurs once in both scripts. Anything uncertain is left out."""
    a, b = lines_of(data), lines_of(jp); cue = lambda l: re.sub(r"^.*?(?=_?\d)", "", l["cue"].lower())
    if [(l["kind"], cue(l)) for l in a] == [(l["kind"], cue(l)) for l in b]: pairs = zip(a, b)
    else:
        one = lambda x: {c: l for c, l in ((l["cue"].lower(), l) for l in x) if c and sum(m["cue"].lower() == c for m in x) == 1}
        u, v = one(a), one(b); pairs = [(u[c], v[c]) for c in u if c in v]
    return {x["key"]: (y["name"], y["text"]) for x, y in pairs}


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
        self.copies = Path(copies) if copies else None; self.user = user; self.log = log; self.path = Path(save); self.output = Path(output); self.sug = Suggestions(suggestions, log, self.copies / LOCAL if self.copies else None); self.changed = False; self.d = self._empty(); self.written = {}; self.ask = None; self.renamed = set(); self.kept = set(); self.open_note = None      # ask(scene, there, new): replace a finished scene that somebody else made?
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
        d = self.read(path); self.end_note(); self.save(); d["was"] = [x for x in d.get("was", []) + [d.get("id")] if x][-20:]; d["id"] = uuid.uuid4().hex[:8]; self.d = d; self.changed = True; self.write_texts(); self.write_changelog(); return self.entries(d)

    def fork(self, path):
        """Go on in a new save file (Save as): it gets a number of its own, and the finished scenes of the former one stay the own ones."""
        self.end_note(); self.d["was"] = [x for x in self.d.get("was", []) + [self.d.get("id")] if x][-20:]; self.d.pop("id", None); self.path = Path(path); self.changed = True; self.forget_imported()

    def write_changelog(self):
        write(self.output / "Changelog.txt", "".join(self._change(*x) for x in self.d["log"]))

    @staticmethod
    def _change(now, where, old, new, user="", *_): return "%s  %s  %s\n  before: %s\n  now:    %s\n" % (local(now), user or "-", where, old or "-", new)

    # ---- lines of the scenes ----
    def _entry(self, scene, l):
        e = self.d["scenes"].get(scene.lower(), {}).get(l["key"]); return e if e and e["src"] == check(l["text"]) else None

    def line(self, scene, l):
        """-> (English text, ticked, where it comes from: 'own', 'imported' (finished scene of somebody else in the output folder), 'suggestion', 'game' (the script is already English) or '')."""
        e = self._entry(scene, l)
        if e: return e["en"], bool(e.get("ok")), "own"
        x = self.imported(scene); t = x["lines"].get(l["key"]) if x else None
        if t and t[0] == (l["kind"], l["sheet"], l["cue"]) and t[1] and not japanese(t[1]) and t[1] != l["text"]: return t[1], not japanese(l["text"]), "imported"
        if not japanese(l["text"]): return l["text"], True, "game"
        t = self.sug.line(scene, l); return t, False, "suggestion" if t else ""

    def set_line(self, scene, l, en, ok):
        old, was, where = self.line(scene, l)
        if en == old and ok == was: return False
        if ok and not en.strip(): return False
        before = dict(en=old, by=self.imported(scene)["by"]) if where == "imported" else self._entry(scene, l)
        now = stamp(); self.d["scenes"].setdefault(scene.lower(), {})[l["key"]] = dict(src=check(l["text"]), en=en, ok=bool(ok), t=now, **self._by(before, en)); self.changed = True
        if en != old: self._note(now, "%s, line %s" % (scene, l["key"]), old, en)
        return True

    def _by(self, e, en):
        """Whose text is it: whoever only ticks the unchanged text of somebody else does not become its translator (checked = who has ticked it)."""
        if e and e["en"] == en and e.get("by") and e["by"] != self.user: return dict(by=e["by"], checked=self.user)
        return dict(by=self.user)

    def authors(self, scene):
        """All translators of a scene, the one with the most lines first."""
        n = {}
        for e in self.d["scenes"].get(scene.lower(), {}).values():
            if e.get("ok") and e.get("by"): n[e["by"]] = n.get(e["by"], 0) + 1
        return ", ".join(sorted(n, key=lambda x: (-n[x], x))) or self.user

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
        self._read_imported(); t = self._imp.get(check(jp), "")
        if t: return t, True, "imported"
        if not japanese(jp): return jp, True, "game"
        t = self.sug.text(jp); return t, False, "suggestion" if t else ""

    def name(self, n):
        """Name of a speaker in a scene. English names of the scripts stay as they are, also when the same name was changed on a page."""
        return self.text(n)[0] if japanese(n) else n

    def _read_imported(self):
        """Imported texts are read again only when their file has changed (looked at not more than twice a second: the pages have 17000 texts)."""
        if time.monotonic() - getattr(self, "_imp_look", -1.0) < 0.5 and self._imp_t[0] == str(self.output): return
        self._imp_look = time.monotonic()
        try: t = (self.output / IMPORTED).stat().st_mtime_ns
        except OSError: t = 0
        if getattr(self, "_imp_t", None) != (str(self.output), t): self._imp_t = (str(self.output), t); self._imp = imported_texts(self.output)

    def set_text(self, jp, en, ok, where):
        old, was, _ = self.text(jp)
        if (en == old and ok == was) or (ok and not en.strip()): return False
        now = stamp(); self.d["texts"][check(jp)] = dict(en=en, ok=bool(ok), t=now, **self._by(self.d["texts"].get(check(jp)), en)); self.changed = True
        if en != old: self._note(now, where, old, en)
        if ok or was: self.renamed.add(jp)
        self.write_texts(); return True

    def _note(self, now, where, old, new):
        """What is typed is kept after every short pause. All of it at the same place, one after the other, is one change: from the text before to the last one (before, every pause left a half sentence in the list)."""
        n = self.open_note
        if n is not None and self.d["log"] and self.d["log"][-1] is n and n[1] == where and n[3] == old and n[4] == self.user:
            n[0] = now; n[3] = new
            if n[2] == new: self.d["log"].pop(); self.open_note = None      # as it was
            return
        self.end_note(); self.open_note = [now, where, old, new, self.user]; self.d["log"].append(self.open_note)

    def end_note(self):
        """The change is complete (another line, another place, end): into Changelog.txt with it."""
        n, self.open_note = self.open_note, None
        if n is None or not any(n is x for x in self.d["log"][-1:]): return
        try:
            self.output.mkdir(parents=True, exist_ok=True)
            with open(self.output / "Changelog.txt", "a", encoding="utf-8") as f: f.write(self._change(*n))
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
        other = self.foreign(scene, lines)
        if reason:
            if p.is_file() and not other: p.unlink(); self._version(scene, None)
            return None, reason
        new = self.translated(scene, data, lines)
        if p.is_file() and p.read_bytes() == new:
            if other: self._version(scene, new, self.authors(scene))
            return p, ""
        if other:
            k = (scene.lower(), other["t"])
            if k not in self.kept and self.ask and self.ask(scene, other, dict(by=self.authors(scene), t=self.last_change(scene))): pass
            else: self.kept.add(k); return None, "the output folder has another version of this scene, it was kept"
        write(p, new); self._version(scene, new, self.authors(scene)); return p, ""

    def waits(self, scene, lines, renamed=()):
        """Every line is ticked, but the finished scene is not there (the name of a speaker was translated only afterwards), or a name in it has changed. Scenes of somebody else are left alone."""
        a, b = self.progress(scene, lines); there = self.target(scene).is_file()
        return bool(b) and a == b and not self.names_missing(lines) and (not there or any(l["name"] in renamed for l in lines)) and not (there and self.foreign(scene, lines))

    def write_texts(self):
        """texts.json of the output: everything that is ticked."""
        write(self.output / "texts.json", json.dumps({k: e["en"] for k, e in sorted(self.d["texts"].items()) if e.get("ok")}, ensure_ascii=False, indent=1))

    # ---- finished scenes of the output folder: whose version is it? (Scenes.json) ----
    def versions(self):
        """{scene in small letters: dict(sha, by, t, id)}: who wrote the finished scene, when, and the save file it came from ("" = imported)."""
        try: d = json.loads((self.output / VERSIONS).read_text(encoding="utf-8")); return d if isinstance(d, dict) else {}
        except (OSError, ValueError): return {}

    def _version(self, scene, data, by=None, t=None, own=True):
        d = self.versions(); k = scene.lower()
        if data is None: d.pop(k, None)
        else:
            if "id" not in self.d: self.d["id"] = uuid.uuid4().hex[:8]; self.changed = True      # save file of an older LegeClo: the number has to be saved, otherwise the scene belongs to nobody at the next start
            d[k] = dict(sha=sha(data), by=self.user if by is None else by, t=t or stamp(), id=self.d["id"] if own else "")
        write(self.output / VERSIONS, json.dumps(d, ensure_ascii=False, indent=1, sort_keys=True)); self.forget_imported()

    def foreign(self, scene, lines=None):
        """The finished scene in the output folder does not come from this save file: dict(by, t), otherwise None. A scene without an entry (older LegeClo) belongs to this save file if nearly all of its lines are ticked here."""
        p = self.target(scene)
        if not p.is_file(): return None
        v = self.versions().get(scene.lower())
        if v and v["sha"] == sha(b := p.read_bytes()):
            if v["id"] and v["id"] in [self.d.get("id")] + self.d.get("was", []): return None
            try: own = self._mine(scene, {l["key"]: l["text"] for l in lines_of(b)})
            except Exception: own = False      # noqa: BLE001  (damaged file)
            return None if own else dict(by=v["by"], t=v["t"])
        if lines is not None:
            a, b = self.progress(scene, lines)
            if a >= b - 1: return None
        return dict(by="", t=time.strftime("%Y-%m-%d %H:%M:%SZ", time.gmtime(p.stat().st_mtime)))

    def imported(self, scene):
        """Finished scene of somebody else in the output folder: dict(by, t, lines={key: (what it belongs to, text)}), otherwise None. The pages ask for every scene whenever they are drawn: the folder is looked at
        not more than twice a second, and a file is read again only when it has changed."""
        k = scene.lower(); own = [self.d.get("id")] + self.d.get("was", [])
        if time.monotonic() - getattr(self, "_other_look", -1.0) >= 0.5 or self._other_dir != str(self.output):
            if getattr(self, "_other_dir", None) != str(self.output): self._other = {}
            self._other_dir = str(self.output); self._other_look = time.monotonic(); self._other_v = self.versions(); there = {}
            try:
                with os.scandir(self.output / "adv" / "scenario") as d:
                    for f in d:
                        if f.name.lower().endswith(".evsc"): i = f.stat(); there[f.name[:-5].lower()] = (f.path, i.st_mtime_ns, i.st_size)
            except OSError: pass
            self._other_files = there
        f = self._other_files.get(k)
        if not f: return None
        c = self._other.get(k)
        if c is None or c[0] != f:
            try: b = Path(f[0]).read_bytes(); c = (f, sha(b), {l["key"]: ((l["kind"], l["sheet"], l["cue"]), l["text"]) for l in lines_of(b)})
            except Exception as ex: self.log("%s cannot be read: %s" % (f[0], ex)); c = (f, "", {})      # noqa: BLE001
            self._other[k] = c
        if not c[2]: return None
        v = self._other_v.get(k)
        if v and v["sha"] == c[1]: return None if v["id"] and v["id"] in own or self._mine(scene, {q: t[1] for q, t in c[2].items()}) else dict(by=v["by"], t=v["t"], lines=c[2])
        e = self.d["scenes"].get(k, {})
        if sum(bool(x.get("ok")) for x in e.values()) >= sum(not japanese(t) for _, t in c[2].values()) - 1: return None      # own scene of an older LegeClo, without an entry
        return dict(by="", t=time.strftime("%Y-%m-%d %H:%M:%SZ", time.gmtime(f[1] / 1e9)), lines=c[2])

    def _mine(self, scene, there):
        """Every line of the finished scene is ticked here with exactly this text: the own work, whatever number the save file had then. there = {key: text}"""
        e = self.d["scenes"].get(scene.lower(), {})
        return bool(there) and all((x := e.get(k)) and x.get("ok") and t in (x["en"], choice_text(x["en"])) for k, t in there.items())

    def forget_imported(self): self._other_look = -1.0

    def finished_elsewhere(self, scene, lines):
        """dict(by, t) when somebody else's finished scene is there and belongs to this script; Watch plays it, so it counts as finished although its lines are not in the save file."""
        x = self.imported(scene)
        if not x or len(x["lines"]) != len(lines) or any(x["lines"].get(l["key"], ("",))[0] != (l["kind"], l["sheet"], l["cue"]) for l in lines): return None
        return dict(by=x["by"], t=x["t"])

    def last_change(self, scene): return max([e["t"] for e in self.d["scenes"].get(scene.lower(), {}).values()], default="")

    def export(self, path, scenes=None):
        """All finished scenes of the output folder (or only the given ones), the translated names and page texts and who made them, in one zip file. Returns the number of scenes."""
        import zipfile
        v = self.versions(); n = 0; keep = {}; tmp = Path(str(path) + ".tmp")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted((self.output / "adv" / "scenario").glob("*.evsc")):
                if scenes is not None and p.stem not in scenes: continue
                b = p.read_bytes(); z.writestr("adv/scenario/" + p.name, b); e = v.get(p.stem.lower()); n += 1
                keep[p.stem.lower()] = dict(sha=sha(b), by=e["by"], t=e["t"]) if e and e["sha"] == sha(b) else dict(sha=sha(b), by=self.user, t=time.strftime("%Y-%m-%d %H:%M:%SZ", time.gmtime(p.stat().st_mtime)))
            z.writestr(VERSIONS, json.dumps(keep, ensure_ascii=False, indent=1)); z.writestr("texts.json", json.dumps({**imported_texts(self.output), **{k: e["en"] for k, e in self.d["texts"].items() if e.get("ok")}}, ensure_ascii=False, indent=1))
        os.replace(tmp, path); return n

    @staticmethod
    def read_export(paths_):
        """Finished scenes from zip files of export() or single .evsc files -> ([dict(scene, data, by, t)], {check value: English text}, [names that could not be read])."""
        import zipfile
        scenes = []; texts = {}; bad = []
        for p in map(Path, paths_):
            try:
                if p.suffix.lower() == ".evsc": lines_of(p.read_bytes()); scenes.append(dict(scene=p.stem, data=p.read_bytes(), by="", t=time.strftime("%Y-%m-%d %H:%M:%SZ", time.gmtime(p.stat().st_mtime)))); continue
                with zipfile.ZipFile(p) as z:
                    names = z.namelist(); v = json.loads(z.read(VERSIONS)) if VERSIONS in names else {}
                    if "texts.json" in names: texts.update({k: t for k, t in json.loads(z.read("texts.json")).items() if re.fullmatch(r"[0-9a-f]{12}", k) and isinstance(t, str) and t})
                    for n in names:
                        if not n.lower().endswith(".evsc") or z.getinfo(n).file_size > 5_000_000: continue
                        stem = n.replace("\\", "/").rsplit("/", 1)[-1][:-5]
                        try: b = z.read(n); lines_of(b)
                        except Exception: bad.append(stem); continue      # noqa: BLE001
                        e = v.get(stem.lower(), {}); scenes.append(dict(scene=stem, data=b, by=str(e.get("by", "")), t=str(e.get("t", ""))))
            except Exception: bad.append(p.name)      # noqa: BLE001
        return scenes, texts, bad

    def import_scenes(self, scenes, texts, original, name, ask):
        """Take over finished scenes. original(scene) -> script of the game folder; name(scene) -> spelling of the game folder or None; ask(scene, there, new) -> True = replace the version that is there.
        Asked only when a different version exists. Returns dict(new, replaced, kept, same, refused=[scenes that do not belong to the script of the game folder])."""
        r = dict(new=0, replaced=0, kept=0, same=0, refused=[])
        for x in scenes:
            n = name(x["scene"])
            if n is None : r["refused"].append(x["scene"]); continue
            try: ok = same_commands(x["data"], original(n))
            except Exception: ok = False      # noqa: BLE001
            if not ok: r["refused"].append(n); continue
            p = self.target(n)
            if p.is_file():
                if p.read_bytes() == x["data"]: r["same"] += 1; continue
                v = self.versions().get(n.lower()); there = dict(by=v["by"], t=v["t"]) if v and v["sha"] == sha(p.read_bytes()) else dict(by="", t=time.strftime("%Y-%m-%d %H:%M:%SZ", time.gmtime(p.stat().st_mtime)))
                if not ask(n, there, dict(by=x["by"], t=x["t"])): r["kept"] += 1; continue
                r["replaced"] += 1
            else: r["new"] += 1
            write(p, x["data"]); self._version(n, x["data"], x["by"], x["t"], own=False)
        if texts:
            have = imported_texts(self.output); have.update(texts); write(self.output / IMPORTED, json.dumps(have, ensure_ascii=False, indent=1, sort_keys=True))
        return r

    # ---- several translators ----
    def merge(self, path):
        """Take over the entries of another save file: a ticked line wins against an open one, otherwise the newer one. Returns the number of entries taken over."""
        o = self.read(path); self.end_note(); n = 0
        for s, l in o["scenes"].items():
            for k, e in l.items():
                if better(e, self.d["scenes"].get(s, {}).get(k)): self.d["scenes"].setdefault(s, {})[k] = e; n += 1
        for k, e in o["texts"].items():
            if better(e, self.d["texts"].get(k)): self.d["texts"][k] = e; n += 1
        have = {tuple(x) for x in self.d["log"]}; self.d["log"] = sorted(self.d["log"] + [x for x in o["log"] if tuple(x) not in have], key=lambda x: x[0]); self.changed = self.changed or n > 0
        if n: self.write_texts(); self.write_changelog()
        return n


# ---- the lists of Watch (characters, chapters, events) ----
FIELDS = ("name", "title", "summary", "text", "version", "no")


class Labels:
    """Texts of the pages, Japanese and official English ones. The lists of Watch are changed in place; source() still knows the text of the game at every place. The same text of the game is the same everywhere."""
    def __init__(self, lookup): self.lookup = lookup; self.places = {}; self.keep = []; self.count = {}

    def add(self, o):
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(v, str):
                    if k in FIELDS and v.strip() and (k, v) != ("version", "base"): self._place(o, k, v)
                elif k == "records":
                    for i, x in enumerate(v or []):
                        if isinstance(x, str) and x.strip(): self._place(v, i, x)
                else: self.add(v)
        elif isinstance(o, (list, tuple)):
            for x in o: self.add(x)

    def _place(self, o, k, jp):
        if (id(o), k) in self.places: return
        self.places[id(o), k] = jp; self.count[jp] = self.count.get(jp, 0) + 1; self.keep.append(o); o[k] = self.lookup(jp) or jp

    def source(self, o, k): return self.places.get((id(o), k), "")

    def refresh(self):
        for o in {id(x): x for x in self.keep}.values():
            for k in (list(o) if isinstance(o, dict) else range(len(o))):
                jp = self.places.get((id(o), k))
                if jp: o[k] = self.lookup(jp) or jp


# ---- texts of the program itself (menus, buttons, messages) ----
MENU = "menu\n"      # before the English text: a menu text never shares its translation with a text of the game
MENU_FILES = (("Pages and options", "watch_pages.py"), ("LegeClo Watch", "watch_qt.py"), ("Player", "realtime_player.py"), ("LegeClo Translate", "translate_qt.py"))
PLACES = re.compile(r"%(?:\.\d+)?[a-zA-Z%]")


def menu_texts():
    """[(part of the program, English text)]: every text T("...") of the windows, read from the program files."""
    import ast
    out = []; seen = set()
    for part, f in MENU_FILES:
        found = []
        for n in ast.walk(ast.parse((APP / f).read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "T" and n.args: found += [(c.lineno, c.col_offset, c.value) for c in ast.walk(n.args[0]) if isinstance(c, ast.Constant) and isinstance(c.value, str)]
            elif isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "SCOPES" for t in n.targets): found += [(e.lineno, e.col_offset, e.elts[0].value) for e in n.value.elts]
        for _, _, s in sorted(found):
            if s.strip() and s not in seen: seen.add(s); out.append((part, s))
    return out


def menu_fits(old, new):
    """The program fills in numbers and names at %d, %s ...: they must be the same ones in the same order."""
    return PLACES.findall(old) == PLACES.findall(new) and "%" not in PLACES.sub("", new if PLACES.search(old) else "")


def menu_own(lookup):
    """{English text: changed text} for ui_lang.set_own. lookup(key) -> text or ""."""
    out = {}
    for _, s in menu_texts():
        t = lookup(MENU + s)
        if t and t not in (s, MENU + s) and menu_fits(s, t): out[s] = t
    return out


DEFAULTS = {"output": "Output", "suggestions": "Suggestions"}


def chosen_folder(cfg, key):
    """Folder chosen in LegeClo Translate. A folder that is gone, or the standard folder of another (older) LegeClo, does not count: then it is the one of this LegeClo."""
    import paths
    own = paths.INSTALL / "Translate" / DEFAULTS[key]; v = cfg.value(key, "") if cfg is not None else ""
    if not v: return own
    p = Path(v); return own if not p.is_dir() or (p.name == DEFAULTS[key] and p.parent.name == "Translate") else p


def originals_folders(cfg):
    """Folders with Japanese scripts, for the scenes whose script in the game folder is English: the chosen one, Translate/Originals, and Skripte_JP in or next to the folder of LegeClo. Only those that exist."""
    import paths
    v = cfg.value("originals", "") if cfg is not None else ""
    return [p for p in ([Path(v)] if v else []) + [paths.INSTALL / "Translate" / "Originals", paths.INSTALL / "Skripte_JP", paths.INSTALL.parent / "Skripte_JP"] if p.is_dir()]


def original_pages(folders, data):
    """Japanese texts for the official English texts of the pages: {(id of the dict or list, key): Japanese text}, from page_texts.json (watch_texts.originals) in one of the folders. data = the three lists of Watch."""
    d = None
    for f in folders:
        try: d = json.loads((Path(f) / "page_texts.json").read_text(encoding="utf-8")); break
        except (OSError, ValueError): continue
    out = {}
    if not isinstance(d, dict): return out
    def put(o, k, t):
        if t and japanese(t): out[id(o), k] = t
    main, theater, reprint = data
    for c in main:
        j = d.get("characters", {}).get(c["base"].lower())
        if not j: continue
        put(c, "name", j["name"])
        for e in c["episodes"]: put(e, "title", j["episodes"].get(e["adv"].lower(), ""))
        if len(j["records"]) == len(c["records"]):
            for i, t in enumerate(j["records"]): put(c["records"], i, t)
        for v in c["voices"]:
            for q in v["parts"]:
                n = j["voices"].get(q["cue"].lower())
                if n: put(v, "name", n[0]); put(q, "text", n[1])
    for key, lists in (("chapters", theater), ("events", reprint)):
        for l in lists.values():
            for e in l:
                j = d.get(key, {}).get(e["quest" if key == "chapters" else "id"])
                for k, t in (j or {}).items(): put(e, k, t)
    return out


def original_script(folders, name):
    """The Japanese script (bytes) of a scene: <name>.evsc or the file of a Japanese game folder (<name>.evsc.bytes), in one of the folders or in adv/scenario below it. None = not there or not Japanese."""
    for d in [x for f in folders for x in (Path(f), Path(f) / "adv" / "scenario")]:
        for f in (d / (name + ".evsc"), d / (name + ".evsc.bytes")):
            if not f.is_file(): continue
            b = f.read_bytes()
            if f.suffix == ".bytes":
                from adv_text_english import text_von_buendel
                _, o, _, b = text_von_buendel(f)
                if o is None: continue
            if any(japanese(l["text"]) for l in lines_of(b)): return b
    return None


def output_folder():
    """Output folder of LegeClo Translate (Watch plays the finished scenes from there)."""
    try: from PySide6.QtCore import QSettings
    except ImportError: return chosen_folder(None, "output")
    return chosen_folder(QSettings("LegeClo", "Translate"), "output")


class Approved:
    """All save files (*.json) of the folder Translate/Approved together. Only ticked entries count; for the same line the newest one. A file that cannot be read is noted and left out."""
    def __init__(self, folder, log=print):
        self.scenes = {}; self.texts = {}; self.files = []
        for p in sorted(Path(folder).glob("*.json")):
            try:
                d = Store.read(p); new = [(self.scenes.setdefault(s.lower(), {}), l) for s, l in d["scenes"].items()] + [(self.texts, d["texts"])]
                for have, entries in new:
                    for k, e in entries.items():
                        if e.get("ok") and e["en"].strip() and better(e, have.get(k)): have[k] = e
                self.files.append(p.name)
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as ex: log("Approved translation %s cannot be used: %s" % (p.name, ex))

    def text(self, jp): return self.texts.get(check(jp), {}).get("en", "")

    def last_change(self, name): return max([e.get("t") or "" for e in self.scenes.get(name.lower(), {}).values()], default="")

    def why_not(self, name, original):
        """Why there is no approved scene, for the log; "" if nobody has translated it."""
        have = self.scenes.get(name.lower())
        if not have: return ""
        l = [x for x in lines_of(original) if japanese(x["text"])]; n = sum(1 for x in l if have.get(x["key"], {}).get("src") == check(x["text"]))
        if n < len(l): return "the approved translation fits %d of %d Japanese lines of this script" % (n, len(l))
        names = sorted({x["name"] for x in lines_of(original) if x["kind"] == "line" and japanese(x["name"]) and not self.text(x["name"])}); return "the approved translation has no English text for %d names of speakers" % len(names) if names else ""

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


def same_commands(a, b):
    """Both scripts have the same commands; only their texts may differ."""
    f = lambda x: [(op, [(t, v if t != 3 else None) for t, v in q]) for op, q in evsc._records(x)[2]]; return f(a) == f(b)


def imported_texts(folder):
    try: d = json.loads((Path(folder) / IMPORTED).read_text(encoding="utf-8")); return d if isinstance(d, dict) else {}
    except (OSError, ValueError): return {}


def finished_texts(folder=None, approved_folder=None):
    """Japanese text -> English text ('' = none): texts.json of the output folder first, then the imported texts, then the approved translations."""
    try: d = json.loads((Path(folder or output_folder()) / "texts.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): d = {}
    a = approved(approved_folder); i = imported_texts(folder or output_folder()); return lambda jp: d.get(check(jp), "") or i.get(check(jp), "") or a.text(jp)


def version(output, scene, data):
    """Entry of a finished scene in Scenes.json: dict(sha, by, t, id), None without one or when the file was changed since then."""
    try: v = json.loads((Path(output) / VERSIONS).read_text(encoding="utf-8")).get(scene.lower())
    except (OSError, ValueError, AttributeError): return None
    return v if isinstance(v, dict) and v.get("sha") == sha(data) else None


def finished_scene(name, original, folder=None, approved_folder=None, log=None):
    """Finished translation of a scene for Watch, or None (log is told why, if there is a translation that cannot be used): the own output folder first, then the approved translations. The own one only counts when it has the same commands as the script of the game folder."""
    p = Path(folder or output_folder()) / "adv" / "scenario" / (name + ".evsc")
    if p.is_file():
        d = p.read_bytes()
        try: fits = same_commands(d, original)
        except Exception: fits = False      # noqa: BLE001  (damaged file)
        if fits:
            newer = approved(approved_folder); new = newer.scene(name, original) if (v := version(p.parents[2], name, d)) and not v["id"] and v["t"] and newer.last_change(name) > v["t"] else None      # imported once, approved translation changed since then
            if new and log: log("%s: the approved translation is newer than the imported scene and is used" % name)
            return new or d
        if log: log("%s: the finished translation %s is damaged or belongs to another version of the script and is not used" % (name, p))
    a = approved(approved_folder); d = a.scene(name, original); why = "" if d or not log else a.why_not(name, original)
    if why: log("%s: shown as in the game, %s" % (name, why))
    return d
