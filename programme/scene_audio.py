"""Szenen-Skript (evsc) -> Zeitleiste, Sprachspur und Untertitel (ASS) fuer die Szenen-Videos.
Nachbildung des Spielablaufs: jede Sprachzeile wird einmal komplett abgespielt, Pausen/Lesezeiten nach dem Aufnahme-Modell:
  Sprache -> Sprache: 0,1 s; Erzaehltext: 1,8 s + 0,052 s je Zeichen; vor einer Sprachzeile nach Text: 0,19 s."""
__version__ = "0.1.0"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent))
import utf8fix  # noqa
import math, os, re, subprocess, textwrap
from pathlib import Path

PLAYER = os.environ.get("LEGECLO_PLAYER") or "the captain"     # ersetzt <name></name> (Spielername) in Text und Sprecherfeld
SUBLANG = os.environ.get("LEGECLO_SUBLANG") or "en"            # Sprache der Untertitel
TRANSDIR = os.environ.get("LEGECLO_TRANSDIR") or ""             # <Ordner>/<sprache>/<skriptname>.json  {"englische Zeile": "Uebersetzung"}
PH = "\x01"                                                      # Platzhalter fuer <name></name> waehrend der Verarbeitung
NARR_BASE, NARR_PER_CHAR, GAP_VV, GAP_NV = 1.8, 0.052, 0.1, 0.19
MK = re.compile(r"^hs_.+_(mo|st)_(\d{2})(\d{2})$", re.I)
CUE = re.compile(r"^voice_[A-Za-z0-9]+_.+_(\d{4})_\d\d$")


def _tokens(path):
    try:      # Videoerstellung: japanische Befehle + englischer Text (story\\evsc.py video_pfad); fehlt das Modul/Original, bleibt es beim Skript
        import sys as _sy; _sd = str(Path(__file__).resolve().parent / "story")
        if _sd not in _sy.path: _sy.path.insert(0, _sd)
        import evsc as _ev; path = _ev.video_pfad(path)
    except ImportError: pass
    b = Path(path).read_bytes()
    i = b.find(b"EVSC")
    toks = [t.decode("utf8", "replace") for t in b[i:].split(b"\0") if len(t) >= 2]
    toks = [t for t in toks if "�" not in t and all(c.isprintable() or c in "\n\t" for c in t)]
    toks = [t.replace("<name></name>", PH) for t in toks]
    st = next((j for j, t in enumerate(toks) if re.match(r"^(ab|hs)_", t)), 0)
    return toks[st:]


def entries(path):
    from collections import Counter
    toks = _tokens(path)
    cnt = Counter(toks)
    spk = {t for t, n in cnt.items() if n >= 3 and len(t) <= 24 and re.fullmatch(r"[A-Za-z' ]+", t)
           and not t.startswith(("cs_", "bgm", "ab_", "voice", "EVSC"))}
    spk.add(PH)
    out, k, last = [], 0, None
    while k < len(toks):
        t = toks[k]
        if MK.match(t):
            if t != last:
                out.append(dict(kind="marker", name=t))
            last = t
        elif t.startswith(("bgm_", "ab_", "cs_", "voice_", "se_")) or re.fullmatch(r"[a-z]{1,4}_[a-z0-9_\-]+", t) or re.fullmatch(r"[\d,]+", t) or t.startswith("EVSC"):
            if t.startswith("ab_") and not any(e["kind"] != "marker" for e in out):
                out.append(dict(kind="bg", name=t))
        elif k + 2 < len(toks) and toks[k + 1].startswith("cs_") and CUE.match(toks[k + 2]):
            sp = toks[k - 1] if k and toks[k - 1] in spk else None
            out.append(dict(kind="voiced", speaker=sp, text=t, acb=toks[k + 1], n=int(CUE.match(toks[k + 2]).group(1))))
            k += 2
        elif t in spk and k + 3 < len(toks) and CUE.match(toks[k + 3]):
            pass
        elif t in spk and k + 1 < len(toks) and not MK.match(toks[k + 1]) and toks[k + 1] not in spk \
                and not toks[k + 1].startswith(("bgm_", "ab_", "cs_", "voice_", "se_", "EVSC")) and not re.fullmatch(r"[\d,]+", toks[k + 1]):
            out.append(dict(kind="narr", speaker=t, text=toks[k + 1]))      # Sprecher ohne Stimme (z. B. der Spieler)
            k += 1
        else:
            out.append(dict(kind="narr", text=t))
        k += 1
    return _localize(out, path)


