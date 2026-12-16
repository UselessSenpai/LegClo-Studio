"""fileInfo des Spiels (Dateiliste des Servers) als EINZIGE Wahrheit fuer die Ablage von Dateien (resource und Export).
Gemeinsam genutzt von import_source.py, live_sync.py, game_extract.py und export_duplikate.py."""
__version__ = "1.0.0"
import json
import re
from pathlib import Path

STRIP = re.compile(r"(\.bytes|\.usm|_usm|\.acb|_acb|\.awb|_awb)+$", re.I)


def clean_stem(name: str) -> str:
    """Dateiname ohne Spiel-Endungen (.bytes/.usm/.acb ...) und ohne eine verbleibende Endung (1-5 Zeichen)."""
    n = STRIP.sub("", Path(name).name)
    m = re.search(r"\.[A-Za-z0-9]{1,5}$", n)
    if m:
        n = n[: m.start()]
    return n or "datei"


class Manifest:
    """fileInfo (Dateiliste des Spiels): Namen/Pfade relativ zu 'resource', die das Spiel wirklich kennt."""
    def __init__(self, local_root):
        self.paths, self.by_base, self.lower = set(), {}, {}
        try:
            for x in json.load(open(Path(local_root) / "fileInfo", encoding="utf-8"))["List"]:
                n = x["Name"]
                self.paths.add(n)
                self.lower[n.lower()] = n
                self.by_base.setdefault(n.rsplit("/", 1)[-1], []).append(n)
        except (OSError, ValueError, KeyError):
            pass

    def __bool__(self):
        return bool(self.paths)

    def known(self, rel_posix):
        """Pfad laut fileInfo (Gross-/Kleinschreibung egal) oder None."""
        return self.lower.get(rel_posix.lower())

    def place(self, rel_posix):
        """Richtiger Pfad laut fileInfo oder None. Steht der Pfad drin: er selbst. Sonst gleicher Dateiname: gibt es ihn in der fileInfo nur EINMAL, ist das der Pfad;
        sonst gewinnt der Pfad mit den meisten gleichen Endkomponenten (eindeutig und mindestens 2, d. h. Ordner + Datei)."""
        k = self.known(rel_posix)
        if k:
            return k
        base = rel_posix.rsplit("/", 1)[-1]
        cands = self.by_base.get(base, [])
        if not cands:
            for q in self.by_base:                       # Dateiname nur in anderer Schreibweise
                if q.lower() == base.lower():
                    cands = self.by_base[q]; break
        if not cands:
            return None
        if len(cands) == 1:
            return cands[0]
        a = rel_posix.lower().split("/")[::-1]

        def score(c):
            b = c.lower().split("/")[::-1]
            n = 0
            for x, y in zip(a, b):
                if x != y:
                    break
                n += 1
            return n
        best = max(score(c) for c in cands)
        top = [c for c in cands if score(c) == best]
        return top[0] if len(top) == 1 and best >= 2 else None

    def export_dirs(self):
        """Alle Ordnerketten (klein, Tupel), in denen game_extract Ausgabedateien einer fileInfo-Datei ablegt:
        Ordner der Datei, oder dort ein Unterordner mit dem Namen ohne Endung (Unity-Buendel mit mehreren Objekten), bei Sound auch '_unkonvertiert'.
        Rueckgabe: {Kette: Menge der Dateinamen-Staemme (klein) die dort erwartet werden, oder None = Name nicht pruefbar}."""
        V = {}
        for n in self.paths:
            parts = n.lower().split("/")
            d = tuple(parts[:-1]); st = clean_stem(parts[-1]).lower()
            V.setdefault(d, set()); V[d].add(st) if V[d] is not None else None
            V[d + (st,)] = None
            if parts[0] == "sound":
                V[d + ("_unkonvertiert",)] = None
        return V


def stem_match(fname, stems):
    """Gehoert die Ausgabedatei zu einem Stamm der fileInfo? name == stamm oder stamm + '.x' / '_x' (Ausgabe: stamm.png, stamm_3.png, stamm_12s.wav, stamm.skel ...)."""
    s = fname.lower()
    while True:
        if s in stems:
            return True
        i = max(s.rfind("."), s.rfind("_"))
        if i <= 0:
            return False
        s = s[:i]


def effective_rel(mf, rel_posix):
    """Wo gehoert die Datei hin? -> (Pfad, Status): 'ok' (steht in der fileInfo), 'umgelegt' (anderer Ort laut fileInfo), 'unbekannt' (fileInfo kennt sie nicht)."""
    k = mf.known(rel_posix)
    if k:
        return k, "ok"
    t = mf.place(rel_posix)
    if t:
        return t, "umgelegt"
    return rel_posix, "unbekannt"
