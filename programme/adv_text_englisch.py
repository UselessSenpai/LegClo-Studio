#!/usr/bin/env python3
"""Englische Skripttexte aus der Sicherung zurueck in den unkonvertierten resource-Ordner (com.dmm...\\files\\resource\\adv\\scenario).

Quelle : Sicherung_adv_<Zeit>\\Export\\Text\\adv\\scenario\\*.evsc   (die alten, umgewandelten Skripte; Text = englisch)
Ziel   : <resource>\\adv\\scenario\\<name>.evsc.bytes               (Unity-Buendel mit dem TextAsset <name>.evsc)
Ablauf : Je Datei wird die Sprache des Textes bestimmt (Kana/Ideogramme gegen lateinische Saetze). Nur Dateien, deren Text ENGLISCH ist, werden
         zurueckgespielt: das TextAsset im vorhandenen Buendel wird durch das alte Skript ersetzt (Buendel neu verpackt, LZ4).
         Das jetzige Buendel (chinesisch aus dem Import) wird vorher unveraendert nach Sicherung_Text_Chinesisch_<Zeit>\\resource\\adv\\scenario kopiert.
         Nichts wird geloescht. Export wird NICHT angefasst (neu umwandeln = Adv_Neu_Aus_Import-Schritt 'umwandeln' bzw. Studio-Sync).
Zusatz : Liegt Handy_Text\\scenario (Kopie vom Handy, Handy_Text_Pruefen.bat) neben dem Programm, werden dort ENGLISCHE Buendel, deren Gegenstueck in resource nicht englisch ist
         (z. B. weil die Sicherung nur japanisch hatte), unveraendert nach resource kopiert (das alte Buendel vorher ebenfalls nach Sicherung_Text_Chinesisch).
Aufruf : adv_text_englisch.py [--zaehlen] [--sicherung <Ordner>]     (--zaehlen: nur zaehlen/Bericht, nichts schreiben)"""
__version__ = "1.1.1"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent))
import utf8fix  # noqa
import argparse, json, os, re, shutil, stat, sys, time
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parent
HERE = APP.parent
BER = HERE / "Berichte"; BER.mkdir(exist_ok=True)      # Berichte und Listen (nur zum Lesen fuer dich)
DAT = HERE / "Daten"; DAT.mkdir(exist_ok=True)          # Daten des Studios (Merker, Bot-Listen, Handy-Kopie)
def _d(n):
    """Daten\\<n>; liegt sie nur noch am alten Platz (Hauptordner), wird die benutzt (bis aufraeumen.py sie verschoben hat)."""
    return HERE / n if (not (DAT / n).exists() and (HERE / n).exists()) else DAT / n


def log(s):
    print(f"[{datetime.now():%H:%M:%S}] {s}", flush=True)


KANA = re.compile(r"[぀-ヿｦ-ﾟ]")
HAN = re.compile(r"[㐀-䶿一-鿿]")
SATZ = re.compile(r"[A-Za-z][A-Za-z0-9 ',.!?;:\-’…\"()]{24,}")


def sprache(data):
    """-> ('en'|'zh'|'ja'|'leer'|'gemischt', Zeichen latein, Zeichen cjk). Nur der Text der Datei (UTF-8-Zeichenketten) zaehlt."""
    t = data.decode("utf-8", "ignore")
    lat = sum(len(m) for m in SATZ.findall(t) if m.count(" ") >= 3)
    kana = len(KANA.findall(t)); han = len(HAN.findall(t)); cjk = kana + han
    if lat == 0 and cjk == 0: return "leer", lat, cjk
    if cjk == 0: return "en", lat, cjk
    if lat >= 3 * cjk: return "en", lat, cjk
    if cjk >= 3 * lat: return ("ja" if kana > han * 0.05 else "zh"), lat, cjk
    return "gemischt", lat, cjk


