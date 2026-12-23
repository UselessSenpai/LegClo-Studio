"""Was fehlt, um eine Skript-Szene (cs_*.evsc) von Anfang an zu rendern? Prueft nur (extrahiert nichts). Ergebnis je Skript (mtime-gecacht)."""
import os, sys, json
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
_cache = {}


_mv = {}
_ix = {}


def _index(root):
    """Sortierte Liste aller Datei-/Ordnernamen (klein) unter root, EINMAL gebaut - statt je Teil den Ordner zu durchsuchen."""
    import bisect  # noqa: F401
    key = str(root)
    if key not in _ix:
        names = []
        try:
            for dp, dn, fn in os.walk(root):
                names.extend(x.lower() for x in dn)
                names.extend(x.lower() for x in fn)
        except OSError:
            pass
        names.sort()
        _ix[key] = names
    return _ix[key]


def _has(root, prefix):
    import bisect
    L = _index(root)
    p = prefix.lower()
    i = bisect.bisect_left(L, p)
    return i < len(L) and L[i].startswith(p)


def _event_pictures(ev):
    return sorted({e["name"] for e in ev if e["k"] == "prefab"})


def _event_ok(s, name):
    """Event picture of PREFAB_PLAY: its prefab is in the resource folder (the parts are checked by Scene())."""
    return (Path(s._res()) / "background/prefabs" / (name.lower() + ".prefab")).is_file()


def _voice_ok(adv, stem, ev):
    """Alle Szenen-Stimmen umgewandelt? (Anzahl WAVs >= Anzahl verschiedener Cues im Skript; eine alte Teil-Umwandlung zaehlt nicht)"""
    need = len({(e["voice"] if e["k"] == "text" else e["cue"]) for e in ev if ((e["k"] == "text" and e["voice"]) or e["k"] == "voice") and not (e["voice"] if e["k"] == "text" else e["cue"]).startswith("chc_")})
    if need == 0:
        return True
    import bisect
    L = _index(adv); p = (stem + "_").lower(); i = bisect.bisect_left(L, p); n = 0
    while i < len(L) and L[i].startswith(p):
        if L[i].endswith(".wav"): n += 1
        i += 1
    return n >= need


def _stimmen(s, stem, ev, export, resource):
    """Stimmen so, wie sie der Renderer findet: je Cue-Sheet (Szenen-ACB laut Skript, Figuren-ACB nach Reparatur von Skript-Tippfehlern) -> [("Stimme", Sheet, 'ok'|'hol'|'fehlt')].
    ok = WAV schon umgewandelt, hol = ACB im Spielordner (wird beim Rendern umgewandelt), fehlt = Cue nirgends zu finden."""
    if resource: s.set_res(resource)
    CL = s._VoiceLen(stem); rang = {"ok": 0, "hol": 1, "missing": 2}; sh = {}
    cues = {e["voice"] for e in ev if e["k"] == "text" and e["voice"]} | {e["cue"] for e in ev if e["k"] == "voice" and e.get("cue")}
    for v in sorted(cues):
        name = CL.sheet_of(v)
        if CL.wav(v) is not None: z = "ok"
        elif CL.cue(v) is not None and _vgm(): z = "hol"
        else: z = "missing"
        if name not in sh or rang[z] > rang[sh[name]]: sh[name] = z
    return [("Voice", n_, z_) for n_, z_ in sorted(sh.items())]


def clear_index():
    _ix.clear()


def _movies(export):
    """Namen aller vorhandenen Film-Dateien (Export/Video/**.mp4), gecacht je Ordner-Zeitstempel."""
    d = Path(export) / "Video"
    key = str(d)
    try:
        mt = d.stat().st_mtime
    except OSError:
        return set()
    if key in _mv and _mv[key][0] == mt:
        return _mv[key][1]
    names = set()
    for root, _, files in os.walk(d):
        names.update(f[:-4] for f in files if f.endswith(".mp4"))
    _mv[key] = (mt, names)
    return names


_ix = {}     # Verzeichnis-Indizes: einmal einlesen statt je Szene/Teil neu zu durchsuchen (viel schneller bei tausenden Dateien)
_fc = {}


def _names(root, deep):
    """Sortierte Namen (Dateien+Ordner) unter root (deep: rekursiv), einmalig gelesen."""
    key = (str(root), deep)
    if key not in _ix:
        out = []
        try:
            if deep:
                for _r, ds, fs in os.walk(root):
                    out.extend(ds); out.extend(fs)
            else:
                out = os.listdir(root)
        except OSError:
            out = []
        _ix[key] = sorted(out)
    return _ix[key]


