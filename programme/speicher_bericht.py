#!/usr/bin/env python3
"""Speicher_Bericht (NUR LESEN - loescht, verschiebt und aendert nichts).
Misst die Groesse aller Ordner/Dateien im Projektordner (neben dem Studio-Ordner) und prueft fuer die Backups, ob ihr Inhalt inzwischen anderswo vollstaendig vorhanden ist:
  * Sicherung_adv_*            : jedes alte englische Skript (Export\\Text\\adv\\scenario) hat im aktuellen Export\\Text ein englisches Gegenstueck?
  * Sicherung_Text_Chinesisch_*: Sprache der gesicherten Skripte (chinesische/japanische/englische) und ob das aktuelle Skript in resource englisch ist
  * Sicherung_Export_Text_*    : Anzahl Dateien, Vergleich mit dem aktuellen Export\\Text
  * Skripte_JP                 : wird es noch von Programmen gelesen?
  * Engine_Test\\sicherung      : Groesse
Fuer jeden Ordner im Projektordner steht dabei, welche Programme ihn nennen (Text-Suche in programme\\*.py, nicht vollstaendig: Ordner koennen auch ueber Einstellungen gelesen werden).
Bericht: Berichte\\Speicher_Bericht.txt
Aufruf : speicher_bericht.py [--ohne-export]   (--ohne-export: Export-Ordner nicht ausmessen, spart Zeit)"""
__version__ = "0.1.1"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import argparse, json, os, re, sys, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parent
HERE = APP.parent
ROOT = HERE.parent


def log(s):
    print(f"[{datetime.now():%H:%M:%S}] {s}", flush=True)


def groesse(p):
    """(Bytes, Dateien) eines Ordners oder einer Datei."""
    p = Path(p)
    try:
        if p.is_file(): return p.stat().st_size, 1
    except OSError: return 0, 0
    tot = n = 0; stack = [str(p)]
    while stack:
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        if e.is_dir(follow_symlinks=False): stack.append(e.path)
                        elif e.is_file(follow_symlinks=False): tot += e.stat().st_size; n += 1
                    except OSError: pass
        except OSError: pass
    return tot, n


def gb(b):
    return f"{b / 1e9:8.2f} GB" if b >= 1e8 else f"{b / 1e6:8.1f} MB"


def lade(p):
    import adv_text_englisch as T
    try:
        e, o, t, b = T.text_von_buendel(p)
        return T.sprache(b)[0] if o is not None else "fehler"
    except Exception: return "fehler"


