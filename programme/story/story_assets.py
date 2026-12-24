"""Selbstextraktion: holt fehlende Dateien einer Story-Szene aus dem Spielordner (resource) in den Export-Ordner.
Nutzt game_extract.process (gleiche Ablage wie die Umwandlung im Studio). Rueckgabe: Liste dessen, was trotzdem fehlt."""
import hashlib, json, os, re, shutil, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))


def _converted(GE, f, resource, export, vgm):
    """Convert one game file into the export folder. With LEGECLO_FILE_CACHE (Watch) a file is converted once and then linked into the folder of every further scene that needs it. Returns the messages."""
    cache = os.environ.get("LEGECLO_FILE_CACHE")
    if not cache: return GE.process(str(f), str(resource), str(export), 30.0, vgm)[1]
    st = f.stat(); d = Path(cache) / hashlib.sha1(("%s|%d|%d|%s" % (f.resolve(), st.st_size, st.st_mtime_ns, bool(vgm))).encode("utf-8")).hexdigest()[:20]
    if not (d / "messages.json").is_file():
        Path(cache).mkdir(parents=True, exist_ok=True); t = Path(tempfile.mkdtemp(prefix="new_", dir=cache))      # finished folders only get their name at the end: nothing half converted is ever used
        lg = GE.process(str(f), str(resource), str(t / "files"), 30.0, vgm)[1]
        if any(l.startswith("ERROR") for l in lg): _link(t / "files", export); shutil.rmtree(t, ignore_errors=True); return lg      # try again next time
        (t / "messages.json").write_text(json.dumps(lg), encoding="utf-8")
        try: os.rename(t, d)
        except OSError:      # another process was faster
            if not (d / "messages.json").is_file(): _link(t / "files", export); shutil.rmtree(t, ignore_errors=True); return lg
            shutil.rmtree(t, ignore_errors=True)
    lg = json.loads((d / "messages.json").read_text(encoding="utf-8")); _link(d / "files", export)
    try: os.utime(d)      # used last: temp_folder.trim removes the oldest first
    except OSError: pass
    return lg


def _link(src, export):
    """All files of src at the same place in the export folder, as a link (no copy, no time); a drive without links gets copies."""
    if not src.is_dir(): return
    for p in src.rglob("*"):
        if not p.is_file(): continue
        q = Path(export) / p.relative_to(src)
        if q.exists(): continue
        q.parent.mkdir(parents=True, exist_ok=True)
        try: os.link(p, q)
        except FileExistsError: pass
        except OSError: shutil.copy2(p, q)


def _extract(files, resource, export, log, vgm):
    import game_extract as GE
    for f in files:
        f = Path(f)
        if not f.exists():
            continue
        try:
            lg = _converted(GE, f, resource, export, vgm)
            for l in lg:
                if l.startswith("ERROR"):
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
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(u), "-fps_mode", "passthrough", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-an", str(dst)], check=False)
        return dst if dst.exists() and dst.stat().st_size > 0 else None
    except Exception as e:  # noqa: BLE001
        log(f"  Movie (full) {name}: {e}")
        return None


