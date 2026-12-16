#!/usr/bin/env python3
"""adv-Ordner der Import-Quelle als WAHR behandeln: resource\\adv wird durch den adv-Ordner der Quelle ersetzt und alles daraus neu nach Export umgewandelt.

Ablauf (nichts wird geloescht - Altes wird in einen Sicherungsordner VERSCHOBEN):
  1. Vergleich (ohne --anwenden): zaehlt/listet, was nur lokal / nur in der Quelle / unterschiedlich gross ist -> Adv_Vergleich.txt
  2. --anwenden:
       a) resource\\adv  und  Export\\<Bild|Spine|Text|Video|Sound>\\adv  -> <Studio>\\..\\Sicherung_adv_<Zeit>\\
       b) Quelle\\adv nach resource\\adv kopieren (nur Dateien, die die fileInfo kennt; alles andere wird gemeldet, nicht kopiert; Groesse wird geprueft)
       c) alles aus resource\\adv neu nach Export umwandeln (wie Studio/Live-Sync, Videos 30-s-Schleife)
Waehrend des Laufs steht die Sperre sync_busy.flag (Studio produziert nichts)."""
__version__ = "1.2.1"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent))
import utf8fix  # noqa
import argparse, json, os, shutil, sys, time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from fileinfo import Manifest
import game_extract as G
from import_source import find_root, exe_dirs, set_busy, log

APP = Path(__file__).resolve().parent
HERE = APP.parent
BER = HERE / "Berichte"; BER.mkdir(exist_ok=True)      # Berichte und Listen (nur zum Lesen fuer dich)
SKIP = (".tmp", ".part", ".download", ".crdownload", ".lock")
KINDS = ("Bild", "Spine", "Text", "Video", "Sound")


def adv_of(root):
    for p in Path(root).iterdir():
        if p.is_dir() and p.name.lower() == "adv":
            return p
    return None


def index(d):
    return {p.relative_to(d).as_posix().lower(): (p, p.stat().st_size) for p in d.rglob("*") if p.is_file() and not p.name.lower().endswith(SKIP)}


