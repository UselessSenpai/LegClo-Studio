"""Kernlogik fuer LegeClo Studio (ohne Oberflaeche): Konfiguration, Bibliothek-Scan, Prozessverwaltung."""
__version__ = "6.3.79"      # Programmversion, bei JEDER Änderung erhöhen (siehe Aenderungen.txt)
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent))
import utf8fix  # noqa
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

APP = Path(__file__).resolve().parent        # Ordner "programme" (hier liegen die Programme)
HERE = APP.parent                                 # Studio-Ordner (Einstellungen, Merker, Logs, Vorlagen, tools)
BASE = HERE.parent                      # D:\Download\LegeClo Project
BER = HERE / "Berichte"; BER.mkdir(exist_ok=True)      # Berichte und Listen (nur zum Lesen fuer dich)
DAT = HERE / "Daten"; DAT.mkdir(exist_ok=True)          # Daten des Studios (Merker, Bot-Listen, Handy-Kopie)
def _d(n):
    """Daten\\<n>; liegt sie nur noch am alten Platz (Hauptordner), wird die benutzt (bis aufraeumen.py sie verschoben hat)."""
    return HERE / n if (not (DAT / n).exists() and (HERE / n).exists()) else DAT / n
PKG = "com.dmm.johren.ntk.legeclo"
CFG_FILE = Path(os.environ.get("LEGECLO_CONFIG", str(HERE / "config.json")))

