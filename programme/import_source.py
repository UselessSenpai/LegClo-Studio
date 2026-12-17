#!/usr/bin/env python3
"""
Zusaetzliche Quelle: ergaenzt den 'resource'-Ordner um Dateien aus einem fremden Android-Ressourcenordner
und konvertiert sie wie Live-Sync nach Export (game_extract.py).

Regeln:
  - Es wird ergaenzt. Existiert eine Datei lokal schon, wird sie nur durch eine GROESSERE (= vollstaendigere) Quelldatei ersetzt, sonst bleibt sie.
  - Nichts wird geloescht, die Quelle wird nur gelesen.
  - Zielpfade bleiben immer unterhalb von 'resource'.
  - Waehrend des Imports steht die Sperre sync_busy.flag (Studio produziert dann nichts).
"""
__version__ = "6.1.9"      # Programmversion, bei JEDER Änderung erhöhen (siehe Aenderungen.txt)
import argparse, os, shutil, subprocess, sys, time
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); import paths      # 17.12.: Tools/GameData of the install folder
from fileinfo import Manifest  # noqa  (fileInfo = Wahrheit fuer die Ablage; auch von live_sync aus import_source importiert)

APP = Path(__file__).resolve().parent        # Ordner "programme" (hier liegen die Programme)
HERE = APP.parent                                 # Studio-Ordner (Einstellungen, Merker, Logs, Vorlagen, tools)
BER = HERE / "Berichte"; BER.mkdir(exist_ok=True)      # Berichte und Listen (nur zum Lesen fuer dich)
BUSY = HERE / "sync_busy.flag"
TOOLS = paths.TOOLS
TOOLS2 = paths.TOOLS
SKIP_SUFFIX = (".tmp", ".part", ".download", ".crdownload", ".lock")


def log(s):
    print(f"[{datetime.now():%H:%M:%S}] {s}", flush=True)


def _ist_skript(rel):
    return str(rel).replace("\\", "/").lower().startswith("adv/scenario/")


def _skript_ersetzen(src, dst):
    """Skript-Buendel (adv/scenario): darf die Quelle die lokale Datei ersetzen?
    REGEL: ein lokales ENGLISCHES Skript wird nie ueberschrieben (auch nicht durch groessere japanische Quelle).
    Ersetzt wird nur: Quelle englisch und lokal nicht englisch - oder gleiche Sprache und Quelle groesser (wie bei allen Dateien).
    Bei jedem Zweifel/Fehler (Sprache nicht bestimmbar, Buendel nicht lesbar) bleibt die lokale Datei."""
    try:
        from adv_text_englisch import sprache, text_von_buendel
        _e, o1, _t, d1 = text_von_buendel(src)
        _e, o2, _t, d2 = text_von_buendel(dst)
        if o1 is None or o2 is None:
            return False
        s1, s2 = sprache(d1)[0], sprache(d2)[0]
        if s2 == "en":
            return False
        if s1 == "en":
            return True
        return Path(src).stat().st_size > Path(dst).stat().st_size
    except Exception:  # noqa: BLE001
        return False


def exe_dirs():
    d = set()
    for n in ("ffmpeg", "ffprobe", "vgmstream-cli"):
        p = shutil.which(n)
        if p:
            d.add(str(Path(p).parent))
    for base in (TOOLS, TOOLS2, paths.TOOLS):
        if base.exists():
            for p in base.rglob("*.exe"):
                if p.name.lower() in ("ffmpeg.exe", "ffprobe.exe", "vgmstream-cli.exe"):
                    d.add(str(p.parent))
    return d


def find_root(src: Path) -> Path:
    """Findet das Verzeichnis, das dem Spiel-Ordner 'resource' entspricht (auch wenn ein hoeherer Ordner gewaehlt wurde)."""
    if src.name.lower() == "resource":
        return src
    best = None
    for p in src.rglob("resource"):
        if p.is_dir() and (best is None or len(p.parts) < len(best.parts)):
            best = p
    return best or src


KNOWN_TOP = {"characters", "adv", "sound", "movie", "video", "still", "back", "bgm", "image", "ui", "spine", "effect", "story", "scenario"}


def known_dirs(local_root):
    k = set(KNOWN_TOP)
    try:
        k |= {q.name.lower() for q in local_root.iterdir() if q.is_dir()}
    except OSError:
        pass
    return k