def export_vergleich(safe, exp):
    """Schritt 6/6: Export alt (Sicherung) gegen neu erzeugten Export vergleichen -> Adv_Export_Vergleich.txt"""
    log("[6/6] Pruefung Export: alte Sicherung gegen neu erzeugte Dateien")
    old = {}; new = {}
    for k in KINDS:
        for base, dic in ((safe / "Export" / k / "adv", old), (exp / k / "adv", new)):
            if base.exists():
                for q in base.rglob("*"):
                    if q.is_file(): dic[f"{k}/{q.relative_to(base).as_posix().lower()}"] = q.stat().st_size
    nur_alt = sorted(set(old) - set(new)); nur_neu = sorted(set(new) - set(old))
    with open(BER / "Adv_Export_Vergleich.txt", "w", encoding="utf-8") as f:
        f.write(f"Export alt (Sicherung): {len(old)} Dateien, neu: {len(new)} Dateien\n\n--- nur ALT (nicht neu erzeugt; liegt weiter in der Sicherung {safe}) ({len(nur_alt)}) ---\n" + "\n".join("  " + x for x in nur_alt) + f"\n\n--- nur NEU ({len(nur_neu)}) ---\n" + "\n".join("  " + x for x in nur_neu[:2000]) + "\n")
    log(f"Export alt {len(old)} / neu {len(new)} Dateien; nur alt {len(nur_alt)}, nur neu {len(nur_neu)} - Liste: Adv_Export_Vergleich.txt")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--anwenden", action="store_true")
    ap.add_argument("--pruefen", action="store_true", help="nur Schritt 6 nachholen: Export gegen die neueste Sicherung_adv_* vergleichen und eine uebrig gebliebene Sperre sync_busy.flag entfernen (nichts wird umgewandelt)")
    ap.add_argument("--tief", action="store_true", help="auch gleich grosse Dateien Byte fuer Byte (SHA-256) vergleichen")
    a = ap.parse_args()
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    res = Path(cfg["resource"]); exp = Path(cfg["export"]); src = Path(cfg.get("extra_source") or "")
    if not a.pruefen and not src.is_dir():
        sys.exit(f"Import-Quelle nicht gefunden: {src}")
    if a.pruefen:
        sich = sorted(p for p in HERE.parent.glob("Sicherung_adv_*") if p.is_dir())
        if not sich:
            sys.exit("Keine Sicherung_adv_* neben dem Studio-Ordner gefunden.")
        log(f"Nehme die neueste Sicherung: {sich[-1]}")
        try:
            export_vergleich(sich[-1], exp)
        finally:
            set_busy(False)
        log("Sperre sync_busy.flag entfernt (falls sie noch lag). Bericht: Adv_Export_Vergleich.txt")
        return
    sroot = find_root(src); sadv = adv_of(sroot)
    if not sadv:
        sys.exit(f"In der Quelle gibt es keinen adv-Ordner: {sroot}")
    ladv = adv_of(res)
    log("[1/6] Vergleich resource\\adv (com.dmm) gegen adv der Import-Quelle")
    log(f"Quelle: {sadv}")
    log(f"Lokal : {ladv or (res / 'adv')}")
    mf = Manifest(res)
    if not mf:
        sys.exit("fileInfo in resource nicht lesbar - Abbruch (sie bestimmt, was kopiert wird).")
    S = index(sadv); L = index(ladv) if ladv else {}
    nur_l = sorted(set(L) - set(S)); nur_s = sorted(set(S) - set(L)); both = sorted(set(S) & set(L))
    gleich = [k for k in both if S[k][1] == L[k][1]]
    anders = []
    if a.tief:
        import hashlib
        def sha(p):
            h = hashlib.sha256()
            with open(p, "rb") as fh:
                for b in iter(lambda: fh.read(1 << 22), b""): h.update(b)
            return h.hexdigest()
        for i, k in enumerate(gleich, 1):
            if sha(S[k][0]) != sha(L[k][0]): anders.append(k)
            if i % 500 == 0: log(f"  verglichen {i}/{len(gleich)}")
    q_gr = [k for k in both if S[k][1] > L[k][1]]; q_kl = [k for k in both if S[k][1] < L[k][1]]
    unbek = [k for k in S if not mf.known("adv/" + k)]
    leer = [k for k in S if S[k][1] == 0]
    tot = sum(v[1] for v in S.values())
    ex_old = {k: sum(1 for q in (exp / k / "adv").rglob("*") if q.is_file()) for k in KINDS if (exp / k / "adv").exists()}
    rep = BER / "Adv_Vergleich.txt"
    with open(rep, "w", encoding="utf-8") as f:
        f.write(f"Quelle: {sadv}\nLokal : {ladv}\n\nQuelle {len(S)} Dateien ({tot / 1e9:.2f} GB), lokal {len(L)} Dateien\n"
                f"  gleich gross: {len(gleich)}" + (f" (davon Inhalt anders: {len(anders)})" if a.tief else " (Inhalt nicht geprueft, --tief)") + "\n"
                f"  nur lokal (nur in resource\\adv): {len(nur_l)}\n  nur in der Quelle (neu): {len(nur_s)}\n"
                f"  Quelle GROESSER als lokal: {len(q_gr)}\n  Quelle KLEINER als lokal: {len(q_kl)}\n  Quelle leer (0 Byte, wird nicht kopiert): {len(leer)}\n"
                f"  Quelldateien, die die fileInfo nicht kennt (werden NICHT kopiert): {len(unbek)}\n\nExport (adv) enthaelt jetzt: {ex_old or 'nichts'}\n")
        for t, l in (("gleich gross, aber Inhalt anders", anders), ("Quelle KLEINER als lokal", q_kl), ("nur lokal", nur_l), ("fileInfo kennt sie nicht", unbek), ("leer", leer)):
            f.write(f"\n--- {t} ({len(l)}) ---\n" + "\n".join(("  %s  (Quelle %d B, lokal %d B)" % (k, S[k][1], L[k][1])) if t.startswith("Quelle KL") else "  " + k for k in l) + "\n")
    log(f"Quelle {len(S)} Dateien ({tot / 1e9:.2f} GB), lokal {len(L)}: gleich gross {len(gleich)}" + (f" (Inhalt anders: {len(anders)})" if a.tief else "") + f", nur lokal {len(nur_l)}, nur Quelle {len(nur_s)}, Quelle groesser {len(q_gr)}, Quelle KLEINER {len(q_kl)}, leer {len(leer)}, nicht in fileInfo {len(unbek)}")
    log(f"Export (adv) enthaelt jetzt: {ex_old or 'nichts'}")
    log(f"Bericht: {rep}")
    if not a.anwenden:
        return
    free = shutil.disk_usage(res.anchor or str(res)).free
    if free < tot + float(cfg.get("min_free_gb", 5)) * 1e9:
        sys.exit(f"Zu wenig Platz auf dem Laufwerk von resource: frei {free / 1e9:.1f} GB, gebraucht {(tot / 1e9 + cfg.get('min_free_gb', 5)):.1f} GB")
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe = HERE.parent / f"Sicherung_adv_{ts}"
    set_busy(True)
    try:
        log("[2/6] Backup + Loeschen: alter resource\\adv und alter Export\\...\\adv werden nach der Sicherung VERSCHOBEN (= gesichert und aus Resource/Export entfernt)")
        moved = []
        if ladv:
            (safe / "resource").mkdir(parents=True, exist_ok=True); shutil.move(str(ladv), str(safe / "resource" / "adv")); moved.append("resource/adv")
        for k in KINDS:
            d = exp / k / "adv"
            if d.exists():
                (safe / "Export" / k).mkdir(parents=True, exist_ok=True); shutil.move(str(d), str(safe / "Export" / k / "adv")); moved.append(f"Export/{k}/adv")
        log(f"Gesichert nach {safe}: {', '.join(moved)}")
        log('[3/6] resource\\adv durch den adv-Ordner der Import-Quelle ersetzen (kopieren)')
        base = res / (ladv.name if ladv else "adv")
        ok = fail = skip = 0
        for i, (k, (p, sz)) in enumerate(sorted(S.items()), 1):
            real = mf.known("adv/" + k)
            if not real or sz == 0:
                skip += 1; continue
            dst = res / real
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_name(dst.name + ".part")
            try:
                shutil.copyfile(p, tmp)
                if tmp.stat().st_size != sz:
                    raise OSError("Groesse stimmt nicht")
                os.replace(tmp, dst); ok += 1
            except OSError as e:
                fail += 1; log(f"  FEHLER {k}: {e}")
                try: tmp.unlink()
                except OSError: pass
            if i % 200 == 0:
                log(f"  kopiert {i}/{len(S)}"); print("@@P %d Kopieren %d/%d" % (int(40 * i / len(S)), i, len(S)), flush=True)
        log(f"Kopiert: {ok}, uebersprungen (nicht in fileInfo/leer): {skip}, Fehler: {fail}")
        if fail:
            log("ACHTUNG: es gab Kopierfehler - die Umwandlung laeuft trotzdem mit dem, was da ist; Fehler oben pruefen.")
        log('[4/6] Pruefung resource\\adv: ' + str(ok) + ' Dateien aus der Quelle kopiert')
        env_dirs = sorted(exe_dirs())
        os.environ["PATH"] = os.pathsep.join(env_dirs) + os.pathsep + os.environ.get("PATH", "")
        vgm = shutil.which("vgmstream-cli")
        if not shutil.which("ffmpeg"): log("WARNUNG: ffmpeg nicht gefunden - Videos schlagen fehl")
        if not vgm: log("HINWEIS: vgmstream-cli nicht gefunden - Sound wird nur roh kopiert")
        newadv = adv_of(res)
        files = [p for p in newadv.rglob("*") if p.is_file() and not p.name.lower().endswith(SKIP)]
        log(f"[5/6] Umwandeln aus resource\\adv nach Export ({len(files)} Dateien, kann lange dauern); die alten Export-Versionen sind schon weg (liegen in der Sicherung)")
        total, logs, unknown = Counter(), [], []
        with ProcessPoolExecutor(max_workers=int(cfg.get("jobs", 4))) as ex:
            futs = [ex.submit(G.process, str(f), str(res), str(exp), 30.0, vgm, str(res / "fileInfo")) for f in files]
            for i, fu in enumerate(as_completed(futs), 1):
                c, l, u = fu.result(); total.update(c); logs += l; unknown += u
                if i % 50 == 0 or i == len(files):
                    log(f"  umgewandelt {i}/{len(files)}"); print("@@P %d Umwandlung %d/%d" % (40 + int(60 * i / len(files)), i, len(files)), flush=True)
        exp.mkdir(parents=True, exist_ok=True)
        with open(BER / "Adv_Umwandlung_Bericht.txt", "w", encoding="utf-8") as f:
            f.write("ZUSAMMENFASSUNG\n" + "".join(f"  {k}: {v}\n" for k, v in sorted(total.items())) + f"  Nicht erkannt: {len(unknown)}\n\nMELDUNGEN\n" + "\n".join(sorted(logs)) + "\n\nNICHT ERKANNT\n" + "\n".join(sorted(unknown)) + "\n")
        export_vergleich(safe, exp)
        log(f"Fertig: {dict(total)} | Bericht: Adv_Umwandlung_Bericht.txt | Sicherung (zum Loeschen, wenn alles passt): {safe}")
    finally:
        set_busy(False)


if __name__ == "__main__":
    main()