DEFAULTS = {
    "resource": str(BASE / PKG / "files" / "resource"),
    "export": str(BASE / "Export"),
    "jobs": max(2, (os.cpu_count() or 4) // 2),
    "workers": 2,            # Videos, die gleichzeitig produziert werden
    "cycle_on": False,       # Rundlauf (Import -> Kabel -> IP nacheinander) automatisch starten
    "cycle_minutes": 5,      # Pause zwischen zwei Rundlaeufen
    "bot_mode": "both",
    "skip_main": 0,
    "skip_support": 0,
    "bot_tap": False,        # Bot tippt waehrend der Szene einmal pro Sekunde auf den Bildschirm
    "bot_targets": False,    # Bot nur bei Charakteren, fuer die noch Dateien fehlen (Namen per Texterkennung)
    "h_from": "reward",              # H-Szenen: reward = nur Reward-Szene (Clips), beginning = von Anfang an (Szene aus Spieldaten rendern)
    "h_episode": False,              # nur noch Bot: Episode (cs_<char>_01) mit abspielen (Episoden stehen immer in der Liste)
    "bot_from": "reward",             # reward = nur Reward-Szene, beginning = von Anfang an
    "bot_parts": "secret1,secret2",   # Zeilen je Charakter: episode, secret1, secret2
    "ton_musik": 50,         # Musik-Lautstaerke in Prozent (0-100, wie die Sound-Einstellung des Spiels; Spielstandard 50). 12,5 = bisherige Lautstaerke (-18 dB) der bisher gerenderten Videos
    "ton_stimme": 50,        # Stimmen-Lautstaerke in Prozent (0-100; Spielstandard der Sound-Einstellung voiceVolume = 50)
    "ton_effekte": 50,       # Effekt-Lautstaerke in Prozent (0-100; Spielstandard 50). 100 = bisherige Lautstaerke (Faktor 1,0) der bisher gerenderten Videos
    "video_preset": "gross",   # Videoformat-Voreinstellung: archiv | gross | mittel | klein | eigene (setzt die vier Werte darunter)
    "video_res": "1920x1080",  # Ausgabegroesse BxH (16:9: 1920x1080, 1600x900, 1280x720, 960x540; 2424x1080 = Handy-Zuschnitt)
    "story_fps": 60,           # Bildrate der Story-Videos: 60 (Spielbildrate) oder 30
    "video_enc": "schnell",    # Kodierung: schnell (veryfast) | kleiner (medium)
    "render_jobs": 1,        # parallele Render-Prozesse fuer den Story-Renderer (1 = wie bisher, 0 = automatisch; bildgleiches Ergebnis)
    "bot_watch": 0,          # Sekunden, die der Bot jede Szene laufen laesst, bevor er SKIP drueckt (0 = sofort)
    "auto_produce": False,
    "quality": "large",      # Videoqualitaet: lossless | large | medium | small
    "gpu": True,             # NVENC (NVIDIA) zum Kodieren, faellt ohne Karte auf CPU zurueck
    "full_scene": True,      # Szenen-Video im Originalablauf (Sprache, Pausen, Untertitel-.ass)
    "player_name": "the captain",   # ersetzt <name></name> in Untertiteln und im Sprecherfeld
    "sub_mode": "sidecar",   # Standard .ass daneben; none | embed | sidecar | srt | burn
    "sub_lang": "en",
    "no_script_fallback": True,   # fehlt das Skript auch nach mehreren Pruefungen: Video nur aus Clips und Bildern (ohne Sprache/Text)
    "script_checks": 3,
    "fallback_minutes": 8,        # Gesamtlaenge der Videos ohne Skript (Minuten)
    "sub_missing": "english",   # fehlende Uebersetzung: skip | english | request
    "ui_lang": "de",
    "player_names": {"en": "the captain", "de": "der Captain", "fr": "le Capitaine", "ja": "キャプテン"},
    "adb_serial": "",        # leer = Handy per USB; Emulator z. B. BlueStacks: 127.0.0.1:5555
    "extra_source": "",      # zusaetzliche Quelle (fremder Android-resource-Ordner), wird nur ergaenzt
    "export_dir": "",        # Zielordner fuer "Exportieren"
    "move_on_export": False, # beim Export verschieben statt kopieren
    "min_free_gb": 5,        # unter dieser Menge freiem Platz wird nicht produziert
}


STATE_FILE = _d("studio_state.json")     # merkt fertige/exportierte/fehlgeschlagene Szenen
_state_lock = threading.Lock()


def load_state():
    try:
        d = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d.setdefault("done", {})       # stem -> {"time":..., "exported": bool, "dest":...}
    d.setdefault("failed", {})     # stem -> {"time":..., "reason":..., "sig":...}
    return d


def save_state(d):
    with _state_lock:
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(STATE_FILE)


_NAMES = [None, {}]


def scene_names():
    """Eigene Titel aus szenen_namen.txt (neben config.json): Zeilen 'hs_astaroth_02 = Titel' (# = Kommentar). Wird bei Aenderung neu gelesen."""
    f = _d("szenen_namen.txt")
    try:
        mt = f.stat().st_mtime
    except OSError:
        return {}
    if _NAMES[0] != mt:
        d = {}
        for ln in f.read_text(encoding="utf-8-sig").splitlines():
            ln = ln.split("#", 1)[0].strip()
            if "=" in ln:
                k, v = ln.split("=", 1)
                if k.strip() and v.strip(): d[k.strip()] = v.strip()
        _NAMES[0], _NAMES[1] = mt, d
    return _NAMES[1]


def scene_title(sc):
    """Anzeigename: eigener Titel aus szenen_namen.txt, sonst '<Figur> - Episode' bzw. '<Figur> - Szene N' (Spieltitel gibt es lokal nicht)."""
    own = scene_names().get(sc.key) or scene_names().get(sc.key.replace("hs_", "", 1))
    if own:
        return own
    fig = " ".join(w.capitalize() for w in sc.char.replace("hs_", "", 1).split("_"))
    return f"{fig} - Episode" if sc.is_episode else f"{fig} - Szene {max(1, int(sc.scene) - 1) if sc.scene.isdigit() else sc.scene}"


def scene_short(sc):
    """Kurzname fuer die Spalte 'Szene': Episode / Szene 1 / Szene 2 (oder eigener Titel)."""
    own = scene_names().get(sc.key) or scene_names().get(sc.key.replace("hs_", "", 1))
    if own:
        return own
    return "Episode" if sc.is_episode else f"Szene {max(1, int(sc.scene) - 1) if sc.scene.isdigit() else sc.scene}"


def write_names_template(scenes):
    """Legt szenen_namen.txt mit allen Szenen an (nur wenn noch nicht vorhanden)."""
    f = _d("szenen_namen.txt")
    if f.exists():
        return f
    lines = ["# Eigene Szenentitel: eine Zeile je Szene,  Schluessel = Titel", "# Leer lassen = automatischer Name (Figur - Episode / Szene 1 / Szene 2)", ""]
    for sc in sorted(scenes, key=lambda x: x.key):
        lines.append(f"{sc.key} = ")
    f.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return f


def out_dir(cfg):
    return Path(cfg["export"]) / ("Video_Szene_Voll" if cfg.get("full_scene") else "Video_Climax_Blend")


def final_path(cfg, stem):
    """Fertiges Video direkt im Ausgabeordner, ohne Unterordner."""
    return out_dir(cfg) / f"{stem}.mp4"


def migrate_flat(cfg):
    """Alte Ablage Video_*/adv/movie/<name> -> direkt in Video_*/ verschieben (vorhandene Ziele bleiben unberuehrt)."""
    n = 0
    for d in ("Video_Szene_Voll", "Video_Climax_Blend"):
        base = Path(cfg["export"]) / d
        old = base / "adv" / "movie"
        if not old.is_dir():
            continue
        for f in list(old.iterdir()):
            if f.is_file() and not (base / f.name).exists():
                try:
                    f.replace(base / f.name); n += 1
                except OSError:
                    pass
        for q in (old, base / "adv"):
            try: q.rmdir()
            except OSError: pass
    return n


def load_config():
    cfg = dict(DEFAULTS)
    try:
        stored = json.loads(CFG_FILE.read_text(encoding="utf-8"))
        cfg.update(stored)
        if not stored.get("auto_v2"):          # einmalig: Automatik standardmaessig aus (Start per Knopf)
            cfg["auto_produce"] = False
        cfg["auto_v2"] = True
    except (OSError, ValueError):
        pass
    cfg["_export_fixed"] = ""
    ex = str(cfg.get("export", "")).replace("\\", "/").rstrip("/")
    for tail in ("/Video_Szene_Voll", "/Video_Climax_Blend", "/Video", "/Bild"):        # Export-Ordner zeigt versehentlich auf einen Unterordner
        if ex.endswith(tail):
            cfg["_export_fixed"] = f"Export-Ordner stand auf '{cfg['export']}' - korrigiert auf '{ex[:-len(tail)]}'"
            cfg["export"] = ex[:-len(tail)]
            break
    return cfg


def ensure_cues(cfg):
    """Cue-Zuordnung (Nummer -> WAV) fuer neue oder geaenderte Sprach-ACBs nachziehen. Gibt (neu, verschobene Namen) zurueck."""
    try:
        sys.path.insert(0, str(APP))
        import acbcues
        return acbcues.sync_all(cfg["resource"], cfg["export"])
    except Exception:  # noqa: BLE001
        return 0, []


def save_config(cfg):
    CFG_FILE.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


# ------------------------------------------------------------------ Werkzeuge
def tool_dirs():
    """Ordner mit ffmpeg / ffprobe / vgmstream-cli / adb (Studio-tools und Export-Tool-tools)."""
    out = []
    roots = [HERE / "tools", BASE / "Export-Tool" / "tools", BASE / "Export-Tool" / "StoryBot" / "tools"]
    for name in ("ffmpeg", "ffprobe", "vgmstream-cli", "adb"):
        if shutil.which(name):
            continue
        for r in roots:
            if not r.exists():
                continue
            hit = next(iter(r.rglob(name + ".exe")), None)
            if hit:
                out.append(str(hit.parent))
                break
    return sorted(set(out))


def translations_dir(cfg):
    return Path(cfg["export"]) / "Text" / "translations"


def proc_env():
    env = os.environ.copy()
    env["PATH"] = os.pathsep.join(tool_dirs()) + os.pathsep + env.get("PATH", "")
    env["PYTHONUNBUFFERED"] = "1"
    try:
        c = load_config()
        lang = c.get("sub_lang", "en")
        env["LEGECLO_SUBLANG"] = lang
        env["LEGECLO_TRANSDIR"] = str(translations_dir(c))
        env["LEGECLO_PLAYER"] = str((c.get("player_names") or {}).get(lang) or c.get("player_name") or "the captain")
    except Exception:  # noqa: BLE001
        pass
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def find_adb():
    p = shutil.which("adb")
    if p:
        return p
    for d in tool_dirs():
        c = Path(d) / "adb.exe"
        if c.exists():
            return str(c)
    return None


def adb_connect(serial):
    """Emulator (BlueStacks): 'adb connect 127.0.0.1:<Port>' - fuer USB-Geraete nicht noetig."""
    adb = find_adb()
    if adb and serial and ":" in serial:
        try:
            subprocess.run([adb, "connect", serial], capture_output=True, text=True, timeout=15)
        except Exception:  # noqa: BLE001
            pass


def adb_status(cfg=None, connect=True):
    """(ok, Text). connect=False: nur abfragen, keine IP-Verbindung aufbauen (waehrend des Rundlaufs, der Quellen selbst verbindet und trennt)."""
    adb = find_adb()
    if not adb:
        return False, "adb nicht gefunden (wird beim ersten StoryBot-Start geladen)"
    serial = ((cfg or {}).get("adb_serial") or "").strip()
    if connect:
        adb_connect(serial)
    try:
        r = subprocess.run([adb, "devices"], capture_output=True, text=True, timeout=15)
    except Exception as e:  # noqa: BLE001
        return False, f"adb-Fehler: {e}"
    devs = [l.split()[0] for l in r.stdout.splitlines()[1:] if l.strip().endswith("device")]
    # wie im Rundlauf: Kabel (Seriennummer ohne ':', kein Emulator) und IP (adb_serial mit ':') getrennt pruefen
    usb = [d for d in devs if ":" not in d and not d.startswith("emulator-")] if serial else list(devs)
    if serial and ":" not in serial:
        usb = [d for d in usb if d == serial]
    ip = serial if ":" in serial else ""
    ip_ok = bool(ip) and ip in devs
    if usb or ip_ok:
        parts = [d + " (Kabel)" for d in usb] if ip_ok else list(usb)
        if ip:
            parts.append(ip + ("" if ip_ok else " ✗"))
        return True, "Handy verbunden: " + ", ".join(parts)
    if ip:
        return False, f"Kein Handy am Kabel, Gerät {ip} nicht erreichbar (BlueStacks: Einstellungen > Erweitert > Android Debug Bridge an, Port prüfen)"
    return False, "Kein Handy verbunden (USB-Debugging an? Verbindung erlauben?)"


# ------------------------------------------------------------------ Bibliothek
RX_MO = re.compile(r"^adv/movie/(?P<char>hs_.+)_mo_(?P<scene>\d{2})(?P<var>\d{2})\.usm\.bytes$")
RX_ST = re.compile(r"^adv/still/(?P<char>hs_.+)_st_(?P<scene>\d{2})(?P<var>\d{2})\.(jpg|png)$")
_cat_cache = {}


def load_catalog(resource):
    """Namen aller Dateien, die der Server fuer dieses Spiel kennt (fileInfo)."""
    f = Path(resource) / "fileInfo"
    try:
        m = f.stat().st_mtime
    except OSError:
        return []
    if _cat_cache.get("key") == (str(f), m):
        return _cat_cache["names"]
    data = json.loads(f.read_text(encoding="utf-8", errors="replace"))
    names = [e["Name"] for e in data.get("List", [])]
    _cat_cache.update(key=(str(f), m), names=names)
    return names


class Scene:
    def __init__(self, char, scene):
        self.char, self.scene = char, scene
        self.clips = {}      # var -> bool vorhanden
        self.stills = {}     # var -> bool vorhanden
        self.produced = False       # fertig: Video vorhanden ODER im Merker (z. B. exportiert/verschoben)
        self.file_exists = False
        self.exported = False
        self.fail = ""              # Grund des letzten Fehlschlags (nur wenn die Eingaben seither gleich sind)
        self.sig = ""
        self.has_climax = False
        self.extra_missing = []   # z. B. Skript/Sprache fehlt (nur Szenen-Modus)
        self.stills_only = False  # Skript zeigt nur Standbilder (entschaerfte Szene, kein Clip-Start)
        self.reward_only = False  # Von Anfang an: vorhandenes Video stammt nur aus dem Reward-Modus
        self.hol = []            # Von Anfang an: Teile nur im Spielordner (noch nicht ausgepackt)
        self.no_start = ""       # Von Anfang an unmoeglich (Skript fehlt) - Grund
        self.ep_list = []        # Episode: alle benoetigten Dateien [(Gruppe, Name, 'ok'|'hol'|'fehlt')]
        self.deep_ok = True      # False, solange die Skript-Pruefung (Episode / Von Anfang an) noch aussteht - dann nicht "bereit"
        self.fallback = False     # Skript fehlt dauerhaft -> Produktion nur aus Clips und Standbildern

    @property
    def key(self):
        return f"{self.char}_{self.scene}"

    @property
    def term_var(self):
        """Letzter Clip der Szene = hoechste Clipnummer (normalerweise 04, z. B. bei Jeanne & Michael 07)."""
        return max(self.clips) if self.clips else "04"

    @property
    def is_episode(self):
        return self.scene == "01"          # Episode (cs_<name>_01): eigener Eintrag nur im Modus "Von Anfang an"

    @property
    def climax_stem(self):
        if self.is_episode:
            return f"{self.char}_episode"
        return f"{self.char}_mo_{self.scene}{self.term_var}"

    @property
    def missing(self):
        return [f"mo_{self.scene}{v}" for v, ok in sorted(self.clips.items()) if not ok] + \
               [f"st_{self.scene}{v}" for v, ok in sorted(self.stills.items()) if not ok] + list(self.extra_missing)

    @property
    def complete(self):
        if not self.deep_ok:
            return False
        if self.hol:                       # Von Anfang an: Anfangsteil noch nicht ausgepackt -> nicht "bereit"
            return False
        if self.is_episode:
            return not self.missing
        return not self.missing and bool(self.clips)

    @property
    def can_produce(self):
        """Manuell produzierbar: komplett, oder nur noch Auspacken aus dem Spielordner offen (passiert beim Rendern)."""
        if not self.deep_ok or self.no_start or self.missing and not self.hol:
            return False
        if self.hol:
            return not self.missing if self.is_episode else (not self.missing and bool(self.clips))
        return self.complete

    @property
    def status(self):
        if self.produced:
            return "fertig · exportiert" if self.exported else "fertig produziert"
        if self.no_start:
            return "Von Anfang an nicht möglich: " + self.no_start
        if self.reward_only and self.can_produce:
            return "Video nur Reward - Anfangsteil fehlt, neu produzieren"
        if self.hol and not self.missing and (self.is_episode or self.clips):
            return f"Anfang noch nicht ausgepackt ({len(self.hol)} Teile: " + ", ".join(self.hol[:3]) + (" ..." if len(self.hol) > 3 else "") + ") - wird beim Produzieren geholt"
        if not self.deep_ok:
            return "wird geprueft ..."
        if self.complete and self.fail:
            return "bereit, aber Fehler: " + self.fail
        if not self.has_climax:
            return "kein Climax-Clip (…04)"
        if self.complete and self.stills_only:
            return "komplett - bereit (nur Standbilder)"
        if self.complete and self.fallback:
            return "komplett - bereit (ohne Skript, nur Bilder)"
        if self.complete:
            return "komplett - bereit"
        return "unvollstaendig: " + ", ".join(self.missing)



_NOSCRIPT = {}    # Szene -> (Anzahl Pruefungen ohne Skript, Zeit der letzten Zaehlung)


_SO_CACHE = {}


def script_stills_only(sp):
    """True, wenn das Skript nie einen Clip startet, aber Standbilder zeigt (z. B. Benkei, Thor Racequeen)."""
    try:
        mt = sp.stat().st_mtime
    except OSError:
        return False
    c = _SO_CACHE.get(sp)
    if c and c[0] == mt:
        return c[1]
    res = False
    try:
        if str(APP) not in sys.path:
            sys.path.insert(0, str(APP))
        import scene_audio as SA
        _, marks, _, _ = SA.timeline(SA.entries(sp), lambda a, n: None, lambda w: 1.0)
        res = bool(marks) and not any(m[1] == "mo" for m in marks) and any(m[1] == "st" for m in marks)
    except Exception:  # noqa: BLE001
        res = False
    _SO_CACHE[sp] = (mt, res)
    return res


def _noscript_count(key, cfg):
    """Zaehlt Pruefungen ohne Skript (hoechstens eine alle 20 s und nicht waehrend der Sync Dateien holt)."""
    n, t = _NOSCRIPT.get(key, (0, 0.0))
    if time.time() - t >= 20 and not sync_busy():
        n, t = n + 1, time.time()
        _NOSCRIPT[key] = (n, t)
    return n


_SCR_CACHE = {}   # Pfad -> (mtime, Clip-Namen im Skript (klein), ACB-Namen)
_RXC = re.compile(rb"hs_[a-z0-9_]+?_mo_\d{4}")


def _script_info(p):
    try:
        mt = p.stat().st_mtime
        c = _SCR_CACHE.get(p)
        if c and c[0] == mt:
            return c
        raw = p.read_bytes()
        stems = {re.sub(r"\d\d$", "", m.group(0).decode()) for m in _RXC.finditer(raw.lower())}
        c = (mt, stems, raw)
        _SCR_CACHE[p] = c
        return c
    except OSError:
        return None


def resolve_script(scr, char, ss, allscripts=None):
    """Skript zur Szene - IMMER nur eins, das die Clips dieser Szene wirklich nennt (auch bei exaktem Namen).
    Reihenfolge: exakter Name, ohne _legend, ohne End-Ziffer, dann alle Skripte durchsuchen.
    Gibt (Pfad|None, ACB-Name, Hinweis) zurueck."""
    nm = char[3:] if char.startswith("hs_") else char
    stem = f"{char}_mo_{ss}".lower()
    cand = [nm] + [x for x in (re.sub(r"_legend$", "", nm), re.sub(r"\d+$", "", nm)) if x != nm]
    seen = []
    for c in cand:
        p = scr / f"cs_{c}_{ss}.evsc"
        if p.exists():
            seen.append(p)
    if allscripts is None:
        allscripts = []
    paths = seen + [p for p in allscripts if p not in seen]
    for k, p in enumerate(paths):
        info = _script_info(p)
        if info and stem in info[1]:
            m = re.search(rb"cs_[A-Za-z0-9_]+_" + ss.encode() + rb"(?![0-9])", info[2])
            return p, (m.group(0).decode() if m else p.stem), ("" if p == seen[0:1] and k == 0 else "anderes Skript")
    why = "Skript passt nicht" if seen else "Skript fehlt"
    return None, f"cs_{nm}_{ss}", why


def scene_sig(cfg, sc, snd, scr, allscr):
    """Fingerabdruck der Eingaben (Clips, Bilder, Skript, Stimme): aendert er sich, lohnt ein neuer Versuch nach einem Fehler."""
    ex = Path(cfg["export"])
    parts = []
    for v in sorted(sc.clips):
        p = ex / "Video" / "adv" / "movie" / f"{sc.char}_mo_{sc.scene}{v}.mp4"
        parts.append(f"{v}:{_mt(p)}")
    for v in sorted(sc.stills):
        stem = f"{sc.char}_st_{sc.scene}{v}"
        parts.append(f"s{v}:{_mt(ex / 'Bild' / 'adv' / 'still' / stem / (stem + '.png'))}")
    if sc.is_episode:
        return f"ep:{_mt(scr / ('cs_' + sc.char[3:] + '_01.evsc'))}"
    if cfg.get("full_scene"):
        sp, acb, _ = resolve_script(scr, sc.char, sc.scene, allscr)
        parts.append(f"scr:{_mt(sp) if sp else 0}:{_mt(snd / (acb + '_1.wav'))}")
    return "|".join(parts)


def _mt(p):
    try:
        return int(p.stat().st_mtime)
    except OSError:
        return 0


def cycle_busy():
    """True, solange ein Rundlauf arbeitet (cycle_busy.flag, nicht aelter als 15 Minuten): dann keine Bibliothekspruefung auf neue Dateien."""
    try:
        return time.time() - (HERE / "cycle_busy.flag").stat().st_mtime < 900
    except OSError:
        return False


def sync_busy():
    """True, solange Live-Sync Dateien holt/prueft/konvertiert ODER ein Rundlauf arbeitet (Flagdateien, nicht aelter als 15 Minuten).
    Waehrenddessen keine Produktion und keine Bibliothekspruefung: erst wenn alle Quellen des Rundlaufs durch sind."""
    for n in ("sync_busy.flag", "cycle_busy.flag"):
        try:
            if time.time() - (HERE / n).stat().st_mtime < 900:
                return True
        except OSError:
            pass
    return False


def free_gb(path):
    try:
        p = Path(path)
        while not p.exists() and p.parent != p:
            p = p.parent
        return shutil.disk_usage(p).free / 1e9
    except OSError:
        return 999.0


def fail_reason(tail, rc):
    """Kurzer Grund aus den letzten Ausgabezeilen eines Produktions-Prozesses."""
    lines = [l.strip() for l in tail if l.strip()]
    low = "\n".join(lines).lower()
    if "no space left" in low or "errno 28" in low or "nicht genug speicher" in low:
        return "Festplatte voll"
    lines = [l for l in lines if not l.startswith(("Fertig:", "GPU-", "NVENC", "[beendet"))]
    for l in reversed(lines):
        if "uebersprungen," in l:
            r = l.split("uebersprungen,", 1)[-1].strip()
            if "keine Schnittmarken" in r:
                r = "Skript enthaelt keine Startbefehle fuer die Clips (" + r.split("fuer", 1)[-1].strip() + ") - Szene besteht dort nur aus Standbildern"
            return r
    for l in reversed(lines):
        if re.search(r"traceback|error|fehler|exception|failed", l, re.I):
            return l[:140]
    return (lines[-1][:140] if lines else f"Prozess endete mit Code {rc}")


_ALLSCR = {}


def beginning_script(cfg, char, scene):
    """Skript-Name (ohne Endung) fuer Szene/Episode im Modus "Von Anfang an". Namen weichen ab (z. B. claudette_legend -> cs_claudette_02,
    khatia_legend -> cs_khatia_legend_mizugi_02): erst exakter Name, dann ohne _legend/Ziffer, dann Suche ueber alle Skripte (Clip-Name im Skript)."""
    scr = Path(cfg["export"]) / "Text" / "adv" / "scenario"
    nm = char[3:] if char.startswith("hs_") else char
    if scene == "01":
        for cnd in dict.fromkeys([nm, re.sub(r"_legend$", "", nm), re.sub(r"\d+$", "", nm)]):
            if (scr / f"cs_{cnd}_01.evsc").exists():
                return f"cs_{cnd}_01"
        return f"cs_{nm}_01"
    key = str(scr)
    if key not in _ALLSCR or time.time() - _ALLSCR[key][0] > 300:
        _ALLSCR[key] = (time.time(), sorted(p.name for p in scr.glob("cs_*.evsc")) if scr.exists() else [])   # nur Dateinamen, kein Lesen
    names = _ALLSCR[key][1]
    if f"cs_{nm}_{scene}.evsc" in names:                   # Normalfall: Name passt direkt
        return f"cs_{nm}_{scene}"
    stem_clip = f"{char}_mo_{scene}".lower()
    cands = [f"cs_{x}_{scene}.evsc" for x in (re.sub(r"_legend$", "", nm), re.sub(r"\d+$", "", nm))]
    cands += [n for n in names if n.startswith(f"cs_{nm}_") and n.endswith(f"_{scene}.evsc")]      # z. B. khatia_legend -> cs_khatia_legend_mizugi_02
    for n in dict.fromkeys(cands):
        if n in names:
            info = _script_info(scr / n)                   # nur diese wenigen Kandidaten lesen: nennt das Skript die Clips der Szene?
            if info and stem_clip in info[1]:
                return n[:-5]
    return f"cs_{nm}_{scene}"


def made_from_beginning(cfg, sc, rec):
    """Gilt das vorhandene Video/der Merker im aktuellen Modus? Im Modus "Von Anfang an" zaehlen nur Videos, die selbst von Anfang an gebaut
    wurden (Merker mode=beginning), von Hand gesetzte Merker oder Episoden. Reward-Videos (alt/unbekannt) fehlt der Anfangsteil."""
    if cfg.get("h_from") != "beginning" or sc.is_episode:
        return True
    if rec and (rec.get("mode") == "beginning" or rec.get("manual")):
        return True
    return _beginning_marker(produced_path(cfg, sc))          # Merker ohne Herkunft (Video von Hand/aus anderem Lauf kopiert): am Untertitel-Stil erkennen


_BM = {}


def _beginning_marker(mp4):
    """True, wenn das Video von 'Von Anfang an' stammt: join_beginning schreibt den Stil 'R_...' (Belohnungsteil) in die .ass daneben."""
    try:
        a = Path(mp4).with_suffix(".ass")
        key = (str(a), a.stat().st_mtime)
        if _BM.get("k") != key:
            _BM["k"] = key
            _BM["v"] = "Style: R_" in a.read_text(encoding="utf-8-sig", errors="replace")[:6000]
        return bool(_BM["v"])
    except OSError:
        return False


def apply_need(cfg, sc, ex):
    """Von Anfang an: Skript/Daten-Pruefung einer Szene bzw. Episode (langsam: Skript wird gelesen) -> extra_missing, hol, no_start."""
    try:
        sys.path.insert(0, str(APP / "story"))
        import story_need
        nm_ = beginning_script(cfg, sc.char, sc.scene)
        need = story_need.missing(ex, nm_, cfg.get("resource"))
        keep = [m for m in sc.extra_missing if not m.startswith("Sprache ") and not m.startswith("Story-Pruefung")] if not sc.is_episode else []
        sc.extra_missing = keep + need[:6] + ([f"... +{len(need) - 6}"] if len(need) > 6 else [])
        sc.hol = story_need.hol_items(ex, nm_, cfg.get("resource"))
        if sc.is_episode:
            sc.ep_list = story_need.checklist(ex, nm_, cfg.get("resource"))
            # alles, was die Checkliste als "fehlt" zeigt, zaehlt auch als fehlend (z. B. Effekttoene, die missing() nicht pruefte) - sonst "bereit" mit roter Checkliste
            extra_ = [f"{g} {n}" for g, n, z in sc.ep_list if z == "fehlt" and not any(n in m for m in need)]
            if extra_:
                sc.extra_missing = sc.extra_missing + extra_[:6] + ([f"... +{len(extra_) - 6}"] if len(extra_) > 6 else [])
        nos_ = [x.replace("Skript ", "").replace("Episode: ", "Episode ") for x in need if x.startswith("Skript") or x.startswith("Episode: Skript")]
        sc.no_start = (("Skript nicht umsetzbar (" if any("nicht umsetzbar" in x for x in nos_) else "Skript fehlt (") + ", ".join(nos_) + ")") if nos_ else ""
        if sc.no_start:
            sc.fallback = False             # keine stille Reward-Notloesung im Modus "Von Anfang an"
            sc.extra_missing = [m for m in sc.extra_missing if not m.startswith("Skript fehlt")]
    except Exception as e:  # noqa: BLE001
        sc.extra_missing.append(f"Story-Pruefung: {e}")
    sc.deep_ok = True


DEEP_ATTRS = ("extra_missing", "hol", "no_start", "fallback", "ep_list", "deep_ok")


def carry_complete(old, scenes, cfg):
    """Ergebnisse der Skript-Pruefung von Eintraegen, die schon KOMPLETT sind, aus der alten Liste uebernehmen (werden nicht neu geprueft).
    old: Schluessel -> alter Eintrag. Rueckgabe: Menge der uebernommenen Schluessel."""
    beg = cfg.get("h_from") == "beginning"
    kept = set()
    for sc in scenes:
        o = old.get(sc.key)
        if o is None or not (beg or sc.is_episode):
            continue
        try:
            ok = bool(o.deep_ok and o.complete and not o.no_start)
        except Exception:  # noqa: BLE001
            ok = False
        if ok:
            for a in DEEP_ATTRS:
                if hasattr(o, a):
                    setattr(sc, a, getattr(o, a))
            kept.add(sc.key)
    return kept


def deep_check(cfg, scenes, progress=None, cancel=None, skip=None):
    """Zweite Stufe der Bibliothekspruefung (im Hintergrund): Skripte lesen und Daten pruefen, damit die Liste sofort erscheint.
    skip: Schluessel, die schon komplett sind und nicht erneut geprueft werden."""
    beg = cfg.get("h_from") == "beginning"
    todo = [s for s in scenes if beg or s.is_episode]
    if not todo:
        return
    ex = Path(cfg["export"])
    scenes = todo
    for k, sc in enumerate(scenes, 1):
        if cancel and cancel():
            return
        if not (skip and sc.key in skip):
            apply_need(cfg, sc, ex)
        if progress and (k % 60 == 0 or k == len(scenes)):
            progress(k, len(scenes))


def files_stamp(cfg):
    """Billiger Fingerabdruck der Quellordner (Anzahl + Aenderungszeit je Ordner, ohne Unterordner zu lesen) und der fileInfo.
    Aendert er sich, sind neue Dateien da (Handy-Import, Auspacken, Bot) - nur dann wird die Bibliothek neu geprueft."""
    out = []
    res, ex = cfg.get("resource") or "", cfg.get("export") or ""
    cands = []
    if res:
        r = Path(res)
        cands += [r / "fileInfo", r / "adv", r / "adv" / "movie", r / "sound" / "native" / "adv", r / "sound" / "native" / "bgm"]
    if ex:
        e = Path(ex)
        cands += [e / "Text" / "adv" / "scenario", e / "Video" / "adv" / "movie"]
    for p_ in cands:
        try:
            s_ = p_.stat()
            n_ = len(os.listdir(p_)) if p_.is_dir() else s_.st_size
            out.append((str(p_), s_.st_mtime_ns, n_))
        except OSError:
            out.append((str(p_), 0, 0))
    return tuple(out)


def scan_library(cfg, deep=True):
    migrate_flat(cfg)
    ex = Path(cfg["export"])
    names = load_catalog(cfg["resource"])
    scenes = {}
    for n in names:
        m = RX_MO.match(n)
        if m:
            sc = scenes.setdefault((m["char"], m["scene"]), Scene(m["char"], m["scene"]))
            sc.clips[m["var"]] = (ex / "Video" / "adv" / "movie" / f"{m['char']}_mo_{m['scene']}{m['var']}.mp4").exists()
            continue
        m = RX_ST.match(n)
        if m:
            sc = scenes.setdefault((m["char"], m["scene"]), Scene(m["char"], m["scene"]))
            stem = f"{m['char']}_st_{m['scene']}{m['var']}"
            sc.stills[m["var"]] = (ex / "Bild" / "adv" / "still" / stem / f"{stem}.png").exists()
    if True:                          # Episode ist immer ein eigener Eintrag (unabhaengig von "Nur Reward" / "Von Anfang an"); ausblenden geht in der Liste
        for ch_ in {c_ for c_, _ in scenes}:
            scenes.setdefault((ch_, "01"), Scene(ch_, "01"))
    snd = ex / "Sound" / "sound" / "native" / "adv"
    scr = ex / "Text" / "adv" / "scenario"
    allscr = sorted(scr.glob("cs_*.evsc")) if (cfg.get("full_scene") and cfg.get("h_from") != "beginning" and scr.exists()) else []
    st = load_state()
    st_changed = False
    added = {}
    for sc in scenes.values():
        sc.extra_missing = []
        sc.hol = []
        sc.no_start = ""
        sc.deep_ok = bool(deep or not (cfg.get("h_from") == "beginning" or sc.is_episode))      # Skript-Pruefung steht noch aus
        if sc.is_episode:
            sc.has_climax = True
            stem = sc.climax_stem
            sc.file_exists = final_path(cfg, stem).exists()
            rec = st["done"].get(stem)
            if sc.file_exists and not rec:
                rec = st["done"][stem] = {"time": time.strftime("%Y-%m-%d %H:%M"), "exported": False}
                added[stem] = rec
                st["failed"].pop(stem, None)
                st_changed = True
            if deep:
                apply_need(cfg, sc, ex)
            sc.produced = sc.file_exists or bool(rec)
            sc.exported = bool(rec and rec.get("exported"))
            sc.sig = scene_sig(cfg, sc, snd, scr, allscr)
            fl = st["failed"].get(stem)
            sc.fail = fl["reason"] if (fl and fl.get("sig") == sc.sig and not sc.produced) else ""
            continue
        if cfg.get("full_scene") and cfg.get("h_from") != "beginning":      # (Von Anfang an sucht die Skripte in der zweiten Stufe)
            sp, acb, why = resolve_script(scr, sc.char, sc.scene, allscr)
            sc.fallback = False
            sc.stills_only = bool(sp is not None and script_stills_only(sp))
            if sp is None:
                need = int(cfg.get("script_checks", 3))
                n = _noscript_count(sc.key, cfg)
                if cfg.get("no_script_fallback", True) and n >= need:
                    sc.fallback = True            # nach mehreren Pruefungen immer noch kein Skript: aus Bildern produzieren
                else:
                    sc.extra_missing.append(f"{why}: cs_{sc.char[3:]}_{sc.scene}" + (f" (Pruefung {min(n, need)}/{need})" if cfg.get("no_script_fallback", True) else ""))
            else:
                _NOSCRIPT.pop(sc.key, None)
                if not (snd / f"{acb}_1.wav").exists():
                    sc.extra_missing.append(f"Sprache {acb}")
        if deep and cfg.get("h_from") == "beginning":          # von Anfang an: zusaetzlich alles, was der Szenen-Render aus den Spieldaten braucht
            apply_need(cfg, sc, ex)
        sc.has_climax = bool(sc.clips) if cfg.get("full_scene") else ("04" in sc.clips)
        stem = sc.climax_stem
        sc.file_exists = final_path(cfg, stem).exists()
        rec = st["done"].get(stem)
        if sc.file_exists and not rec:
            rec = st["done"][stem] = {"time": time.strftime("%Y-%m-%d %H:%M"), "exported": False}
            added[stem] = rec
            st["failed"].pop(stem, None)
            st_changed = True
        sc.produced = (sc.file_exists or bool(rec)) and made_from_beginning(cfg, sc, rec)
        sc.reward_only = bool((sc.file_exists or rec) and not sc.produced)     # Video/Merker aus dem Reward-Modus: Anfangsteil fehlt
        sc.exported = bool(rec and rec.get("exported")) and sc.produced
        sc.sig = scene_sig(cfg, sc, snd, scr, allscr)
        fl = st["failed"].get(stem)
        sc.fail = fl["reason"] if (fl and fl.get("sig") == sc.sig and not sc.produced) else ""
    if st_changed:
        fresh = load_state()               # Zustand neu lesen: waehrend der Pruefung geaenderte Merker (Zuruecksetzen, Markieren) nicht ueberschreiben
        for stem, rec in added.items():
            fresh["done"].setdefault(stem, rec)
            fresh["failed"].pop(stem, None)
        save_state(fresh)
    return sorted(scenes.values(), key=lambda s: (s.char, s.scene))


def forget_missing(cfg):
    """Merker loeschen, wenn das Video weg ist (z. B. von Hand geloescht): nicht exportiert -> weg; exportiert -> nur wenn auch das Ziel fehlt."""
    st = load_state()
    n = 0
    for stem, rec in list(st["done"].items()):
        if any((Path(cfg["export"]) / d / f"{stem}.mp4").exists() for d in ("Video_Szene_Voll", "Video_Climax_Blend")):
            continue
        dest = rec.get("dest")
        if rec.get("manual"):
            continue                                   # von Hand als fertig markiert
        if rec.get("exported") and (not dest or Path(dest).exists()):
            continue
        del st["done"][stem]
        n += 1
    if n:
        save_state(st)
    return n


def still_path(cfg, sc, var):
    stem = f"{sc.char}_st_{sc.scene}{var}"
    return Path(cfg["export"]) / "Bild" / "adv" / "still" / stem / f"{stem}.png"


def clip_path(cfg, sc, var):
    return Path(cfg["export"]) / "Video" / "adv" / "movie" / f"{sc.char}_mo_{sc.scene}{var}.mp4"


def produced_path(cfg, sc):
    return final_path(cfg, sc.climax_stem)


# ------------------------------------------------------------------ Kommandos
def cmd_produce_beginning(cfg, stems, reward_only=False):
    """H-Szene bzw. Episode per Story-Render (Engine) aus dem Skript, ein Lauf, kein Zusammenfuegen mit Clips. reward_only=True: nur ab dem Einblenden der Belohnungsszene (--from-reward). Szene -> out_dir/<stem>.mp4, Episode -> hs_<name>_episode.mp4 (eigenes Video)."""
    ex = Path(cfg["export"]); root = ex.parent; steps = []

    def b(n, d):
        return [sys.executable, "-u", str(APP / "story" / "story_build.py"), str(ex / "Text/adv/scenario" / (n + ".evsc")), str(d), "--root", str(root),
                "--resource", cfg["resource"], "--fps", str(cfg.get("story_fps", 60)), "--quality", str(cfg.get("quality", "large")), "--size", str(cfg.get("video_res", "1920x1080")), "--enc", str(cfg.get("video_enc", "schnell")),
                "--player", cfg.get("player_name", "the captain"), "--subs", cfg.get("sub_mode", "sidecar") if cfg.get("sub_mode", "sidecar") in ("none", "burn", "sidecar", "srt", "embed") else "sidecar",
                "--jobs", str(cfg.get("render_jobs", 1)),
                "--musik-prozent", str(cfg.get("ton_musik", 50)), "--stimme-prozent", str(cfg.get("ton_stimme", 50)), "--effekt-prozent", str(cfg.get("ton_effekte", 50))]
    for stem in stems:
        m = re.match(r"^(?P<char>hs_.+)_mo_(?P<scene>\d{2})(?P<var>\d{2})$", stem)
        me = re.match(r"^hs_(?P<c>.+)_episode$", stem)
        if m:
            c_, scn = m["char"][3:], beginning_script(cfg, m["char"], m["scene"])
        elif me:
            c_, scn = me["c"], beginning_script(cfg, "hs_" + me["c"], "01")
        else:
            continue
        dst = final_path(cfg, stem)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not (ex / "Text/adv/scenario" / (scn + ".evsc")).exists():          # nichts Halbes bauen
            msg = f"Von Anfang an nicht moeglich - Skript fehlt: {scn}"
            steps.append([sys.executable, "-c", f"import sys; print({msg!r}, flush=True); sys.exit(3)"])
            continue
        if me:                                    # Episode: ganzes Skript, eigenes Video
            steps.append(b(scn, dst))
            continue
        steps.append(b(scn, dst) + (["--from-reward"] if reward_only else []))      # Engine: ganzes Skript bzw. ab Belohnungsszene in EINEM Lauf (frueher: Schnipsel + Clip-Belohnung + Zusammenfuegen)
    import json as _j
    return [sys.executable, "-u", str(APP / "story" / "story_batch.py"), _j.dumps(steps)]


def _reward_cmd(cfg, stems, dst):
    """Belohnungsszene normal bauen (climax_videos) in einen eigenen Ordner (vorhandene werden dort uebersprungen)."""
    ex = Path(cfg["export"]); full = bool(cfg.get("full_scene"))
    return [sys.executable, "-u", str(APP / "climax_videos.py"), "--blend", "--src", str(ex / "Video"), "--dst", str(dst),
            "--still-dir", str(ex / "Bild" / "adv" / "still"), "--only", ",".join(stems), "--pattern", stems[0][-2:]] + \
           (["--full", "--subs", "sidecar" if cfg.get("sub_mode", "sidecar") != "burn" else "burn", "--sub-lang", cfg.get("sub_lang", "en"), "--missing", cfg.get("sub_missing", "english")] if full else []) + \
           ["--quality", str(cfg.get("quality", "large"))] + (["--gpu"] if cfg.get("gpu") else [])


def cmd_produce(cfg, stems, fallback=False):
    """fallback=True: ohne Skript, nur aus Clips und Standbildern (kein --full)."""
    if not fallback:      # Engine fuer beide Umfaenge: "Von Anfang an" = ganzes Skript, "Nur Reward" = ab der Belohnungsszene (--from-reward); nur ohne Skript (fallback) bleiben Clips
        return cmd_produce_beginning(cfg, stems, reward_only=(cfg.get("h_from") != "beginning" and not all(x.endswith("_episode") for x in stems)))
    ex = Path(cfg["export"])
    full = bool(cfg.get("full_scene")) and not fallback
    return [sys.executable, "-u", str(APP / "climax_videos.py"), "--blend",
            "--src", str(ex / "Video"), "--dst", str(out_dir(cfg)), "--flat",
            "--still-dir", str(ex / "Bild" / "adv" / "still"),
            "--only", ",".join(stems), "--pattern", stems[0][-2:]] + (["--full", "--subs", cfg.get("sub_mode", "none"), "--sub-lang", cfg.get("sub_lang", "en"), "--missing", cfg.get("sub_missing", "english")] if full else []) + (["--target-minutes", str(cfg.get("fallback_minutes", 8))] if fallback else [])+ ["--quality", str(cfg.get("quality", "large"))] + (["--gpu"] if cfg.get("gpu") else [])


def cmd_subs_neu(cfg, stems):
    """Untertitel aus den beim Rendern gespeicherten Zeiten (<video>.zeiten.json) neu schreiben - ohne Skript, ohne neue Zeitleiste."""
    return [sys.executable, "-u", str(APP / "story" / "subs_neu.py")] + [str(final_path(cfg, st)) for st in stems] + \
           ["--player", cfg.get("player_name", "the captain"), "--subs", cfg.get("sub_mode", "sidecar")]


def has_zeiten(cfg, stem):
    return final_path(cfg, stem).with_suffix(".zeiten.json").exists()


def cmd_subs_only(cfg, stems):
    ex = Path(cfg["export"])
    return [sys.executable, "-u", str(APP / "climax_videos.py"), "--blend", "--full", "--subs-only", "--subs", cfg.get("sub_mode", "none"), "--src", str(ex / "Video"), "--dst", str(out_dir(cfg)), "--flat", "--flat",
            "--still-dir", str(ex / "Bild" / "adv" / "still"), "--only", ",".join(stems), "--pattern", "04"]


def export_scenes(cfg, scenes, dest, move=False, log=print):
    """Fertige Videos (mit .ass) in den Zielordner kopieren/verschieben und im Merker als exportiert eintragen."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    st = load_state()
    n = 0
    for s in scenes:
        stem = s.climax_stem
        src = final_path(cfg, stem)
        if not src.exists():
            log(f"[Export] {stem}: Datei nicht mehr im Ausgabeordner (schon verschoben?)")
            continue
        try:
            for ext in (".mp4", ".ass", ".zeiten.json"):
                f = src.with_suffix(ext)
                if not f.exists():
                    continue
                t = dest / f.name
                shutil.copy2(f, t)
                if t.stat().st_size != f.stat().st_size:
                    raise OSError(f"Groesse stimmt nicht: {t.name}")
            if move:
                for ext in (".mp4", ".ass", ".zeiten.json"):
                    f = src.with_suffix(ext)
                    if f.exists():
                        f.unlink()
            _old = st["done"].get(stem) or {}
            st["done"][stem] = {"time": time.strftime("%Y-%m-%d %H:%M"), "exported": True, "dest": str(dest), **({"mode": _old["mode"]} if _old.get("mode") else {}), **({"manual": True} if _old.get("manual") else {})}
            n += 1
        except OSError as e:
            log(f"[Export] {stem}: Fehler {e}")
    save_state(st)
    return n


def cmd_bot(cfg):
    c = [sys.executable, "-u", str(APP / "story_bot.py"), "--mode", cfg["bot_mode"]]
    if cfg["bot_mode"] in ("main", "both", "current"):
        c += ["--skip-main", str(cfg["skip_main"])] if cfg["bot_mode"] != "current" else ["--skip", str(cfg["skip_main"])]
    if cfg["bot_mode"] in ("support", "both"):
        c += ["--skip-support", str(cfg["skip_support"])]
    if (cfg.get("adb_serial") or "").strip():
        c += ["--serial", cfg["adb_serial"].strip()]
    c += ["--from", str(cfg.get("h_from", cfg.get("bot_from", "reward")))]
    _parts = [x for x in str(cfg.get("bot_parts", "secret1,secret2")).split(",") if x and x != "episode"]
    c += ["--parts", ",".join((["episode"] if cfg.get("h_episode") else []) + _parts)]
    if cfg.get("bot_targets"):
        c += ["--targets", str(DAT / "bot_targets.txt")]
    if float(cfg.get("bot_watch", 0) or 0) > 0:
        c += ["--scene-seconds", str(cfg["bot_watch"])]
        if cfg.get("bot_tap"):
            c += ["--tap-scene"]
    return c


def cmd_sync(cfg):
    return [sys.executable, "-u", str(APP / "live_sync.py"), "--local", cfg["resource"], "--out", cfg["export"]] + (["--serial", cfg["adb_serial"].strip()] if (cfg.get("adb_serial") or "").strip() else [])


def cmd_cycle(cfg):
    """Rundlauf: Import-Ordner -> Kabel -> IP, nacheinander und jeweils komplett, alle cycle_minutes Minuten."""
    return [sys.executable, "-u", str(APP / "sync_cycle.py")]


def cmd_import(cfg):
    return [sys.executable, "-u", str(APP / "import_source.py"), "--src", cfg["extra_source"], "--local", cfg["resource"],
            "--out", cfg["export"], "--jobs", str(cfg["jobs"])]


def cmd_convert_all(cfg):
    vgm = shutil.which("vgmstream-cli", path=proc_env()["PATH"]) or "vgmstream-cli"
    return [sys.executable, "-u", str(APP / "game_extract.py"), cfg["resource"], cfg["export"],
            "--jobs", str(cfg["jobs"]), "--loop", "30", "--vgmstream", vgm]


# ------------------------------------------------------------------ Prozesse
def _pid_alive(pid):
    if sys.platform != "win32":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    import ctypes
    h = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
    if not h:
        return False
    code = ctypes.c_ulong()
    ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
    ctypes.windll.kernel32.CloseHandle(h)
    return code.value == 259


def bot_pid():
    """PID eines laufenden Bots (auch eines, den dieses Studio nicht gestartet hat) oder 0."""
    try:
        pid = int((HERE / "bot.pid").read_text().strip())
    except (OSError, ValueError):
        return 0
    return pid if _pid_alive(pid) else 0


def kill_bot():
    """Bot hart beenden, samt Unterprozessen."""
    pid = bot_pid()
    try:
        (HERE / "bot_stop.flag").write_text("1", encoding="utf-8")        # falls der harte Abbruch nicht klappt
    except OSError:
        pass
    if pid:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            os.kill(pid, 15)
    return pid


_PROG_PREFIX = ("@@", "out_time", "frame=", "fps=", "stream_", "bitrate=", "total_size=", "dup_frames=", "drop_frames=", "speed=", "progress=")


class Job:
    """Startet ein Kommando, leitet jede Ausgabezeile an cb(name, zeile) weiter."""

    def __init__(self, name, cmd, cb, cwd=None):
        self.name, self.cmd, self.cb, self.cwd = name, cmd, cb, cwd or str(HERE)
        self.proc = None
        self.thread = None
        self.returncode = None
        self.tail = []

    @property
    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self):
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.proc = subprocess.Popen(self.cmd, cwd=self.cwd, env=proc_env(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     text=True, encoding="utf-8", errors="replace", creationflags=flags)
        self.thread = threading.Thread(target=self._pump, daemon=True)
        self.thread.start()
        return self

    def _pump(self):
        for line in self.proc.stdout:
            self.cb(self.name, line.rstrip())
            if line.startswith(_PROG_PREFIX):
                continue                      # Fortschrittszeilen gehoeren nicht in den Fehler-Auszug
            self.tail.append(line.rstrip())
            del self.tail[:-40]
        self.returncode = self.proc.wait()
        self.cb(self.name, f"[beendet, Code {self.returncode}]")

    def stop(self):
        if self.name == "rundlauf":                  # sauber beenden: der Rundlauf bricht seinen Unterprozess selbst ab (Stop-Datei)
            try:
                (HERE / "cycle_stop.flag").write_text("1", encoding="utf-8")
            except OSError:
                pass
            if self.running:
                try:
                    self.proc.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    self.proc.terminate()
            return
        if self.name == "bot":
            kill_bot()
        if self.running:
            self.proc.terminate()

    def wait(self):
        if self.thread:
            self.thread.join()
        return self.returncode
