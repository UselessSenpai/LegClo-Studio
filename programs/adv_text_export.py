#!/usr/bin/env python3
"""Skripttexte aus dem unkonvertierten resource-Ordner neu in den Export umwandeln (nur adv\\scenario).

Hintergrund: Der Studio-Import ueberspringt Ausgabedateien, die es schon gibt (game_extract 'have'). Wurden die Buendel in resource spaeter ersetzt
(z. B. englische Texte zurueck), blieb der Export deshalb auf dem alten Text.
Quelle : <resource>\\adv\\scenario\\<name>.evsc.bytes   (Unity-Buendel mit dem TextAsset <name>.evsc)
Ziel   : <export>\\Text\\adv\\scenario\\<name>.evsc      (Inhalt des TextAssets, Byte fuer Byte, wie game_extract ihn schreibt)
Ablauf : Je Buendel wird der Text gelesen; ist die Zieldatei anders oder fehlt sie, wird sie geschrieben. Die alte Zieldatei wird vorher nach
         Backup_Export_Text_<Zeit>\\Export\\Text\\adv\\scenario kopiert. Gleiche Dateien bleiben unberuehrt. Nichts wird geloescht, resource bleibt unveraendert.
Aufruf : adv_text_export.py [--zaehlen]     (--zaehlen: nur zaehlen/Bericht, nichts schreiben)"""
__version__ = "0.1.0"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent))
import utf8fix  # noqa
import argparse, json, os, re, shutil, stat, sys, time
from collections import Counter
from datetime import datetime
from pathlib import Path

from adv_text_english import sprache, text_von_buendel

APP = Path(__file__).resolve().parent
HERE = APP.parent
BER = HERE / "Reports"; BER.mkdir(exist_ok=True)      # Berichte und Listen (nur zum Lesen fuer dich)


def log(s):
    print(f"[{datetime.now():%H:%M:%S}] {s}", flush=True)


