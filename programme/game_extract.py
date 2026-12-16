#!/usr/bin/env python3
"""
Universeller Extraktor für Spieldateien (Unity/CRIWARE/Spine).
Erkennt Formate am Dateiinhalt (nicht am Namen), wandelt um und sortiert:

  Video/   USM  -> MP4 (ffmpeg)
  Sound/   ACB/AWB/HCA/ADX -> WAV (vgmstream-cli), Unity-AudioClips, WAV/OGG/MP3
  Bild/    Unity-Texture2D -> PNG, vorhandene PNG/JPG/WEBP
  Spine/   .atlas / .skel (+ PNG-Texturen aus demselben Ordner)
  Text/    sonstige TextAssets aus Unity-Bundles

Alles andere wird NICHT angefasst, nur in bericht.txt aufgelistet.
Originaldateien werden nie verändert (nur gelesen).

Voraussetzungen:
  pip install UnityPy pillow
  ffmpeg im PATH
  vgmstream-cli im PATH (nur für ACB/AWB/HCA/ADX; sonst --vgmstream PFAD)

Beispiel:
  python game_extract.py "D:/dump" "D:/ausgabe" --jobs 8
  python game_extract.py "D:/dump" "D:/ausgabe" --loop 30     # Videos als 30-s-Schleife
"""
__version__ = "6.2.3"      # Programmversion, bei JEDER Änderung erhöhen (siehe Aenderungen.txt)
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent))
import utf8fix  # noqa
from fileinfo import Manifest, STRIP, clean_stem, effective_rel  # noqa  (fileInfo = Wahrheit fuer die Ablage)
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path



# ---------------------------------------------------------------- Erkennung
def sniff(b: bytes, name: str = "") -> str:
    n = name.lower()
    if b[:7] == b"UnityFS":
        return "unity"
    if b[:4] == b"CRID":
        return "usm"
    if b[:4] == b"@UTF":
        return "acb"
    if b[:4] == b"AFS2":
        return "awb"
    if len(b) > 3 and bytes([b[0] & 0x7F, b[1] & 0x7F, b[2] & 0x7F]) == b"HCA":
        return "hca"
    if b[:2] == b"\x80\x00" and b"(c)CRI" in b[:0x400]:
        return "adx"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if b[:3] == b"\xff\xd8\xff":
        return "jpg"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "webp"
    if b[:4] == b"RIFF" and b[8:12] == b"WAVE":
        return "wav"
    if b[:4] == b"OggS":
        return "ogg"
    if b[:3] == b"ID3":
        return "mp3"
    if n.endswith(".atlas") or (b[:400].count(b"size:") and b"filter:" in b[:600]):
        return "atlas"
    if n.endswith((".skel", ".skel.bytes")):
        return "skel"
    return "unbekannt"


def which(name):
    return shutil.which(name) or shutil.which(name + ".exe")


# ---------------------------------------------------------------- Helfer
def safe(name: str) -> str:
    """Windows-sichere Dateinamen: keine Leerzeichen/Punkte am Ende, keine verbotenen Zeichen."""
    n = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(name)).strip(" .")
    return n or "datei"


def ensure(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


OVERWRITE = False


def have(p):
    return p.exists() and not OVERWRITE


class Ctx:
    def __init__(self, out, loop, vgm):
        self.out, self.loop, self.vgm = Path(out), loop, vgm
        self.count = Counter()
        self.log = []   # Meldungen
        self.unknown = []


def to_mp4(usm_bytes, dst, loop, ctx):
    if have(dst):
        ctx.count["übersprungen"] += 1
        return
    ensure(dst)
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "in.usm"
        src.write_bytes(usm_bytes)
        enc = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
               "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-an"]
        if loop > 0:
            mid = Path(td) / "once.mp4"
            subprocess.run(enc + [str(mid)], check=True)
            dur = float(subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=nw=1:nk=1", str(mid)],
                capture_output=True, text=True, check=True).stdout.strip())
            loops = max(int(loop / dur + 0.999) - 1, 0)
            subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                            "-stream_loop", str(loops), "-i", str(mid),
                            "-t", str(loop), "-c", "copy", str(dst)], check=True)
        else:
            subprocess.run(enc + [str(dst)], check=True)
    ctx.count["Video"] += 1


