#!/usr/bin/env python3
"""
Erzeugt aus allen '...04'-Clips (z. B. *_0204.mp4, *_0304.mp4) in Export\\Video Climax-Videos:
letzten Teil des Original-Loops (Cumshot) einmal abspielen, dann letztes Bild halten, insgesamt 30 s.
Ausgabe: Export\\Video_Climax\\<gleiche Unterordner>. Originale bleiben unveraendert.
Optionen:  --lead N   Frames Vorlauf vor dem Loop-Ende (Standard 14)
           --end N    Climax-Teil endet N Frames vor Loop-Ende (Standard 4)
           --slow F   Tempo des Climax-Teils, 0.5 = halbes Tempo (Standard), 1 = normal, 0.3 = sehr langsam
           --mode freeze|loop   (freeze = Standbild am Ende, loop = Climax-Teil als Dauerschleife)
           --total 30  --pattern 04
"""
__version__ = "6.3.9"      # Programmversion, bei JEDER Änderung erhöhen (siehe Aenderungen.txt)
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent))
import utf8fix  # noqa
import argparse
import json, time, re, shutil, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); import paths      # 17.12.: Tools/GameData of the install folder
import numpy as np

APP = Path(__file__).resolve().parent        # Ordner "programme" (hier liegen die Programme)
HERE = APP.parent                                 # Studio-Ordner (Einstellungen, Merker, Logs, Vorlagen, tools)
SRC = HERE.parent / "Export" / "Video"
DST = HERE.parent / "Export" / "Video_Climax"


def find(name):
    p = shutil.which(name)
    if p:
        return p
    for d in (paths.TOOLS,):
        for f in d.rglob(name + ".exe"):
            return str(f)
    sys.exit(name + " nicht gefunden (Ordner tools).")


