#!/usr/bin/env python3
"""Makes jp_words.json.gz from the database of the Python package jamdict-data (JMdict, KANJIDIC2) with the words that occur in Japanese texts.
Call: jp_words_build.py <jamdict.db> <text file with the Japanese texts, UTF-8>. Only needed when the dictionary is to be made again."""
__version__ = "0.1.0"
import collections
import gzip
import json
import sqlite3
import sys
from pathlib import Path

import jp_words as J


def kind(p):
    p = p.lower()
    return "1" if p.startswith("ichidan verb") else "5" if p.startswith("godan verb") else "i" if p.startswith("adjective (keiyoushi)") else "s" if p.startswith("suru verb -") else "k" if p.startswith("kuru verb") else ""


def main(db, texts):
    c = sqlite3.connect(db); G = lambda q: c.execute(q).fetchall(); forms = collections.defaultdict(lambda: ([], [])); first = collections.Counter()
    for t, k in (("Kanji", 0), ("Kana", 1)):
        for i, s in G("select idseq, text from %s order by ID" % t): forms[i][k].append(s)
    for t, x in (("Kanji", "KJP"), ("Kana", "KNP")):
        for (i,) in G("select a.idseq from %s a join %s b on b.kid = a.ID" % (t, x)): first[i] += 1
    sense = collections.defaultdict(list); gloss = collections.defaultdict(list); pos = collections.defaultdict(set); usually_kana = set()
    for i, s in G("select ID, idseq from Sense order by ID"): sense[s].append(i)
    for s, t in G("select sid, text from SenseGloss where lang in ('eng', '')"): gloss[s].append(t)
    for s, t in G("select sid, text from pos"): pos[s].add(t)
    for (s,) in G("select sid from misc where text like 'word usually written using kana alone%'"): usually_kana.add(s)
    index = collections.defaultdict(list)
    for i, (a, b) in forms.items():
        for w in a: index[w].append(i)
        for w in b:
            if not a or len(w) > 1 and (len(w) > 2 or first[i] or any(s in usually_kana for s in sense[i])): index[w].append(i)
    used = set(); done = set(); text = Path(texts).read_text(encoding="utf-8"); chars = set(text)
    for row in set(text.split("\n")):
        for i in range(len(row)):
            for e in range(i + 1, min(len(row), i + J.LONGEST) + 1):
                if not J._letter(row[e - 1]): break
                w = row[i:e]
                if w in done: continue
                done.add(w)
                for b, need, _ in J.bases(w):
                    for n in index.get(b, ()):
                        if not need or any(kind(p) == need for s in sense[n] for p in pos[s]): used.add((b, n))
    entries = []; number = {}; words = collections.defaultdict(list)
    for w, n in sorted(used, key=lambda x: (x[0], -first[x[1]], x[1])):
        if n not in number:
            a, b = forms[n]; number[n] = len(entries); entries.append([a[:3], b[:2], "".join(sorted({kind(p) for s in sense[n] for p in pos[s]})), ["; ".join(gloss[s][:4]) for s in sense[n][:4] if gloss[s]]])
        words[w].append(number[n])
    kanji = {}
    for i, l in G("select ID, literal from character"):
        if l in chars:
            r = G("select r_type, value from reading r join rm_group g on r.gid = g.ID where g.cid = %d" % i); m = [v for v, x in G("select value, m_lang from meaning m join rm_group g on m.gid = g.ID where g.cid = %d" % i) if not x or x == "en"]
            kanji[l] = [[v for t, v in r if t == "ja_on"][:3], [v for t, v in r if t == "ja_kun"][:4], m[:5]]
    d = json.dumps(dict(source="JMdict and KANJIDIC2, (c) EDRDG, www.edrdg.org, CC BY-SA 4.0; extract", words=words, entries=entries, kanji=kanji), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    J.FILE.write_bytes(gzip.compress(d, 9, mtime=0)); print("%d forms, %d entries, %d kanji, %d KB" % (len(words), len(entries), len(kanji), J.FILE.stat().st_size // 1024))


if __name__ == "__main__":
    main(*sys.argv[1:3])