def trans_file(path):
    return Path(TRANSDIR) / SUBLANG / (Path(path).stem + ".json") if TRANSDIR else None


def _localize(out, path):
    """Uebersetzung einsetzen (falls Sprache != en) und den Spielernamen der Sprache an die Stelle von <name></name> setzen."""
    import json
    tr = {}
    tf = trans_file(path)
    if SUBLANG != "en" and tf and tf.exists():
        try:
            tr = json.loads(tf.read_text(encoding="utf8"))
        except (OSError, ValueError):
            tr = {}
    for e in out:
        if "text" not in e:
            continue
        key = e["text"].replace(PH, "<name></name>")
        e["src"] = key
        if SUBLANG != "en":
            t = tr.get(key)
            e["missing"] = not t
            if t:
                e["text"] = t.replace("<name></name>", PH)
        e["text"] = e["text"].replace(PH, PLAYER)
        if e.get("speaker"):
            e["speaker"] = e["speaker"].replace(PH, PLAYER)
    return out


def missing_lines(ents):
    """Englische Zeilen, fuer die in der gewaehlten Untertitelsprache keine Uebersetzung vorliegt."""
    seen, res = set(), []
    for e in ents:
        if e.get("missing") and e["src"] not in seen:
            seen.add(e["src"])
            res.append(e["src"])
    return res


def wav_dur(ff, p):
    try:
        r = subprocess.run([ff.replace("ffmpeg", "ffprobe") if "ffmpeg" in ff else "ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", str(p)], capture_output=True, text=True)
        return float(r.stdout.strip())
    except Exception:  # noqa: BLE001
        return 0.0


def timeline(ents, voice_path, dur_of):
    """-> (events, marks). events: dict(t0,t1,kind,speaker,text,wav); marks: [(t, 'mo'|'st', SS, VV)]"""
    t, ev, marks, started = 0.0, [], [], False
    bg = None
    for i, e in enumerate(ents):
        k = e["kind"]
        if k == "bg":
            bg = e["name"]
        elif k == "marker":
            if not started:
                continue
            m = MK.match(e["name"])
            marks.append((t, m.group(1).lower(), m.group(2), m.group(3)))
        elif k == "narr":
            started = True
            d = NARR_BASE + NARR_PER_CHAR * len(e["text"])
            ev.append(dict(t0=t, t1=t + d, kind="narr", speaker=e.get("speaker"), text=e["text"], wav=None))
            t += d
            nxt = next((x for x in ents[i + 1:] if x["kind"] in ("voiced", "narr")), None)
            if nxt and nxt["kind"] == "voiced":
                t += GAP_NV
        elif k == "voiced":
            started = True
            w = voice_path(e["acb"], e["n"])
            d = dur_of(w) if w else NARR_BASE + NARR_PER_CHAR * len(e["text"])      # keine Stimme (Cue fehlt im Spiel): Text wie Erzaehlertext stehen lassen
            ev.append(dict(t0=t, t1=t + d, kind="voiced", speaker=e["speaker"], text=e["text"], wav=w))
            t += d
            nxt = next((x for x in ents[i + 1:] if x["kind"] in ("voiced", "narr")), None)
            if nxt and nxt["kind"] == "voiced":
                t += GAP_VV
    return ev, marks, t, bg


