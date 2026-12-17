#!/usr/bin/env python3
"""
Live-Sync: holt neu heruntergeladene Dateien per ADB vom Handy in den PC-Ordner 'resource'
und konvertiert sie sofort nach Export (game_extract.py). Parallel zum StoryBot laufen lassen.
Neue Dateien werden erst geholt, wenn sie in zwei Abfragen hintereinander vorhanden waren
(dann sind sie fertig heruntergeladen). Strg+C beendet.
"""
__version__ = "6.3.1"      # Programmversion, bei JEDER Änderung erhöhen (siehe Aenderungen.txt)
import argparse, os, re, shutil, subprocess, sys, time
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); import paths      # 17.12.: Tools/GameData of the install folder
import sys as _sys0
_sys0.path.insert(0, str(Path(__file__).resolve().parent)); _sys0.path.insert(0, str(Path(__file__).resolve().parent / "story"))
import resource_regeln as RR      # Regeln (11.12.): JP-Fassung / Global-Fassung / Skripte englisch + JP-Ablauf

APP = Path(__file__).resolve().parent        # Ordner "programme" (hier liegen die Programme)
HERE = APP.parent                                 # Studio-Ordner (Einstellungen, Merker, Logs, Vorlagen, tools)
BER = HERE / "Berichte"; BER.mkdir(exist_ok=True)      # Berichte und Listen (nur zum Lesen fuer dich)
FLAG = HERE / "sync_now.flag"
BUSY = HERE / "sync_busy.flag"
TOOLS = paths.TOOLS
TOOLS2 = paths.TOOLS
PKG = "com.dmm.johren.ntk.legeclo"
PHONE_DIR = f"/sdcard/Android/data/{PKG}/files/resource"
BASE = HERE.parent
DEF_LOCAL = paths.resource_dir() or (paths.GAME_DATA / PKG / "files" / "resource")
DEF_OUT = HERE / "Export"


def log(s):
    print(f"[{datetime.now():%H:%M:%S}] {s}", flush=True)


def find_adb():
    p = shutil.which("adb")
    if p:
        return p
    for c in (paths.TOOLS / "adb" / "platform-tools" / "adb.exe", paths.TOOLS / "adb" / "platform-tools" / "adb.exe"):
        if c.exists():
            return str(c)
    sys.exit("adb nicht gefunden (platform-tools). Einmal den StoryBot im Studio starten, dann laedt er adb.")


