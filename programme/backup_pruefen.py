#!/usr/bin/env python3
"""Backup_Pruefen (NUR LESEN - loescht/verschiebt/aendert nichts): Ist der Inhalt von Sicherung_adv_* heute anderswo vorhanden?
resource\\adv\\** der Sicherung: MD5 jeder Datei gegen die JP-fileInfo (JP-Ordner, Quelle auf dem PC) und die Global-fileInfo (Handy) -
   'JP'      = der JP-Ordner hat genau diese Datei  -> jederzeit wiederherstellbar
   'GLOBAL'  = nur die Global-Fassung (Handy/BlueStacks/Import noetig, um sie wieder zu bekommen)
   'EINZIG'  = in keiner Liste, auch nicht identisch in resource -> nur hier vorhanden (geht beim Loeschen verloren)
Export\\** der Sicherung (Bild/Text/Video, abgeleitete Daten): gleicher Pfad im heutigen Export vorhanden? gleiche Groesse?
Bericht: Berichte\\Backup_Pruefung.txt (mit Liste der EINZIGEN Dateien)
Aufruf : backup_pruefen.py [--sicherung <Ordner>] [--jp <JP-Stammordner>] [--schnell (statt MD5 nur Groesse gegen die Listen)] [--ohne-export]"""
__version__ = "0.1.0"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import argparse, hashlib, json, os, sys, time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parent
HERE = APP.parent
ROOT = HERE.parent
JP_STANDARD = r"D:\Download\legeclox_cl\legeclox_cl\legeclox_cl_Data"


def log(s):
    print(f"[{datetime.now():%H:%M:%S}] {s}", flush=True)


def lade_liste(p):
    return {x["Name"]: x for x in json.loads(Path(p).read_text(encoding="utf-8-sig"))["List"]}


