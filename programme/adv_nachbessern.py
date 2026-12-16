#!/usr/bin/env python3
"""Nach adv_neu.py: Dateien, deren Umwandlung fehlschlug (Zeilen 'FEHLER <Pfad>: ...' in Adv_Umwandlung_Bericht.txt), werden mit der NEUEN Datei (aus der Import-Quelle)
erneut umgewandelt (alte Ausgabe wird ueberschrieben). Die alte Datei aus der Sicherung wird NICHT benutzt. Was wieder fehlschlaegt, steht in Adv_Nachbessern_Bericht.txt.
Hinweis: ffmpeg-Meldungen 'Error during demuxing: Invalid data found' bei mo_main01_01/02/03 sind harmlos (Rueckgabe 0, alle Bilder da; kommt mit alten und neuen Dateien)."""
__version__ = "1.1.1"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent))
import utf8fix  # noqa
import json, os, re, shutil, sys
from collections import Counter
from pathlib import Path
import game_extract as G
from import_source import exe_dirs, set_busy, log

HERE = Path(__file__).resolve().parent.parent
BER = HERE / "Berichte"; BER.mkdir(exist_ok=True)      # Berichte und Listen (nur zum Lesen fuer dich)


def main():
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    res = Path(cfg["resource"]); exp = Path(cfg["export"])
    rep = BER / "Adv_Umwandlung_Bericht.txt"
    if not rep.exists():
        sys.exit("Adv_Umwandlung_Bericht.txt fehlt - zuerst Adv_Neu_Aus_Import.bat (Umwandlung) zu Ende laufen lassen.")
    adv = next(p for p in res.iterdir() if p.is_dir() and p.name.lower() == "adv")
    bad = []
    for l in rep.read_text(encoding="utf-8", errors="replace").splitlines():
        if not l.startswith("FEHLER "):
            continue
        p = Path(l[7:].split(": ", 1)[0].strip())
        try:
            p.relative_to(adv)
        except ValueError:
            continue
        bad.append(p)
    bad = sorted(set(bad))
    log(f"{len(bad)} fehlgeschlagene Dateien im Bericht ")
    if not bad:
        return
    os.environ["PATH"] = os.pathsep.join(sorted(exe_dirs())) + os.pathsep + os.environ.get("PATH", "")
    vgm = G.which("vgmstream-cli")
    set_busy(True)
    out = []; total = Counter()
    try:
        for p in bad:
            rel = p.relative_to(adv)
            if not p.exists():
                out.append(f"DATEI FEHLT: {rel.as_posix()}"); continue
            G.OVERWRITE = True
            c, l, u = G.process(str(p), str(res), str(exp), 30.0, vgm, str(res / "fileInfo"))
            total.update(c)
            fe = [x for x in l if x.startswith("FEHLER")]
            out.append(("WIEDER FEHLER: " if fe else "ok: ") + rel.as_posix() + ("  " + fe[0][:300] if fe else ""))
            log(out[-1])
    finally:
        set_busy(False)
    (BER / "Adv_Nachbessern_Bericht.txt").write_text("\n".join(out) + "\n", encoding="utf-8")
    log(f"Fertig: {dict(total)} | Bericht: Adv_Nachbessern_Bericht.txt")


if __name__ == "__main__":
    main()