def dir_index(local_root, mf=None):
    """Alle Ordner von 'resource' (auch tief verschachtelte) und die Ordner laut fileInfo: Name (klein) -> Menge der Pfade (Tupel, Originalschreibweise).
    legit = Ordnernamen, die laut fileInfo/lokal wirklich doppelt hintereinander vorkommen (X/X), die also nicht zusammengefasst werden duerfen."""
    idx, legit = {}, set()
    def add(parts):
        for i in range(len(parts)):
            idx.setdefault(parts[i].lower(), set()).add(tuple(parts[:i + 1]))
            if i and parts[i].lower() == parts[i - 1].lower():
                legit.add(parts[i].lower())
    try:
        for dp, dn, _ in os.walk(local_root):
            rp = Path(dp).relative_to(local_root).parts
            for d in dn:
                add(list(rp) + [d])
    except OSError:
        pass
    if mf:
        for n in mf.paths:
            add(n.split("/")[:-1])
    return idx, legit


def _unique_dir(idx, name):
    c = idx.get(name.lower()) if idx else None
    return list(next(iter(c))) if c and len(c) == 1 else None


def norm_rel(rel, src_name, known, mf=None, idx=None, legit=frozenset()):
    """Gleicht den Quellpfad an den Aufbau von 'resource' an: ueberzaehlige Ordner vorne weg, doppelte Ordner zusammenfassen
    (worldmap/worldmap -> worldmap), und ein gewaehlter Unterordner (auch tief verschachtelt, z. B. ui/worldmap) kommt an seinen vorhandenen Platz:
    ist der Ordner schon da, werden nur die Inhalte hineinkopiert."""
    if mf:
        pl = mf.place(rel.as_posix())
        if pl:
            return Path(pl)
    parts = list(rel.parts)
    low = [x.lower() for x in parts]

    def is_top(x):                               # Ordner liegt direkt unter resource
        return any(len(q) == 1 for q in (idx or {}).get(x, ()))

    def nested(x):                               # eindeutiger tiefer liegender Ordner dieses Namens
        u = _unique_dir(idx, x)
        return u if u and len(u) > 1 else None
    if low:
        for k, x in enumerate(low[:-1]):
            if is_top(x):
                parts = parts[k:]; break
            n_ = nested(x)
            if n_:
                parts = n_ + parts[k + 1:]; break
            if x in known:
                parts = parts[k:]; break
        else:
            if is_top(src_name.lower()) or src_name.lower() in known:
                parts = [src_name] + parts
            elif nested(src_name):
                parts = nested(src_name) + parts
    i = 0
    while i < len(parts) - 2:                    # X/X/... -> X/... (nur Ordner, nie der Dateiname; ausser das Spiel hat wirklich X/X)
        if parts[i].lower() == parts[i + 1].lower() and parts[i].lower() not in legit:
            del parts[i]
        else:
            i += 1
    return Path(*parts)