def _has_prefix(root, prefix, deep=False):
    import bisect
    a = _names(root, deep)
    i = bisect.bisect_left(a, prefix)
    return i < len(a) and a[i].startswith(prefix)


def _find_char(s, cid):
    if cid not in _fc:
        _fc[cid] = s.find_char(cid)
    return _fc[cid]


def _res_has(resource, kind, name):
    """Liegt das Teil im Spielordner (resource), sodass es beim Rendern automatisch umgewandelt wird?"""
    if not resource:
        return False
    r = Path(resource)
    try:
        if kind == "voice":
            return (r / "sound/native/adv" / f"{name}.acb.bytes").exists() and bool(_vgm())
        if kind == "chcvoice":
            return (r / "sound/native/chc" / f"{name}.acb.bytes").exists() and bool(_vgm())
        if kind == "se":
            return (r / "sound/native/adv" / f"{name}.acb.bytes").exists() and bool(_vgm())
        if kind == "bgm":
            return (r / "sound/native/bgm" / f"{name}.acb.bytes").exists() and bool(_vgm())
        if kind == "bg":
            return _has_prefix(r / "adv/back", name, True)
        if kind == "still":
            return _has_prefix(r / "adv/still", name, True)
        if kind == "figure":
            return (r / "characters" / name / "avatar/standing/export").exists()
        if kind == "movie":
            return _has_prefix(r / "adv/movie", name + ".usm", True)
    except OSError:
        pass
    return False


_EFFT = None
def _effekt_art(name):
    """Art des ADV-Effekts nach AdvEffectTypeList (effect_types.json): 0 Spine, 1 Shuriken, 2 Prefab; unbekannt -> None."""
    global _EFFT
    if _EFFT is None:
        try:
            _EFFT = {e["effect"]: e["kind"] for e in json.load(open(Path(__file__).with_name("effect_types.json"), encoding="utf-8"))}
        except (OSError, ValueError):
            _EFFT = {}
    return _EFFT.get(name)


def _effekt_skelett(name):
    try:
        e = next((e for e in json.load(open(Path(__file__).with_name("effect_types.json"), encoding="utf-8")) if e["effect"] == name), None)
    except (OSError, ValueError):
        e = None
    return "ae_mahou_hatsudou_blue" if e and e.get("mahou") else name


def _effekt_ok(export, name, resource=None):
    """ADV-Effekt (CHARA_EFFECT_ANIMATION): je nach Art in der AdvEffectTypeList.
    Spine (0): Skeleton + Atlas + Textur; Shuriken (1) / Prefab (2): die Prefab-Datei im Spielordner (resource)."""
    art = _effekt_art(name)
    if art in (1, 2):
        r = Path(resource) if resource else Path(export).parent / "com.dmm.johren.ntk.legeclo/files/resource"      # Prefab-Effekte liegen nur im Spielordner (wie story_render._res)
        cand = [r / "battle/map/effect" / name / (name + ".prefab"), r / "particleeffect/prefabs/adv" / (name + ".prefab")]
        return any(c.exists() for c in cand)
    export = Path(export)
    name = _effekt_skelett(name)      # Zauber-Effekte spielt das Spiel mit dem Skelett ae_mahou_hatsudou_blue (EffectTypeCaseSpine, libil2cpp 0x2bbef4c)
    d = export / "Spine/effectspine/adventure" / name / (name + "_skeletondata")
    if not ((d / (name + ".skel")).exists() and (d / (name + ".atlas")).exists()):
        return False
    return any(q.exists() for q in (d / (name + ".png"), export.parent / "Effekt_Test" / (name + ".png"))) or next(iter(export.parent.rglob(name + ".png")), None) is not None


def _vgm():
    import shutil
    return shutil.which("vgmstream-cli") or shutil.which("vgmstream-cli.exe")


