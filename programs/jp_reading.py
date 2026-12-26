#!/usr/bin/env python3
"""Furigana (small hiragana above the kanji) for the Japanese text in LegeClo Translate, without internet.
Where a reading comes from, best source first: 1. the script of the game itself (<ruby=reading>kanji</ruby>), 2. Janome, which chooses the reading from the whole sentence (Apache License 2.0),
3. the dictionary (jp_words). A reading is "sure" if the game gives it or Janome and the dictionary agree; all others are drawn as uncertain. Without Janome only the dictionary is used."""
__version__ = "0.1.0"
import re
import threading

_TAG = re.compile(r"<ruby=([^>]*)>(.*?)</ruby>|</?(?:ruby|size|color)[^>]*>", re.S)
# Words with two everyday readings that the sentence often does not decide; the analysis always takes the same one.
OPEN = frozenset("方 上手 下手 人気 一日 明日 家 後 他 中 間 空 辛い 開く 入る 主 角 下 上 市場 大事 大人気 一時 何時 何人 側 傍 描く 抱く 止める 汚れ 行う 目下 生物 仮名 寒気 色紙 最中 十分 分 歩 一行 工夫 見物 心中 避ける 臭い 潜る 怒る 摩る 退く 解く 剥く 梳く".split())

_NUMBERS = "一二三四五六七八九十百千"


def is_kanji(c): return "\u4e00" <= c <= "\u9fff" or "\u3400" <= c <= "\u4dbf" or "\uf900" <= c <= "\ufaff" or c in "々〆ヶ"
def hira(s): return "".join(chr(ord(c) - 96) if "ァ" <= c <= "ヶ" else c for c in s)


def split_ruby(s):
    """The text without tags, and the readings that stand in the script: [(start, length, reading)]. Dots (<ruby=・>) are emphasis and no reading."""
    out = []; found = []; n = at = 0
    for m in _TAG.finditer(s):
        a = s[at:m.start()]; out.append(a); n += len(a); at = m.end()
        if m.group(2) is None: continue
        w = m.group(2); r = m.group(1).strip()
        if w and r and any(is_kanji(c) for c in w) and re.search("[ぁ-んァ-ヶ]", r): found.append((n, len(w), r))
        out.append(w); n += len(w)
    out.append(s[at:]); return "".join(out), found


def align(word, reading):
    """Reading for the kanji only: 食べ物 + たべもの -> [(0, 1, た), (2, 1, もの)]. None if the kana of the word do not fit the reading."""
    parts = [m for m in re.finditer("([\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff々〆ヶ]+)|([^\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff々〆ヶ]+)", word)]
    m = re.fullmatch("".join("(.+?)" if p.group(1) else re.escape(hira(p.group())) for p in parts), hira(reading))
    if not m: return None
    return [(p.start(), len(p.group()), r) for p, r in zip([p for p in parts if p.group(1)], m.groups())]