def to_wav(src_path: Path, outdir: Path, ctx):
    """ACB/AWB/HCA/ADX -> WAV über vgmstream-cli (alle Subsongs)."""
    stem = clean_stem(src_path.name)
    if not ctx.vgm:
        shutil.copy2(src_path, ensure(outdir / "_unkonvertiert" / src_path.name))
        ctx.count["Sound (roh kopiert, vgmstream fehlt)"] += 1
        return
    ensure(outdir / "x")
    r = subprocess.run([ctx.vgm, "-S", "0", "-o", str(outdir / f"{stem}_?s.wav"),
                        str(src_path)], capture_output=True, text=True)
    if r.returncode != 0:
        ctx.log.append(f"FEHLER vgmstream {src_path.name}: {r.stderr.strip()[:200]}")
        ctx.count["Fehler"] += 1
    else:
        ctx.count["Sound"] += 1
        try:                                      # Cue-Nummer -> WAV-Nummer fuer Sprach-ACBs ablegen
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import acbcues
            if src_path.name.lower().endswith((".acb", ".acb.bytes")):
                acbcues.write_cues(src_path, outdir)
        except Exception:  # noqa: BLE001
            pass


# ---------------------------------------------------------------- Blob-Verarbeitung
def handle_blob(b: bytes, name: str, rel: Path, ctx, src_path=None):
    """Verarbeitet Inhalte (aus Datei oder aus Unity-TextAsset)."""
    kind = sniff(b, name)
    stem = clean_stem(name)
    if kind == "usm":
        to_mp4(b, ctx.out / "Video" / rel / f"{stem}.mp4", ctx.loop, ctx)
    elif kind in ("acb", "awb", "hca", "adx"):
        outdir = ctx.out / "Sound" / rel
        if src_path is not None:
            if kind == "awb" and src_path.with_suffix(".acb").exists():
                return  # wird über die ACB mitverarbeitet
            to_wav(src_path, outdir, ctx)
        else:
            with tempfile.TemporaryDirectory() as td:
                tmp = Path(td) / (stem + "." + kind)
                tmp.write_bytes(b)
                to_wav(tmp, outdir, ctx)
    elif kind in ("png", "jpg", "webp"):
        dst = ctx.out / "Bild" / rel / f"{stem}.{kind}"
        if not have(dst):
            ensure(dst).write_bytes(b)
            ctx.count["Bild"] += 1
    elif kind in ("wav", "ogg", "mp3"):
        dst = ctx.out / "Sound" / rel / f"{stem}.{kind}"
        if not have(dst):
            ensure(dst).write_bytes(b)
            ctx.count["Sound"] += 1
    elif kind in ("atlas", "skel"):
        ext = ".atlas" if kind == "atlas" else ".skel"
        dst = ctx.out / "Spine" / rel / f"{stem}{ext}"
        if not have(dst):
            ensure(dst).write_bytes(b)
            ctx.count["Spine"] += 1
    else:
        return False
    return True


def handle_unity(path: Path, rel: Path, ctx):
    import UnityPy
    env = UnityPy.load(str(path))
    objs = [o for o in env.objects if o.type.name != "AssetBundle"]
    sub = rel / clean_stem(path.name) if len(objs) > 1 else rel
    rest = Counter()
    for o in objs:
        t = o.type.name
        try:
            d = o.read()
            name = safe(getattr(d, "m_Name", "") or f"{t}_{o.path_id}")
            if t == "TextAsset":
                s = d.m_Script
                raw = s.encode("utf-8", "surrogateescape") if isinstance(s, str) else bytes(s)
                if not handle_blob(raw, name, sub, ctx):
                    dst = ctx.out / "Text" / sub / (name if "." in name else name + ".txt")
                    if not have(dst):
                        ensure(dst).write_bytes(raw)
                        ctx.count["Text"] += 1
            elif t == "Texture2D":
                dst = ctx.out / "Bild" / sub / f"{name}.png"
                if not have(dst):
                    ensure(dst)
                    d.image.save(dst)
                    ctx.count["Bild"] += 1
            elif t == "AudioClip":
                for sname, data in d.samples.items():
                    dst = ctx.out / "Sound" / sub / (sname if "." in sname else sname + ".wav")
                    if not have(dst):
                        ensure(dst).write_bytes(data)
                        ctx.count["Sound"] += 1
            elif t != "Sprite":          # Sprite = nur Ausschnitt-Verweis auf die schon exportierte Textur
                rest[t] += 1
        except Exception as e:  # noqa: BLE001
            ctx.log.append(f"FEHLER {path.name} [{t}]: {e}")
            ctx.count["Fehler"] += 1
    if rest:
        ctx.log.append(f"INFO {path.name}: nicht exportiert (z. B. Prefab/Mesh – dafür AssetRipper): "
                       + ", ".join(f"{k} x{v}" for k, v in rest.items()))
        ctx.count["Unity-Objekte nicht exportiert"] += sum(rest.values())


# ---------------------------------------------------------------- Pro Datei
_MF = {}


def _manifest(mpath):
    """fileInfo je Arbeitsprozess einmal laden."""
    if mpath not in _MF:
        _MF[mpath] = Manifest(Path(mpath).parent) if mpath else None
    return _MF[mpath]