def _kg_parts(export, stem, ev, resource):
    """Teile der Kampfkarten-Szene (ALTER_KOMAGEKI): [(Gruppe, Name, vorhanden)] - SD-Figuren, Effekte, Karte."""
    kg = [e for e in ev if e["k"] == "kg"]
    if not kg:
        return []
    import komageki as K
    export = Path(export); out = []
    for cid in sorted({int(e["a"][3]) for e in kg if e["cmd"] == "CHARA_IN"}):
        sub = f"{cid:09d}"
        a = export / "Spine/characters" / sub / "avatar/sd"
        b = export / "Bild/characters" / sub / "avatar/sd"
        al = (sorted(a.rglob("sd_*.atlas")) or sorted(a.rglob("*.atlas"))) if a.exists() else []      # wie komageki._sd: Skelett meist sd_<name>, sonst das einzige (902900300 = tresurebox)
        ok = bool(al) and (len({x.stem for x in al}) == 1 or al[0].stem.startswith("sd_")) and b.exists() and any(b.rglob(al[0].stem + ".png"))
        out.append(("SD character", sub, ok))
    for eid in sorted({int(e["a"][2]) for e in kg if e["cmd"] == "PLAY_EFFECT"}):
        if eid in K.PARTICLE_EFFECTS:
            n = K.PARTICLE_EFFECTS[eid]; out.append(("Battle effect", n, bool(resource and (Path(resource) / "particleeffect/prefabs/common" / (n + ".prefab")).exists()))); continue
        n = K.EFFECTS.get(eid)
        if n is None:
            out.append(("Battle effect", str(eid), False)); continue
        ok = (export / "Spine/effectspine" / n / (n + "_skeletondata") / (n + ".skel")).exists() and (export / "Bild/effectspine" / n / (n + "_skeletondata") / (n + ".png")).exists()
        out.append(("Battle effect", n, ok))
    m = K.map_of(stem); res = Path(resource) if resource else None
    if m is None:
        out.append(("Battle card", "no battle with this scene in the tables", False)); return out
    import battle_map as BM
    try: need = BM.files(res, m) if res else [BM.material_path(m)]
    except Exception: need = [BM.material_path(m)]      # noqa: BLE001 - the material itself is missing
    if m["effect"]: need.append("battle/map/effect/%s/%s.prefab" % (m["effect"], m["effect"]))
    for f in need: out.append(("Battle card", f.rsplit("/", 1)[-1], bool(res and (res / f).exists())))
    return out


def missing(export, stem, resource=None):
    """Liste fehlender Teile fuer Skript <stem> (ohne Endung). Leer = renderbar."""
    export = Path(export)
    sp = export / "Text/adv/scenario" / (stem + ".evsc")
    if not sp.exists():
        return [f"Script {stem}"]
    key = (str(sp), sp.stat().st_mtime, str(export), str(resource))
    if key in _cache:
        return _cache[key]
    os.environ["LEGECLO_ROOT"] = str(export.parent)
    import story_render as s
    s.set_root(export.parent)
    miss = []
    try:
        ev, _ = s.compile_script(str(sp), lengths=False)
    except Exception as e:  # noqa: BLE001
        _cache[key] = [f"Script {stem} cannot be implemented: " + str(e).split(" - no clip")[0].split(", no clip")[0][:140]]
        return _cache[key]
    adv = export / "Sound/sound/native/adv"
    import re as _re
    for g_, n_, z_ in _stimmen(s, stem, ev, export, resource):      # Stimmen wie der Renderer sie findet (Cue-Sheet laut Skript, Tippfehler-Reparatur)
        if z_ == "missing": miss.append(f"Character voice {n_}" if n_.startswith("chc") else f"Language {n_}")
    for n in sorted({e["args"][0] for e in ev if e["k"] == "audio" and e["op"] == "SE_START"}):
        if not (adv / f"{n}_1.wav").exists() and not _res_has(resource, "se", n):
            pass  # Effektton nicht im Spielordner (nie heruntergeladen): kein Pflichtteil, Szene laeuft ohne ihn
    for e in ev:
        if e["k"] == "audio" and e["op"] == "BGM_START" and not (export / "Sound/sound/native/bgm" / f"{e['args'][0]}_1.wav").exists() and not _res_has(resource, "bgm", e["args"][0]):
            miss.append(f"Music {e['args'][0]}")
        elif e["k"] == "bg" and e["name"] not in ("ab_997_black", "ab_998_white", "ab_999_clear") and not _has_prefix(export / "Bild/adv/back", e["name"]) and not _res_has(resource, "bg", e["name"]):
            miss.append(f"Background {e['name']}")
        elif e["k"] == "still" and not (export / "Bild/adv/still" / e["name"]).exists() and not _res_has(resource, "still", e["name"]):
            miss.append(f"Still {e['name']}")
    vids = _movies(export)
    for nm in sorted({e["name"] for e in ev if e["k"] == "movie"}):
        if nm not in vids and not _res_has(resource, "movie", nm):
            miss.append(f"Film {nm}")
    miss += [f"Event picture {n}" for n in _event_pictures(ev) if not _event_ok(s, n)]
    for cid in sorted({e.get("model", e["id"]) for e in ev if e["k"] == "show" and e.get("model", e["id"]) % 1000 != 999 and e.get("model", e["id"]) != 0}):      # Modell = charaID (2. Argument von CHARA_DISP_REGISTRATION); e["id"] ist nur die Skript-Kennung (z. B. 888)
        if not _find_char(s, cid) and not _res_has(resource, "figure", f"{cid:09d}"):
            miss.append(f"Character {cid:09d}")
    for nm in sorted({str(e["args"][1]) for e in ev if e["k"] == "effect"}):
        if not _effekt_ok(export, nm, resource):
            miss.append(f"Effect prefab {nm}" if _effekt_art(nm) in (1, 2) else f"Effect {nm}")
    for g_, n_, ok_ in _kg_parts(export, stem, ev, resource):
        if not ok_:
            miss.append(f"{g_} {n_}")
    _cache[key] = sorted(set(miss))
    return _cache[key]