def _rr(x, y, w, h, r):
    k = r * 0.5523
    return (f"m {x+r} {y} l {x+w-r} {y} b {x+w-r+k:.0f} {y} {x+w} {y+r-k:.0f} {x+w} {y+r} l {x+w} {y+h-r} "
            f"b {x+w} {y+h-r+k:.0f} {x+w-r+k:.0f} {y+h} {x+w-r} {y+h} l {x+r} {y+h} "
            f"b {x+r-k:.0f} {y+h} {x} {y+h-r+k:.0f} {x} {y+h-r} l {x} {y+r} b {x} {y+r-k:.0f} {x+r-k:.0f} {y} {x+r} {y}")


def _srt_ts(s):
    s = max(s, 0)
    return f"{int(s//3600):02d}:{int(s%3600//60):02d}:{int(s%60):02d},{int(round((s%1)*1000))%1000:03d}"


def write_srt(path, events, t_off):
    """Untertitel als .srt (ohne Stil; Sprecher als Praefix) - wird von fast allen Playern verstanden."""
    out, n = [], 0
    for e in events:
        a, b = e["t0"] - t_off, e["t1"] - t_off + 0.15
        if b <= 0:
            continue
        n += 1
        txt = ("%s: " % e["speaker"] if e["speaker"] else "") + e["text"]
        out.append(f"{n}\n{_srt_ts(a)} --> {_srt_ts(b)}\n{txt}\n")
    Path(path).write_text("\n".join(out), encoding="utf-8-sig")


def _ts(s):
    cs = int(round(max(s, 0) * 100))      # erst auf Hundertstel runden: sonst entsteht bei x,996 s die ungueltige Zeit 0:00:60.00
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs % 6000 / 100:05.2f}"


_NAME_FONTS = (r"C:\Windows\Fonts\arialbd.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")


def _text_w(text, size):
    """Breite von text (fett, Arial bzw. metrikgleiche Liberation Sans) bei Schriftgroesse size in Pixeln; None wenn keine Schrift gefunden."""
    try:
        from PIL import ImageFont
    except Exception:
        return None
    for f in _NAME_FONTS:
        if os.path.exists(f):
            try: return float(ImageFont.truetype(f, 100).getlength(text)) * size / 100.0
            except Exception: continue
    return None


def name_fs(text, k, plate_w=262, pad=16, fs0=26):
    """Schriftgroesse des Namens: das Namensfeld hat feste Groesse (Plate, plate_w x k breit, Rand pad x k); ein Name, der nicht hineinpasst, wird verkleinert
    (Beobachtung im Spiel, kein Code-Beleg), bis er hineinpasst. Ohne Schrift zum Messen: Breite je Zeichen = 0,62 x Groesse (fette Arial, Mittel), Hinweis im Code statt Messung."""
    fs = fs0 * k; avail = (plate_w - 2 * pad) * k
    w = _text_w(text, fs)
    if w is None: w = len(text) * 0.62 * fs
    if w > avail: fs = fs * avail / w
    return max(1, int(fs))