def gray_frames(ff, path, n, w=160, h=90):
    r = subprocess.run([ff, "-v", "error", "-i", str(path), "-frames:v", str(n), "-vf",
                        f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"], capture_output=True)
    a = np.frombuffer(r.stdout, np.uint8)
    k = len(a) // (w * h)
    return a[:k * w * h].reshape(k, h, w).astype(np.float32)


def loop_period(ff, path):
    """Laenge des Original-Loops in Frames: erstes Bild, das dem ersten Bild exakt gleicht (Videos sind per -stream_loop verlaengert)."""
    f = gray_frames(ff, path, 260)
    if len(f) < 150:                                      # Clip ist nur ein einzelner Loop (nicht verlaengert)
        return len(f)
    d = np.array([np.abs(f[i] - f[0]).mean() for i in range(len(f))])
    cand = [i for i in range(20, len(f)) if d[i] < 0.3]
    return cand[0] if cand else int(np.argmin(d[20:]) + 20)


def period_frames(ff, path):
    P = loop_period(ff, path)
    return P, gray_frames(ff, path, P)


def wdiff(Fa, ia, Fb, ib, w=3):
    """Unterschied der w Bilder VOR Position ia in Fa und VOR Position ib in Fb (zyklisch)."""
    return float(np.mean([np.abs(Fa[(ia - t) % len(Fa)] - Fb[(ib - t) % len(Fb)]).mean() for t in range(1, w + 1)]))


def best_match(Fa, ia, Fb):
    return min(range(len(Fb)), key=lambda j: wdiff(Fa, ia, Fb, j))


def _vel(F, i):
    return F[i % len(F)] - F[(i - 3) % len(F)]


def _cos(u, v):
    return float((u * v).sum() / (np.linalg.norm(u) * np.linalg.norm(v) + 1e-6))


def pose_next(Fa, ia, Fb):
    """Startphase j in Fb, so dass Fb[j] direkt auf das zuletzt gezeigte Bild Fa[ia-1] folgt:
    gleiche Pose UND gleiche Bewegungsrichtung (unabhaengig vom Tempo der Variante)."""
    la = Fa[(ia - 1) % len(Fa)]
    va = _vel(Fa, ia - 1)
    best, bj = 1e9, 0
    for j in range(len(Fb)):
        sc = float(np.abs(la - Fb[(j - 1) % len(Fb)]).mean())
        if _cos(va, _vel(Fb, j - 1)) < 0.3:
            sc += 4.0
        if sc < best:
            best, bj = sc, j
    return bj


def pose_prev(Fl, Fc, s):
    """Endphase jj im Vorgaenger Fl, so dass das letzte Bild Fl[jj-1] zur Pose vor Climax-Beginn Fc[s-1] passt."""
    tgt = Fc[(s - 1) % len(Fc)]
    vt = _vel(Fc, s - 1)
    best, bj = 1e9, 0
    for jj in range(len(Fl)):
        sc = float(np.abs(Fl[(jj - 1) % len(Fl)] - tgt).mean())
        if _cos(_vel(Fl, jj - 1), vt) < 0.3:
            sc += 4.0
        if sc < best:
            best, bj = sc, jj
    return bj


def still_match(ff, img, F):
    """Phase in F (Loop-Frames), die dem Startbild am aehnlichsten ist."""
    r = subprocess.run([ff, "-v", "error", "-i", str(img), "-vf", "scale=160:90,format=gray", "-frames:v", "1", "-f", "rawvideo", "-"], capture_output=True)
    a = np.frombuffer(r.stdout, np.uint8).astype(np.float32)
    if a.size < 160 * 90:
        return 0
    a = a[:160 * 90].reshape(90, 160)
    a = a - a.mean()
    return int(min(range(len(F)), key=lambda j: float(np.abs((F[j] - F[j].mean()) - a).mean())))


def find_still(v, still_dir, which="02"):
    """hs_x_mo_0204.mp4 -> hs_x_st_0202 (Szene 02) bzw. 0304 -> hs_x_st_0302 (Szene 03)"""
    m = re.search(r"^(.*)_mo_(\d{2})\d{2}\.mp4$", v.name)
    if not m:
        return None
    stem = f"{m.group(1)}_st_{m.group(2)}{which}"
    p = still_dir / stem / (stem + ".png")
    return p if p.exists() else None


INTRO_FADE = 0.5
GPU = False
QUALITY = "large"      # lossless | large | medium | small
Q_OFFSET = {"large": 0, "medium": 6, "small": 12}


def V(crf, still=False):
    """Video-Encoder-Argumente: x264 (CPU) oder NVENC (GPU, --gpu). crf = Qualitaetswert wie bei x264."""
    if QUALITY == "lossless" and int(crf) >= 16:      # nur die Endkodierung (16/17) unkomprimiert, Zwischenschritte bleiben normal
        return ["-c:v", "libx264", "-crf", "0", "-preset", "veryfast", "-pix_fmt", "yuv420p"]
    if int(crf) >= 16:
        crf = int(crf) + Q_OFFSET.get(QUALITY, 0)
    if GPU:
        cq = {10: 13, 14: 17, 16: 19}.get(int(crf), int(crf) + 3)
        return ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", str(cq), "-b:v", "0", "-spatial-aq", "1", "-pix_fmt", "yuv420p"]
    if still:
        return ["-c:v", "libx264", "-crf", str(crf), "-tune", "stillimage", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-crf", str(crf), "-preset", "veryfast", "-pix_fmt", "yuv420p"]


def gpu_ok(ff):
    try:
        r = subprocess.run([ff, "-v", "error", "-f", "lavfi", "-i", "color=s=256x256:d=0.2", "-c:v", "h264_nvenc", "-f", "null", "-"], capture_output=True, timeout=60)
        return r.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def _dur(fp, p):
    try:
        return float(subprocess.run([fp, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout)
    except Exception:  # noqa: BLE001
        return 0.0


def prepare_full(a, v, ff, fp, preds):
    """Zeitleiste aus Skript (evsc) + Sprachdateien. Gibt dict zurueck oder eine Meldung (str), warum die Szene nicht geht."""
    import scene_audio as SA
    base = v.name[:-len(a.pattern) - 4]                      # hs_x_mo_02
    ss = base[-2:]
    ch = base[3:base.rindex("_mo_")]
    root = a.src.parent
    sc = root / "Text" / "adv" / "scenario" / f"cs_{ch}_{ss}.evsc"
    sdir = root / "Text" / "adv" / "scenario"
    stem = f"hs_{ch}_mo_{ss}".encode().lower()
    cands = [sc] + [sdir / f"cs_{alt}_{ss}.evsc" for alt in (re.sub(r"_legend$", "", ch), re.sub(r"\d+$", "", ch)) if alt != ch]
    found = None
    for q in cands + sorted(sdir.glob("cs_*.evsc")):   # nur ein Skript, das die Clips dieser Szene wirklich nennt
        try:
            if q.exists() and stem in q.read_bytes().lower():
                found = q
                break
        except OSError:
            pass
    if found is None:
        return f"Skript passt nicht oder fehlt: {sc.name}"
    sc = found
    if not sc.exists():
        return f"Skript fehlt: {sc.name}"
    snd = root / "Sound" / "sound" / "native" / "adv"
    ents = SA.entries(sc)
    if SA.SUBLANG != "en":
        ml = SA.missing_lines(ents)
        if ml and getattr(a, "missing", "skip") != "english":
            if getattr(a, "missing", "skip") == "request" and SA.TRANSDIR:
                pass
                op = Path(SA.TRANSDIR) / SA.SUBLANG / "_offen" / (sc.stem + ".json")
                op.parent.mkdir(parents=True, exist_ok=True)
                old = {}
                try:
                    old = json.loads(op.read_text(encoding="utf8")) if op.exists() else {}
                except (OSError, ValueError):
                    pass
                op.write_text(json.dumps({k: old.get(k, "") for k in ml}, ensure_ascii=False, indent=1), encoding="utf8")
            return f"keine Uebersetzung ({SA.SUBLANG}) fuer {len(ml)} Zeilen von {sc.name}" + (" - offene Zeilen in translations\\" + SA.SUBLANG + "\\_offen" if getattr(a, "missing", "skip") == "request" else "")
    miss = []

    _cm = {}

    def vp(acb, n):
        if acb not in _cm:                       # Cue-Nummer -> WAV-Nummer (weicht ab, wenn die Szene eine Cue-Nummer auslaesst)
            try:
                _cm[acb] = json.loads((snd / f"{acb}.cues.json").read_text(encoding="utf8"))
            except (OSError, ValueError):
                _cm[acb] = {}
        if _cm[acb] and str(n) not in _cm[acb]:      # Cue existiert in der ACB des Spiels gar nicht -> das Spiel spielt dort nichts: stumm, kein Fehler
            return None
        p = snd / f"{acb}_{_cm[acb].get(str(n), n)}.wav"
        if not p.exists():
            miss.append(p.name)
            return None
        return p
    ev, marks, tend, bg = SA.timeline(ents, vp, lambda w: _dur(fp, w))
    if miss and a.incomplete == "skip":
        return "Sprachdateien fehlen: " + ", ".join(sorted(set(miss))[:4]) + (" ..." if len(set(miss)) > 4 else "")
    mt = {}
    # Vorladeblock: mehrere verschiedene Marken zum selben Zeitpunkt (z. B. alle Clips am Skriptanfang) sind keine Startbefehle -> ignorieren, wenn es spaeter echte gibt
    from collections import defaultdict
    by_t = defaultdict(set)
    for t, kind, s_, vv in marks:
        by_t[round(t, 2)].add((kind, vv))
    later = defaultdict(list)
    for t, kind, s_, vv in marks:
        later[(kind, vv)].append(round(t, 2))
    decl = {t for t, ks in by_t.items() if len(ks) >= 3 and all(any(x > t for x in later[k]) for k in ks if k[0] == "mo")}
    for t, kind, s_, vv in marks:
        if round(t, 2) in decl and any(x > round(t, 2) for x in later[(kind, vv)]):
            continue
        mt.setdefault((kind, vv), t)
    need = [("mo", f"{k:02d}") for k in range(1, len(preds) + 1)] + [("mo", a.pattern)]
    lack = [f"{k}_{s_}{vv}" for k, vv in need for s_ in [ss] if (k, vv) not in mt]
    stills = None
    if lack and not any(k[0] == "mo" for k in mt) and any(k[0] == "st" for k in mt):
        # Skript startet nie einen Clip, zeigt nur Standbilder (entschaerfte Szene) -> Standbild-Video mit Sprache und Text
        seq = []
        for t, kind, s_, vv in sorted(marks):
            if kind == "st" and (not seq or seq[-1][1] != vv):
                seq.append((t, vv))
        stills = seq
    elif lack:
        return "im Skript keine Schnittmarken fuer " + ", ".join(lack)
    if stills:
        t_start, t_cl = stills[0][0], stills[0][0]
    else:
        t_start = mt.get(("st", "01"), mt[("mo", "01")])
        t_cl = mt[("mo", a.pattern)]
    fade = max(round(a.fade * 60), 1) / 60.0
    pre = []
    for k in range(1, 1 if stills else len(preds) + 1):
        t_next = mt[("mo", f"{k + 1:02d}")] if ("mo", f"{k + 1:02d}") in mt and k < len(preds) else t_cl
        pre.append(max(t_next - mt[("mo", f"{k:02d}")] + fade, 1.0))     # nie kuerzer als 1 s (Clips, die im Skript sofort ersetzt werden)
    intro = None
    if getattr(a, "intro", False) and bg and t_start > 1.0:
        for f_ in (root / "Bild").rglob("*"):
            if f_.is_file() and f_.stem.lower() == bg.lower() and f_.suffix.lower() in (".png", ".jpg", ".jpeg"):
                intro = f_
                break
    t_off = 0.0 if intro else t_start
    t_end = tend + 2.5
    bgm = None
    if not a.no_bgm:
        bdir = root / "Sound" / "sound" / "native" / "bgm"
        names = []
        for t_ in SA._tokens(sc):
            if t_.startswith("bgm_") and t_ not in names:
                names.append(t_)
        h_name = _script_h_bgm(sc) or "bgm_scene_0016"    # Musik der H-Szene laut Skript (zuletzt gestartete BGM vor dem ersten Clip); Rueckfall: alte Standardmusik
        segs = []
        if intro and len(names) > 1 and names[0] != h_name:
            segs.append((names[0], 0.0, t_start + 1.5))
        segs.append((h_name, (t_start - t_off) if intro else 0.0, t_end - t_off))
        bgm = []
        for nm, t0_, t1_ in segs:
            f_ = bdir / f"{nm}_1.wav"
            if f_.exists():
                bgm.append((f_, t0_, t1_))
    return dict(ev=ev, hold=0.0 if stills else mt[("mo", "01")] - t_start, total=t_end - t_cl, pre=pre, intro=intro, t_start=t_start, t_off=t_off, tend=t_end,
                bgm=bgm, root=root, stills=stills)


def _script_h_bgm(sc):
    """BGM, die das Skript beim ersten Filmstart spielt (letztes BGM_START ohne BGM_STOP danach) - sonst None."""
    try:
        import sys as _s
        d = str(Path(__file__).resolve().parent / "story")
        if d not in _s.path:
            _s.path.insert(0, d)
        import story_render as R
        ev = R.compile_script(str(sc), lengths=False)
        ev = ev[0] if isinstance(ev, tuple) else ev
        t_mv = next((e["t"] for e in ev if e["k"] == "movie"), None)
        if t_mv is None:
            return None
        cur = None
        for e in ev:
            if e["t"] > t_mv:
                break
            if e["k"] == "audio" and e.get("op") == "BGM_START":
                cur = e["args"][0]
            elif e["k"] == "audio" and e.get("op") == "BGM_STOP":
                cur = None
        return cur
    except Exception:
        return None


ISO3 = {"en": "eng", "de": "ger", "fr": "fre", "ja": "jpn"}


def finish_full(a, ff, fp, full, tmp):
    """Sprachspur auf das fertige Video legen, Untertitel je nach --subs schreiben/einbetten."""
    import scene_audio as SA
    total = _dur(fp, tmp)
    wav = tmp.with_suffix(".voice.wav")
    SA.mix_voices(ff, full["ev"], full["t_off"], total, wav, full.get("bgm"), a.bgm_db)
    evs = [e for e in full["ev"] if e["t1"] - full["t_off"] > 0]
    srt = None
    if a.subs in ("srt", "embed"):
        srt = tmp.with_suffix(".srt.tmp")
        SA.write_srt(srt, evs, full["t_off"])
        if a.subs == "srt":
            full["srt_tmp"] = srt
    mux = tmp.with_suffix(".mux.mp4")
    cmd = [ff, "-y", "-v", "error", "-i", str(tmp), "-i", str(wav)]
    if a.subs == "embed":
        cmd += ["-f", "srt", "-i", str(srt)]
    cmd += ["-map", "0:v", "-map", "1:a"]
    if a.subs == "embed":
        cmd += ["-map", "2:s", "-c:s", "mov_text", "-metadata:s:s:0", f"language={ISO3.get(a.sub_lang, 'eng')}", "-disposition:s:0", "0"]
    cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(mux)]
    subprocess.run(cmd, check=True)
    mux.replace(tmp)
    wav.unlink()
    if a.subs == "embed" and srt:
        srt.unlink()
    if a.subs in ("sidecar", "burn"):
        ass = tmp.with_suffix(".ass.tmp")
        SA.write_ass(ass, evs, full["t_off"])
        if a.subs == "sidecar":
            full["ass_tmp"] = ass
        else:
            burned = tmp.with_suffix(".burn.mp4")
            subprocess.run([ff, "-y", "-v", "error", "-i", tmp.name, "-vf", f"ass={ass.name}", *V(17), "-c:a", "copy", "-movflags", "+faststart", burned.name],
                           check=True, cwd=str(tmp.parent))
            burned.replace(tmp)
            ass.unlink()


def write_subs_only(a, v, out, ff, fp):
    """.ass und .srt zu einem vorhandenen Video neu schreiben (gleiche Zeitleiste wie beim Bau)."""
    import scene_audio as SA
    base = v.name[:-len(a.pattern) - 4]
    preds = [p for p in (v.with_name(f"{base}{n:02d}.mp4") for n in range(1, int(a.pattern))) if p.exists()]
    full = prepare_full(a, v, ff, fp, preds)
    if isinstance(full, str):
        print(f"  {v.name}: Untertitel nicht geschrieben, {full}", flush=True)
        return False
    evs = [e for e in full["ev"] if e["t1"] - full["t_off"] > 0]
    if a.subs == "srt":
        SA.write_srt(out.with_suffix(".srt"), evs, full["t_off"])
        kind = ".srt"
    else:                                           # Standard: .ass (mit Stil); .srt nur wenn so eingestellt
        SA.write_ass(out.with_suffix(".ass"), evs, full["t_off"])
        kind = ".ass"
    print(f"  {v.name}: Untertitel {kind} neu geschrieben (Name: {SA.PLAYER}, Sprache: {SA.SUBLANG})", flush=True)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lead", type=int, default=14)
    ap.add_argument("--end", type=int, default=4, help="Frames vor dem Loop-Ende, an denen der Climax-Teil endet/eingefroren wird (Cum ist am Loop-Ende schon weg)")
    ap.add_argument("--mode", choices=["freeze", "loop"], default="freeze")
    ap.add_argument("--slow", type=float, default=0.5, help="Geschwindigkeit des Climax-Teils (0.5 = halbes Tempo, 1 = normal)")
    ap.add_argument("--blend", action="store_true", help="Vorgaenger-Clip (z. B. 0203 vor 0204) abspielen und weich in den Climax ueberblenden")
    ap.add_argument("--pre-loops", type=int, default=1, help="--blend: wie oft jeder Vorgaenger-Clip in seiner Originallaenge laeuft (1 = einmal, Originalzeit)")
    ap.add_argument("--pre-seconds", type=float, default=30, help="--blend: Mindestlaenge pro Vorgaenger-Clip in Sekunden (ganze Loops, Zeiten addieren sich); 0 = nur --pre-loops")
    ap.add_argument("--target-minutes", type=float, default=0, help="--blend ohne --full: Gesamtlaenge in Minuten (Vorgaenger-Clips laufen entsprechend laenger, ganze Schleifen); 0 = --pre-seconds")
    ap.add_argument("--fade", type=float, default=0.05, help="--blend: Dauer der kurzen Ueberblendung in Sekunden (bildgenau ausgerichtete Schnitte, nur zum Glaetten)")
    ap.add_argument("--still-dir", type=Path, default=None, help="Ordner mit den Abschlussbildern (Standard: Export\\Bild\\adv\\still)")
    ap.add_argument("--still-fade", type=float, default=0.6, help="Dauer der Ueberblendung in das Abschlussbild (Sekunden)")
    ap.add_argument("--no-still", action="store_true", help="kein Abschlussbild, stattdessen letztes Videobild halten")
    ap.add_argument("--climax-seconds", type=float, default=0, help="Climax-Teil auf genau so viele Sekunden dehnen (z. B. 6); ueberschreibt --slow")
    ap.add_argument("--start-hold", type=float, default=3, help="Dauer des Startbilds am Anfang (Sekunden, nur --blend)")
    ap.add_argument("--start-fade", type=float, default=0.1, help="Ueberblendung Startbild -> erster Clip (Sekunden)")
    ap.add_argument("--no-start", action="store_true", help="kein Startbild voranstellen")
    ap.add_argument("--full", action="store_true", help="Szenen-Video im Original-Ablauf (Laenge/Pausen nach Skript, mit Sprache und Untertiteln)")
    ap.add_argument("--subs", choices=["none", "sidecar", "srt", "embed", "burn"], default="none",
                    help="--full: none = keine Untertitel (Standard); embed = als umschaltbare Spur im Video (mov_text, fast alle Player); sidecar = .ass neben dem Video (mit Stil); srt = .srt neben dem Video; burn = fest ins Bild")
    ap.add_argument("--sub-lang", default="en", help="Sprachcode der Untertitelspur (en, de, fr, ja)")
    ap.add_argument("--missing", choices=["skip", "english", "request"], default="skip", help="fehlt die Uebersetzung in --sub-lang: skip = Video nicht bauen, english = englischen Text nehmen, request = nicht bauen und Datei mit offenen Zeilen schreiben")
    ap.add_argument("--flat", action="store_true", help="Ausgabe direkt in --dst (ohne Unterordner adv/movie)")
    ap.add_argument("--subs-only", action="store_true", help="vorhandene Videos nicht neu bauen, nur .ass und .srt neu schreiben (z. B. nach Aenderung des Spielernamens)")
    ap.add_argument("--intro", action="store_true", help="--full: auch die Vorszene (Hintergrundbild + Text vor dem Startbild) mitnehmen; Standard: Video beginnt mit dem H-Szenen-Startbild")
    ap.add_argument("--quality", default="large", choices=["lossless", "large", "medium", "small"], help="Ausgabequalitaet der Szenen-Videos")
    ap.add_argument("--gpu", action="store_true", help="Kodieren mit der NVIDIA-Grafikkarte (NVENC); faellt ohne passende Karte/ffmpeg auf CPU zurueck")
    ap.add_argument("--no-bgm", action="store_true", help="--full: keine Hintergrundmusik")
    ap.add_argument("--bgm-db", type=float, default=-18.0, help="--full: Lautstaerke der Hintergrundmusik in dB (Standard -18 = dezent)")
    ap.add_argument("--only", default="", help="nur diese Clips (Namen ohne .mp4, mit Komma getrennt)")
    ap.add_argument("--total", type=float, default=30, help="Laenge von Climax + Abschlussbild zusammen in Sekunden (Standard 30); die Vorgaenger-Zeiten kommen dazu. Ohne Abschlussbild: Haltezeit des letzten Bildes. Bei --mode loop: Gesamtlaenge")
    ap.add_argument("--incomplete", choices=["skip", "build"], default="skip", help="skip = Szenen mit fehlenden Vorgaenger-Clips/Bildern ueberspringen (spaeter nachholen), build = trotzdem mit dem bauen, was da ist")
    ap.add_argument("--shard", default="", help="K/N: nur jede N-te Szene (K = 1..N) bearbeiten, damit N Fenster parallel arbeiten koennen")
    ap.add_argument("--pattern", default="04")
    ap.add_argument("--src", type=Path, default=SRC)
    ap.add_argument("--dst", type=Path, default=DST)
    a = ap.parse_args()
    if a.still_dir is None:
        a.still_dir = a.src.parent / "Bild" / "adv" / "still"
    ff, fp = find("ffmpeg"), find("ffprobe")
    global GPU, QUALITY
    GPU = False
    QUALITY = a.quality
    if a.gpu:
        GPU = gpu_ok(ff)
        print("GPU-Kodierung (NVENC) aktiv" if GPU else "NVENC nicht verfuegbar - nutze die CPU", flush=True)
    rx = re.compile(r"\d{2}" + re.escape(a.pattern) + r"\.mp4$")
    only = {x.strip().lower() for x in a.only.split(",") if x.strip()}
    vids = [v for v in sorted(a.src.rglob("*.mp4")) if rx.search(v.name) and (not only or v.stem.lower() in only)]
    if a.shard:
        k_, n_ = (int(x) for x in a.shard.split("/"))
        vids = [v for i, v in enumerate(vids) if i % n_ == k_ - 1]
        print(f"Teil {k_} von {n_}", flush=True)
    print(f"{len(vids)} Clips mit Endung {a.pattern} gefunden", flush=True)
    ok = skip = bad = n_inc = 0
    for v in vids:
        out = (a.dst / v.name) if a.flat else (a.dst / v.relative_to(a.src))
        if a.subs_only:
            if out.exists() and write_subs_only(a, v, out, ff, fp):
                ok += 1
            else:
                skip += 1
            continue
        if out.exists():
            skip += 1
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        _t0 = time.time()
        _tm = {}
        print("@@P 3 Vorbereitung", flush=True)
        try:
            P = loop_period(ff, v)
            e = P - a.end
            s = max(e - a.lead, 0)
            vf = f"select='between(n,{s},{e})',setpts=N/60/TB"
            slow = a.slow
            if a.climax_seconds > 0:
                slow = ((e - s + 1) / 60.0) / a.climax_seconds
            if slow < 1:
                vf += f",setpts=PTS/{slow:.5f},minterpolate=fps=60:mi_mode=mci:mc_mode=aobmc:vsbmc=1"
            tmp = out.with_suffix(".tmp.mp4")
            base = v.name[:-len(a.pattern) - 4]                     # hs_x_mo_02
            preds = [v.with_name(f"{base}{n:02d}.mp4") for n in range(1, int(a.pattern))]
            if a.blend and a.incomplete == "skip":
                miss = [p.name for p in preds if not p.exists()]
                if not a.full and not a.no_start and not find_still(v, a.still_dir, "01"):
                    miss.append("Startbild")
                if not a.full and not a.no_still and not find_still(v, a.still_dir):
                    miss.append("Abschlussbild")
                if miss:
                    print(f"  {v.name}: uebersprungen, es fehlt noch: {', '.join(miss)}", flush=True)
                    n_inc += 1
                    continue
            preds = [p for p in preds if p.exists()]               # 0201, 0202, 0203 (andere Gesichtsausdruecke)
            full = None
            hold_v, total_v, pre_list, intro_img = a.start_hold, a.total, None, None
            if a.full:
                full = prepare_full(a, v, ff, fp, preds)
                if isinstance(full, str):
                    print(f"  {v.name}: uebersprungen, {full}", flush=True)
                    n_inc += 1
                    continue
                hold_v, total_v, pre_list, intro_img = full["hold"], full["total"], full["pre"], full["intro"]
            if full and full.get("stills"):
                imgs = []
                for t_, vv_ in full["stills"]:
                    im_ = find_still(v, a.still_dir, vv_)
                    if not im_:
                        break
                    imgs.append((t_, im_))
                if len(imgs) != len(full["stills"]):
                    print(f"  {v.name}: uebersprungen, Standbild fehlt: {[vv for _, vv in full['stills']]}", flush=True)
                    n_inc += 1
                    continue
                print(f"  {v.name}: Szene besteht nur aus Standbildern ({len(imgs)}) - Standbild-Video", flush=True)
                fd_ = 0.6
                files, durs = [], []
                for k_, (t_, im_) in enumerate(imgs):
                    t_n = imgs[k_ + 1][0] if k_ + 1 < len(imgs) else full["tend"]
                    d_ = max(t_n - t_, 1.0) + (fd_ if k_ + 1 < len(imgs) else 0.0)
                    sc_ = out.with_name(f"{out.stem}.stl{k_}.mp4")
                    subprocess.run([ff, "-y", "-v", "error", "-loop", "1", "-framerate", "30", "-i", str(im_), "-t", f"{d_:.4f}",
                                    "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,format=yuv420p", "-r", "30",
                                    *V(16, still=True), str(sc_)], check=True)
                    files.append(sc_)
                    durs.append(d_)
                flt, last, cum = "", "[0:v]", durs[0]
                for n_ in range(1, len(files)):
                    flt += f"{last}[{n_}:v]xfade=transition=fade:duration={fd_:.3f}:offset={cum - fd_:.4f}[x{n_}];"
                    last = f"[x{n_}]"
                    cum += durs[n_] - fd_
                flt += f"{last}setpts=PTS-STARTPTS[o]"
                cmd = [ff, "-y", "-v", "error"]
                for f_ in files:
                    cmd += ["-i", str(f_)]
                cmd += ["-filter_complex", flt, "-map", "[o]", "-an", "-r", "30", *V(16), str(tmp)]
                _tm["Clips"] = time.time() - _t0
            elif a.blend and preds:
                if not full and a.target_minutes > 0:
                    a.pre_seconds = max((a.target_minutes * 60 - a.start_hold - a.total) / len(preds), 1.0)
                enc = ["-an", "-r", "60", *V(16)]
                Pc, Fc = period_frames(ff, v)
                PF = [period_frames(ff, p) for p in preds]
                n_pred = len(preds)
                starts = [0]
                _si = None if (a.no_start or (full and full["hold"] <= 0.01)) else find_still(v, a.still_dir, "01")
                if _si:
                    starts[0] = still_match(ff, _si, PF[0][1])      # erster Clip beginnt in der Pose des Startbilds
                Pl, Fl = PF[-1]
                q = pose_prev(Fl, Fc, s)
                nfrs, ends = [], []
                for k_ in range(n_pred):                          # Frames je Vorgaenger + Endphase; naechster Clip startet passend zur Endphase
                    Pk = PF[k_][0]
                    if full:
                        n0 = int(round(pre_list[k_] * 60))
                        if k_ == n_pred - 1:
                            r_ = (q - (starts[k_] + n0)) % Pk
                            nk = n0 + r_ if r_ <= Pk / 2 else n0 - (Pk - r_)
                        else:
                            nk = n0
                    else:
                        kl_ = max(int(a.pre_seconds * 60 / Pk + 0.999), 1) if a.pre_seconds > 0 else a.pre_loops
                        nk = kl_ * Pk
                        if k_ == n_pred - 1:
                            nk += (q - starts[k_]) % Pk
                    nk = max(int(nk), 6)
                    nfrs.append(nk)
                    ends.append((starts[k_] + nk) % Pk)
                    if k_ + 1 < n_pred:
                        starts.append(pose_next(PF[k_][1], ends[-1], PF[k_ + 1][1]))
                try:                                              # Qualitaet der Schnitte ins Protokoll (Posenabweichung 0-255, klein = sauber)
                    qual = []
                    for k_ in range(1, n_pred):
                        Fa_, Fb_ = PF[k_ - 1][1], PF[k_][1]
                        qual.append(round(float(np.abs(Fa_[(ends[k_ - 1] - 1) % len(Fa_)] - Fb_[(starts[k_] - 1) % len(Fb_)]).mean()), 1))
                    qual.append(round(float(np.abs(Fl[(q - 1) % len(Fl)] - Fc[(s - 1) % len(Fc)]).mean()), 1))
                    print(f"  Schnittqualitaet (Posenabweichung je Uebergang, ~1-3 sauber): {qual}  Startphasen {starts} Climax-Phase {q}", flush=True)
                except Exception:  # noqa: BLE001
                    pass
                files, durs, temps = [], [], []
                for idx, p in enumerate(preds):
                    Pp, Fp = PF[idx]
                    nfr = nfrs[idx]
                    kl = (starts[idx] + nfr) // Pp + 1
                    one = out.with_name(f"{out.stem}.one{idx}.mp4")
                    pre = out.with_name(f"{out.stem}.pre{idx}.mp4")
                    subprocess.run([ff, "-y", "-v", "error", "-i", str(p), "-vf", f"select='lt(n,{Pp})',setpts=N/60/TB", "-an", "-r", "60",
                                    *V(10), str(one)], check=True)
                    subprocess.run([ff, "-y", "-v", "error", "-i", str(one), "-vf",
                                    f"loop=loop={kl + 2}:size={Pp}:start=0,select='between(n,{starts[idx]},{starts[idx] + nfr - 1})',setpts=N/60/TB"] + enc + [str(pre)], check=True)
                    got = int(subprocess.run([fp, "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(pre)],
                                             capture_output=True, text=True).stdout.strip() or 0)
                    if got != nfr:
                        print(f"  WARNUNG: Vorgaenger {idx} hat {got} statt {nfr} Frames (Phase koennte abweichen)", flush=True)
                    temps += [one, pre]
                    files.append(pre)
                    durs.append(nfr / 60.0)
                has_start = False
                start_img = None if (a.no_start or (full and full["hold"] <= 0.01)) else find_still(v, a.still_dir, "01")
                if start_img:
                    sclip = out.with_name(f"{out.stem}.pre_start.mp4")
                    sdur = hold_v + a.start_fade
                    subprocess.run([ff, "-y", "-v", "error", "-loop", "1", "-framerate", "60", "-i", str(start_img), "-t", f"{sdur:.4f}",
                                    "-vf", "scale=1280:720,format=yuv420p", "-r", "60", *V(16, still=True), str(sclip)], check=True)
                    temps.append(sclip)
                    files.insert(0, sclip)
                    durs.insert(0, sdur)
                    has_start = True
                if intro_img is not None:
                    iclip = out.with_name(f"{out.stem}.pre_intro.mp4")
                    idur = full["t_start"] + INTRO_FADE
                    subprocess.run([ff, "-y", "-v", "error", "-loop", "1", "-framerate", "60", "-i", str(intro_img), "-t", f"{idur:.4f}",
                                    "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,format=yuv420p", "-r", "60",
                                    *V(16, still=True), str(iclip)], check=True)
                    temps.append(iclip)
                    files.insert(0, iclip)
                    durs.insert(0, idur)
                segclip = out.with_name(f"{out.stem}.seg.mp4")
                subprocess.run([ff, "-y", "-v", "error", "-i", str(v), "-vf", vf] + enc + [str(segclip)], check=True)
                temps.append(segclip)
                files.append(segclip)
                fade = max(round(a.fade * 60), 1) / 60.0
                cum = durs[0]
                flt, last = "", "[0:v]"
                for n in range(1, len(files)):
                    lab = f"[x{n}]"
                    fd = (INTRO_FADE if (intro_img is not None and n == 1) else a.start_fade if (has_start and n == (2 if intro_img is not None else 1)) else fade)
                    flt += f"{last}[{n}:v]xfade=transition=fade:duration={fd:.5f}:offset={cum - fd:.5f}{lab};"
                    last = lab
                    if n < len(files) - 1:
                        cum = cum + durs[n] - fd
                still = None if a.no_still else find_still(v, a.still_dir)
                if still:
                    nseg = int(subprocess.run([fp, "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries", "stream=nb_read_frames",
                                               "-of", "csv=p=0", str(segclip)], capture_output=True, text=True).stdout.strip() or 0)
                    L = cum - fade + nseg / 60.0                       # Laenge bis zum Ende des Climax
                    stclip = out.with_name(f"{out.stem}.seg_still.mp4")
                    subprocess.run([ff, "-y", "-v", "error", "-loop", "1", "-framerate", "60", "-i", str(still), "-t", f"{total_v - nseg / 60.0:.4f}",
                                    "-vf", "scale=1280:720,format=yuv420p", "-r", "60", *V(16, still=True),
                                    str(stclip)], check=True)
                    temps.append(stclip)
                    files.append(stclip)
                    flt += (f"{last}tpad=stop_mode=clone:stop_duration={a.still_fade}[pd];"
                            f"[pd][{len(files) - 1}:v]xfade=transition=fade:duration={a.still_fade}:offset={L:.5f},setpts=PTS-STARTPTS[o]")
                else:
                    flt += f"{last}tpad=stop_mode=clone:stop_duration={total_v},setpts=PTS-STARTPTS[o]"
                _tm["Clips"] = time.time() - _t0
                cmd = [ff, "-y", "-v", "error"]
                for f_ in files:
                    cmd += ["-i", str(f_)]
                cmd += ["-filter_complex", flt, "-map", "[o]", "-an", "-r", "60", *V(16), str(tmp)]
            elif a.mode == "freeze" and not a.no_still and find_still(v, a.still_dir):
                still = find_still(v, a.still_dir)
                segclip = out.with_name(f"{out.stem}.seg.mp4")
                stclip = out.with_name(f"{out.stem}.seg_still.mp4")
                subprocess.run([ff, "-y", "-v", "error", "-i", str(v), "-vf", vf, "-an", "-r", "60", "-c:v", "libx264", "-crf", "14",
                                "-preset", "veryfast", "-pix_fmt", "yuv420p", str(segclip)], check=True)
                nseg = int(subprocess.run([fp, "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries", "stream=nb_read_frames",
                                           "-of", "csv=p=0", str(segclip)], capture_output=True, text=True).stdout.strip() or 0)
                subprocess.run([ff, "-y", "-v", "error", "-loop", "1", "-framerate", "60", "-i", str(still), "-t", f"{a.total - nseg / 60.0:.4f}",
                                "-vf", "scale=1280:720,format=yuv420p", "-r", "60", *V(16, still=True), str(stclip)], check=True)
                cmd = [ff, "-y", "-v", "error", "-i", str(segclip), "-i", str(stclip), "-filter_complex",
                       f"[0:v]tpad=stop_mode=clone:stop_duration={a.still_fade}[pd];[pd][1:v]xfade=transition=fade:duration={a.still_fade}:offset={nseg / 60.0:.5f},setpts=PTS-STARTPTS[o]",
                       "-map", "[o]", "-an", "-r", "60", *V(16), str(tmp)]
            elif a.mode == "freeze":
                cmd = [ff, "-y", "-v", "error", "-i", str(v), "-vf", vf + f",tpad=stop_mode=clone:stop_duration={a.total},setpts=PTS-STARTPTS",
                       "-an", "-r", "60", *V(16), str(tmp)]
            else:
                seg = out.with_suffix(".seg.mp4")
                subprocess.run([ff, "-y", "-v", "error", "-i", str(v), "-vf", vf, "-an", "-r", "60", "-c:v", "libx264", "-crf", "14",
                                "-preset", "veryfast", "-pix_fmt", "yuv420p", str(seg)], check=True)
                cmd = [ff, "-y", "-v", "error", "-stream_loop", "2000", "-i", str(seg), "-t", str(a.total), "-c:v", "libx264", "-crf", "16",
                       "-preset", "veryfast", "-pix_fmt", "yuv420p", str(tmp)]
            _t1 = time.time()
            print("@@P 10 Video bauen", flush=True)
            print("@@D %.3f" % float(total_v), flush=True)
            if cmd and cmd[0] == ff and "-progress" not in cmd:
                cmd[2:2] = ["-progress", "pipe:1", "-nostats"]
            subprocess.run(cmd, check=True)
            print("@@P 80 Ton und Untertitel", flush=True)
            _tm["Zusammenfuegen"] = time.time() - _t1
            _t2 = time.time()
            if full:
                finish_full(a, ff, fp, full, tmp)
            if full:
                _tm["Ton"] = time.time() - _t2
            tmp.replace(out)
            print("@@P 100 Fertig", flush=True)
            if full and full.get("ass_tmp"):
                Path(full["ass_tmp"]).replace(out.with_suffix(".ass"))
            if full and full.get("srt_tmp"):
                Path(full["srt_tmp"]).replace(out.with_suffix(".srt"))
            if a.mode == "loop" and not a.blend:
                seg.unlink()
            for x in list(out.parent.glob(out.stem + ".*.mp4")):
                if x.name != out.name and x.stem.split(".")[-1][:3] in ("one", "pre", "seg", "stl"):
                    x.unlink()
            ok += 1
            print(f"  {v.name}: Loop {P} Frames, Climax ab Frame {s}", flush=True)
            print("  Dauer %.1f min (%s)" % ((time.time() - _t0) / 60, ", ".join(f"{k} {x / 60:.1f}" for k, x in _tm.items())), flush=True)
        except Exception as ex:  # noqa: BLE001
            bad += 1
            print("  Fehler", v.name, ex, flush=True)
    print(f"Fertig: {ok} erzeugt, {skip} schon vorhanden, {n_inc} unvollstaendig uebersprungen, {bad} Fehler -> {a.dst}")


if __name__ == "__main__":
    main()