_info = {}
_KANA = None


def sprache_text(data):
    """Sprache des Skripttextes: 'en' | 'ja' | 'zh' | 'gemischt' | 'leer'. Gleiche Regel wie adv_text_englisch.sprache (Kana/Ideogramme gegen lateinische Saetze)."""
    import re
    t = data.decode("utf-8", "ignore")
    lat = sum(len(m) for m in re.findall(r"[A-Za-z][A-Za-z0-9 ',.!?;:\-\u2019\u2026\"()]{24,}", t) if m.count(" ") >= 3)
    kana = len(re.findall("[\u3040-\u30ff\uff66-\uff9f]", t)); han = len(re.findall("[\u3400-\u4dbf\u4e00-\u9fff]", t)); cjk = kana + han
    if lat == 0 and cjk == 0: return "empty"
    if cjk == 0 or lat >= 3 * cjk: return "en"
    if cjk >= 3 * lat: return "ja" if kana > han * 0.05 else "zh"
    return "gemischt"


def info(export, stem, resource=None):
    """Kurzinfo zur Szene (gecacht): Dauer (s), Textzeilen, erster Hintergrund/Standbild fuer die Vorschau, fehlende Teile."""
    export = Path(export)
    sp = export / "Text/adv/scenario" / (stem + ".evsc")
    key = (str(sp), sp.stat().st_mtime if sp.exists() else 0, str(export))
    miss = missing(export, stem, resource)
    if key in _info:
        return dict(_info[key], missing=miss)
    r = dict(total=0.0, lines=0, preview=None, sprache=None)
    if sp.exists():
        try: r["sprache"] = sprache_text(sp.read_bytes())      # nur Anzeige (Warnzeichen), kein Fehlerpunkt; Cache-Schluessel enthaelt die Aenderungszeit -> neue Daten = neue Anzeige
        except Exception:  # noqa: BLE001
            pass
        try:
            import story_render as s
            try: ev, tot = s.compile_script(str(sp))
            except s.FilmLaengeFehlt: ev, tot = s.compile_script(str(sp), lengths=False)[0], 0.0      # volle Filmlaenge noch nicht geholt: Gesamtzeit unbekannt (kein Ersatzwert), Zeilen/Vorschau trotzdem
            r["total"] = tot; r["lines"] = sum(1 for e in ev if e["k"] == "text")
            for e in ev:
                if e["k"] == "still":
                    d = export / "Bild/adv/still" / e["name"]
                    f = next(iter(sorted(d.glob("*.png"))), None) if d.exists() else None
                    if f: r["preview"] = str(f); break
                if e["k"] == "bg" and e["name"] not in ("ab_997_black", "ab_998_white", "ab_999_clear"):
                    d = next(iter(sorted((export / "Bild/adv/back").glob(e["name"] + "*"))), None)
                    f = d / (d.name + ".png") if d else None
                    if f and f.exists(): r["preview"] = str(f); break
        except Exception:  # noqa: BLE001
            pass
    _info[key] = r
    return dict(r, missing=miss)