def ensure(scene_path, export, resource, log=print, sound=True):
    """scene_path: .evsc; export: Export-Ordner; resource: Spiel-Ordner 'resource' (kann fehlen)."""
    import story_render as s
    export = Path(export); resource = Path(resource) if resource else None
    if Path(s.ROOT).resolve() != export.resolve():      # Aufruf mit anderem Export: wie bisher Projekt = dessen Elternordner; story_build uebergibt s.ROOT (auch einen temporaeren Export, Projektordner bleibt)
        s.set_root(export.parent)
    miss = []; _extract = globals()['_extract'] if sound else (lambda files, *a: globals()['_extract']([f for f in files if '.acb' not in Path(f).name], *a))      # sound=False: only the pictures (LegeClo Translate)
    vgm = shutil.which("vgmstream-cli") or shutil.which("vgmstream-cli.exe")
    stem = Path(scene_path).stem
    have_res = bool(resource and resource.exists())
    ev0 = []
    try:                      # Filme in voller Laenge zuerst: Skriptzeiten haengen davon ab (MOVIE_PLAY Art 0/2 mit Flag 0 wartet bis zum Filmende, libil2cpp 0x238d860)
        ev0, _ = s.compile_script(str(scene_path), lengths=False)
        for nm_ in sorted({e["name"] for e in ev0 if e["k"] == "movie" and e.get("wait")}):
            if full_movie(resource if have_res else None, export, nm_, log): log(f"  Movie (full length): {nm_}")
    except Exception as e:  # noqa: BLE001
        log(f"  Movie (full): {e}")
    # Kampfkarten-Szene (ALTER_KOMAGEKI): SD-Figuren und Kampfeffekte - VOR Scene(), weil Scene() sie schon in der Vorpruefung braucht
    kg = [e for e in ev0 if e['k'] == 'kg']
    if kg:
        import komageki as K
        for cid in sorted({int(e['a'][3]) for e in kg if e['cmd'] == 'CHARA_IN'}):
            sub = f"{cid:09d}"
            if not (export / "Spine/characters" / sub / "avatar/sd").exists() and have_res:
                log(f"  Fetching SD character: {sub}")
                q = resource / "characters" / sub / "avatar/sd/export"
                _extract(sorted(q.glob("*")) if q.exists() else [], resource, export, log, vgm)
        for eid in sorted({int(e['a'][2]) for e in kg if e['cmd'] == 'PLAY_EFFECT'}):
            n = K.EFFECTS.get(eid)
            if n and not (export / "Spine/effectspine" / n / (n + "_skeletondata") / (n + ".skel")).exists() and have_res:
                log(f"  Fetching battle effect: {n}")
                q = resource / "effectspine" / n
                _extract(sorted(q.glob("*")) if q.exists() else [], resource, export, log, vgm)
    sc = s.Scene(str(scene_path))
    import os as _os

    def _durchgang(_ex, _log):
        miss = []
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
                        _log(f"  Fetching character voice: {sh}")
                        _ex([resource / "sound/native/chc" / f"{sh}.acb.bytes"], resource, export, log, vgm)
                    if not any(chd.glob(sh + "_*.wav")):
                        miss.append(f"Character voice {sh}")
            else:      # Szenen-Stimmen: Cue-Sheet laut Skript (heisst nicht immer wie das Skript: cs_claudette_01 -> cs_claudette_legend_01)
                n_need = len(cues); n_have = len(list(adv.glob(sh + "_*.wav")))
                if n_have < n_need:          # zu wenige WAVs (alte/teilweise Umwandlung) -> neu umwandeln; cues.json allein reicht nicht
                    if have_res:
                        _log(f"  Fetching voices: {sh}")
                        _ex([resource / "sound/native/adv" / f"{sh}.acb.bytes"], resource, export, log, vgm)
                    if len(list(adv.glob(sh + "_*.wav"))) < n_need:
                        miss.append(f"Voices {sh} (vgmstream-cli missing or .acb not found)")
        # Effekttoene (adv/se_scene_NNNN_01.acb)
        for n in sorted({e['args'][0] for e in sc.ev if e['k'] == 'audio' and e['op'] == 'SE_START' and e['args'][0] == e['args'][0].strip()}):      # Name mit Leerzeichen am Rand: Spiel uebergibt ihn unveraendert -> kein Ton, nichts zu holen
            if not (adv / f"{n}_1.wav").exists():
                if have_res:
                    _log(f"  Fetching sound effect: {n}")
                    _ex([resource / "sound/native/adv" / f"{n}.acb.bytes"], resource, export, log, vgm)
                if not (adv / f"{n}_1.wav").exists():
                    miss.append(f"Sound effect {n}")
        # Kartenton (Kapitelkarte): sound/native/se/se_jingle.acb
        if any(e['k'] == 'jingle' for e in sc.ev):
            sed = export / "Sound/sound/native/se"
            if not any(sed.glob("se_jingle_*.wav")):
                if have_res:
                    _log("  Fetching card sound: se_jingle")
                    _ex([resource / "sound/native/se" / "se_jingle.acb.bytes"], resource, export, log, vgm)
                if not any(sed.glob("se_jingle_*.wav")):
                    miss.append("Card sound se_jingle")
        # Battle card: sounds of the effects (se/se_bui.acb) and of the movements of the small characters (chb/<sheet>.acb), only the waves that are needed
        if getattr(sc, 'kg', None) is not None and have_res and sound:
            sc.kg.end = sc.total; todo = {s.battle_sound(c)[0] for _, c in sc.kg.sounds()} | {q[0] for _, c, sh in sc.kg.unit_sounds() for q in [s.unit_sound(c, sh)] if q}
            for f in sorted(todo):
                if f.exists(): continue
                import subprocess, tempfile, acbcues
                sheet, n = f.stem.rsplit('_', 1); _log(f"  Fetching battle sound: {f.stem}"); f.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory() as td:
                    a = Path(td) / 'x.acb'; a.write_bytes(acbcues.acb_bytes(resource / "sound/native" / f.parent.name / (sheet + ".acb.bytes")))
                    r = subprocess.run([str(vgm), "-s", n, "-o", str(f), str(a)], capture_output=True, text=True) if vgm else None
                if r is None or r.returncode or not f.exists(): miss.append(f"Battle sound {f.stem}")
        # Musik
        bg = export / "Sound/sound/native/bgm"
        for e in sc.ev:
            if e['k'] == 'audio' and e['op'] == 'BGM_START':
                n = e['args'][0]
                if not (bg / f"{n}_1.wav").exists():
                    if have_res:
                        _log(f"  Fetching music: {n}")
                        _ex([resource / "sound/native/bgm" / f"{n}.acb.bytes"], resource, export, log, vgm)
                    if not (bg / f"{n}_1.wav").exists():
                        miss.append(f"Music {n}")
        # Figuren
        ids = sorted({e.get('model', e['id']) for e in sc.ev if e['k'] == 'show'})      # Modell = charaID (2. Argument von CHARA_DISP_REGISTRATION)
        for cid in ids:
            if s.find_char(cid):
                continue
            d9 = f"{cid:09d}"
            if have_res:
                _log(f"  Fetching character: {d9}")
                sd = resource / "characters" / d9 / "avatar/standing/export"
                _ex(sorted(sd.glob("*")) if sd.exists() else [], resource, export, log, vgm)
                # Texturen der Material-Buendel liegen unter Bild/..._material/
            if not s.find_char(cid):
                miss.append(f"Character {d9} (Textur/Skelett)")
        # Spine-Effekte (CHARA_EFFECT_ANIMATION, Art 0; Zauber-Effekte spielen das Skelett ae_mahou_hatsudou_blue): resource/effectspine/adventure/<skelett>/
        for nm_ in sorted({str(e['args'][1]) for e in sc.ev if e['k'] == 'effect' and len(e['args']) > 1}):
            try:
                if s.effekt_typ(nm_)['kind'] != 0: continue      # Shuriken/Prefab liest der Renderer direkt aus resource
            except Exception:  # noqa: BLE001
                continue      # unbekannter Effekt: der Renderer bricht mit Beleg ab
            sk = s.effekt_skelett(nm_); d = export / "Spine/effectspine/adventure" / sk / (sk + "_skeletondata")
            if not (d / (sk + ".skel")).exists():
                if have_res:
                    _log(f"  Fetching effect: {sk}")
                    q = resource / "effectspine/adventure" / sk
                    _ex(sorted(q.glob("*")) if q.exists() else [], resource, export, log, vgm)
                if not (d / (sk + ".skel")).exists():
                    miss.append(f"Effect {sk}")
        # Hintergruende, Standbilder, Filme
        for e in sc.ev:
            if e['k'] == 'bg' and e['name'] not in ('ab_997_black', 'ab_998_white', 'ab_999_clear'):
                if not list((export / "Bild/adv/back").glob(e['name'] + "*")):
                    if have_res:
                        _ex(sorted((resource / "adv/back").rglob(e['name'] + "*")), resource, export, log, vgm)
                    if not list((export / "Bild/adv/back").glob(e['name'] + "*")):
                        miss.append(f"Background {e['name']}")
            elif e['k'] == 'still':
                if not (export / "Bild/adv/still" / e['name']).exists():
                    if have_res:
                        _ex(sorted((resource / "adv/still").rglob(e['name'] + "*")), resource, export, log, vgm)
                    if not (export / "Bild/adv/still" / e['name']).exists():
                        miss.append(f"Still {e['name']}")
            elif e['k'] == 'prefab':      # event picture: read from the game files directly (Scene() has already checked it)
                try: s.event_prefab(e['name'])
                except s.LayoutNichtBelegt as ex: miss.append(str(ex))
            elif e['k'] == 'movie' and not sc.movie_path(e['name']):
                if have_res:
                    _log(f"  Fetching movie: {e['name']}")
                    _ex(sorted((resource / "adv/movie").rglob(e['name'] + ".usm*")), resource, export, log, vgm)
                if sc.movie_path(e['name']):
                    continue
                miss.append(f"Film {e['name']} (only via phone sync/conversion)")
        return miss
    if have_res and _os.environ.get("LEGECLO_FETCH_PARALLEL", "1") != "0":      # 16.12. (belegt Holen_Gleich_Test 15:15: 3 Szenen, alle Dateien gleich; =0 fuer den Vergleich): erst alle fehlenden Dateien sammeln und gleichzeitig umwandeln (je Datei dieselbe Umwandlung), danach der normale Durchgang (findet alles vor, prueft wie bisher)
        jobs_ = []
        _durchgang(lambda files, *a_: jobs_.append(list(files)), log)
        if jobs_:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=6) as ex_:
                list(ex_.map(lambda fs_: _extract(fs_, resource, export, log, vgm), jobs_))
    miss += _durchgang(_extract, log)
    return sorted(set(miss))
