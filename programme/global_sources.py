#!/usr/bin/env python3
"""Welche fehlenden englischen Skripte gibt es noch aus dem GLOBAL-Spiel (Handy/Global-Konto) und welche muessen uebersetzt werden?
Nur LESEN am Handy: es wird die fileInfo des Handys (Dateiliste des Global-Servers fuer diese Spiel-Version) per adb geholt und mit
 - dem resource-Ordner (Sprache jedes Skripts: Adv-Text-Pruefung wie adv_text_english.py) und
 - der Kopie der Handy-Skripte (Handy_Text\\scenario, aus Handy_Text_Pruefen.bat)
verglichen. Fuer jedes Skript OHNE englischen Text in resource gilt:
  A  'auf dem Handy nur japanisch'      -> das Global-Spiel liefert das Skript selbst nur japanisch = JP-exklusiv, kein englischer Text irgendwo: UEBERSETZEN
  B  'in der Global-Dateiliste, aber auf dem Handy nicht geladen' -> beim Global-Konto/Handy laden (Geschichte ansehen / Daten laden), danach Handy_Text_Pruefen.bat + Adv_Text_Englisch_Zurueck.bat: pruefen ob englisch
  C  'nicht in der Global-Dateiliste'   -> gibt es im Global-Spiel nicht = nur Japan: UEBERSETZEN
Bericht: Global_Quellen_Bericht.txt, Tabelle: Global_Quellen.csv (Studio-Ordner). resource und Export bleiben unveraendert.
Aufruf: global_sources.py [--serial <adb-Seriennummer>] [--ohne-handy (vorhandene Handy_Text\\fileInfo_Handy benutzen)]"""
__version__ = "0.1.0"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent))
import utf8fix  # noqa
import argparse, csv, json, re, subprocess, sys
from collections import Counter, OrderedDict
from datetime import datetime
from pathlib import Path
import adv_text_english as T
import phone_text_check as H

APP = Path(__file__).resolve().parent
HERE = APP.parent
BER = HERE / "Reports"; BER.mkdir(exist_ok=True)      # Berichte und Listen (nur zum Lesen fuer dich)
DAT = HERE / "Data"; DAT.mkdir(exist_ok=True)          # Daten des Studios (Merker, Bot-Listen, Handy-Kopie)
def _d(n):
    """Daten\\<n>; liegt sie nur noch am alten Platz (Hauptordner), wird die benutzt (bis aufraeumen.py sie verschoben hat)."""
    return HERE / n if (not (DAT / n).exists() and (HERE / n).exists()) else DAT / n


def waehle_geraet(adb, cfg, serial):
    out = subprocess.run([adb, "devices"], capture_output=True, text=True).stdout
    dev = [l.split()[0] for l in out.splitlines()[1:] if l.strip() and l.split()[1] == "device"]
    if serial: return serial
    emu = cfg.get("adb_serial") or ""
    echt = [d for d in dev if d != emu]
    if len(echt) == 1: return echt[0]
    if len(dev) == 1: return dev[0]
    sys.exit("No single phone found (USB debugging on, cable, allow access on the phone). Choose with --serial <no>.")