def checklist(export, stem, resource=None):
    """Vollstaendige Detail-Checkliste: [(Gruppe, Name, Zustand)], Zustand 'ok' | 'hol' (liegt im Spielordner, wird beim Rendern geholt) | 'fehlt'."""
    export = Path(export)
    sp = export / "Text/adv/scenario" / (stem + ".evsc")
    out = [("Script", stem, "ok" if sp.exists() else "missing")]
    if not sp.exists():
        return out
    os.environ["LEGECLO_ROOT"] = str(export.parent)
    import story_render as s
    s.set_root(export.parent)
    try:
        ev, _ = s.compile_script(str(sp), lengths=False)
    except Exception as e:  # noqa: BLE001      # Skript ist da, enthaelt aber Befehle, die der Renderer nicht belegt umsetzt (Abbruch statt Schaetzung) - Grund nennen, nicht 'fehlt'
        return [("Script cannot be implemented", f"{stem}: " + str(e).split(" - no clip")[0].split(", no clip")[0][:140], "missing")]

    def st(have, kind, name):
        return "ok" if have else ("hol" if _res_has(resource, kind, name) else "missing")
    adv = export / "Sound/sound/native/adv"
    import re as _re
    for g_, n_, z_ in _stimmen(s, stem, ev, export, resource):
        out.append((g_, n_, z_))
    for n in sorted({e["args"][0] for e in ev if e["k"] == "audio" and e["op"] == "SE_START" and e["args"][0] == e["args"][0].strip()}):      # Name mit Leerzeichen am Rand: das Spiel uebergibt ihn unveraendert (procCommand_UserInstructionSeStart 0x238d080 -> seStart, kein Trim) -> kein Cue-Sheet dieses Namens, kein Ton, nichts zu holen
        out.append(("Sound effect", n, st((adv / f"{n}_1.wav").exists(), "se", n)))
    seen = set()
    for e in ev:
        if e["k"] == "audio" and e["op"] == "BGM_START":
            n = e["args"][0]
            if ("Music", n) not in seen:
                seen.add(("Music", n)); out.append(("Music", n, st((export / "Sound/sound/native/bgm" / f"{n}_1.wav").exists(), "bgm", n)))
    for e in ev:
        if e["k"] == "bg" and e["name"] not in ("ab_997_black", "ab_998_white", "ab_999_clear") and ("Background", e["name"]) not in seen:
            seen.add(("Background", e["name"])); out.append(("Background", e["name"], st(_has_prefix(export / "Bild/adv/back", e["name"]), "bg", e["name"])))
        elif e["k"] == "still" and ("Still", e["name"]) not in seen:
            seen.add(("Still", e["name"])); out.append(("Still", e["name"], st((export / "Bild/adv/still" / e["name"]).exists(), "still", e["name"])))
        elif e["k"] == "movie" and ("Movie", e["name"]) not in seen:
            seen.add(("Movie", e["name"])); out.append(("Movie", e["name"], st(e["name"] in _movies(export), "movie", e["name"])))
    out += [("Event picture", n, "ok" if _event_ok(s, n) else "missing") for n in _event_pictures(ev)]
    for cid in sorted({e.get("model", e["id"]) for e in ev if e["k"] == "show" and e.get("model", e["id"]) % 1000 != 999 and e.get("model", e["id"]) != 0}):      # Modell = charaID, nicht die Skript-Kennung
        out.append(("Character", f"{cid:09d}", st(bool(_find_char(s, cid)), "figure", f"{cid:09d}")))
    for nm in sorted({str(e["args"][1]) for e in ev if e["k"] == "effect"}):
        out.append(("Effect prefab" if _effekt_art(nm) in (1, 2) else "Effect", nm, "ok" if _effekt_ok(export, nm, resource) else "missing"))
    for g_, n_, ok_ in _kg_parts(export, stem, ev, resource):
        out.append((g_, n_, "ok" if ok_ else "missing"))
    return out


_hol = {}


def hol_items(export, stem, resource=None):
    """Teile, die nur im Spielordner liegen (noch nicht ausgepackt): ['Film hs_x', ...]. Der Anfangsteil wurde dann nie aufgenommen/umgewandelt."""
    sp = Path(export) / "Text/adv/scenario" / (stem + ".evsc")
    if not sp.exists():
        return []
    key = (str(sp), sp.stat().st_mtime, str(export), str(resource))
    if key not in _hol:
        try:
            _hol[key] = [f"{g} {n}" for g, n, z in checklist(export, stem, resource) if z == "hol"]
        except Exception:  # noqa: BLE001
            _hol[key] = []
    return _hol[key]