def write_ass(path, events, t_off, W=1280, H=720, narr_hold=0.0, k=1.0):
    x0 = int(W * 0.235)
    hdr = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n"
           "[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,"
           "ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
           f"Style: Text,Arial,{int(26*k)},&H00FFFFFF,&H00FFFFFF,&H00402A1C,&H80000000,0,0,0,0,100,100,0,0,1,2.6,0.6,7,10,10,10,1\n"
           f"Style: Name,Arial,{int(26*k)},&H00FFFFFF,&H00FFFFFF,&H00305AA0,&H00000000,1,0,0,0,100,100,0,0,1,2.2,0,7,10,10,10,1\n"
           f"Style: Plate,Arial,{int(20*k)},&H0040A5F2,&H0040A5F2,&H0090D8FF,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1\n\n"
           "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n")
    L = []
    evs = sorted(events, key=lambda e: (e["t0"], e["t1"]))
    for i, e in enumerate(evs):
        a, b = e["t0"] - t_off, e["t1"] - t_off + 0.15
        if i + 1 < len(evs):                      # nie in die naechste Zeile hineinragen (sonst liegen zwei Texte uebereinander)
            b = min(b, evs[i + 1]["t0"] - t_off - 0.02)
        if b <= 0:
            continue
        if b - a < 0.2:
            b = a + 0.2
        wrapped = textwrap.wrap(e["text"], 58) or [""]
        n = len(wrapped)
        ty = int(min(H * 0.785, H * 0.965 - n * 32 * k))
        if e["speaker"]:
            py = int(H * 0.72)
            L.append(f"Dialogue: 0,{_ts(a)},{_ts(b)},Plate,,0,0,0,,{{\\pos(0,0)\\p1\\bord1.5\\blur1}}{_rr(x0, py, int(262*k), int(34*k), int(17*k))}")
            nfs = name_fs(e['speaker'], k); ny = py + int(2*k) + int((int(26*k) - nfs) / 2)      # Name passt sich der festen Namensfeld-Breite an, senkrecht mittig wie vorher
            L.append(f"Dialogue: 1,{_ts(a)},{_ts(b)},Name,,0,0,0,,{{\\an7\\pos({x0+int(16*k)},{ny})\\fs{nfs}}}{e['speaker']}")
            ty = max(ty, py + int(44*k))
        body = "\\N".join(wrapped).replace("{", "(").replace("}", ")")
        L.append(f"Dialogue: 1,{_ts(a)},{_ts(b)},Text,,0,0,0,,{{\\an7\\pos({x0+4},{ty})}}{body}")
    Path(path).write_text(hdr + "\n".join(L) + "\n", encoding="utf-8-sig")


def _acb_of_wav(wav, res=None):
    """ACB (.acb.bytes) zur exportierten WAV (bgm_scene_0018_1.wav -> resource/sound/native/bgm/bgm_scene_0018.acb.bytes; adv/se_scene_0003_01_1.wav -> adv/se_scene_0003_01.acb.bytes)."""
    import re
    from pathlib import Path
    p = Path(wav); nm = re.sub(r"_\d+$", "", p.stem)
    if res is None:
        for q in p.parents:
            if (q / "com.dmm.johren.ntk.legeclo/files/resource").is_dir(): res = q / "com.dmm.johren.ntk.legeclo/files/resource"; break
    return None if res is None else Path(res) / "sound/native" / p.parent.name / (nm + ".acb.bytes")


def cue_volume(wav, res):
    """Volume that the cue sheet (ACB) of the game gives this sound (1.0 = unchanged), see acbcues.wave_volumes."""
    import acbcues, re
    m = re.search(r"_(\d+)$", Path(wav).stem); p = _acb_of_wav(wav, res); v = acbcues.wave_volumes(p) if p is not None and Path(p).exists() else None
    if m is None or v is None or v.get(int(m.group(1))) is None: raise RuntimeError("Sound %s: volume not readable (cue sheet or sound/native/alter.acf.bytes missing or unclear) - no clip is created" % wav)
    return v[int(m.group(1))]


def layered(path, res, load, SR):
    """Sound effect whose cue starts several waveforms (acbcues.layers): the finished sum with volume, or None for an ordinary cue with one waveform."""
    import acbcues, numpy as np
    acb = _acb_of_wav(path, res); ly = acbcues.layers(acb) if acb is not None and Path(acb).exists() else None
    if ly is None or (len(ly) == 1 and ly[0]["delay"] == 0 and ly[0]["attack"] == 0 and ly[0]["cents"] == 0): return None
    if acbcues.wave_loops(acb) is not False: raise RuntimeError("Sound effect %s: several layers with a loop - no clip is created" % path)
    parts = []
    for l in ly:
        f = Path(path).with_name(re.sub(r"_\d+$", "_%d" % l["n"], Path(path).stem) + ".wav")
        if not f.exists(): raise RuntimeError("Sound effect %s: layer %s missing - no clip is created" % (path, f.name))
        x = load(f, 2)
        if l["cents"]:      # pitch = playback speed 2^(cents/1200)
            t = np.arange(int(len(x) / 2 ** (l["cents"] / 1200.0))) * 2 ** (l["cents"] / 1200.0); k = np.minimum(t.astype(np.int64), len(x) - 2); u = (t - k)[:, None].astype(np.float32); x = x[k] * (1 - u) + x[k + 1] * u
        if l["attack"]: x = x * np.minimum(np.arange(len(x)) / (l["attack"] * SR), 1).astype(np.float32)[:, None]
        parts.append((int(round(l["delay"] * SR)), x * np.float32(l["volume"])))
    out = np.zeros((max(i + len(x) for i, x in parts), 2), np.float32)
    for i, x in parts: out[i:i + len(x)] += x
    return out