def text_von_buendel(path):
    import UnityPy
    e = UnityPy.load(Path(path).read_bytes())      # aus dem Speicher laden: kein offenes Datei-Handle (sonst kann Windows die Datei nicht ersetzen)
    for o in e.objects:
        if o.type.name == "TextAsset":
            t = o.read(); s = t.m_Script
            return e, o, t, (s.encode("utf-8", "surrogateescape") if isinstance(s, str) else bytes(s))
    return e, None, None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zaehlen", action="store_true")
    ap.add_argument("--sicherung")
    a = ap.parse_args()
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    res = Path(cfg["resource"])
    if a.sicherung: sich = Path(a.sicherung)
    else:
        c = sorted(p for p in HERE.parent.glob("Sicherung_adv_*") if p.is_dir())
        if not c: sys.exit("Keine Sicherung_adv_* neben dem Studio-Ordner gefunden.")
        sich = c[-1]
    src = sich / "Export/Text/adv/scenario"
    if not src.is_dir(): sys.exit(f"In der Sicherung fehlt {src}")
    dst = None
    for p in res.iterdir():
        if p.is_dir() and p.name.lower() == "adv":
            for q in p.iterdir():
                if q.is_dir() and q.name.lower() == "scenario": dst = q
    if dst is None: sys.exit(f"{res}\\adv\\scenario nicht gefunden")
    log(f"Sicherung: {sich}"); log(f"Ziel     : {dst}")
    if not a.zaehlen:       # Reste eines abgebrochenen frueheren Laufs (eigene Zwischendateien) entfernen
        for p in dst.glob("*.evsc.bytes.tmp"):
            try: p.unlink()
            except OSError: pass
    ziel = {p.name.lower(): p for p in dst.iterdir() if p.is_file()}
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    zh_dir = HERE.parent / f"Sicherung_Text_Chinesisch_{stamp}" / "resource" / "adv" / "scenario"
    files = sorted(src.glob("*.evsc"))
    log(f"{len(files)} alte Skripte in der Sicherung")
    from collections import Counter
    zaehl = Counter(); listen = {k: [] for k in ("zh", "ja", "gemischt", "leer", "ohne_ziel", "fehler", "gleich", "vom_handy")}
    fertig = 0
    busy = HERE / "sync_busy.flag"
    if not a.zaehlen:
        try: busy.write_text(str(time.time()), encoding="utf-8")
        except OSError: pass
    try:
        for i, f in enumerate(files, 1):
            try:
                data = f.read_bytes()
                sp, lat, cjk = sprache(data)
                zaehl[sp] += 1
                if sp != "en":
                    listen[sp].append(f.stem); continue
                tz = ziel.get(f.stem.lower() + ".evsc.bytes")
                if tz is None:
                    listen["ohne_ziel"].append(f.stem); continue
                e, o, t, cur = text_von_buendel(tz)
                if o is None:
                    listen["fehler"].append(f.stem + " (kein TextAsset im Buendel)"); continue
                if cur == data:
                    listen["gleich"].append(f.stem); continue
                if a.zaehlen:
                    fertig += 1; continue
                zh_dir.mkdir(parents=True, exist_ok=True)
                kopie = zh_dir / tz.name
                if not kopie.exists(): shutil.copy2(tz, kopie)
                t.m_Script = data.decode("utf-8", "surrogateescape"); t.save()
                out = e.file.save(packer="lz4")
                tmp = tz.with_name(tz.name + ".tmp")
                tmp.write_bytes(out)
                ok = False; err = None
                for versuch in range(6):
                    try:
                        try: os.chmod(tz, stat.S_IREAD | stat.S_IWRITE)
                        except OSError: pass
                        os.replace(tmp, tz); ok = True; break
                    except PermissionError as ex:
                        err = ex; time.sleep(0.5)
                if not ok:
                    try: tmp.unlink()
                    except OSError: pass
                    raise err
                # Gegenprobe: neu laden und Byte fuer Byte vergleichen
                _e, _o, _t, chk = text_von_buendel(tz)
                if chk != data:
                    shutil.copy2(kopie, tz); listen["fehler"].append(f.stem + " (Gegenprobe fehlgeschlagen, Original zurueckkopiert)"); continue
                fertig += 1
            except Exception as ex:  # noqa: BLE001
                listen["fehler"].append(f"{f.stem}: {type(ex).__name__}: {ex}")
            if i % 200 == 0: log(f"  {i}/{len(files)}  zurueckgespielt: {fertig}")
        hd = _d("Handy_Text") / "scenario"
        if hd.is_dir():
            for hf in sorted(hd.glob("*.evsc.bytes")):
                try:
                    tz = ziel.get(hf.name.lower())
                    if tz is None: continue
                    _e, _o, _t, hdata = text_von_buendel(hf)
                    if _o is None or sprache(hdata)[0] != "en": continue
                    _e2, _o2, _t2, cur = text_von_buendel(tz)
                    if _o2 is not None and sprache(cur)[0] == "en": continue
                    if a.zaehlen:
                        listen["vom_handy"].append(hf.name); continue
                    zh_dir.mkdir(parents=True, exist_ok=True)
                    kopie = zh_dir / tz.name
                    if not kopie.exists(): shutil.copy2(tz, kopie)
                    tmp = tz.with_name(tz.name + ".tmp")
                    shutil.copyfile(hf, tmp)
                    ok = False; err = None
                    for versuch in range(6):
                        try:
                            try: os.chmod(tz, stat.S_IREAD | stat.S_IWRITE)
                            except OSError: pass
                            os.replace(tmp, tz); ok = True; break
                        except PermissionError as ex:
                            err = ex; time.sleep(0.5)
                    if not ok:
                        try: tmp.unlink()
                        except OSError: pass
                        raise err
                    listen["vom_handy"].append(hf.name)
                except Exception as ex:  # noqa: BLE001
                    listen["fehler"].append(f"{hf.name} (Handy): {type(ex).__name__}: {ex}")
    finally:
        if not a.zaehlen:
            try:
                if busy.exists(): busy.unlink()
            except OSError: pass
    rep = BER / "Adv_Text_Englisch_Bericht.txt"
    with open(rep, "w", encoding="utf-8") as fh:
        fh.write(f"Adv_Text_Englisch {__version__}  {datetime.now():%Y-%m-%d %H:%M:%S}  ({'nur gezaehlt' if a.zaehlen else 'angewendet'})\nSicherung: {sich}\nZiel: {dst}\n")
        if not a.zaehlen: fh.write(f"Chinesische Buendel gesichert in: {zh_dir.parent.parent.parent}\n")
        fh.write(f"\nSprache der alten Skripte: {dict(zaehl)}\n{'zurueckzuspielen' if a.zaehlen else 'zurueckgespielt'} (englisch, anders als jetzt): {fertig}\n")
        for k, v in listen.items():
            fh.write(f"\n=== {k}: {len(v)} ===\n")
            for n in v: fh.write(n + "\n")
    log(f"Sprache: {dict(zaehl)}")
    log(f"{'Zurueckzuspielen' if a.zaehlen else 'Zurueckgespielt'}: {fertig};  schon gleich: {len(listen['gleich'])};  ohne Ziel: {len(listen['ohne_ziel'])};  Fehler: {len(listen['fehler'])}")
    log(f"Bericht: {rep}")


if __name__ == "__main__":
    main()