def exe_dirs():
    d = set()
    for n in ("ffmpeg", "ffprobe", "vgmstream-cli"):
        if shutil.which(n):
            continue
        for T in (TOOLS, TOOLS2):
            hit = next(iter(T.rglob(n + ".exe")), None) if T.exists() else None
            if hit:
                d.add(str(hit.parent))
                break
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", type=Path, default=DEF_LOCAL)
    ap.add_argument("--out", type=Path, default=DEF_OUT)
    ap.add_argument("--interval", type=int, default=20)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--loop", type=float, default=30, help="Videos auf N Sekunden loopen (0 = aus, Original ca. 1 s)")
    ap.add_argument("--serial", default=None)
    ap.add_argument("--once", action="store_true", help="Einmal-Durchlauf (fuer den Rundlauf): alles Offene holen, einsortieren, exportieren und beenden, sobald nichts mehr offen ist")
    a = ap.parse_args()
    if a.serial and ":" in a.serial:                      # Emulator (BlueStacks): erst verbinden
        subprocess.run([find_adb(), "connect", a.serial], capture_output=True)
    if not a.serial:
        # Mehrere Geraete (z. B. Handy per USB UND Emulator) ohne Seriennummer: adb bricht mit 'more than one device/emulator' ab.
        # Dann wird das Geraet genommen, auf dem der Spiel-Ordner lesbar ist - gibt es genau eines; sonst Abbruch mit Hinweis (keine Raterei).
        try:
            o_ = subprocess.run([find_adb(), "devices"], capture_output=True, text=True, timeout=30).stdout
            devs_ = [l.split()[0] for l in o_.splitlines()[1:] if l.strip().endswith("device")]
        except (OSError, subprocess.TimeoutExpired):
            devs_ = []
        if len(devs_) > 1:
            ok_ = [d_ for d_ in devs_ if subprocess.run([find_adb(), "-s", d_, "shell", "ls", PHONE_DIR], capture_output=True, text=True, timeout=60).returncode == 0]
            if len(ok_) == 1:
                a.serial = ok_[0]; log(f"Mehrere Geraete ({', '.join(devs_)}) - Spiel-Ordner nur auf {a.serial} lesbar, nehme dieses.")
            else:
                sys.exit(f"Mehrere Geraete verbunden ({', '.join(devs_)}), Spiel-Ordner auf {len(ok_)} davon lesbar - bitte in config.json 'adb_serial' setzen (z. B. 127.0.0.1:6610).")
    adb = [find_adb()] + (["-s", a.serial] if a.serial else [])
    env = os.environ.copy()
    env["PATH"] = os.pathsep.join(sorted(exe_dirs())) + os.pathsep + env.get("PATH", "")
    vgm = shutil.which("vgmstream-cli", path=env["PATH"]) or "vgmstream-cli"

    def run(*args, **kw):
        t = kw.pop("timeout", 120 if args and args[0] == "pull" else 90)
        try:
            return subprocess.run(adb + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=t, **kw)
        except subprocess.TimeoutExpired:
            log(f"adb hat nicht geantwortet ({' '.join(args)[:60]} ... nach {t} s) - starte adb neu")
            subprocess.run(adb[:1] + ["kill-server"], capture_output=True, timeout=30)
            subprocess.run(adb[:1] + ["start-server"], capture_output=True, timeout=30)
            return subprocess.CompletedProcess(args, 1, "", "timeout")

    r = run("shell", "ls", PHONE_DIR)
    if r.returncode != 0 or not r.stdout.strip():
        sys.exit(f"Handy-Ordner nicht lesbar ({PHONE_DIR}).\n{r.stdout}{r.stderr}\n"
                 "-> Dann geht Live-Sync auf diesem Geraet nicht; bitte Bescheid sagen.")
    log(f"Handy-Ordner lesbar. Lokal: {a.local}")

    def phone_files():
        r = run("shell", f"cd '{PHONE_DIR}' && find . -type f")
        return {l.strip()[2:] for l in r.stdout.splitlines() if l.startswith("./")}

    def _parse_sizes(text):
        out = {}
        for ln in text.splitlines():
            parts = ln.strip().split(" ", 1)
            if len(parts) == 2 and parts[0].isdigit():
                nm = parts[1][2:] if parts[1].startswith("./") else parts[1]
                out[nm] = int(parts[0])
        return out

    def _count(rel, shallow=False):
        r = run("shell", f"cd '{PHONE_DIR}' && find '{rel}' {'-maxdepth 1 ' if shallow else ''}-type f | wc -l")
        try:
            return int(r.stdout.strip().split()[0])
        except (ValueError, IndexError):
            return -1

    def _stat(rel, shallow=False):
        r = run("shell", f"cd '{PHONE_DIR}' && find '{rel}' {'-maxdepth 1 ' if shallow else ''}-type f -exec stat -c '%s %n' {{}} +")
        return _parse_sizes(r.stdout)

    CHARS = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_"

    def _prefix(rel, pre, depth=0):
        """Dateien in rel mit Namensanfang pre; solange die Ausgabe gekappt wird, immer feiner nach Anfangsbuchstaben zerlegen."""
        pat = f"-name '{pre}*' " if pre else ""
        r = run("shell", f"cd '{PHONE_DIR}' && find '{rel}' -maxdepth 1 -type f {pat}| wc -l")
        try:
            want = int(r.stdout.strip().split()[0])
        except (ValueError, IndexError):
            want = -1
        if want == 0:
            return {}
        r = run("shell", f"cd '{PHONE_DIR}' && find '{rel}' -maxdepth 1 -type f {pat}-exec stat -c '%s %n' {{}} +")
        got = _parse_sizes(r.stdout)
        if want < 0 or len(got) >= want or depth >= 12:
            if len(got) < want:
                log(f"  Warnung: {rel}/{pre}*: nur {len(got)} von {want} Dateien gelistet")
            return got
        res = {}
        for ch in CHARS:
            res.update(_prefix(rel, pre + ch, depth + 1))
        return res

    def _stat_flat(rel):
        return _prefix(rel, "")

    split_mode = {"on": False}

    def _scan(rel, depth=0):
        """Liste von rel; ist die Ausgabe kuerzer als die echte Dateizahl (adb kappt lange Ausgaben), wird in Unterordner zerlegt."""
        want = _count(rel)
        got = _stat(rel)
        if want < 0 or len(got) >= want:
            return got
        if depth >= 4:
            log(f"  Warnung: {rel}: nur {len(got)} von {want} Dateien gelistet")
            return got
        split_mode["on"] = True
        res = _stat_flat(rel)
        r = run("shell", f"cd '{PHONE_DIR}' && find '{rel}' -mindepth 1 -maxdepth 1 -type d")
        for d in [x.strip() for x in r.stdout.splitlines() if x.strip()]:
            res.update(_scan(d[2:] if d.startswith("./") and rel == "." else d, depth + 1))
        return res

    def phone_sizes():
        """rel -> Groesse in Bytes. Fuer Android-Ordner mit sehr vielen Dateien wird in Teilordner zerlegt (sonst fehlen Dateien)."""
        res = _scan(".")
        if res:
            return res
        r = run("shell", f"cd '{PHONE_DIR}' && find . -type f -exec ls -l {{}} +")
        out = {}
        for ln in r.stdout.splitlines():
            m = re.match(r"\S+\s+\d+\s+\S+\s+\S+\s+(\d+)\s+\S+\s+\S+\s+\./(.+)$", ln.strip())
            if m:
                out[m.group(2)] = int(m.group(1))
        return out

    def local_size(rel):
        try:
            return (a.local / rel).stat().st_size
        except OSError:
            return -1

    def set_busy(on):
        try:
            if on:
                BUSY.write_text(str(time.time()), encoding="utf-8")
            elif BUSY.exists():
                BUSY.unlink()
        except OSError:
            pass

    local_have = {p.relative_to(a.local).as_posix() for p in a.local.rglob("*") if p.is_file()}
    try:                                 # fileInfo des PCs: Handy-Dateien, die dort unter anderem Pfad stehen und lokal schon vorhanden sind, nicht erneut holen
        from fileinfo import Manifest
        mf_ = Manifest(a.local)
    except Exception:                    # noqa: BLE001
        mf_ = None

    def covered(rel, sz):
        """Handy-Datei <rel> (nicht in der fileInfo) gehoert laut fileInfo an einen anderen Pfad, und dort liegt lokal schon eine mindestens gleich grosse Datei.
        Der Import-Aufraeumer (repair) wuerde die geholte Datei dort wieder wegwerfen - sie jedes Mal neu zu holen und umzuwandeln waere sinnlos."""
        if not mf_ or rel in mf_.paths:
            return False
        tgt = mf_.place(rel)
        return bool(tgt) and tgt != rel and local_size(tgt) >= sz
    unz_ = set()

    def dest(rel):
        """Zielpfad (resource UND Export) laut fileInfo: steht der Handy-Pfad dort drin, bleibt er; sonst der eindeutige fileInfo-Pfad zum Dateinamen;
        sonst unveraendert, aber gemeldet (sync_unzugeordnet.txt)."""
        if not mf_:
            return rel
        k = mf_.known(rel)
        if k:
            return k
        t = mf_.place(rel)
        if t:
            return t
        if rel not in unz_:
            unz_.add(rel)
            log(f"  WARNUNG: {rel} steht nicht in der fileInfo (Ablage wie auf dem Handy) - siehe sync_unzugeordnet.txt")
            try:
                with open(BER / "sync_unzugeordnet.txt", "a", encoding="utf-8") as uf:
                    uf.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {rel}\n")
            except OSError:
                pass
        return rel
    log(f"Lokal vorhanden: {len(local_have)} Dateien")
    RG = RR.Regeln(HERE, a.local, log)
    if RG.aktiv:
        log(f"Regeln aktiv (JP-Ordner {RG.jp_root}): JP-Fassung bleibt, ui = Handy-Fassung, Skripte = englischer Text + JP-Ablauf")
    expected = {}                        # rel -> Groesse der (ggf. gemischten) Datei im Zwischenordner
    skript_info = {}
    fails = {}                           # rel -> Fehlversuche; ab 5 wird die Datei nicht mehr blockierend behandelt
    last_beat = 0.0
    pending = {}                         # rel -> Groesse beim letzten Durchlauf (stabil = fertig heruntergeladen)
    empty_n = 0
    batch_dir = HERE / "sync_batch"
    set_busy(False)
    try:
        while True:
            flag_ = FLAG.exists()
            forced = flag_ or a.once                       # Einmal-Durchlauf: ohne Zwei-Abfragen-Wartezeit (Gegenpruefung nach 2 s)
            if flag_:
                try:
                    FLAG.unlink()
                except OSError:
                    pass
                log("Sync erzwungen - pruefe Handy sofort (ohne Wartezeit)")
            sizes = phone_sizes()
            if not sizes:
                empty_n += 1
                if a.once and empty_n >= 3:
                    set_busy(False)
                    sys.exit("Handy lieferte dreimal keine Dateiliste (gesperrt/getrennt?) - Durchlauf abgebrochen.")
                log("Handy lieferte keine Dateiliste (gesperrt/getrennt?) - versuche es spaeter erneut")
                time.sleep(max(1, int(a.interval)))
                continue
            empty_n = 0
            # Kandidaten: neu auf dem Handy ODER lokal vorhanden, aber andere Dateigroesse (neu/ueberschrieben/unvollstaendig)
            if time.time() - last_beat > 300 or forced:           # Lebenszeichen, damit man sieht, dass der Sync wirklich pruft
                last_beat = time.time()
                n_new = sum(1 for rel, sz in sizes.items() if rel not in local_have and not covered(rel, sz))
                n_diff = sum(1 for rel, sz in sizes.items() if rel in local_have and local_size(rel) < sz and not rel.lower().startswith('adv/scenario/'))
                n_real = sum(1 for rel, sz in sizes.items() if rel in local_have and not rel.lower().startswith('adv/scenario/') and RG.holen(rel, sz, local_size(rel)))      # nach den Regeln wirklich zu holen
                log(f"Pruefung: {len(sizes)} Dateien auf dem Handy, {n_new} neu, {n_real} mit anderer Groesse (werden geholt), {max(0, n_diff - n_real)} weitere weichen ab, bleiben aber (JP-Fassung gilt), {len(local_have)} lokal")
            # Kandidaten nach den Regeln (resource_regeln.py): JP-Dateien werden nie ersetzt (fehlende kommen aus dem JP-Ordner), ui = Handy-Fassung (andere Groesse), Skripte nur wenn lokal nicht englisch und
            # das Handy-Skript englisch ist; alles andere wie bisher (fehlt lokal oder Handy-Datei groesser). Ohne erreichbaren JP-Ordner gelten die alten Regeln.
            cand = {rel for rel, sz in sizes.items() if RG.holen(rel, sz, local_size(rel) if rel in local_have else -1)}
            RG.speichern()
            n_cov = 0
            if mf_:
                cov_ = {rel for rel in cand if covered(rel, sizes[rel])}
                n_cov = len(cov_)
                cand -= cov_
            if n_cov and not getattr(main, "_cov_logged", False):
                main._cov_logged = True
                log(f"{n_cov} Handy-Dateien liegen laut fileInfo unter anderem Pfad und sind lokal schon (gleich gross oder groesser) vorhanden - werden nicht erneut geholt")
            cand = {rel for rel in cand if fails.get(rel, 0) < 5}
            changed = {rel for rel in cand if rel in local_have}
            if a.once and not cand:
                log("Einmal-Durchlauf: alles geholt, einsortiert und exportiert - nichts mehr offen, beende.")
                set_busy(False)
                break
            if forced:
                log(f"Groessenvergleich: {len(sizes)} Dateien auf dem Handy, {len(cand) - len(changed)} neu, {len(changed)} mit anderer Groesse")
                for rel in sorted(changed)[:20]:
                    log(f"  abweichend: {rel} (Handy {sizes[rel]} B, lokal {local_size(rel)} B)")
                if cand:
                    set_busy(True)
                    time.sleep(2)
                    s2 = phone_sizes()
                    ready = sorted(rel for rel in cand if s2.get(rel) == sizes[rel])
                else:
                    ready = []
                    log("Erzwungener Sync: alles vollstaendig und gleich gross")
            else:
                ready = sorted(rel for rel in cand if pending.get(rel) == sizes[rel])      # zweimal gleich gross = fertig
            pending = {rel: sizes[rel] for rel in cand}
            set_busy(bool(cand))                    # Studio reiht waehrend des Syncs nichts in die Produktion ein
            if ready:
                shutil.rmtree(batch_dir, ignore_errors=True)
                got = []
                _tot_b = max(1, sum(sizes[r_] for r_ in ready))
                _done_b = 0
                for rel in ready:
                    dst = batch_dir / dest(rel)
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    ok = False
                    for attempt in range(3):
                        r = run("pull", f"{PHONE_DIR}/{rel}", str(dst))
                        if r.returncode == 0 and dst.exists() and dst.stat().st_size == sizes[rel]:
                            ok = True
                            break
                        log(f"  {rel}: Uebertragung unvollstaendig (Versuch {attempt + 1}/3)")
                    if ok:
                        got.append(rel)
                    _done_b += sizes[rel]
                    print("@@P %d Uebertragung %d/%d" % (int(85 * _done_b / _tot_b), len(got), len(ready)), flush=True)
                for rel in ready:
                    if rel not in got:
                        fails[rel] = fails.get(rel, 0) + 1
                        if fails[rel] == 5:
                            log(f"  {rel}: 5x fehlgeschlagen - wird vorerst uebergangen")
                log(f"{len(got)} Dateien geholt und auf Groesse geprueft ({len([x for x in got if x in changed])} davon ersetzt), konvertiere ...")
                if RG.aktiv:             # Skripte: englisch? dann mit dem JP-Ablauf mischen, sonst nicht uebernehmen (lokales Englisch bleibt)
                    for rel in [x for x in got if RR.ist_skript(x)]:
                        bd_ = batch_dir / dest(rel)
                        ok_, txt_ = RG.skript_vorbereiten(bd_, rel, sizes[rel])
                        if ok_:
                            expected[rel] = bd_.stat().st_size; skript_info[rel] = txt_
                        else:
                            got.remove(rel)
                            log(f"  Skript {rel}: nicht uebernommen ({txt_})")
                    RG.speichern()
                if got:
                    try:
                        subprocess.run([sys.executable, "-u", str(APP / "game_extract.py"), str(batch_dir),
                                        str(a.out), "--jobs", str(a.jobs), "--vgmstream", vgm]
                                       + (["--loop", str(a.loop)] if a.loop else []) + (["--overwrite"] if any(x in changed for x in got) else []) + (["--manifest", str(a.local / "fileInfo")] if mf_ else []),
                                       env=env, timeout=3600)
                    except subprocess.TimeoutExpired:
                        log("Umwandlung nach 60 Minuten abgebrochen (haengt?) - die Dateien werden trotzdem einsortiert")
                    try:
                        rep = (a.out / "bericht.txt").read_text(encoding="utf-8", errors="replace")
                        with open(a.out / "sync_bericht.txt", "a", encoding="utf-8") as bf:
                            bf.write(f"\n=== {datetime.now():%Y-%m-%d %H:%M:%S} ({len(got)} Dateien) ===\n{rep}")
                    except OSError:
                        pass
                    for rel in got:
                        d_ = dest(rel)
                        dst = a.local / d_
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        if dst.exists():
                            dst.unlink()
                        shutil.move(str(batch_dir / d_), str(dst))
                        if local_size(d_) == expected.get(rel, sizes[rel]):
                            if d_ == rel:
                                local_have.add(rel)
                            if rel in skript_info:
                                RG.merke(rel, dst, "MISCH" if "gemischt" in skript_info[rel] else "QUELLE", f"Handy: {skript_info[rel]}")
                                log(f"  Skript {rel}: {skript_info[rel]}")
                        else:
                            local_have.discard(rel)
                            fails[rel] = fails.get(rel, 0) + 1
                            log(f"  {rel}: Groesse nach dem Einsortieren falsch - wird erneut geholt")
                    RG.speichern()
                    log("Fertig, Dateien nach 'resource' einsortiert.")
                    print("@@P 100 Fertig", flush=True)
                shutil.rmtree(batch_dir, ignore_errors=True)
                if len(got) == len(ready) and not (cand - set(ready)):
                    set_busy(False)
            for _ in range(max(1, int(a.interval))):    # in 1-s-Schritten warten, damit "Sync jetzt" sofort greift
                if FLAG.exists():
                    break
                time.sleep(1)
    except KeyboardInterrupt:
        log("Beendet.")
    finally:
        if a.once:
            set_busy(False)


if __name__ == "__main__":
    main()
