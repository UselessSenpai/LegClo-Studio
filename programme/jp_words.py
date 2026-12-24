#!/usr/bin/env python3
"""Reading and meaning of Japanese words, without internet (LegeClo Translate: move the mouse over the Japanese text).
jp_words.json.gz holds the words and kanji that occur in the game's Japanese texts. Source: JMdict and KANJIDIC2 of the Electronic Dictionary Research and Development Group (EDRDG, www.edrdg.org), licence CC BY-SA 4.0;
the file is an extract of them and stands under the same licence. Made by jp_words_build.py."""
__version__ = "0.1.0"
import gzip
import json
from pathlib import Path

FILE = Path(__file__).resolve().parent / "jp_words.json.gz"
LONGEST = 16
_ROWS = {"う": "わいえおっ", "つ": "たちてとっ", "る": "らりれろっ", "く": "かきけこい", "ぐ": "がぎげごい", "す": "さしせそし", "ぬ": "なにねのん", "む": "まみめもん", "ぶ": "ばびべぼん"}


def _rules():
    """(ending, ending of the base form, kind of the ending that must have been there, kinds of the base form, name). Kinds: 1 = ichidan verb, 5 = godan verb, i = adjective, s = suru, k = kuru, '' = finished word."""
    r = []; add = lambda a, b, have, base, name: r.append((a, b, have, base, name))
    te = [("", "", "te form"), ("いる", "1", "progressive"), ("る", "1", "progressive"), ("しまう", "5", "completely"), ("おく", "5", "in advance")]
    for base, kind in [(k, "5") for k in _ROWS] + [("る", "1"), ("する", "s"), ("くる", "k"), ("来る", "k")]:
        if kind == "5": a, i, e, o, t = _ROWS[base]; d = "だ" if base in "ぐぬむぶ" else "た"
        elif kind == "1": a = i = t = ""; e = "れ"; o = "よ"; d = "た"
        elif kind == "s": a = i = t = "し"; e = "すれ"; o = "しよ"; d = "た"
        else: k = "来" if base == "来る" else "き"; a = "来" if k == "来" else "こ"; i = t = k; e = "来れ" if k == "来" else "くれ"; o = a + "よ"; d = "た"
        g = "で" if d == "だ" else "て"
        for x, have, name in (("ない", "i", "negative"), ("ず", "", "without"), ("ぬ", "", "negative"), ("ん", "", "negative"), ("ないで", "", "without"), ("なきゃ", "", "must")): add(("せ" if kind == "s" and x in ("ず", "ぬ", "ん") else a) + x, base, have, kind, name)
        for x, have, name in (("ます", "", "polite"), ("ました", "", "polite past"), ("ません", "", "polite negative"), ("ませんでした", "", "polite past negative"), ("ましょう", "", "polite volitional"), ("たい", "i", "want to"), ("ながら", "", "while"), ("そう", "", "looks like"), ("なさい", "", "command"), ("すぎる", "1", "too much"), ("", "", "stem")):
            if i + x: add(i + x, base, have, kind, name)
        for x, have, name in te: add(t + g + x, base, have, kind, name)
        for x, name in (("", "past"), ("ら", "if"), ("り", "such as")): add(t + d + x, base, "", kind, name)
        add(t + ("じゃ" if d == "だ" else "ちゃ") + "う", base, "5", kind, "completely"); add(t + ("ど" if d == "だ" else "と") + "く", base, "5", kind, "in advance"); add(e + "ば", base, "", kind, "if"); add(o + "う", base, "", kind, "volitional")
        if kind == "5": add(a + "れる", base, "1", kind, "passive"); add(a + "せる", base, "1", kind, "causative"); add(e + "る", base, "1", kind, "potential"); add(e, base, "", kind, "command")
        elif kind == "1": add("られる", base, "1", kind, "passive / potential"); add("させる", base, "1", kind, "causative"); add("ろ", base, "", kind, "command")
        elif kind == "s": add("される", base, "1", kind, "passive"); add("させる", base, "1", kind, "causative"); add("しろ", base, "", kind, "command")
        else: add(a + "られる", base, "1", kind, "passive / potential"); add(a + "させる", base, "1", kind, "causative"); add(a + "い", base, "", kind, "command")
    for x, have, name in (("く", "", "adverb"), ("くて", "", "te form"), ("かった", "", "past"), ("かったら", "", "if"), ("くない", "i", "negative"), ("ければ", "", "if"), ("さ", "", "noun"), ("そう", "", "looks like"), ("すぎる", "1", "too much")): add(x, "い", have, "i", name)
    for x in ("って", "った", "ったら"): add("行" + x, "行く", "", "5", {"って": "te form", "った": "past", "ったら": "if"}[x])
    return sorted(r, key=lambda x: -len(x[0]))


_RULES = _rules()


def bases(word):
    """[(possible base form, needed kinds or '', [names of the forms])], the word itself first."""
    out = [(word, "", [])]; seen = {(word, "")}; k = 0
    while k < len(out) and len(out) < 400:
        w, kind, names = out[k]; k += 1
        if len(names) >= 4: continue
        for a, b, have, base, name in _RULES:
            if w.endswith(a) and len(w) - len(a) + len(b) > 1 and (not names or have == kind) and (len(w) > len(a) or base in "sk"):
                n = (w[:len(w) - len(a)] + b, base)
                if n not in seen: seen.add(n); out.append((*n, [name] + names))
    return out


class Words:
    """words = {written form or reading: [numbers]}, entries = [[written forms, readings, kinds, meanings]], kanji = {kanji: [on readings, kun readings, meanings]}"""
    def __init__(self, file=FILE):
        d = json.loads(gzip.decompress(Path(file).read_bytes()).decode("utf-8")); self.words, self.entries, self.kanji = d["words"], d["entries"], d["kanji"]

    def exact(self, w):
        """Entries for a word as it stands in the text: [(entry, names of the forms)]."""
        out = []; seen = set()
        for b, kind, names in bases(w):
            for n in self.words.get(b, ()):
                e = self.entries[n]
                if n not in seen and (not kind or kind in e[2]): seen.add(n); out.append((e, names))
        return out

    def at(self, text, i):
        """Longest word that begins at the place i: (length, [(entry, forms)], shorter words [(word, entry)]), length 0 = none."""
        best = 0; found = []; shorter = []; end = i
        while end < len(text) and end - i < LONGEST and _letter(text[end]): end += 1
        for e in range(end, i, -1):
            r = self.exact(text[i:e])
            if not r: continue
            if not best: best, found = e - i, r
            elif len(shorter) < 2: shorter.append((text[i:e], r[0][0]))
        return best, found, shorter


def _letter(c): return "\u3040" <= c <= "\u30ff" or "\u3400" <= c <= "\u4dbf" or "\u4e00" <= c <= "\u9fff" or c in "々〆ヶ"
