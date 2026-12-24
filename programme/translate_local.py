#!/usr/bin/env python3
"""LegeClo Translate - suggestions from a language model that runs on the user's own computer.

A program such as Ollama (port 11434) or LM Studio (port 1234) offers the model at an address of this computer (the usual "chat completions" interface). Only addresses of this computer are accepted: no text leaves it.
Every line that has neither a suggestion nor an entry of the translator is sent with its speaker, the lines before it and the terms of the glossary. An answer is checked before it becomes a suggestion; a line without a usable
answer stays empty. The results are files like the other suggestions, in a folder outside the program (Documents/LegeClo Translate/Local suggestions), so they are still there after an update."""
__version__ = "0.1.0"
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import translate_store as store

SERVERS = (("Ollama", "http://127.0.0.1:11434"), ("LM Studio", "http://127.0.0.1:1234"))
BEFORE = 10      # lines before the present one that the model sees
LONGEST = 420    # letters; the text box of the game does not hold more
GAME_LETTERS = {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2026": "...", "\u2013": "\u2014", "\u2015": "\u2014", "\uff5e": "~", "\u301c": "~", "\u00a0": " ", "\u266a\ufe0e": "\u266a"}
_OPEN = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # never through a proxy

RULES = """You translate a Japanese fantasy game into natural English, one line at a time.
Answer with the English translation of the last line only: no quotation marks around it, no name of the speaker, no notes, no Japanese, no line breaks.
- Translate everything the line says and add nothing.
- %s stands for the name of the player. Keep it exactly like this wherever the line has it, and do not use it elsewhere.
- No honorifics such as -san or -kun. The player is a man. A line without a speaker is narration or a thought of the player.
- An interrupted sentence ends with \u2014, a pause is written as ...
- Keep the way of speaking of a character the same as in the lines before.""" % store.PLAYER


def own_address(url):
    """The address without a slash at the end; ValueError if it is not one of this computer."""
    u = urllib.parse.urlparse(url if "://" in url else "http://" + url)
    if u.scheme != "http" or u.hostname not in ("127.0.0.1", "localhost", "::1"): raise ValueError("only an address of this computer is allowed: %s" % url)
    return "http://%s" % u.netloc


def _ask(url, path, data=None, timeout=5):
    r = urllib.request.Request(own_address(url) + path, data=json.dumps(data).encode() if data is not None else None, headers={"Content-Type": "application/json"})
    with _OPEN.open(r, timeout=timeout) as f: return json.loads(f.read().decode("utf-8"))


def find(extra=""):
    """[(name of the program, address, [models])] of everything that answers on this computer."""
    out = []
    for n, u in ((("Own address", extra),) if extra else ()) + SERVERS:
        try: m = [x["id"] for x in _ask(u, "/v1/models", timeout=2).get("data") or []]
        except (OSError, ValueError, KeyError, TypeError): continue
        if u not in [x[1] for x in out]: out.append((n, u, m))
    return out


def glossary(path):
    """[(Japanese words, English)] of Glossary.md: the first two columns of its table."""
    out = []
    try: rows = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError: return out
    for r in rows:
        c = [x.strip() for x in r.strip().strip("|").split("|")]
        if r.startswith("|") and len(c) >= 2 and store.japanese(c[0]):
            for a, b in zip(*(lambda x, y: (x, y if len(y) == len(x) else [c[1]] * len(x)))([re.sub(r"\(.*?\)", "", x).strip() for x in c[0].split(" / ")], c[1].split(" / "))): out.append((a, b.strip()))
    return [x for x in out if store.japanese(x[0])]


def clean(answer, speaker=""):
    """The bare line: without thoughts of the model, quotation marks around it, name of the speaker, line breaks and letters the game does not have."""
    s = re.sub(r"(?s)<think>.*?</think>", "", answer or ""); s = re.sub(r"(?s)^.*</think>", "", s).strip()
    for a, b in GAME_LETTERS.items(): s = s.replace(a, b)
    s = re.sub(r"\s*\n\s*", " ", s).strip()
    if speaker and s.lower().startswith(speaker.lower() + ":"): s = s[len(speaker) + 1:].strip()
    if len(s) > 1 and s[0] == s[-1] == '"' and '"' not in s[1:-1]: s = s[1:-1].strip()
    return s


def fault(jp, en):
    """Why an answer cannot be used, or ''."""
    if not en: return "empty"
    if store.japanese(en): return "it still contains Japanese"
    if jp.count(store.PLAYER) != en.count(store.PLAYER): return "it must contain %s exactly %d times" % (store.PLAYER, jp.count(store.PLAYER))
    if re.sub(re.escape(store.PLAYER), "", en).count("<"): return "it contains unknown marks"
    if len(en) > LONGEST or len(en) > 60 + 6 * len(jp): return "it is too long"
    return ""


class Worker(threading.Thread):
    """Translates scenes in the background. report(done, all, scene, message) is called from this thread; stop() ends it after the present line. Every scene is saved, also half finished ones: the next start goes on there."""
    def __init__(self, url, model, scenes, read, st, folder, terms=(), report=lambda *a: None, timeout=300):
        super().__init__(daemon=True); self.url = own_address(url); self.model = model; self.scenes = list(scenes); self.read = read; self.st = st; self.folder = Path(folder); self.terms = list(terms); self.report = report; self.timeout = timeout
        self._stop_wish = threading.Event(); self.new = 0; self.empty = 0; self.error = ""

    def stop(self): self._stop_wish.set()

    def messages(self, jp, speaker, before, wrong=""):
        near = "[\u4e00-\u9fff]"; t = ["%s = %s" % x for x in self.terms if (re.search("(?<!%s)%s(?!%s)" % (near, x[0], near), jp) if len(x[0]) == 1 else x[0] in jp)]; parts = []      # a single character only as a word of its own
        if t: parts.append("Terms:\n" + "\n".join(t))
        if before: parts.append("Lines before:\n" + "\n".join("%s: %s\n-> %s" % x if x[2] else "%s: %s" % x[:2] for x in before))
        parts.append("Last line (speaker: %s):\n%s" % (speaker or "none, narration", jp))
        if wrong: parts.append("Your last answer could not be used, because %s. Answer again." % wrong)
        return [dict(role="system", content=RULES), dict(role="user", content="\n\n".join(parts))]

    def line(self, jp, speaker, before):
        """English text of a line, '' if there is no usable answer after two tries."""
        why = ""
        for n in range(2):
            a = _ask(self.url, "/v1/chat/completions", dict(model=self.model, messages=self.messages(jp, speaker, before, why), temperature=0.2 + 0.3 * n, max_tokens=4000, reasoning_effort="none", stream=False), self.timeout)
            en = clean(a["choices"][0]["message"].get("content"), speaker); why = fault(jp, en)
            if not why: return en
        return ""

    def open_lines(self, scene, lines): return [l for l in lines if store.japanese(l["text"]) and not self.st.line(scene, l)[0]]

    def scene(self, name):
        lines = store.lines_of(self.read(name)); todo = {l["key"] for l in self.open_lines(name, lines)}
        if not todo: return
        p = self.folder / (name.lower() + ".json")
        try: have = json.loads(p.read_text(encoding="utf-8"))["lines"]
        except (OSError, ValueError, KeyError): have = {}
        before = []; saved = time.time(); n = 0
        try:
            for l in lines:
                who = self.st.text(l["name"])[0] or ("" if store.japanese(l["name"]) else l["name"]); jp = re.sub(r"<ruby=[^>]*>(.*?)</ruby>", r"\1", l["text"]).replace("$n", ""); en = self.st.line(name, l)[0]
                if l["key"] in todo and not self._stop_wish.is_set():
                    en = self.line(jp, who.replace(store.PLAYER, "the player"), before[-BEFORE:]); n += 1
                    if en: have[l["key"]] = [store.check(l["text"]), en]; self.new += 1
                    else: self.empty += 1
                    self.report(n, len(todo), name, "")
                    if time.time() - saved > 60: self.save(p, name, have); saved = time.time()
                before.append((who or "narration", jp, en))
                if self._stop_wish.is_set(): break
        finally: self.save(p, name, have)

    def save(self, p, name, have):
        if have: store.write(p, json.dumps({"scene": name, "lines": have}, ensure_ascii=False, indent=0)); self.st.sug.forget(name)

    def run(self):
        for s in self.scenes:
            if self._stop_wish.is_set(): break
            try: self.scene(s)
            except (urllib.error.URLError, TimeoutError, ConnectionError) as ex: self.error = "the model does not answer: %s" % ex; break
            except Exception as ex: self.report(0, 0, s, "%s: %s: %s" % (s, type(ex).__name__, ex))      # noqa: BLE001 - one unreadable scene does not end the rest
        self.report(-1, 0, "", self.error)