def _unterordner(basis, *teile):
    p = Path(basis)
    for t in teile:
        n = None
        if p.is_dir():
            for q in p.iterdir():
                if q.is_dir() and q.name.lower() == t.lower(): n = q; break
        if n is None: return None
        p = n
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", "--zaehlen", dest="zaehlen", action="store_true")
    a = ap.parse_args()
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    res, exp = Path(cfg["resource"]), Path(cfg["export"])
    src = _unterordner(res, "adv", "scenario")
    if src is None: sys.exit(f"{res}\\adv\\scenario not found")
    dst = _unterordner(exp, "Text", "adv", "scenario")
    if dst is None: sys.exit(f"{exp}\\Text\\adv\\scenario not found (export never created?) - nothing done")
    log(f"Source: {src}"); log(f"Target: {dst}")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    sich = HERE.parent / f"Backup_Export_Text_{stamp}" / "Export" / "Text" / "adv" / "scenario"
    files = sorted(p for p in src.iterdir() if p.is_file() and p.name.lower().endswith(".evsc.bytes"))
    log(f"{len(files)} bundles in resource")
    zaehl = Counter(); neu_sprache = Counter(); listen = {k: [] for k in ("written", "newly created", "already the same", "errors")}
    nicht_en = []        # Skripte ohne englischen Text (keine englische Fassung in resource)
    busy = HERE / "sync_busy.flag"
    if not a.zaehlen:
        try: busy.write_text(str(time.time()), encoding="utf-8")
        except OSError: pass
        for p in dst.glob("*.evsc.tmp"):
            try: p.unlink()
            except OSError: pass
    try:
        for i, f in enumerate(files, 1):
            stem = f.name[:-len(".evsc.bytes")]
            try:
                e, o, t, data = text_von_buendel(f)
                if o is None:
                    listen["errors"].append(stem + " (no TextAsset in the bundle)"); continue
                sp_ = sprache(data)[0]
                zaehl[sp_] += 1
                if sp_ != "en": nicht_en.append((stem, sp_))
                ziel = dst / (stem + ".evsc")
                vorhanden = ziel.is_file()
                if vorhanden and ziel.read_bytes() == data:
                    listen["already the same"].append(stem); continue
                neu_sprache[sprache(data)[0]] += 1
                if a.zaehlen:
                    listen["written" if vorhanden else "newly created"].append(stem); continue
                if vorhanden:
                    sich.mkdir(parents=True, exist_ok=True)
                    k = sich / ziel.name
                    if not k.exists(): shutil.copy2(ziel, k)
                tmp = ziel.with_name(ziel.name + ".tmp")
                tmp.write_bytes(data)
                ok = False; err = None
                for versuch in range(6):
                    try:
                        if vorhanden:
                            try: os.chmod(ziel, stat.S_IREAD | stat.S_IWRITE)
                            except OSError: pass
                        os.replace(tmp, ziel); ok = True; break
                    except PermissionError as ex:
                        err = ex; time.sleep(0.5)
                if not ok:
                    try: tmp.unlink()
                    except OSError: pass
                    raise err
                if ziel.read_bytes() != data:
                    listen["errors"].append(stem + " (cross-check failed)"); continue
                listen["written" if vorhanden else "newly created"].append(stem)
            except Exception as ex:  # noqa: BLE001
                listen["errors"].append(f"{stem}: {type(ex).__name__}: {ex}")
            if i % 400 == 0: log(f"  {i}/{len(files)}")
    finally:
        if not a.zaehlen:
            try:
                if busy.exists(): busy.unlink()
            except OSError: pass
    rep = BER / "Adv_Text_Export_Report.txt"
    with open(rep, "w", encoding="utf-8") as fh:
        fh.write(f"Adv_Text_Export {__version__}  {datetime.now():%Y-%m-%d %H:%M:%S}  ({'only counted' if a.zaehlen else 'applied'})\nSource: {src}\nTarget: {dst}\n")
        if not a.zaehlen and (listen["written"]): fh.write(f"Old export files backed up in: {sich.parent.parent.parent.parent}\n")
        fh.write(f"\nLanguage of the bundles in resource: {dict(zaehl)}\nLanguage of the changed/new export files: {dict(neu_sprache)}\n")
        for k, v in listen.items():
            fh.write(f"\n=== {k}: {len(v)} ===\n")
            if k != "already the same":
                for n in v: fh.write(n + "\n")
    # Liste: wo fehlen englische Texte? Charakter-Geschichten (cs_<figur>_...) nach Figur, Szenen (sc_/andere) nach Folge
    fig = {}; szn = {}
    for stem, sp_ in sorted(nicht_en):
        gr = re.sub(r"_\d+$", "", stem)
        if stem.startswith("cs_"):
            fig.setdefault(gr[3:].split("_")[0], {}).setdefault(gr, []).append((stem[len(gr) + 1:], sp_))
        else:
            szn.setdefault("_".join(stem.split("_")[:2]), []).append((stem, sp_))
    lst = BER / "Missing_English_Texts.txt"
    with open(lst, "w", encoding="utf-8") as fh:
        fh.write(f"Scripts WITHOUT English text in resource ({len(nicht_en)} of {len(files)}), as of {datetime.now():%Y-%m-%d %H:%M:%S}\n")
        fh.write("Language per script: ja = Japanese, zh = Chinese, mixed/empty = not clear\n")
        n_cs = sum(1 for st, _ in nicht_en if st.startswith("cs_"))
        fh.write(f"\n=== CHARACTER STORIES (cs_): {n_cs} scripts, {len(fig)} characters ===\n")
        for f_ in sorted(fig):
            n_ = sum(len(v) for v in fig[f_].values())
            fh.write(f"\n{f_}  ({n_} scripts)\n")
            for gr, parts in sorted(fig[f_].items()):
                fh.write(f"  {gr}: parts {', '.join(p_ for p_, _ in parts)}  [{'/'.join(sorted({x for _, x in parts}))}]\n")
        fh.write(f"\n=== SCENES (sc_ and others): {len(nicht_en) - n_cs} scripts, {len(szn)} episodes ===\n")
        for k_ in sorted(szn):
            fh.write(f"{k_}: {', '.join(st[len(k_) + 1:] for st, _ in szn[k_])}\n")
    log(f"Missing English texts: {len(nicht_en)} scripts, list: {lst}")
    log(f"Bundle language: {dict(zaehl)}")
    log(f"{'To write' if a.zaehlen else 'Written'}: {len(listen['written'])};  newly created: {len(listen['newly created'])};  already the same: {len(listen['already the same'])};  errors: {len(listen['errors'])}")
    log(f"Report: {rep}")


if __name__ == "__main__":
    main()