def repair(local_root):
    """Raeumt falsch einsortierte Dateien in 'resource' auf. 1) laut fileInfo: Datei nicht dort, wo das Spiel sie erwartet -> an den richtigen Pfad
    (bei Duplikaten bleibt die groessere Datei, die kleinere wird geloescht). 2) ohne fileInfo: doppelte Ordner X/X/..."""
    mf = Manifest(local_root)
    if mf:
        moved = dup = 0
        dupdir = HERE / "import_duplikate"
        if dupdir.exists():                         # Altlast frueherer Versionen (geparkte kleinere Duplikate): nicht mehr noetig
            shutil.rmtree(dupdir, ignore_errors=True)
            log("Alter Ordner import_duplikate geleert.")
        for f in sorted(local_root.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(local_root).as_posix()
            if rel == "fileInfo" or rel in mf.paths:
                continue
            tgt = mf.place(rel)
            if not tgt or tgt == rel:
                continue
            dst = local_root / tgt
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():
                loser = f if f.stat().st_size <= dst.stat().st_size else dst
                keep = dst if loser is f else f
                loser.unlink()                      # kleinere (unvollstaendigere) Kopie wird verworfen
                if keep is f:
                    shutil.move(str(f), str(dst))
                dup += 1
            else:
                shutil.move(str(f), str(dst))
                moved += 1
        for d in sorted((q for q in local_root.rglob("*") if q.is_dir()), key=lambda q: -len(q.parts)):
            try:
                d.rmdir()                       # nur leere Ordner
            except OSError:
                pass
        log(f"Aufgeraeumt (fileInfo): {moved} Dateien an den richtigen Pfad verschoben, {dup} kleinere Duplikate verworfen.")
        return
    _repair_double(local_root)


def _repair_double(local_root):
    """Raeumt doppelt verschachtelte Ordner in 'resource' auf (X/X/... -> X/..., auf jeder Tiefe); bei Namensgleichheit gewinnt die groessere Datei."""
    moved = 0
    _, legit = dir_index(local_root, Manifest(local_root))
    changed = True
    while changed:
        changed = False
        for dp, dn, _ in sorted(os.walk(local_root), key=lambda t: -len(t[0])):
            top = Path(dp)
            if top.name.lower() in legit or not (top / top.name).is_dir():
                continue
            inner = top / top.name
            for f in sorted(inner.rglob("*")):
                if not f.is_file():
                    continue
                dst = top / f.relative_to(inner)
                dst.parent.mkdir(parents=True, exist_ok=True)
                if dst.exists():
                    if f.stat().st_size > dst.stat().st_size:
                        dst.unlink()
                    else:
                        f.unlink()
                        continue
                shutil.move(str(f), str(dst))
                moved += 1
            shutil.rmtree(inner, ignore_errors=True)
            changed = True
            break
    log(f"Aufgeraeumt: {moved} Dateien aus doppelten Ordnern an die richtige Stelle verschoben.")


def set_busy(on):
    try:
        if on:
            BUSY.write_text(str(time.time()), encoding="utf-8")
        elif BUSY.exists():
            BUSY.unlink()
    except OSError:
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, required=True)
    ap.add_argument("--local", type=Path, required=True, help="resource-Ordner (Ziel der Ergaenzung)")
    ap.add_argument("--out", type=Path, required=True, help="Export-Ordner")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--loop", type=float, default=30)
    ap.add_argument("--dry", action="store_true", help="nur pruefen: Bericht import_pruefung.txt, nichts kopieren/aendern")
    ap.add_argument("--repair", action="store_true", help="nur doppelt verschachtelte Ordner in resource aufraeumen")
    a = ap.parse_args()
    if a.repair:
        repair(a.local.resolve())
        return

    if not a.src.is_dir():
        sys.exit(f"Quellordner nicht gefunden: {a.src}")
    try:
        if a.src.resolve() == a.local.resolve():
            sys.exit("Quellordner ist derselbe wie 'resource' - nichts zu tun.")
    except OSError:
        pass
    root = find_root(a.src)
    log(f"Quelle: {root}")
    local_root = a.local.resolve()
    local_root.mkdir(parents=True, exist_ok=True)
    if not a.dry:
        repair(local_root)                       # fruehere Fehlimporte (X/X/...) zuerst geradeziehen

    env = os.environ.copy()
    env["PATH"] = os.pathsep.join(sorted(exe_dirs())) + os.pathsep + env.get("PATH", "")
    vgm = shutil.which("vgmstream-cli", path=env["PATH"]) or "vgmstream-cli"

    known = known_dirs(local_root)
    mf = Manifest(local_root)
    import resource_regeln as RR      # Regeln (11.12.): JP-Fassung bleibt, ui = Quelle, Skripte = englischer Text + JP-Ablauf
    RG = RR.Regeln(HERE, local_root, log)
    jp_bleibt = jp_fuellen = 0
    skript_info = {}
    idx, legit = dir_index(local_root, mf)
    new, same, diff, bad, repl = [], 0, [], 0, {}
    skript_bleibt = 0
    skript_neu = set()
    srcmap = {}; unmatched = []
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        rel0 = p.relative_to(root)
        rel = norm_rel(rel0, root.name, known, mf, idx, legit)
        if mf:        # Mit fileInfo wird NUR importiert, was die fileInfo eindeutig an einen Pfad stellt; alles andere wird gemeldet statt geraten
            pl_ = mf.known(rel.as_posix()) or mf.place(rel.as_posix()) or mf.place(rel0.as_posix()) or mf.place((Path(root.name) / rel0).as_posix())
            if not pl_:
                if rel0.name.lower() != "fileinfo":
                    unmatched.append(rel0.as_posix())
                continue
            rel = Path(pl_)
        srcmap[rel] = p
        if p.suffix.lower() in SKIP_SUFFIX:
            continue
        try:
            sz = p.stat().st_size
        except OSError:
            bad += 1
            continue
        if sz == 0:
            bad += 1
            continue
        dst = (local_root / rel).resolve()
        try:
            dst.relative_to(local_root)           # Zielpfad muss unterhalb von resource bleiben
        except ValueError:
            bad += 1
            continue
        if dst.exists():
            if dst.stat().st_size == sz:
                same += 1
            elif RG.aktiv and not _ist_skript(rel) and RG.art(rel.as_posix()) == "JP":
                jp_bleibt += 1                    # JP-Fassung (Bilder/Videos/Stimmen/Ablauf): eine vorhandene lokale Datei wird nie ersetzt
            elif RG.aktiv and not _ist_skript(rel) and RG.art(rel.as_posix()) == "GLOBAL":
                new.append(rel)                   # ui: die Fassung der Quelle gilt (andere Groesse = ersetzen, auch wenn sie kleiner ist)
                repl[rel.as_posix()] = sz
            elif _ist_skript(rel):                # Skript-Texte: Sprache entscheidet, nicht die Groesse (japanischer Text ist groesser als der englische); lokales Englisch bleibt IMMER
                if _skript_ersetzen(p, dst):
                    new.append(rel)
                    repl[rel.as_posix()] = sz
                    skript_neu.add(rel.as_posix())
                else:
                    skript_bleibt += 1
            elif sz > dst.stat().st_size:
                new.append(rel)                   # Quelle ist groesser = vollstaendiger -> ersetzt die lokale Datei
                repl[rel.as_posix()] = sz
            else:
                diff.append((rel.as_posix(), sz, dst.stat().st_size))
        else:
            if RG.aktiv and not _ist_skript(rel) and RG.art(rel.as_posix()) == "JP" and RG.im_jp(rel.as_posix()):
                jp_fuellen += 1                   # fehlt lokal, gibt es im JP-Ordner: kommt von dort (resource_abgleich.py --anwenden --nur-fehlende), nicht aus dem Import
                continue
            new.append(rel)
    if jp_bleibt or jp_fuellen:
        log(f"JP-Regel: {jp_bleibt} vorhandene JP-Dateien bleiben unveraendert, {jp_fuellen} fehlende kommen aus dem JP-Ordner (nicht aus dem Import)")
    if unmatched:
        up_ = BER / "import_unzugeordnet.txt"
        with open(up_, "w", encoding="utf-8") as uf:
            uf.write(f"Quelle: {root}\nDiese {len(unmatched)} Dateien kennt die fileInfo nicht (oder nicht eindeutig) - NICHT importiert:\n" + "\n".join(sorted(unmatched)) + "\n")
        log(f"WARNUNG: {len(unmatched)} Quelldateien stehen nicht (eindeutig) in der fileInfo und werden NICHT importiert - Liste: {up_}")
    if skript_bleibt:
        log(f"{skript_bleibt} Skripte (adv\\scenario) weichen von der Quelle ab - lokale Skripte bleiben (englisch wird nie ueberschrieben); {len(skript_neu)} Skripte werden ersetzt (Quelle englisch, lokal nicht)")
    log(f"{len(new) + same + len(diff) + skript_bleibt} Dateien in der Quelle: {len(new)} neu, {same} schon vorhanden, "
        f"{len(repl)} davon groesser als lokal (ersetzen), {len(diff)} kleiner (bleiben unveraendert), {bad} uebersprungen (leer/unlesbar)")
    for rel, s1, s2 in sorted(diff)[:20]:
        log(f"  Quelle kleiner: {rel} (Quelle {s1} B, lokal {s2} B) - lokale Datei bleibt")
    if a.dry:
        from collections import Counter
        top = Counter(r.parts[0] for r in new)
        rep = BER / "import_pruefung.txt"
        with open(rep, "w", encoding="utf-8") as f:
            f.write(f"Quelle: {root}\nZiel: {local_root}\n{len(new)} Dateien gehoeren noch nach resource (davon {len(repl)} ersetzen eine kleinere lokale)\n\nNach Ordner: {dict(top)}\n\n")
            f.write("Quelle kleiner als lokal (bleibt lokal):\n" + "\n".join(f"  {x[0]} Quelle {x[1]} B, lokal {x[2]} B" for x in diff[:200]) + "\n\nNeu/ersetzen:\n")
            f.write("\n".join(("  * " if r.as_posix() in repl else "  + ") + r.as_posix() for r in sorted(new)))
        log(f"Pruefung: {len(new)} Dateien fehlen in resource {dict(top)} - Bericht: {rep}")
        return
    if not new:
        log("Nichts zu ergaenzen.")
        return

    batch = HERE / "import_batch"
    shutil.rmtree(batch, ignore_errors=True)
    set_busy(True)
    try:
        got = []
        for rel in new:
            s = srcmap[rel]
            d = batch / rel
            d.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.copyfile(s, d)
                if d.stat().st_size == s.stat().st_size:
                    if RG.aktiv and _ist_skript(rel):          # Skript: englisch? dann mit JP-Ablauf mischen; nicht englisch + lokal vorhanden -> nicht uebernehmen
                        ok_, txt_ = RG.skript_vorbereiten(d, rel.as_posix(), s.stat().st_size)
                        if not ok_:
                            log(f"  Skript {rel.as_posix()}: nicht uebernommen ({txt_})")
                            continue
                        skript_info[rel.as_posix()] = txt_
                    got.append(rel)
                else:
                    log(f"  {rel}: Kopie unvollstaendig - uebersprungen")
            except OSError as e:
                log(f"  {rel}: nicht lesbar ({e}) - uebersprungen")
        log(f"{len(got)} Dateien kopiert, konvertiere nach Export ...")
        if got:
            subprocess.run([sys.executable, "-u", str(APP / "game_extract.py"), str(batch), str(a.out),
                            "--jobs", str(a.jobs), "--vgmstream", vgm] + (["--loop", str(a.loop)] if a.loop else []) + (["--manifest", str(local_root / "fileInfo")] if mf else []), env=env)
            try:
                rep = (a.out / "bericht.txt").read_text(encoding="utf-8", errors="replace")
                with open(a.out / "sync_bericht.txt", "a", encoding="utf-8") as bf:
                    bf.write(f"\n=== {datetime.now():%Y-%m-%d %H:%M:%S} Import ({len(got)} Dateien) ===\n{rep}")
            except OSError:
                pass
            moved = skipped = skript_ersetzt = 0
            for rel in dict.fromkeys(got):        # jede Datei nur einmal (Doppelte in der Liste wuerden die schon verschobene Datei suchen)
                src = batch / rel
                dst = local_root / rel
                try:
                    if not src.exists():          # Datei im Zwischenordner fehlt -> uebersprungen, Import laeuft weiter (beim naechsten Import wird sie neu geholt)
                        log(f"  {rel}: im Zwischenordner nicht mehr vorhanden - uebersprungen")
                        skipped += 1
                        continue
                    if dst.exists():              # nur ersetzen, wenn die Quelle groesser ist (falls Live-Sync inzwischen eine groessere geholt hat, bleibt sie)
                        if str(rel).replace("\\", "/") not in repl:
                            continue
                        if _ist_skript(rel):
                            if not _skript_ersetzen(src, dst):         # Gegenpruefung unmittelbar vor dem Ersetzen: lokales Englisch bleibt
                                continue
                            skript_ersetzt += 1
                        elif dst.stat().st_size >= src.stat().st_size and not (RG.aktiv and RG.art(str(rel).replace("\\", "/")) == "GLOBAL"):
                            continue
                        dst.unlink()
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(src), str(dst))
                    moved += 1
                    if str(rel).replace("\\", "/") in skript_info:
                        RG.merke(str(rel).replace("\\", "/"), dst, "MISCH" if "gemischt" in skript_info[str(rel).replace("\\", "/")] else "QUELLE", "Import: " + skript_info[str(rel).replace("\\", "/")])
                except OSError as e:
                    log(f"  {rel}: konnte nicht nach 'resource' verschoben werden ({e}) - uebersprungen")
                    skipped += 1
            if skript_ersetzt:                      # ersetzte Skripte: der Export-Schritt oben ueberspringt vorhandene Dateien -> Text im Export nachziehen
                log(f"{skript_ersetzt} Skripte ersetzt - Export-Text wird nachgezogen ...")
                subprocess.run([sys.executable, "-u", str(APP / "adv_text_export.py")], env=env)
            log(f"Fertig: {moved} Dateien nach 'resource' ergaenzt und nach Export konvertiert" + (f", {skipped} uebersprungen (beim naechsten Import erneut)." if skipped else "."))
    finally:
        RG.speichern()
        shutil.rmtree(batch, ignore_errors=True)
        set_busy(False)


if __name__ == "__main__":
    main()