def _level(vol, t):
    """Volume at the times t: a number, or steps [(time, volume)] = volume of the sound category, set anew by every sound that starts (story/sound_plan.py)."""
    import numpy as np
    if not isinstance(vol, list): return np.float32(vol)
    tt = np.array([x[0] for x in vol]); vv = np.array([x[1] for x in vol], np.float32)
    return vv[np.clip(np.searchsorted(tt, t + 1e-6, side="right") - 1, 0, len(vv) - 1)][:, None]


def loop_sequence(b, info, skip, need, what):
    """Wellenform wie CRI sie abspielt: HCA-Schleife (acbcues.hca_loop): erster Durchlauf Sample 0..end, danach springt die Wiedergabe immer nach 'start' zurueck (Einleitung nur einmal).
    Die exportierte WAV enthaelt Einleitung + 2 Schleifen + 10 s Ausblenden (vgmstream) - nur die ersten 'end' Samples sind das Original, der Rest darf nie benutzt werden.
    Ohne Schleife (LoopFlag != 2): einmal, danach Stille (Rueckgabe kuerzer als need). Ohne lesbare Schleifendaten kein Schaetzen -> Abbruch."""
    import numpy as np
    if info is None: raise RuntimeError("%s: loop points not readable (ACB/HCA header missing) - no clip is created" % what)
    if info.get("rate", 44100) != 44100:      # a few sounds have 48000 Hz (se_scene_0131_01): b is already converted to 44100 Hz, the points of the file are not
        k = 44100.0 / info["rate"]; info = {a: v if a in ("loop", "rate") else int(round(v * k)) for a, v in info.items()}; n = info["end"] if info.get("loop") else info["total"]
        if 0 < n - len(b) <= 64: info["end" if info.get("loop") else "total"] = len(b)      # the converter of ffmpeg leaves out the last few samples
    n_end = int(info["end"]) if info.get("loop") else int(info["total"])
    if len(b) < n_end: raise RuntimeError("%s: WAV shorter than the waveform in the ACB (%d < %d samples) - no clip is created" % (what, len(b), n_end))
    head = b[:n_end]
    if not info.get("loop") or skip + need <= len(head):
        return head[skip:skip + need]
    lp = b[int(info["start"]):n_end]
    if len(lp) == 0: raise RuntimeError("%s: empty loop in the ACB - no clip is created" % what)
    seq = np.concatenate([head] + [lp] * ((skip + need - len(head)) // len(lp) + 1))
    return seq[skip:skip + need]


def mix_voices(ff, events, t_off, total, out_wav, bgm=None, bgm_db=-18.0, se=None, voice_gain=1.0, res=None):
    """Stimmen (mono -> beide Kanaele) + optional Musik. bgm = [(wav, t0, t1)] in Video-Zeit; Musik wird geloopt, ein-/ausgeblendet."""
    import numpy as np, wave
    SR = 44100
    N = int(total * SR) + SR
    mix = np.zeros((N, 2), np.float32)

    def _direct(p):
        """A finished WAV of the converter (16 bit, 44100 Hz) read here instead of by a program of its own: the same numbers as from ffmpeg. None = other format, ffmpeg does it."""
        try:
            with wave.open(str(p), "rb") as w:
                c = w.getnchannels()
                if w.getsampwidth() != 2 or w.getframerate() != SR or c not in (1, 2) or w.getcomptype() != "NONE": return None
                x = np.frombuffer(w.readframes(w.getnframes()), "<i2")
        except (OSError, EOFError, wave.Error): return None
        if c == 2: return (x[:len(x) // 2 * 2].astype(np.float32) / np.float32(32768.0)).reshape(-1, 2)
        return _mono(x)

    def _mono(x):
        v = x.astype(np.float32) / np.float32(32768.0) * np.float32(math.sqrt(0.5)); return np.repeat(v[:, None], 2, 1)

    def _dekodieren(p, ch):
        if ch == 2:
            x = _direct(p)
            if x is not None: return x
        r = subprocess.run([ff, "-v", "error", "-i", str(p), "-f", "f32le", "-ac", str(ch), "-ar", str(SR), "-"], capture_output=True)
        x = np.frombuffer(r.stdout, np.float32)
        return x.reshape(-1, ch) if ch > 1 else x
    # 16.12.: alle benoetigten Dateien vorab gleichzeitig dekodieren (je Datei ein ffmpeg wie bisher); gemischt wird danach in derselben Reihenfolge -> gleiche Summe
    _vorab = {}
    if os.environ.get("LEGECLO_SOUND_PARALLEL", "1") != "0":      # am PC belegt (Engine_Gleich_Ton 16.12.: 3 Szenen, Bild + Ton gleich)
        from concurrent.futures import ThreadPoolExecutor
        _jobs = [(e["wav"], 2) for e in events if e["kind"] == "voiced" and e["wav"]] + [(b_[0], 2) for b_ in (bgm or [])] + [(s_[0], 2) for s_ in (se or [])]
        _jobs = list(dict.fromkeys((str(p_), c_) for p_, c_ in _jobs))
        with ThreadPoolExecutor(max_workers=8) as _ex:
            for k_, v_ in zip(_jobs, _ex.map(lambda j_: _dekodieren(*j_), _jobs)): _vorab[k_] = v_

    def load(p, ch):
        v_ = _vorab.get((str(p), ch))
        return v_ if v_ is not None else _dekodieren(p, ch)
    for e in events:
        if e["kind"] == "voiced" and e["wav"]:
            x = load(e["wav"], 2)      # a mono voice comes from the middle: 0.7071 on each side (pan law of the mixer, libcri 0xb6480), the same as the conversion of ffmpeg
            if e.get("len"): x = x[:int(e["len"] * SR)]      # VOICE_STOP: Stimme vorzeitig beendet
            i = int(round((e["t0"] - t_off) * SR))
            if i < 0:                                    # Zeile hat vor dem Ausschnitt begonnen: Rest der Stimme mischen
                x = x[-i:]; i = 0
            if i >= N or len(x) == 0:
                continue
            n = min(len(x), N - i)
            voice_gain_ = voice_gain * cue_volume(e["wav"], res)
            mix[i:i + n] += x[:n] * np.float32(voice_gain_)      # Stimmen-Lautstaerke (Studio-Regler Voice; 1,0 = wie bisher)
    # Musik: bgm = [(wav, t0, t1, fade_ein_s, fade_aus_s, lautstaerke)] in Video-Zeit (Quelle: Spielcode, siehe belege.TON_*):
    # Lautstaerke = Skript-Lautstaerke (0 -> 1) x Sound-Einstellung 0,5; Schleife = ganze Wellenform (ACB LoopFlag 2) nahtlos; Ein-/Ausblenden linear ueber die Skript-Zeit
    for bg_ in (bgm or []):
        if len(bg_) == 3:                                # Climax-Videos (eigene Option --bgm-db, kein Story-Skript): 3er-Eintrag wie bisher
            path, t0, t1 = bg_; fi = fo = 1.5; vol = 10 ** (bgm_db / 20); t_end = t1; fo_ext = 0.0
        else:
            path, t0, t1, fi, fo, vol = bg_; t_end = t1 + fo; fo_ext = fo
        b = load(path, 2)
        if len(b) < SR:
            continue
        # BGM_STOP: Ton laeuft waehrend der Ausblendzeit weiter und blendet dabei aus
        a, z = int(max(t0 - t_off, 0) * SR), min(int((t_end - t_off) * SR), N)
        need = z - a
        if need <= 0:
            continue
        skip = int(max(t_off - t0, 0) * SR)              # Musik lief schon vor dem Ausschnitt: an der richtigen Stelle der Schleife weiter
        import acbcues
        seg = loop_sequence(b, acbcues.hca_loop(_acb_of_wav(path, res)), skip, need, "Music " + str(path)) * np.float32(vol if len(bg_) == 3 else cue_volume(path, res))      # CRI-Schleife (Start-/Endpunkt aus dem HCA-Kopf), keine ganze Datei neu starten
        need = len(seg)
        if need == 0: continue
        z = a + need
        tt = (np.arange(need) + a) / SR + t_off          # absolute Zeit je Sample
        if len(bg_) > 3: seg = seg * _level(vol, tt)
        env = np.ones(need, np.float32)
        if fi > 0:
            env = np.minimum(env, np.clip((tt - t0) / fi, 0, 1).astype(np.float32))
        if fo > 0:
            env = np.minimum(env, np.clip((t_end - tt) / fo, 0, 1).astype(np.float32))
        mix[a:z] += seg * env[:, None]
    wet = {}      # sounds for a bus with reverb: {settings: sum}
    for se_ in (se or []):                               # Effekttoene: ab t0, bis t1; Schleife nur wenn die ACB-Wellenform eine Schleife ist (LoopFlag 2), sonst einmal
        path, t0, t1, fo = se_[:4]
        loop = se_[4] if len(se_) > 4 else True
        vol = se_[5] if len(se_) > 5 else 1.0; once = len(se_) > 6 and se_[6]; cut = se_[7] if len(se_) > 7 else None; info = se_[8] if len(se_) > 8 else None      # once: a single sound out of a large cue sheet, plays exactly once
        ly = None if once else layered(path, res, load, SR); x = load(path, 2) if ly is None else ly
        a, z = int(max(t0 - t_off, 0) * SR), min(int((t1 - t_off) * SR), N)
        need = z - a
        if need <= 0 or len(x) < 10:
            continue
        import acbcues
        inf_ = None if once or ly is not None else acbcues.hca_loop(_acb_of_wav(path, res))
        skip = int(max(t_off - t0, 0) * SR)      # sound began before this part of the scene: continue at the right place
        if inf_ is not None or loop:      # gleiche CRI-Schleife wie bei der Musik (Export-WAV = Einleitung + 2 Schleifen + Ausblenden darf nicht als Ganzes wiederholt werden)
            x = loop_sequence(x, inf_, skip, need, "Sound effect " + str(path))
            if len(x) < need: need = len(x); z = a + need      # einmaliger Ton endet von selbst (kein Schleifen, kein Ausblenden)
        else:
            x = x[skip:skip + need]; need = len(x); z = a + need
            if need == 0: continue
        seg = x[:need] * np.float32(info["volume"] if info else 1.0 if ly is not None else cue_volume(path, res)) * _level(vol, (np.arange(need) + a) / SR + t_off)
        if fo > 0:      # stop of the script: linear fade that ends at t1
            seg = seg * np.clip((t1 - t_off - (np.arange(need) + a) / SR) / fo, 0, 1).astype(np.float32)[:, None]
        if cut is not None:      # the same cue starts anew: the running sound stops at once, also in the middle of its fade
            z = max(a, min(z, int((cut - t_off) * SR)))
        mix[a:z] += seg[:z - a]
        for ps_, g_ in (info["wet"] if info else []):
            wet.setdefault(ps_, np.zeros((N, 2), np.float32))[a:z] += seg[:z - a] * np.float32(g_ / info["volume"])
    if wet:
        import reverb
        for ps_, x in wet.items(): mix += reverb.reverb(x, ps_, SR)
    mix = mix[:int(total * SR)]
    w = wave.open(str(out_wav), "wb")
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(mix, -1, 1) * 32767).astype(np.int16).tobytes())
    w.close()
