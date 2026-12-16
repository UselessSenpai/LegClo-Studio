#!/usr/bin/env python3
"""Skripttexte aus dem unkonvertierten resource-Ordner neu in den Export umwandeln (nur adv\\scenario).

Hintergrund: Der Studio-Import ueberspringt Ausgabedateien, die es schon gibt (game_extract 'have'). Wurden die Buendel in resource spaeter ersetzt
(z. B. englische Texte zurueck), blieb der Export deshalb auf dem alten Text.
Quelle : <resource>\\adv\\scenario\\<name>.evsc.bytes   (Unity-Buendel mit dem TextAsset <name>.evsc)
Ziel   : <export>\\Text\\adv\\scenario\\<name>.evsc      (Inhalt des TextAssets, Byte fuer Byte, wie game_extract ihn schreibt)
Ablauf : Je Buendel wird der Text gelesen; ist die Zieldatei anders oder fehlt sie, wird sie geschrieben. Die alte Zieldatei wird vorher nach
         Sicherung_Export_Text_<Zeit>\\Export\\Text\\adv\\scenario kopiert. Gleiche Dateien bleiben unberuehrt. Nichts wird geloescht, resource bleibt unveraendert.
Aufruf : adv_text_export.py [--zaehlen]     (--zaehlen: nur zaehlen/Bericht, nichts schreiben)"""
__version__ = "1.1.1"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent))
import utf8fix  # noqa
import argparse, json, os, re, shutil, stat, sys, time
from collections import Counter
from datetime import datetime
from pathlib import Path

from adv_text_englisch import sprache, text_von_buendel

APP = Path(__file__).resolve().parent
HERE = APP.parent
BER = HERE / "Berichte"; BER.mkdir(exist_ok=True)      # Berichte und Listen (nur zum Lesen fuer dich)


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
    ap.add_argument("--zaehlen", action="store_true")
    a = ap.parse_args()
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    res, exp = Path(cfg["resource"]), Path(cfg["export"])
    src = _unterordner(res, "adv", "scenario")
    if src is None: sys.exit(f"{res}\\adv\\scenario nicht gefunden")
    dst = _unterordner(exp, "Text", "adv", "scenario")
    if dst is None: sys.exit(f"{exp}\\Text\\adv\\scenario nicht gefunden (Export nie angelegt?) - nichts getan")
    log(f"Quelle: {src}"); log(f"Ziel  : {dst}")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    sich = HERE.parent / f"Sicherung_Export_Text_{stamp}" / "Export" / "Text" / "adv" / "scenario"
    files = sorted(p for p in src.iterdir() if p.is_file() and p.name.lower().endswith(".evsc.bytes"))
    log(f"{len(files)} Buendel in resource")
    zaehl = Counter(); neu_sprache = Counter(); listen = {k: [] for k in ("geschrieben", "neu_angelegt", "gleich", "fehler")}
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
                    listen["fehler"].append(stem + " (kein TextAsset im Buendel)"); continue
                sp_ = sprache(data)[0]
                zaehl[sp_] += 1
                if sp_ != "en": nicht_en.append((stem, sp_))
                ziel = dst / (stem + ".evsc")
                vorhanden = ziel.is_file()
                if vorhanden and ziel.read_bytes() == data:
                    listen["gleich"].append(stem); continue
                neu_sprache[sprache(data)[0]] += 1
                if a.zaehlen:
                    listen["geschrieben" if vorhanden else "neu_angelegt"].append(stem); continue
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
                    listen["fehler"].append(stem + " (Gegenprobe fehlgeschlagen)"); continue
                listen["geschrieben" if vorhanden else "neu_angelegt"].append(stem)
            except Exception as ex:  # noqa: BLE001
                listen["fehler"].append(f"{stem}: {type(ex).__name__}: {ex}")
            if i % 400 == 0: log(f"  {i}/{len(files)}")
    finally:
        if not a.zaehlen:
            try:
                if busy.exists(): busy.unlink()
            except OSError: pass
    rep = BER / "Adv_Text_Export_Bericht.txt"
    with open(rep, "w", encoding="utf-8") as fh:
        fh.write(f"Adv_Text_Export {__version__}  {datetime.now():%Y-%m-%d %H:%M:%S}  ({'nur gezaehlt' if a.zaehlen else 'angewendet'})\nQuelle: {src}\nZiel: {dst}\n")
        if not a.zaehlen and (listen["geschrieben"]): fh.write(f"Alte Export-Dateien gesichert in: {sich.parent.parent.parent.parent}\n")
        fh.write(f"\nSprache der Buendel in resource: {dict(zaehl)}\nSprache der geaenderten/neuen Export-Dateien: {dict(neu_sprache)}\n")
        for k, v in listen.items():
            fh.write(f"\n=== {k}: {len(v)} ===\n")
            if k != "gleich":
                for n in v: fh.write(n + "\n")
    # Liste: wo fehlen englische Texte? Charakter-Geschichten (cs_<figur>_...) nach Figur, Szenen (sc_/andere) nach Folge
    fig = {}; szn = {}
    for stem, sp_ in sorted(nicht_en):
        gr = re.sub(r"_\d+$", "", stem)
        if stem.startswith("cs_"):
            fig.setdefault(gr[3:].split("_")[0], {}).setdefault(gr, []).append((stem[len(gr) + 1:], sp_))
        else:
            szn.setdefault("_".join(stem.split("_")[:2]), []).append((stem, sp_))
    lst = BER / "Fehlende_Englische_Texte.txt"
    with open(lst, "w", encoding="utf-8") as fh:
        fh.write(f"Skripte OHNE englischen Text in resource ({len(nicht_en)} von {len(files)}), Stand {datetime.now():%Y-%m-%d %H:%M:%S}\n")
        fh.write("Sprache je Skript: ja = japanisch, zh = chinesisch, gemischt/leer = nicht eindeutig\n")
        n_cs = sum(1 for st, _ in nicht_en if st.startswith("cs_"))
        fh.write(f"\n=== CHARAKTER-GESCHICHTEN (cs_): {n_cs} Skripte, {len(fig)} Figuren ===\n")
        for f_ in sorted(fig):
            n_ = sum(len(v) for v in fig[f_].values())
            fh.write(f"\n{f_}  ({n_} Skripte)\n")
            for gr, parts in sorted(fig[f_].items()):
                fh.write(f"  {gr}: Teile {', '.join(p_ for p_, _ in parts)}  [{'/'.join(sorted({x for _, x in parts}))}]\n")
        fh.write(f"\n=== SZENEN (sc_ u. a.): {len(nicht_en) - n_cs} Skripte, {len(szn)} Folgen ===\n")
        for k_ in sorted(szn):
            fh.write(f"{k_}: {', '.join(st[len(k_) + 1:] for st, _ in szn[k_])}\n")
    log(f"Fehlende englische Texte: {len(nicht_en)} Skripte, Liste: {lst}")
    log(f"Buendel-Sprache: {dict(zaehl)}")
    log(f"{'Zu schreiben' if a.zaehlen else 'Geschrieben'}: {len(listen['geschrieben'])};  neu angelegt: {len(listen['neu_angelegt'])};  schon gleich: {len(listen['gleich'])};  Fehler: {len(listen['fehler'])}")
    log(f"Bericht: {rep}")


if __name__ == "__main__":
    main()