def lade_text(p):
    import adv_text_englisch as T
    try: return T.sprache(Path(p).read_bytes())[0]
    except Exception: return "fehler"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--ohne-export", action="store_true")
    a = ap.parse_args()
    cfg = {}
    try: cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    except Exception: pass
    res = Path(cfg.get("resource", ""))
    exp = Path(cfg.get("export", ROOT / "Export"))
    prog = {}
    for p in APP.rglob("*.py"):
        if "old" in p.parts or "__pycache__" in p.parts: continue
        try: prog[p.name] = p.read_text(encoding="utf-8", errors="replace")
        except OSError: pass
    L = []; W = L.append
    W(f"Speicher_Bericht {__version__}  {datetime.now():%Y-%m-%d %H:%M:%S}  (NUR LESEN)\nProjektordner: {ROOT}\nStudio: {HERE}\n")

    # 1) Groessen
    eintraege = sorted(ROOT.iterdir(), key=lambda p: p.name.lower())
    todo = [p for p in eintraege if not (a.ohne_export and p == exp)]
    log(f"{len(todo)} Eintraege im Projektordner ausmessen ...")
    with ThreadPoolExecutor(max_workers=4) as ex:
        erg = dict(zip([p.name for p in todo], ex.map(groesse, todo)))
    gesamt = sum(v[0] for v in erg.values())
    W(f"=== Groesse je Eintrag im Projektordner (gesamt {gb(gesamt).strip()}) ===")
    for n, (b, c) in sorted(erg.items(), key=lambda x: -x[1][0]):
        p = ROOT / n
        wer = sorted(f for f, t in prog.items() if n.lower() in t.lower() and f != Path(__file__).name)[:6]
        W(f"  {gb(b)}  {c:>8} Dateien  {n}{'/' if p.is_dir() else ''}" + (f"   <- genannt in: {', '.join(wer)}" if wer else ""))
    if a.ohne_export: W(f"  (Export-Ordner {exp} nicht ausgemessen: --ohne-export)")

    # 2) Skripte lokal
    import adv_text_englisch as T
    sc = None
    if res.is_dir():
        for p in res.iterdir():
            if p.is_dir() and p.name.lower() == "adv":
                for q in p.iterdir():
                    if q.is_dir() and q.name.lower() == "scenario": sc = q
    sprachen = Counter(); sp_lokal = {}
    if sc:
        fs = sorted(sc.glob("*.evsc.bytes")); log(f"{len(fs)} Skripte in resource pruefen ...")
        for f in fs:
            s = lade(f); sprachen[s] += 1; sp_lokal[f.name[:-len('.evsc.bytes')].lower()] = s
    W(f"\n=== Skripte in resource: {dict(sprachen)} ===")

    ex_scen = exp / "Text" / "adv" / "scenario"
    ex_sp = {}
    if ex_scen.is_dir():
        fs = sorted(ex_scen.glob("*.evsc")); log(f"{len(fs)} Skripte im Export\\Text pruefen ...")
        for f in fs: ex_sp[f.stem.lower()] = lade_text(f)
    W(f"Skripte in Export\\Text\\adv\\scenario: {dict(Counter(ex_sp.values()))}")

    # 3) Sicherung_adv_*
    for sdir in sorted(ROOT.glob("Sicherung_adv_*")):
        alt = sdir / "Export" / "Text" / "adv" / "scenario"
        W(f"\n=== {sdir.name} ===")
        if not alt.is_dir(): W("  kein Export\\Text\\adv\\scenario darin"); continue
        fs = sorted(alt.glob("*.evsc")); c = Counter(); fehlt = []; nicht_en = []
        for f in fs:
            sp_alt = lade_text(f)
            c[f"alt {sp_alt}"] += 1
            if sp_alt != "en": continue
            if ex_sp.get(f.stem.lower()) == "en" and sp_lokal.get(f.stem.lower()) == "en": c["englisch auch heute in resource UND Export"] += 1
            else:
                c["NICHT mehr englisch in resource/Export"] += 1; nicht_en.append(f"{f.stem}: resource {sp_lokal.get(f.stem.lower(), 'fehlt')}, Export {ex_sp.get(f.stem.lower(), 'fehlt')}")
        for k, v in c.items(): W(f"  {k}: {v}")
        W("  -> LOESCHBAR, wenn 'NICHT mehr englisch' = 0 (die alten englischen Skripte sind dann heute in resource und Export englisch vorhanden; kleine Unterschiede im Ablauf durch das Mischen mit JP sind gewollt)." if c.get("NICHT mehr englisch in resource/Export", 0) == 0 else f"  -> NICHT loeschen: {c['NICHT mehr englisch in resource/Export']} alte englische Skripte sind heute nicht englisch")
        for x in nicht_en[:30]: W("      " + x)
        for f, t in prog.items():
            if "Sicherung_adv" in t and f != Path(__file__).name: W(f"  Hinweis: {f} nennt 'Sicherung_adv' (Quelle fuer Zurueckspielen/Vergleich - ohne diese Sicherung bricht dieses Programm mit Meldung ab)")

    # 4) Sicherung_Text_Chinesisch_*
    for sdir in sorted(ROOT.glob("Sicherung_Text_Chinesisch_*")):
        alt = sdir / "resource" / "adv" / "scenario"
        W(f"\n=== {sdir.name} ===")
        if not alt.is_dir(): W("  kein resource\\adv\\scenario darin"); continue
        c = Counter(); heute_nicht_en = []
        for f in sorted(alt.glob("*.evsc.bytes")):
            n = f.name[:-len('.evsc.bytes')]; c[f"gesichert: {lade(f)}"] += 1
            if sp_lokal.get(n.lower()) != "en": heute_nicht_en.append(f"{n}: resource heute {sp_lokal.get(n.lower(), 'fehlt')}")
        for k, v in c.items(): W(f"  {k}: {v}")
        W(f"  heute in resource NICHT englisch: {len(heute_nicht_en)}")
        for x in heute_nicht_en[:20]: W("      " + x)

    # 5) Sicherung_Export_Text_*
    for sdir in sorted(ROOT.glob("Sicherung_Export_Text_*")):
        b, n = groesse(sdir); W(f"\n=== {sdir.name}: {n} Dateien, {gb(b).strip()} (Export-Text vor einer Neuerzeugung; aktueller Export\\Text: {len(ex_sp)} Skripte) ===")

    # 6) Skripte_JP
    sj = ROOT / "Skripte_JP"
    if sj.is_dir():
        b, n = groesse(sj)
        wer = sorted(f for f, t in prog.items() if "Skripte_JP" in t and f != Path(__file__).name)
        W(f"\n=== Skripte_JP: {n} Dateien, {gb(b).strip()} ===\n  wird gelesen von: {', '.join(wer) or '(keinem Programm)'}\n  -> erst loeschbar, wenn diese Programme auf den JP-Ordner umgestellt sind.")

    # 7) Engine_Test\sicherung
    es = ROOT / "Engine_Test" / "sicherung"
    if es.is_dir():
        b, n = groesse(es); W(f"\n=== Engine_Test\\sicherung: {n} Dateien, {gb(b).strip()} (Code-Sicherungen vor Aenderungen) ===")
    W("\nHinweis: nichts wurde geloescht. Empfehlung bei Loeschung: Ordner zuerst umbenennen (z. B. mit _ALT), einen Rundlauf und eine Probe-Produktion machen, dann erst loeschen.")
    out = HERE / "Berichte"; out.mkdir(exist_ok=True)
    (out / "Speicher_Bericht.txt").write_text("\n".join(L) + "\n", encoding="utf-8")
    log(f"Fertig: {out / 'Speicher_Bericht.txt'}")


if __name__ == "__main__":
    main()