def process(path: str, in_root: str, out_root: str, loop: float, vgm, manifest=None):
    path, in_root = Path(path), Path(in_root)
    ctx = Ctx(out_root, loop, vgm)
    rel = path.parent.relative_to(in_root)
    mf = _manifest(manifest)
    if mf:       # Ablage NUR laut fileInfo: liegt die Quelldatei an einem anderen Ort als dort, geht die Ausgabe an den richtigen Ort; unbekannte Dateien werden gemeldet
        rp = (rel / path.name).as_posix()
        if rp != "fileInfo":
            tgt, stt = effective_rel(mf, rp)
            if stt == "umgelegt":
                rel = Path(tgt).parent
                ctx.log.append(f"INFO {rp}: laut fileInfo gehoert die Datei nach {tgt} - Export dort abgelegt")
                ctx.count["laut fileInfo umgelegt"] += 1
            elif stt == "unbekannt":
                ctx.log.append(f"WARNUNG nicht in fileInfo: {rp} (Ablage unveraendert wie in der Quelle)")
                ctx.count["nicht in fileInfo"] += 1
    try:
        with open(path, "rb") as f:
            head = f.read(2048)
        kind = sniff(head, path.name)
        if kind == "unity":
            handle_unity(path, rel, ctx)
        elif kind == "unbekannt":
            ctx.unknown.append(str(path))
        elif kind in ("acb", "awb", "hca", "adx"):
            handle_blob(head, path.name, rel, ctx, src_path=path)
        else:
            handle_blob(path.read_bytes(), path.name, rel, ctx)
            if kind == "atlas":  # Texturen zum Atlas mitkopieren
                for png in path.parent.glob("*.png"):
                    dst = ctx.out / "Spine" / rel / png.name
                    if not have(dst):
                        shutil.copy2(png, ensure(dst))
    except Exception as e:  # noqa: BLE001
        ctx.log.append(f"FEHLER {path}: {e}")
        ctx.count["Fehler"] += 1
    return ctx.count, ctx.log, ctx.unknown


def main():
    if sys.version_info < (3, 9):
        sys.exit("Python 3.9 oder neuer nötig (aktuell %d.%d). Bitte Start.bat verwenden." % sys.version_info[:2])
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("input", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--overwrite", action="store_true", help="vorhandene Ausgabedateien neu schreiben")
    ap.add_argument("--loop", type=float, default=0, help="Videos auf N Sekunden loopen (0 = aus)")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--vgmstream", default=None, help="Pfad zu vgmstream-cli")
    ap.add_argument("--manifest", default=None, help="Pfad zur fileInfo (Standard: <input>/fileInfo, falls vorhanden)")
    a = ap.parse_args()
    global OVERWRITE
    OVERWRITE = a.overwrite

    if not which("ffmpeg"):
        print("WARNUNG: ffmpeg nicht gefunden – Videos werden fehlschlagen.")
    vgm = a.vgmstream or which("vgmstream-cli")
    if not vgm:
        print("HINWEIS: vgmstream-cli nicht gefunden – ACB/AWB/HCA/ADX werden nur roh kopiert.")

    mpath = a.manifest or (str(a.input / "fileInfo") if (a.input / "fileInfo").is_file() else None)
    if mpath and not Path(mpath).is_file():
        sys.exit(f"fileInfo nicht gefunden: {mpath}")
    print(f"fileInfo: {mpath or 'nicht vorhanden - Ablage wie in der Quelle'}")
    files = [p for p in a.input.rglob("*") if p.is_file() and a.output not in p.parents]
    print(f"{len(files)} Dateien gefunden")
    total, logs, unknown = Counter(), [], []
    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        futs = [ex.submit(process, str(f), str(a.input), str(a.output), a.loop, vgm, mpath) for f in files]
        for i, fu in enumerate(as_completed(futs), 1):
            c, l, u = fu.result()
            total.update(c)
            logs += l
            unknown += u
            if i % 100 == 0:
                print(f"  {i}/{len(files)}")
                print("@@P %d Umwandlung %d/%d" % (int(100 * i / max(1, len(files))), i, len(files)), flush=True)

    a.output.mkdir(parents=True, exist_ok=True)
    with open(a.output / "bericht.txt", "w", encoding="utf-8") as f:
        f.write("ZUSAMMENFASSUNG\n")
        for k, v in sorted(total.items()):
            f.write(f"  {k}: {v}\n")
        f.write(f"  Nicht erkannt (unangetastet): {len(unknown)}\n\nMELDUNGEN\n")
        f.write("\n".join(sorted(logs)) + "\n\nNICHT ERKANNT\n")
        f.write("\n".join(sorted(unknown)) + "\n")
    print("Fertig:", dict(total), f"| nicht erkannt: {len(unknown)}")
    print(f"Details: {a.output / 'bericht.txt'}")


if __name__ == "__main__":
    main()