def md5_von(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def gb(b):
    return f"{b / 1e9:.2f} GB" if b >= 1e8 else f"{b / 1e6:.1f} MB"


def dateien(basis):
    for dp, dn, fn in os.walk(basis):
        for f in fn:
            p = Path(dp) / f
            try: yield p, p.stat().st_size
            except OSError: pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sicherung"); ap.add_argument("--jp"); ap.add_argument("--schnell", action="store_true"); ap.add_argument("--ohne-export", action="store_true")
    a = ap.parse_args()
    cfg = {}
    try: cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    except Exception: pass
    sich = Path(a.sicherung) if a.sicherung else (sorted(p for p in ROOT.glob("Sicherung_adv_*") if p.is_dir()) or [None])[-1]
    if sich is None: sys.exit("Keine Sicherung_adv_* gefunden.")
    jp_root = Path(a.jp or cfg.get("jp_root") or JP_STANDARD)
    res = Path(cfg.get("resource", "")); exp = Path(cfg.get("export", ROOT / "Export"))
    handy_fi = next((p for p in (HERE / "Daten" / "Handy_Text" / "fileInfo_Handy", HERE / "Handy_Text" / "fileInfo_Handy") if p.is_file()), None)
    if not (jp_root / "resource" / "fileInfo").is_file(): sys.exit(f"JP-fileInfo nicht gefunden: {jp_root}")
    JPL = lade_liste(jp_root / "resource" / "fileInfo")
    GLL = lade_liste(handy_fi) if handy_fi else {}
    log(f"Sicherung: {sich}\nJP-Liste {len(JPL)}, Global-Liste {len(GLL)}")
    L = []; W = L.append
    W(f"Backup_Pruefen {__version__}  {datetime.now():%Y-%m-%d %H:%M:%S}  (NUR LESEN, {'nur Groesse' if a.schnell else 'MD5'})\nSicherung: {sich}\n")

    # --- resource\adv der Sicherung
    rb = sich / "resource"
    dat = list(dateien(rb)) if rb.is_dir() else []
    log(f"resource der Sicherung: {len(dat)} Dateien ({gb(sum(s for _, s in dat))})")
    klass = Counter(); gross = Counter(); einzig = []
    heute = {}
    def job(x):
        p, s = x
        rel = p.relative_to(rb).as_posix()
        j, g = JPL.get(rel), GLL.get(rel)
        if a.schnell:
            if j and j["Size"] == s: return rel, s, "JP"
            if g and g["Size"] == s: return rel, s, "GLOBAL"
        else:
            h = None
            if (j and j["Size"] == s) or (g and g["Size"] == s): h = md5_von(p)
            if h:
                if j and h == j["Hash"].lower(): return rel, s, "JP"
                if g and h == g["Hash"].lower(): return rel, s, "GLOBAL"
        # keine Liste passt: ist sie heute in resource identisch vorhanden?
        lp = res / rel
        try:
            if lp.is_file() and lp.stat().st_size == s and (a.schnell or md5_von(lp) == md5_von(p)): return rel, s, "HEUTE_GLEICH"
        except OSError: pass
        return rel, s, "EINZIG"
    t0 = time.time(); done = 0
    with ThreadPoolExecutor(max_workers=4) as ex:
        for rel, s, k in ex.map(job, dat):
            klass[k] += 1; gross[k] += s; done += 1
            if k == "EINZIG": einzig.append((rel, s))
            if done % 1000 == 0:
                el = time.time() - t0; log(f"  {done}/{len(dat)}  ({el:.0f} s, Rest ca. {el / done * (len(dat) - done):.0f} s)")
    W("=== resource\\adv der Sicherung ===")
    for k, t in (("JP", "JP-Ordner hat genau diese Datei (wiederherstellbar)"), ("GLOBAL", "nur Global-Fassung (Handy noetig)"), ("HEUTE_GLEICH", "in keiner Liste, aber heute identisch in resource"), ("EINZIG", "NUR in der Sicherung (geht beim Loeschen verloren)")):
        W(f"  {k:13s} {klass[k]:>7} Dateien  {gb(gross[k]):>10}  {t}")
    if einzig:
        W("\n  --- EINZIG (nur hier vorhanden) ---")
        for rel, s in sorted(einzig)[:400]: W(f"    {rel}  ({s} B)")
        if len(einzig) > 400: W(f"    ... und {len(einzig) - 400} weitere")

    # --- Export der Sicherung
    if not a.ohne_export and (sich / "Export").is_dir():
        eb = sich / "Export"; ed = list(dateien(eb)); log(f"Export der Sicherung: {len(ed)} Dateien ({gb(sum(s for _, s in ed))})")
        W("\n=== Export der Sicherung (abgeleitete Daten: Bild/Text/Video) ===")
        st = defaultdict(Counter); sg = defaultdict(Counter); fehlt = []
        for p, s in ed:
            rel = p.relative_to(eb); top = rel.parts[0]
            hp = exp / rel
            try: hs = hp.stat().st_size if hp.is_file() else None
            except OSError: hs = None
            k = "fehlt heute" if hs is None else ("gleiche Groesse" if hs == s else "andere Groesse")
            st[top][k] += 1; sg[top][k] += s
            if hs is None: fehlt.append((rel.as_posix(), s))
        for top in sorted(st):
            W(f"  {top}: " + "; ".join(f"{k} {v} ({gb(sg[top][k])})" for k, v in st[top].items()))
        if fehlt:
            W(f"\n  --- im heutigen Export FEHLEND ({len(fehlt)}, erste 300) ---")
            for r, s in sorted(fehlt)[:300]: W(f"    {r}  ({s} B)")
    W("\nHinweis: nichts wurde geloescht. EINZIG = nur in der Sicherung; 'andere Groesse' im Export ist nach dem Ersetzen durch JP-Fassungen zu erwarten.")
    out = HERE / "Berichte"; out.mkdir(exist_ok=True)
    (out / "Backup_Pruefung.txt").write_text("\n".join(L) + "\n", encoding="utf-8")
    log(f"Fertig: {out / 'Backup_Pruefung.txt'}")


if __name__ == "__main__":
    main()
