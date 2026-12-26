#!/usr/bin/env python3
"""Englische Skripttexte aus der Sicherung zurueck in den unkonvertierten resource-Ordner (com.dmm...\\files\\resource\\adv\\scenario).

Quelle : Sicherung_adv_<Zeit>\\Export\\Text\\adv\\scenario\\*.evsc   (die alten, umgewandelten Skripte; Text = englisch)
Ziel   : <resource>\\adv\\scenario\\<name>.evsc.bytes               (Unity-Buendel mit dem TextAsset <name>.evsc)
Ablauf : Je Datei wird die Sprache des Textes bestimmt (Kana/Ideogramme gegen lateinische Saetze). Nur Dateien, deren Text ENGLISCH ist, werden
         zurueckgespielt: das TextAsset im vorhandenen Buendel wird durch das alte Skript ersetzt (Buendel neu verpackt, LZ4).
         Das jetzige Buendel (chinesisch aus dem Import) wird vorher unveraendert nach Backup_Text_Chinese_<Zeit>\\resource\\adv\\scenario kopiert.
         Nichts wird geloescht. Export wird NICHT angefasst (neu umwandeln = Adv_Neu_Aus_Import-Schritt 'umwandeln' bzw. Studio-Sync).
Zusatz : Liegt Handy_Text\\scenario (Kopie vom Handy, Handy_Text_Pruefen.bat) neben dem Programm, werden dort ENGLISCHE Buendel, deren Gegenstueck in resource nicht englisch ist
         (z. B. weil die Sicherung nur japanisch hatte), unveraendert nach resource kopiert (das alte Buendel vorher ebenfalls nach Sicherung_Text_Chinesisch).
Aufruf : adv_text_english.py [--zaehlen] [--sicherung <Ordner>]     (--zaehlen: nur zaehlen/Bericht, nichts schreiben)"""
__version__ = "0.1.0"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent))
import utf8fix  # noqa
import argparse, json, os, re, shutil, stat, sys, time
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parent
HERE = APP.parent
BER = HERE / "Reports"; BER.mkdir(exist_ok=True)      # Berichte und Listen (nur zum Lesen fuer dich)
DAT = HERE / "Data"; DAT.mkdir(exist_ok=True)          # Daten des Studios (Merker, Bot-Listen, Handy-Kopie)
def _d(n):
    """Daten\\<n>; liegt sie nur noch am alten Platz (Hauptordner), wird die benutzt (bis aufraeumen.py sie verschoben hat)."""
    return HERE / n if (not (DAT / n).exists() and (HERE / n).exists()) else DAT / n


def log(s):
    print(f"[{datetime.now():%H:%M:%S}] {s}", flush=True)


KANA = re.compile(r"[぀-ヿｦ-ﾟ]")
HAN = re.compile(r"[㐀-䶿一-鿿]")
SATZ = re.compile(r"[A-Za-z][A-Za-z0-9 ',.!?;:\-’…\"()]{24,}")


