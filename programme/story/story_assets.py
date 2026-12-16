"""Selbstextraktion: holt fehlende Dateien einer Story-Szene aus dem Spielordner (resource) in den Export-Ordner.
Nutzt game_extract.process (gleiche Ablage wie die Umwandlung im Studio). Rueckgabe: Liste dessen, was trotzdem fehlt."""
import re, shutil, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))


def _extract(files, resource, export, log, vgm):
    import game_extract as GE
    for f in files:
        f = Path(f)
        if not f.exists():
            continue
        try:
            cnt, lg, _ = GE.process(str(f), str(resource), str(export), 30.0, vgm)
            for l in lg:
                if l.startswith("FEHLER"):
                    log("  " + l)
        except Exception as e:  # noqa: BLE001
            log(f"  Extraktion {f.name}: {e}")


def full_movie(resource, export, name, log=print):
    """Film in voller Originallaenge (ohne die 30-s-Schleife der normalen Umwandlung) nach Export/Video/adv/movie_voll/<name>.mp4.
    Noetig, weil MOVIE_PLAY im Spiel bis zum Ende des Films wartet (Spielcode: procCommand_UserInstructionMoviePlay)."""
    import subprocess, tempfile
    dst = Path(export) / "Video/adv/movie_voll" / (name + ".mp4")
    if dst.exists() and dst.stat().st_size > 0:
        return dst
    if not resource:
        return None
    srcs = sorted((Path(resource) / "adv/movie").rglob(name + ".usm*"))
    if not srcs:
        return None
    try:
        import UnityPy
        raw = None
        for o in UnityPy.load(str(srcs[0])).objects:
            if o.type.name == "TextAsset":
                b = o.get_raw_data(); i = b.find(b"CRID")
                if i >= 0: raw = b[i:]; break
        if raw is None:
            raw = srcs[0].read_bytes(); i = raw.find(b"CRID"); raw = raw[i:] if i >= 0 else None
        if raw is None:
            return None
        dst.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as td:
            u = Path(td) / "in.usm"; u.write_bytes(raw)
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(u), "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-an", str(dst)], check=False)
        return dst if dst.exists() and dst.stat().st_size > 0 else None
    except Exception as e:  # noqa: BLE001
        log(f"  Film (voll) {name}: {e}")
        return None