def lade_liste(p):
    d = json.loads(Path(p).read_text(encoding="utf-8"))
    return {x["Name"]: x for x in d["List"]}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--serial"); ap.add_argument("--without-phone", "--ohne-handy", dest="ohne_handy", action="store_true")
    a = ap.parse_args()
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    res = Path(cfg["resource"])
    hd = _d("Phone_Text"); hd.mkdir(exist_ok=True)
    fi_h = hd / "fileInfo_Phone"
    if not a.ohne_handy:
        adb = H.adb_exe(); ser = waehle_geraet(adb, cfg, a.serial); print("Phone:", ser)
        ok = False
        for c in (f"/sdcard/Android/data/{H.PKG}/files/resource/fileInfo", f"/storage/emulated/0/Android/data/{H.PKG}/files/resource/fileInfo"):
            r = subprocess.run([adb, "-s", ser, "pull", c, str(fi_h)], capture_output=True, text=True, errors="replace")
            if fi_h.exists() and fi_h.stat().st_size > 1000: ok = True; print("fileInfo from the phone:", c); break
        if not ok: sys.exit("fileInfo not found/readable on the phone - stopped (nothing written).")
    if not fi_h.exists(): sys.exit(f"{fi_h} missing (without --without-phone it is fetched from the phone again).")
    phone_fi = lade_liste(fi_h)
    local_fi = lade_liste(res / "fileInfo") if (res / "fileInfo").exists() else {}
    ph_sc = {n.split("/")[-1].replace(".evsc.bytes", ""): v for n, v in phone_fi.items() if n.lower().startswith("adv/scenario/")}
    lo_sc = {n.split("/")[-1].replace(".evsc.bytes", ""): v for n, v in local_fi.items() if n.lower().startswith("adv/scenario/")}
    print(f"Scripts according to the phone fileInfo: {len(ph_sc)};  according to fileInfo in resource: {len(lo_sc)}")
    # Handy-Dateien (Kopie aus Handy_Text_Pruefen)
    hs = hd / "scenario"
    if not hs.is_dir(): sys.exit("Phone_Text\\scenario missing - run phone_text_check.py first.")
    auf_handy = {}
    for f in hs.glob("*.evsc.bytes"):
        try:
            e, o, t, b = T.text_von_buendel(f)
            auf_handy[f.name[:-len(".evsc.bytes")]] = T.sprache(b)[0] if o is not None else "fehler"
        except Exception: auf_handy[f.name[:-len(".evsc.bytes")]] = "fehler"
    # Sprache in resource
    sc = None
    for p in res.iterdir():
        if p.is_dir() and p.name.lower() == "adv":
            for q in p.iterdir():
                if q.is_dir() and q.name.lower() == "scenario": sc = q
    if sc is None: sys.exit(f"{res}\\adv\\scenario not found")
    fehlt = []
    files = sorted(sc.glob("*.evsc.bytes"))
    for i, f in enumerate(files, 1):
        try:
            e, o, t, b = T.text_von_buendel(f)
            sp = T.sprache(b)[0] if o is not None else "fehler"
        except Exception: sp = "fehler"
        if sp != "en": fehlt.append((f.name[:-len(".evsc.bytes")], sp))
        if i % 500 == 0: print(f"  {i}/{len(files)}", flush=True)
    print(f"{len(fehlt)} of {len(files)} scripts without English text")
    stat = {}
    for stem, sp in fehlt:
        if stem in auf_handy: stat[stem] = ("A", "on the phone, language " + auf_handy[stem])
        elif stem in ph_sc: stat[stem] = ("B", "in the global list, not loaded on the phone")
        else: stat[stem] = ("C", "not in the global file list")
    z = Counter(v[0] for v in stat.values())
    gl = OrderedDict()
    for stem, _ in fehlt:
        gr = re.sub(r"_\d+$", "", stem); gl.setdefault(gr, []).append(stem)
    rows = []
    for gr, ss in gl.items():
        typ = "Character" if gr.startswith("cs_") else "Scene"
        fig = gr[3:].split("_")[0] if typ == "Character" else "_".join(gr.split("_")[:2])
        codes = {stat[s][0] for s in ss}
        akt = "Global account/phone: load the story, then check" if "B" in codes else "TRANSLATE (no English text in the global game)"
        rows.append([typ, fig, gr, " ".join(f"{s[len(gr)+1:]}:{stat[s][0]}" for s in ss), akt])
    with open(BER / "Global_Sources.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";"); w.writerow(["Type", "Character/episode", "Script group", "Parts (A/B/C)", "Action"]); w.writerows(rows)
    with open(BER / "Global_Sources_Report.txt", "w", encoding="utf-8") as f:
        f.write(f"Global_Sources {__version__}  {datetime.now():%Y-%m-%d %H:%M:%S}\n")
        f.write(f"fileInfo phone: {len(phone_fi)} files, of which {len(ph_sc)} scripts;  fileInfo resource: {len(local_fi)} files, of which {len(lo_sc)} scripts\n")
        nur_lokal = [s for s in lo_sc if s not in ph_sc]; nur_handy = [s for s in ph_sc if s not in lo_sc]
        f.write(f"Scripts only in the fileInfo of resource (not in the one of the phone): {len(nur_lokal)};  only in the one of the phone: {len(nur_handy)}\n")
        f.write(f"\nScripts without English text in resource: {len(fehlt)}\n")
        f.write(f"  A  only Japanese on the phone (JP-exclusive, TRANSLATE): {z['A']}\n")
        f.write(f"  B  in the global file list, not loaded on the phone (load global account/phone): {z['B']}\n")
        f.write(f"  C  not in the global file list (Japan only, TRANSLATE): {z['C']}\n")
        for code, tit in (("B", "B - FETCH FROM THE GLOBAL GAME"), ("A", "A - ONLY JAPANESE IN THE GLOBAL GAME"), ("C", "C - NOT IN THE GLOBAL GAME")):
            f.write(f"\n=== {tit} ===\n")
            for gr, ss in gl.items():
                t_ = [s for s in ss if stat[s][0] == code]
                if t_: f.write(f"{gr}: {', '.join(s[len(gr)+1:] for s in t_)}\n")
    print(f"A (only Japanese on the phone): {z['A']};  B (in the global list, not loaded): {z['B']};  C (not in the global list): {z['C']}")
    print("Report: Global_Sources_Report.txt   Table: Global_Sources.csv")


if __name__ == "__main__":
    main()