def sprache(data):
    """-> ('en'|'zh'|'ja'|'empty'|'mixed', Zeichen latein, Zeichen cjk). Nur der Text der Datei (UTF-8-Zeichenketten) zaehlt."""
    t = data.decode("utf-8", "ignore")
    lat = sum(len(m) for m in SATZ.findall(t) if m.count(" ") >= 3)
    kana = len(KANA.findall(t)); han = len(HAN.findall(t)); cjk = kana + han
    if lat == 0 and cjk == 0: return "empty", lat, cjk
    if cjk == 0: return "en", lat, cjk
    if lat >= 3 * cjk: return "en", lat, cjk
    if cjk >= 3 * lat: return ("ja" if kana > han * 0.05 else "zh"), lat, cjk
    return "mixed", lat, cjk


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
    ap.add_argument("--count", "--zaehlen", dest="zaehlen", action="store_true")
    ap.add_argument("--backup", "--sicherung", dest="sicherung", metavar="BACKUP")
    a = ap.parse_args()
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    res = Path(cfg["resource"])
    if a.sicherung: sich = Path(a.sicherung)
    else:
        c = sorted(p for p in HERE.parent.glob("Sicherung_adv_*") if p.is_dir())
        if not c: sys.exit("No Sicherung_adv_* backup found next to the Studio folder.")
        sich = c[-1]
    src = sich / "Export/Text/adv/scenario"
    if not src.is_dir(): sys.exit(f"Missing in the backup: {src}")
    dst = None
    for p in res.iterdir():
        if p.is_dir() and p.name.lower() == "adv":
            for q in p.iterdir():
                if q.is_dir() and q.name.lower() == "scenario": dst = q
    if dst is None: sys.exit(f"{res}\\adv\\scenario not found")
    log(f"Backup: {sich}"); log(f"Target   : {dst}")
    if not a.zaehlen:       # Reste eines abgebrochenen frueheren Laufs (eigene Zwischendateien) entfernen
        for p in dst.glob("*.evsc.bytes.tmp"):
            try: p.unlink()
            except OSError: pass
    ziel = {p.name.lower(): p for p in dst.iterdir() if p.is_file()}
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    zh_dir = HERE.parent / f"Backup_Text_Chinese_{stamp}" / "resource" / "adv" / "scenario"
    files = sorted(src.glob("*.evsc"))
    log(f"{len(files)} old scripts in the backup")
    from collections import Counter
    zaehl = Counter(); listen = {k: [] for k in ("zh", "ja", "mixed", "empty", "without target", "errors", "already the same", "from the phone")}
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
                    listen["without target"].append(f.stem); continue
                e, o, t, cur = text_von_buendel(tz)
                if o is None:
                    listen["errors"].append(f.stem + " (no TextAsset in the bundle)"); continue
                if cur == data:
                    listen["already the same"].append(f.stem); continue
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
                    shutil.copy2(kopie, tz); listen["errors"].append(f.stem + " (cross-check failed, original copied back)"); continue
                fertig += 1
            except Exception as ex:  # noqa: BLE001
                listen["errors"].append(f"{f.stem}: {type(ex).__name__}: {ex}")
            if i % 200 == 0: log(f"  {i}/{len(files)}  restored: {fertig}")
        hd = _d("Phone_Text") / "scenario"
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
                        listen["from the phone"].append(hf.name); continue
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
                    listen["from the phone"].append(hf.name)
                except Exception as ex:  # noqa: BLE001
                    listen["errors"].append(f"{hf.name} (phone): {type(ex).__name__}: {ex}")
    finally:
        if not a.zaehlen:
            try:
                if busy.exists(): busy.unlink()
            except OSError: pass
    rep = BER / "Adv_Text_English_Report.txt"
    with open(rep, "w", encoding="utf-8") as fh:
        fh.write(f"Adv_Text_English {__version__}  {datetime.now():%Y-%m-%d %H:%M:%S}  ({'only counted' if a.zaehlen else 'applied'})\nBackup: {sich}\nTarget: {dst}\n")
        if not a.zaehlen: fh.write(f"Chinese bundles backed up in: {zh_dir.parent.parent.parent}\n")
        fh.write(f"\nLanguage of the old scripts: {dict(zaehl)}\n{'to restore' if a.zaehlen else 'restored'} (English, different from now): {fertig}\n")
        for k, v in listen.items():
            fh.write(f"\n=== {k}: {len(v)} ===\n")
            for n in v: fh.write(n + "\n")
    log(f"Language: {dict(zaehl)}")
    log(f"{'To restore' if a.zaehlen else 'Restored'}: {fertig};  already the same: {len(listen['already the same'])};  without target: {len(listen['without target'])};  errors: {len(listen['errors'])}")
    log(f"Report: {rep}")


if __name__ == "__main__":
    main()