def ensure(scene_path, export, resource, log=print):
    """scene_path: .evsc; export: Export-Ordner; resource: Spiel-Ordner 'resource' (kann fehlen)."""
    import story_render as s
    export = Path(export); resource = Path(resource) if resource else None
    root = export.parent
    s.set_root(root)
    miss = []
    vgm = shutil.which("vgmstream-cli") or shutil.which("vgmstream-cli.exe")
    stem = Path(scene_path).stem
    have_res = bool(resource and resource.exists())
    try:                      # Filme in voller Laenge zuerst: Skriptzeiten haengen davon ab (MOVIE_PLAY Art 0/2 mit Flag 0 wartet bis zum Filmende, libil2cpp 0x238d860)
        ev0, _ = s.compile_script(str(scene_path), lengths=False)
        for nm_ in sorted({e["name"] for e in ev0 if e["k"] == "movie" and e.get("wait")}):
            if full_movie(resource if have_res else None, export, nm_, log): log(f"  Film (volle Laenge): {nm_}")
    except Exception as e:  # noqa: BLE001
        log(f"  Film (voll): {e}")
    sc = s.Scene(str(scene_path))
    # Stimmen (cs_*/sc_*: <stem>.acb -> <stem>_<n>.wav + cues.json)
    adv = export / "Sound/sound/native/adv"
    has_voice = any(e['k'] == 'text' and e['voice'] for e in sc.ev)
    if have_res: s.set_res(resource)
    CL = s._VoiceLen(stem); blaetter = {}
    for e in sc.ev:
        if e['k'] == 'text' and e['voice']: blaetter.setdefault(CL.sheet_of(e['voice']), set()).add(e['voice'])
    chd = export / "Sound/sound/native/chc"
    for sh, cues in sorted(blaetter.items()):
        if sh.startswith('chc'):      # Figuren-Stimmen (chc_<figur>_NNNN: kurze Reaktionslaute aus sound/native/chc/<figur>.acb); Tippfehler im Skript-Cue sind in sheet_of schon repariert
            if not any(chd.glob(sh + "_*.wav")):
                if have_res:
                    log(f"  Hole Figuren-Stimme: {sh}")
                    _extract([resource / "sound/native/chc" / f"{sh}.acb.bytes"], resource, export, log, vgm)
                if not any(chd.glob(sh + "_*.wav")):
                    miss.append(f"Figuren-Stimme {sh}")
        else:      # Szenen-Stimmen: Cue-Sheet laut Skript (heisst nicht immer wie das Skript: cs_claudette_01 -> cs_claudette_legend_01)
            n_need = len(cues); n_have = len(list(adv.glob(sh + "_*.wav")))
            if n_have < n_need:          # zu wenige WAVs (alte/teilweise Umwandlung) -> neu umwandeln; cues.json allein reicht nicht
                if have_res:
                    log(f"  Hole Stimmen: {sh}")
                    _extract([resource / "sound/native/adv" / f"{sh}.acb.bytes"], resource, export, log, vgm)
                if len(list(adv.glob(sh + "_*.wav"))) < n_need:
                    miss.append(f"Stimmen {sh} (vgmstream-cli fehlt oder .acb nicht gefunden)")
    # Effekttoene (adv/se_scene_NNNN_01.acb)
    for n in sorted({e['args'][0] for e in sc.ev if e['k'] == 'audio' and e['op'] == 'SE_START' and e['args'][0] == e['args'][0].strip()}):      # Name mit Leerzeichen am Rand: Spiel uebergibt ihn unveraendert -> kein Ton, nichts zu holen
        if not (adv / f"{n}_1.wav").exists():
            if have_res:
                log(f"  Hole Effektton: {n}")
                _extract([resource / "sound/native/adv" / f"{n}.acb.bytes"], resource, export, log, vgm)
            if not (adv / f"{n}_1.wav").exists():
                miss.append(f"Effektton {n}")
    # Kartenton (Kapitelkarte): sound/native/se/se_jingle.acb
    if any(e['k'] == 'jingle' for e in sc.ev):
        sed = export / "Sound/sound/native/se"
        if not any(sed.glob("se_jingle_*.wav")):
            if have_res:
                log("  Hole Kartenton: se_jingle")
                _extract([resource / "sound/native/se" / "se_jingle.acb.bytes"], resource, export, log, vgm)
            if not any(sed.glob("se_jingle_*.wav")):
                miss.append("Kartenton se_jingle")
    # Musik
    bg = export / "Sound/sound/native/bgm"
    for e in sc.ev:
        if e['k'] == 'audio' and e['op'] == 'BGM_START':
            n = e['args'][0]
            if not (bg / f"{n}_1.wav").exists():
                if have_res:
                    log(f"  Hole Musik: {n}")
                    _extract([resource / "sound/native/bgm" / f"{n}.acb.bytes"], resource, export, log, vgm)
                if not (bg / f"{n}_1.wav").exists():
                    miss.append(f"Musik {n}")
    # Figuren
    ids = sorted({e.get('model', e['id']) for e in sc.ev if e['k'] == 'show'})      # Modell = charaID (2. Argument von CHARA_DISP_REGISTRATION)
    for cid in ids:
        if s.find_char(cid):
            continue
        d9 = f"{cid:09d}"
        if have_res:
            log(f"  Hole Figur: {d9}")
            sd = resource / "characters" / d9 / "avatar/standing/export"
            _extract(sorted(sd.glob("*")) if sd.exists() else [], resource, export, log, vgm)
            # Texturen der Material-Buendel liegen unter Bild/..._material/
        if not s.find_char(cid):
            miss.append(f"Figur {d9} (Textur/Skelett)")
    # Hintergruende, Standbilder, Filme
    for e in sc.ev:
        if e['k'] == 'bg' and e['name'] not in ('ab_997_black', 'ab_998_white', 'ab_999_clear'):
            if not list((export / "Bild/adv/back").glob(e['name'] + "*")):
                if have_res:
                    _extract(sorted((resource / "adv/back").rglob(e['name'] + "*")), resource, export, log, vgm)
                if not list((export / "Bild/adv/back").glob(e['name'] + "*")):
                    miss.append(f"Hintergrund {e['name']}")
        elif e['k'] == 'still':
            if not (export / "Bild/adv/still" / e['name']).exists():
                if have_res:
                    _extract(sorted((resource / "adv/still").rglob(e['name'] + "*")), resource, export, log, vgm)
                if not (export / "Bild/adv/still" / e['name']).exists():
                    miss.append(f"Standbild {e['name']}")
        elif e['k'] == 'movie' and not sc.movie_path(e['name']):
            if have_res:
                log(f"  Hole Film: {e['name']}")
                _extract(sorted((resource / "adv/movie").rglob(e['name'] + ".usm*")), resource, export, log, vgm)
            if sc.movie_path(e['name']):
                continue
            miss.append(f"Film {e['name']} (erst per Handy-Sync/Umwandlung)")
    return sorted(set(miss))
