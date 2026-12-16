#!/usr/bin/env python3
"""Japanische Original-Skripte fuer die Videoerstellung sichern (Befehle/Zeiten/Ressourcen) und gegen die englischen vergleichen.

Warum: Ein Skript (.evsc) enthaelt Befehle UND Text in einer Datei. Die Videoerstellung soll die Befehle des japanischen Originals (Absicht der Kuenstler) benutzen, die Untertitel bleiben englisch.
Ablauf: <Projekt>\\Skripte_JP\\<name>.evsc = japanisches Skript (TextAsset aus <name>.evsc.bytes). Beim Rendern verbindet story\\evsc.py (video_pfad) japanische Befehle + englischen Text zu
        <Projekt>\\Skripte_Video\\<name>.evsc (wird bei Bedarf neu erzeugt). Ist die Zuordnung nicht eindeutig (andere Zeilenzahl/Stimme): kein Clip, Meldung im Bericht.
Quellen (in dieser Reihenfolge, nur Buendel mit japanischem Text, vorhandene Dateien werden nicht ueberschrieben):
        --quelle <Ordner> (mehrfach), sonst D:\\Download\\legeclox_cl\\...\\resource\\adv\\scenario (falls vorhanden), resource\\adv\\scenario des Studios, Sicherung_adv_*\\resource\\adv\\scenario.
Aufruf: skripte_jp.py [--quelle ORDNER ...] [--nur-pruefen]        Bericht: Berichte\\Skripte_JP_Bericht.txt"""
__version__ = "1.0.0"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import argparse, json, os, re, sys, time
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parent
HERE = APP.parent
KANA = re.compile(r"[\u3040-\u30ff\uff66-\uff9f]")


def log(s):
    print(f"[{datetime.now():%H:%M:%S}] {s}", flush=True)


def text_von_buendel(path):
    import UnityPy
    e = UnityPy.load(Path(path).read_bytes())
    for o in e.objects:
        if o.type.name == "TextAsset":
            s = o.read().m_Script
            return s.encode("utf-8", "surrogateescape") if isinstance(s, str) else bytes(s)
    return None


def ist_japanisch(data):
    import evsc
    try: _, _, recs = evsc._records(data)
    except Exception: return False
    op = evsc._rm_op(recs)
    t = [a[1][1] for o, a in recs if o == op and len(a) >= 2 and a[1][0] == 3]
    return bool(t) and sum(1 for x in t if KANA.search(x)) * 2 >= len(t)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quelle", action="append", default=[])
    ap.add_argument("--nur-pruefen", action="store_true")
    a = ap.parse_args()
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8")); root = HERE.parent
    qs = [Path(q) for q in a.quelle]
    if not qs:
        c = Path(r"D:\Download\legeclox_cl\legeclox_cl\legeclox_cl_Data\resource\adv\scenario")
        if c.is_dir(): qs.append(c)
        r = Path(cfg["resource"]) / "adv" / "scenario"
        if r.is_dir(): qs.append(r)
        qs += [p / "resource" / "adv" / "scenario" for p in sorted(root.glob("Sicherung_adv_*"), reverse=True) if (p / "resource" / "adv" / "scenario").is_dir()]
    store = root / "Skripte_JP"; store.mkdir(exist_ok=True)
    neu = 0; schon = 0; nicht_jp = 0; fehler = []
    for q in qs:
        files = sorted(q.glob("*.evsc.bytes")); log(f"Quelle {q}: {len(files)} Skripte")
        for f in files:
            stem = f.name[:-len(".evsc.bytes")]; ziel = store / (stem + ".evsc")
            if ziel.exists(): schon += 1; continue
            try:
                data = text_von_buendel(f)
                if data is None: fehler.append(f"{stem}: kein TextAsset"); continue
                if not ist_japanisch(data): nicht_jp += 1; continue
                if not a.nur_pruefen: ziel.write_bytes(data)
                neu += 1
            except Exception as ex: fehler.append(f"{stem}: {ex}")
    log(f"Skripte_JP: neu {neu}, schon vorhanden {schon}, nicht japanisch {nicht_jp}, Fehler {len(fehler)}")
    # Vergleich: englische Skripte im Export gegen japanische Originale
    import evsc
    exp = Path(cfg["export"]) / "Text/adv/scenario"
    ok = []; gleich_befehle = 0; unterschiede = []; unzuordenbar = []; nur_jp = 0
    for jp in sorted(store.glob("*.evsc")):
        en = exp / jp.name
        if not en.is_file(): continue
        try:
            eb = en.read_bytes()
            if not evsc._englisch(evsc._records(eb)[2]): nur_jp += 1; continue
            _, n, u = evsc.zusammenfuehren(jp.read_bytes(), eb)
            ok.append(jp.stem)
            if u == 0: gleich_befehle += 1
            else: unterschiede.append(f"{jp.stem}: {u if u > 0 else 'Aufbau verschieden'}")
        except evsc.NichtZuordenbar as ex: unzuordenbar.append(f"{jp.stem}: {ex}")
        except Exception as ex: unzuordenbar.append(f"{jp.stem}: {ex}")
    log(f"Vergleich: {len(ok)} englische Skripte verbindbar (Befehle identisch: {gleich_befehle}, Befehle anders: {len(unterschiede)}), nicht zuordenbar: {len(unzuordenbar)}, Export nur japanisch: {nur_jp}")
    (HERE / "Berichte").mkdir(exist_ok=True)
    with open(HERE / "Berichte" / "Skripte_JP_Bericht.txt", "w", encoding="utf-8") as fh:
        fh.write(f"Skripte_JP {__version__}  {datetime.now():%Y-%m-%d %H:%M:%S}\nSpeicher: {store}\n\n")
        fh.write(f"Neu gesichert: {neu}\nSchon vorhanden: {schon}\nNicht japanisch (uebersprungen): {nicht_jp}\nFehler: {len(fehler)}\n\n")
        fh.write(f"Englisch + japanisch verbindbar: {len(ok)}\n  Befehle identisch: {gleich_befehle}\n  Befehle anders (Anzahl abweichender Zahlenwerte): {len(unterschiede)}\n  NICHT zuordenbar (kein Clip): {len(unzuordenbar)}\n  Export nur japanisch (nichts zu verbinden): {nur_jp}\n\n")
        for t, l in (("BEFEHLE ANDERS", unterschiede), ("NICHT ZUORDENBAR", unzuordenbar), ("FEHLER", fehler)):
            fh.write(f"--- {t} ({len(l)}) ---\n" + "\n".join(l) + "\n\n")
    log("Bericht: Berichte\\Skripte_JP_Bericht.txt")


if __name__ == "__main__":
    main()