class Reader:
    def __init__(self, words):
        """words = jp_words.Words or None."""
        self.words = words; self.tok = None; self.why = ""; self._done = {}
        try:
            from janome.tokenizer import Tokenizer
            self.tok = Tokenizer()
        except Exception as ex: self.why = "%s: %s" % (type(ex).__name__, ex)      # noqa: BLE001  (not installed or damaged: dictionary only)

    def _known(self, word):
        """Readings of a word in its base form, the usual one first."""
        if self.words is None: return []
        out = []
        for n in self.words.words.get(word, ()):
            e = self.words.entries[n]
            if word in e[0]: out += [r for r in e[1] if r not in out]
        return out

    def _compound(self, text, i, ends):
        """A word of the dictionary written in kanji only that the analysis has cut in pieces (一人, 二十歳): (length, readings) or None."""
        e = i
        while e < len(text) and is_kanji(text[e]): e += 1
        for j in range(e, i + 1, -1):
            if j in ends:
                r = self._known(text[i:j])
                if r: return j - i, r
        return None

    def _sentence(self, text):
        toks = []; at = 0
        for x in self.tok.tokenize(text):
            i = text.find(x.surface, at)
            if i < 0: continue
            toks.append((i, x)); at = i + len(x.surface)
        ends = {i + len(x.surface) for i, x in toks}; out = []; skip = 0
        for i, x in toks:
            w = x.surface
            if i < skip or not any(is_kanji(c) for c in w): continue
            c = self._compound(text, i, ends)
            if c and c[0] > len(w):
                n, known = c; got = hira("".join(y.reading if y.reading != "*" else "" for k, y in toks if i <= k < i + n))
                out.append((i, n, got if got in known[1:] and not text[i] in _NUMBERS else known[0], text[i:i + n] not in OPEN and (len(known) == 1 or got in known or text[i] in _NUMBERS))); skip = i + n; continue
            if x.reading == "*": out += self._dictionary(text, i, i + len(w)); continue
            a = align(w, x.reading)
            if a is None: out.append((i, len(w), hira(x.reading), False)); continue
            base = x.base_form if x.base_form != "*" else w; known = self._known(base); r = hira(x.reading); s = False
            if base in OPEN: s = False
            elif w == base: s = r in [hira(k) for k in known]
            else:
                for k in known:
                    b = align(base, k)
                    if b and [q[2] for q in b][:len(a)] == [q[2] for q in a][:len(b)]: s = True; break
                if base in ("来る", "くる") or base.endswith("来る") or base == "する": s = True      # irregular: the kanji itself changes its reading (き, く, こ)
            out += [(i + p, n, q, s) for p, n, q in a]
        return out

    def _dictionary(self, text, i, end):
        """Longest word of the dictionary from the left to the right; sure only with a single possible reading."""
        out = []
        while self.words is not None and i < end:
            if not is_kanji(text[i]): i += 1; continue
            n, found, _ = self.words.at(text, i)
            if n > 1 and not is_kanji(text[i + n - 1]) and not found[0][1]:      # 今日は (hello) in the middle of a sentence is 今日 + は
                k = n
                while k > 1 and not is_kanji(text[i + k - 1]): k -= 1
                r = self.words.exact(text[i:i + k]); f = [e for e in r if text[i:i + k] in e[0][0]]
                if f and text[i + k:i + n] in ("は", "の", "で", "に", "が", "を", "と", "も"): n, found = k, f
            if not n: i += 1; continue
            e, forms = found[0]; w = text[i:i + n]; base = next((b for b in e[0] if b[0] == w[0]), e[0][0] if e[0] else w); a = align(base, e[1][0]); one = len(found) == 1 and len(e[1]) == 1 and base not in OPEN and (w == base or base[0] != "来")
            for p, m, q in a or []:
                if w[p:p + m] == base[p:p + m]: out.append((i + p, m, q, one))
            i += n
        return out

    def read(self, text, fixed=()):
        """[(start, length, reading, sure)] for one row of text; fixed = readings of the script."""
        key = (text, tuple(fixed))
        if key in self._done: return self._done[key]
        try: r = self._sentence(text) if self.tok is not None else self._dictionary(text, 0, len(text))
        except Exception as ex: self.why = "%s: %s" % (type(ex).__name__, ex); r = []      # noqa: BLE001  (a reading is only a help)
        r = [q for q in r if not any(q[0] < a + n and a < q[0] + q[1] for a, n, _ in fixed)] + [(a, n, x, True) for a, n, x in fixed]
        if len(self._done) > 2000: self._done.clear()
        self._done[key] = r = sorted(q for q in r if q[2] and q[2] != text[q[0]:q[0] + q[1]]); return r


_reader = []; _lock = threading.Lock()


def load(words):
    """The reader, made once (a few seconds: call it in the background)."""
    with _lock:
        if not _reader: _reader.append(Reader(words))
        return _reader[0]


def ready(): return _reader[0] if _reader else None
