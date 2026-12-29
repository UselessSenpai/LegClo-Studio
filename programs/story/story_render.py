"""Story-Szenen (sc_*.evsc) -> Zeitleiste -> Einzelbild/Video. Alle Werte stehen mit Quelle in evidence.py (Spielcode/-daten, libil2cpp, resources.assets);
Aufnahmen des Originalvideos dienen nur der Kontrolle, nie als Produktionswert. Fehlt ein Beleg, entsteht kein Clip."""
import zlib
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent.parent))
import utf8fix  # noqa
import sys, json, subprocess, math, functools, queue, re, struct, time, threading, weakref
from pathlib import Path
import numpy as np, cv2
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from evsc import parse as _parse_roh, S, NichtZuordenbar


def parse(path):
    """Skript lesen: Videoerstellung nutzt japanische Befehle + englischen Text (evsc.video_pfad); nicht eindeutig zuordenbar -> keine Szene (kein Raten)."""
    try: return _parse_roh(path)
    except NichtZuordenbar as ex: raise LayoutNichtBelegt(str(ex))
import raster
try:
    import raster_gl
except Exception:
    raster_gl = None
_gl_ok = [raster_gl is not None]
_gl_strict = [False]   # True: bei OpenGL-Fehler abbrechen statt auf CPU auszuweichen
_UVW = set()
def _uv_auf_atlasseite(a):
    """Spine normiert die UVs mit der Seitengroesse aus dem .atlas (size:), die Textur wird darueber gestreckt. Weicht die PNG davon ab
    (Yato: Atlas 4047x2048), rechnet der Rasterizer die UVs (in Atlas-Pixeln) auf die echte Texturgroesse um - sonst sitzen alle Teile falsch."""
    data, tex = a[0], a[1]
    pw, ph = data.get('pw'), data.get('ph')
    if not pw or not ph or not data.get('draw'): return a
    th, tw = tex.shape[:2]
    if tw == pw and th == ph: return a
    if (pw, ph, tw, th) not in _UVW:
        _UVW.add((pw, ph, tw, th)); print('Note: texture %dx%d differs from the atlas page %dx%d - UVs are normalised to the atlas page' % (tw, th, pw, ph), flush=True)
    fx, fy = tw / float(pw), th / float(ph)
    d2 = {k: v for k, v in data.items() if k not in ('pw', 'ph', '_g', '_s', '_v')}      # the positions fit the real texture now: without the page size and the packed pose the processor way does not convert them a second time
    d2['draw'] = [dict(e, uvs=[u * (fx if i % 2 == 0 else fy) for i, u in enumerate(e['uvs'])]) for e in data['draw']]
    return (d2,) + tuple(a[1:])
def DRAW(*a, **k):
    """GPU (OpenGL) wenn moeglich, sonst CPU-Rasterizer"""
    a = _uv_auf_atlasseite(a)
    if _gl_strict[0] and raster_gl is None:
        raise RuntimeError("OpenGL module (raster_gl) not available")
    if _gl_ok[0]:
        try:
            return raster_gl.draw(*a, **k)
        except Exception as ex:
            if _gl_strict[0]:
                raise
            _gl_ok[0] = False
            print("OpenGL not usable - CPU rasterizer (slower):", ex, flush=True)
    return raster.draw(*a, **k)
import os, shutil
import sys as _sys
_sys.path.insert(0, str(HERE.parent))      # programs/ (paths.py)
import paths as _paths


def find_node():
    """node: only from Tools (downloaded by the first-start setup, 17.12.)."""
    return _paths.tool('node') or 'node'
NODE = find_node()


def ensure_node():
    """Node for the Spine poses: Tools/node (the setup downloads it). Missing: clear stop with the hint to run the setup."""
    global NODE
    NODE = find_node()
    if not Path(NODE).exists():
        raise RuntimeError("Node.js missing in Tools\\node - start Start_Watch_Render.bat or Legacy/Start_Studio.bat once (setup downloads it).")
    return NODE
SPINE = str(HERE / 'spine_pose.bundle.js')

_POSE_NOTES = set()
POSE_BYTES = 400 << 20      # calculated poses that stay in the memory (Scene.trim_poses)
def _pose_bytes(d):
    """Memory of one pose: its corner points and their packed form (texture positions and triangles are shared by the poses of a batch)."""
    return 0 if not d else sum(getattr(e.get('verts'), 'nbytes', 0) for e in d.get('draw') or ()) + (len(d['_g'][0]) if d.get('_g') else 0)
STACK = 16      # poses per request for the figures; reading an answer stops Python for its whole length, with 48 poses that was up to 25 ms
_POSE_ALT = os.environ.get('LEGECLO_POSE_OLD') == '1'
_OFF_LOCK = threading.Lock()
_PS = [None]; _PS_LOCK = threading.Lock(); _PS_SINCE = [None]; PS_LIMIT = 20.0      # s: a request takes 5 to 50 ms, on a very slow computer not more than about one second
_PS_FIRST = [False]
def pose_first(on=None):
    """Windows: the pose program goes slightly before other programs (on = True, while a scene plays) or not. Without a value: for a pose program that has just been started."""
    if on is not None: _PS_FIRST[0] = bool(on)
    p = _PS[0]
    if os.name != 'nt' or p is None or (on is None and not _PS_FIRST[0]): return
    try:
        import ctypes
        f = ctypes.windll.kernel32.SetPriorityClass; f.argtypes = [ctypes.c_void_p, ctypes.c_uint32]; f(int(p._handle), 0x8000 if _PS_FIRST[0] else 0x20)      # ABOVE_NORMAL_PRIORITY_CLASS, NORMAL_PRIORITY_CLASS
    except Exception: pass  # noqa: BLE001
def _ps_watch(p):
    """Ends a pose program that does not answer any more; the request then goes the way for a crashed one (new process)."""
    while p.poll() is None:
        t = _PS_SINCE[0]
        if t is not None and time.monotonic() - t > PS_LIMIT: print('Note: the pose program did not answer for %.0f s and is started again' % PS_LIMIT, flush=True); p.kill(); return
        time.sleep(1.0)
def _pose_server(args, env, binaer=False, names=False):
    """Dauerhafter Node-Prozess (spine_pose.bundle.js server): gleiche Rechnung wie der Einzelaufruf (frisches Skeleton je Stapel, gleicher Aufwaermlauf),
    nur ohne Neustart von Node und ohne erneutes Einlesen der Skelettdatei je Stapel. Gleichheit mit dem Einzelaufruf: Werkzeuge\\Engine_Gleich_Test.bat.
    binaer=True: Rueckgabe gleich die Liste der Posen (verts/uvs als float64-, tris als int32-Felder mit genau den Zahlen des JSON-Wegs), sonst wie subprocess.run.
    None = Fehler/abgeschaltet (dann Einzelaufruf)."""
    if os.environ.get('LEGECLO_POSE_SERVER', '1') == '0': return None      # am PC belegt (Engine_Gleich_Test 16.12.); =0 nur fuer den Gleichheitstest
    q = {k: v for k, v in (env if env is not None else os.environ).items() if k in ('STORY_PREV', 'STORY_SHOW', 'STORY_HIDE')}
    with _PS_LOCK:
        try:
            if _PS[0] is None or _PS[0].poll() is not None:
                _PS[0] = subprocess.Popen([NODE, SPINE, 'server'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=1 << 20, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))      # Windows: the priority of the program that starts it, see pose_first
                threading.Thread(target=_ps_watch, args=(_PS[0],), daemon=True, name='legeclo-pose-watch').start(); pose_first()
                if hasattr(os, 'setpriority'):      # preparing poses never takes time from the drawing
                    try: os.setpriority(os.PRIO_PROCESS, _PS[0].pid, 10)
                    except OSError: pass
            p = _PS[0]; _PS_SINCE[0] = time.monotonic(); p.stdin.write((json.dumps({'anims': list(args)} if names else {'a': list(args), 'env': q, 'bin': 1 if binaer else 0}) + '\n').encode('utf-8')); p.stdin.flush()
            h = json.loads(p.stdout.readline().decode('utf-8'))
            if names: return h.get('anims') if h.get('ok') else None
            if not h.get('ok'): return None      # Fehler: der Einzelaufruf ermittelt die genaue Meldung und Zeit
            if binaer:
                nf, ni = h['bin']; F = np.frombuffer(p.stdout.read(nf), np.float64); I = np.frombuffer(p.stdout.read(ni), np.int32)
                of = oi = 0; out = h['meta']; ou = sum(e['n'][0] for fr in out for e in fr['draw']); fixed = []; same = {}
                for b_, c_ in h['parts']: fixed.append((F[ou:ou + b_], I[oi:oi + c_])); ou += b_; oi += c_      # texture positions and triangles: once for all poses of the batch
                for fr in out:
                    a0 = of; no = []
                    for e in fr['draw']:
                        a_, k_ = e.pop('n'); e['verts'] = F[of:of + a_]; of += a_; e['uvs'], e['tris'] = fixed[k_]; no.append(k_)
                    if no: fr['_v'] = (F[a0:of], same.setdefault(tuple(no), {}))      # for raster_gl.pack: all corner points in one piece, and what poses with the same parts have in common
                for ln in h.get('notes') or []:
                    if ln.strip() and ln not in _POSE_NOTES: _POSE_NOTES.add(ln); print(ln, flush=True)
                return out
            out = p.stdout.readline().decode('utf-8')
        except Exception:  # noqa: BLE001
            try: _PS[0].kill()
            except Exception: pass  # noqa: BLE001
            _PS[0] = None; return None
        finally: _PS_SINCE[0] = None
    return subprocess.CompletedProcess([NODE, SPINE, 'pose'] + list(args), 0, out, '\n'.join(h.get('notes') or []))

def pose_daten(args, env=None):
    """Posen eines Stapels als Liste: binaer ueber den Pose-Server (LEGECLO_POSE_BINARY=0 schaltet ab), sonst JSON wie bisher."""
    if os.environ.get('LEGECLO_POSE_BINARY', '1') != '0':      # am PC belegt (Engine_Gleich_Binaer 16.12.: 3 Szenen x 1800 Bilder + Ton gleich)
        d = _pose_server(args, env, True)
        if d is not None: return d
    return json.loads(run_pose(args, env).stdout)

def run_pose(args, env=None):
    """Spine-Pose (node). Meldungen des Skripts (stderr) werden immer ausgegeben; bei Fehler wird ein Stapel (48 Zeiten) nicht verworfen,
    sondern Zeit fuer Zeit erneut gerechnet, bis die schuldige Zeit feststeht - dann Abbruch mit der echten Meldung (kein Ersatzwert)."""
    r = _pose_server(args, env) or subprocess.run([NODE, SPINE, 'pose'] + args, capture_output=True, text=True, env=env)
    if r.returncode == 0:
        for ln in sorted(set(r.stderr.splitlines())):
            if ln.strip() and ln not in _POSE_NOTES: _POSE_NOTES.add(ln); print(ln, flush=True)      # jede Meldung nur einmal je Prozess (nicht je 48-Zeiten-Stapel)
        return r
    err = (r.stderr or '').strip().splitlines()
    msg = next((x.strip() for x in reversed(err) if x.strip().startswith('Error')), err[-1].strip() if err else 'no message (code %s)' % r.returncode)
    ts = args[3].split(',')
    if len(ts) > 1:
        for t_ in ts:
            r1 = subprocess.run([NODE, SPINE, 'pose'] + args[:3] + [t_], capture_output=True, text=True, env=env)
            if r1.returncode != 0:
                e1 = (r1.stderr or '').strip().splitlines()
                msg = next((x.strip() for x in reversed(e1) if x.strip().startswith('Error')), e1[-1].strip() if e1 else msg)
                raise RuntimeError('Spine pose failed (%s / %s, time %s s): %s' % (args[1], args[2], t_, msg))
    raise RuntimeError('Spine pose failed (%s / %s): %s' % (args[1], args[2], msg))
U = Path(os.environ.get('LEGECLO_ROOT', "/mnt/user-data/uploads/LegeClo Project")); ROOT = U / "Export"
def set_size(w, h):
    """Ausgabegroesse waehlen (vor dem Anlegen einer Szene aufrufen). Alle Layout-Werte folgen aus Breite/Hoehe wie im Spiel (CanvasScaler 1280x720, Expand: min(W/1280, H/720) Pixel je Canvas-Einheit; Hintergrund 'cover' mit BGZ; Figurengroesse nach Hoehe)."""
    w = int(w); h = int(h)
    P['W'] = w; P['H'] = h; P['SLOT'] = 300 * min(w / 1280.0, h / 720.0); P['BGZ'] = max(1.0, w / 1280.0, h / 720.0)
def set_root(p):
    global U, ROOT
    U = Path(p); ROOT = U / "Export"
def set_export(p):
    """Nur den Export-Ordner (umgewandelte Spieldateien) umstellen, Projektordner U bleibt (Stumme_Cues.json, Effekt_Test, Spine_Test). Watch: temporaerer Export je Szene."""
    global ROOT
    ROOT = Path(p)
P = dict(W=2424, H=1080, K=1.08, Y0=307.5, SLOT=300 * min(2424 / 1280.0, 1080 / 720.0), BGZ=max(1.0, 2424 / 1280.0, 1080 / 720.0), BGW=1500.0, BGH=845.0, DIM=0.7921, ENTER=0.25, SPR_FPS=12)
OPN = json.load(open(HERE / 'opnames.json'))

def find_char(i):
    for sub in (f"{i:09d}",):
        d = ROOT / "Spine/characters" / sub / "avatar/standing/export"
        atl = sorted(d.glob("st_*.atlas")) if d.exists() else []
        if not atl and d.exists():      # manche Figuren (z. B. tutankhamun_link, 002202103) heissen im Standing-Ordner nicht st_<name>: dann der einzige Atlas dort (nie sd_*)
            atl = sorted(q for q in d.glob("*.atlas") if not q.name.startswith("sd_"))
        if atl:
            stem = atl[0].stem
            tex = next(iter((ROOT / "Bild/characters" / sub / "avatar/standing/export").glob("*/" + stem + ".png")), None)
            tex = tex or (U / "Spine_Test" / f"{stem}.png")
            if not Path(tex).exists():
                print('Texture missing (character is skipped):', stem, flush=True)
                return None
            return dict(dir=str(d), stem=stem, tex=str(tex))
    return None

@functools.lru_cache(None)
@functools.lru_cache(None)
def _anims(d, stem):
    """['name:length', ...] of a skeleton, from the pose program that is running anyway; a program start of its own takes 70 to 150 ms each."""
    r = _pose_server([str(d), stem], None, names=True)
    return ' '.join(r).split() if r is not None else subprocess.run([NODE, SPINE, 'anims', str(d), stem], capture_output=True, text=True).stdout.split()

@functools.lru_cache(None)
def anim_names(d, stem):
    return [a.split(':')[0] for a in _anims(d, stem)]

@functools.lru_cache(None)
def anim_dauern(d, stem):
    """Name -> Dauer in s (Spine-Animation, aus dem Skeleton; 'anims' gibt sie mit 6 Stellen aus)."""
    out = _anims(d, stem)
    return {a.split(':')[0]: float(a.split(':')[1]) for a in out if ':' in a}

def face_gruppen(names):
    """AnimationAvatar.CreateAnimationNamePairArray: Animationsnamen nach Muster-Schluessel (Teil vor '/', sonst leer) gruppiert, in Reihenfolge des ersten Auftretens;
    je Gruppe ein Feld mit 13 Plaetzen (faceType 1..13), Platz = Nummer aus 'st_NN_' (ExtractAnimationIndex). Das Muster Nr. n = n-te Gruppe (GetAnimationNameByFacePatternAndType)."""
    g = {}
    for n in names:
        key = n.split('/')[0] if '/' in n else ''; base = n.split('/')[-1]
        m = re.search(r'st_(\d+)_', base)
        if not m: continue
        arr = g.setdefault(key, [None] * 13); i = int(m.group(1))
        if 1 <= i <= 13: arr[i - 1] = n
    return list(g.values())

LINE_PAD = 0.0
# Textzeit (Code-Beleg, s. Kapitel1_Folge1_Klaerung.md): UpdateFps = Application.targetFrameRate = 60 (CommonSetting.SetQualitySettings);
# Standard-Config (DisplayConfigSetting.SetDefaultSetting): Textgeschwindigkeit 0,05 s/Zeichen = 3 Frames (float32 nachgerechnet), Auto-Intervall 2 s = 120 Frames.
# --- COLOR_*_H Wisch-Blende (AdvFadeView) -------------------------------------------------
# Alles aus Spielcode/-daten: Bild = AdvFadeRootView (AdventureMainView-Prefab: Anker 0..1, sizeDelta +200; Eltern AdventureMainView
# Anker 0..1, offsetMin/Max +-50 = -100; Eltern AdvBehaviour-Root: Anker 0..1, RectTransform per AddComponent) + sizeDelta D;
# D = fadeSize (= referenceResolution 1280x720 der Seite) x GetScreenRatio (16:9 -> 1); Anker 0..1, Pivot 0,5;
# Zeigen: Position -D -> 0 (Sprite LRwhitein), Verbergen: 0 -> +D (LRwhiteout), linear ueber die Frames; Ende des Verbergens = Bild weg.
# Sprite-Alpha: Texture2D LRwhitein / LRwhiteout (resources.assets, 1704x1) -> blende_alpha.json.
BLENDE_REF_W = 1280.0; BLENDE_REF_H = 720.0
BLENDE_ADDCOMPONENT_SIZEDELTA = 0.0      # Unity: sizeDelta eines per AddComponent<RectTransform> erzeugten Objekts (Engine-Wert; mit Aufnahme geprueft: 0 passt, 100 nicht)
_BL = {}
def blende_alpha(u, zeigen, W):
    """Deckkraft je Bildspalte (W Spalten) der Wisch-Blende bei Fortschritt u (0..1)."""
    if not _BL:
        import json as _j
        d = _j.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fade_alpha.json'), encoding='utf-8'))
        for k, v in d.items(): _BL[k] = np.asarray(v, dtype=np.float32) / 255.0
    if not zeigen and u >= 1.0: return np.zeros(W, dtype=np.float32)      # Verbergen fertig -> Bild ausgeblendet
    D = BLENDE_REF_W                                                       # x GetScreenRatio (16:9 = 1)
    Wi = BLENDE_REF_W + BLENDE_ADDCOMPONENT_SIZEDELTA - 100.0 + 200.0 + D  # Eltern-Breite + sizeDelta
    pos = (-D + D * u) if zeigen else D * u
    xs = (np.arange(W, dtype=np.float32) + 0.5) / W * BLENDE_REF_W - BLENDE_REF_W / 2
    uu = (xs - (pos - Wi / 2)) / Wi * 1704.0
    a = np.interp(uu, np.arange(1704, dtype=np.float32) + 0.5, _BL['LRwhitein' if zeigen else 'LRwhiteout'])
    return np.where((uu < 0) | (uu > 1704), 0.0, a).astype(np.float32)

UPDATE_FPS = 60; CHAR_FRAMES = 3; AUTO_FRAMES = 120
def ms2fr(ms):
    """AdvEventScriptCtrl.changeMillisecToFrame: Frames = Round(ms/1000*60) (Unity Mathf.Round = Rundung zur geraden Zahl; Python round() ebenso)."""
    return int(round(float(ms) / 1000.0 * UPDATE_FPS))
WIN_ANIM = 0.0       # Zusatz je Zeile (Fit)
def _fv_alpha(e, t):
    """BLACK_/WHITE_ OUT/IN: Deckkraft der AdvFadeView zur Zeit t (libil2cpp: AdvFadeView.updateAnimation 0x28107f0, playShowingAnimation 0x280fedc, playHidingAnimation 0x280ff64, AdvStageScreen.startFadeOut/InWhite 0x25fd470/0x25fd414: Farbe weiss/schwarz, maxAlpha 1.0).
    Je Frame: Zeit = Min(Zeit + 1, Frames); u = Zeit/Frames (Frames <= 0: u = 1); OUT (Showing): Deckkraft = u, IN (Hiding): 1 - u. Geschrieben wird die Deckkraft NUR, wenn sie KLEINER als maxAlpha (1.0) ist
    (0x2810898-0x28108a4): das letzte Bild des Einblendens (u = 1) wird nicht geschrieben, die Blende bleibt bei (n-1)/n stehen; ein 1-Bild-OUT aendert nichts. Vor dem ersten Update (Bild 0) und beim Start gilt die zuletzt geschriebene Deckkraft (prev).
    Bildzaehlung wie bei der Graustufe: erstes Update im Bild nach dem Befehl. Beleg: Handy-Aufnahme cs_astaroth_02 (Weissblende 80 ms: 0,2/0,4/0,6/0,8, Haltebild 8 Bilder, zurueck 0,6/0,4/0,2; 30 ms: 3 Bilder bei 0,5; 15 ms: unsichtbar)."""
    n = int(e['n']); j = int(math.floor((t - e['t']) * UPDATE_FPS + 1e-6)); p = float(e['prev'])
    mx = np.float32(e.get('mx', 1.0))      # maxAlpha (AdvFadeView +0xe4): BLACK_/WHITE_ = 1,0; COLOR_IN/OUT = Alpha-Argument / 100 (AdvStageScreen.startFadeInColorArrange 0x25ff4bc)
    if j < 1: return p
    if e['dir'] == 'out':
        k = min(j, n)
        while k >= 1 and not (np.float32(k) / np.float32(n) < mx): k -= 1      # nur Werte < maxAlpha werden geschrieben
        return p if k < 1 else float(np.float32(k) / np.float32(n))
    if n <= 0: return 0.0
    k = min(j, n)
    if k >= n: return 0.0      # Ende des Einblendens: Blende wird ausgeblendet (0x28108cc)
    v_ = np.float32(1.0) - np.float32(k) / np.float32(n)
    return float(v_) if v_ < mx else p
def _fv_col(e, t):
    """Colour of the AdvFadeView at time t. playShowingAnimation (0x280fedc) and playHidingAnimation (0x280ff64) overwrite R, G, B (+0xd4 to +0xdc) at once but leave the last written opacity (+0xe0) alone;
    the image gets both only in updateFrame -> applyFadeColor (0x2810778 / 0x2810718). So the picture of the command itself still shows the old colour (col0), every later one the new colour."""
    return e['col'] if math.floor((t - e['t']) * UPDATE_FPS + 1e-6) >= 1 else e['col0']
RES = [None]          # resource-Ordner des Spiels (set_res); sonst Standard unter U

def set_res(p):
    RES[0] = Path(p) if p else None

def _imread(path, flags=cv2.IMREAD_COLOR):
    """cv2.imread, aber auch mit Pfaden, die die Windows-ANSI-Codepage nicht kennt (z. B. Vollbreite-Zeichen wie '＆' in sd_andromeda＆cassiopeia.png): Bytes lesen und dekodieren."""
    try:
        return cv2.imdecode(np.fromfile(str(path), np.uint8), flags)
    except Exception:
        return None

def _res():
    return RES[0] or (U / 'com.dmm.johren.ntk.legeclo/files/resource')

def _lev1(a, b):
    """True, wenn sich a und b in genau EINEM Zeichen unterscheiden (Einfuegen, Weglassen oder Ersetzen)"""
    if a == b or abs(len(a) - len(b)) > 1: return False
    if len(a) > len(b): a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]: i += 1
    if len(a) == len(b): return a[i + 1:] == b[i + 1:]
    return a[i:] == b[i + 1:]

# Belegte Namensabweichungen im Skript (Sprecher der Zeile und Cue-Nummer im ACB stimmen): Lucifer = "Rushifa" (Lautschrift), Gan Ning "common" = normale Fassung chc_kannei
_SHEET_ALIAS = {'chc_rushifa': 'chc_lucifer', 'chc_common_kannei': 'chc_kannei'}

_SHEET_OF = {}      # (Szene, Cue klein) -> Cue-Sheet laut Skript (VOICE_START: Arg 0; Textzeile: Arg 4)
def note_sheet(stem, sheet, cue):
    if sheet and cue: _SHEET_OF[(str(stem).lower(), str(cue).lower())] = str(sheet).strip().lower()

_STUMM = {}
def stumme_erlaubt(stem):
    """Von Eric festgelegt: Szenen-Cues, die als stumme Zeile gelten duerfen, obwohl das ACB sie nicht enthaelt - <Projekt>\\Stumme_Cues.json {"zuordnung": {"cs_sariel_mizugi_03": ["voice_s3_sariel_mizugi_0037_01"]}}.
    Gilt nur zusammen mit dem Datenbeleg STIMME_CUE_FEHLT (ACB liegt vor und enthaelt den Cue nachweislich nicht); jede andere Szene mit fehlendem Cue bleibt ein Abbruch ohne Clip."""
    p = U / 'Stumme_Cues.json'
    try: mt = p.stat().st_mtime
    except OSError: return set()
    if _STUMM.get('mt') != (str(p), mt):
        try: d = json.loads(p.read_text(encoding='utf-8-sig')).get('zuordnung', {})
        except Exception: d = {}
        _STUMM['mt'] = (str(p), mt); _STUMM['d'] = {str(k).lower(): {str(c).lower() for c in v} for k, v in d.items() if isinstance(v, list)}
    return _STUMM['d'].get(str(stem).lower(), set())

_BGZ = {}
def bg_zuordnung(name):
    """Hintergrund-Name laut Skript -> Name der Datei. Nur fuer Platzhalter im Spiel-Skript, die es als Datei nicht gibt (z. B. japanische Bezeichnungen wie 汎用_校庭_昼): <Projekt>\\Hintergrund_Zuordnung.json,
    von Eric festgelegt (kein Datenbeleg aus dem Spiel). Ohne Eintrag oder ohne Datei bleibt der Name unveraendert."""
    import unicodedata as _ud
    p = ROOT.parent / 'Hintergrund_Zuordnung.json'
    try: mt = p.stat().st_mtime
    except OSError: return name
    if _BGZ.get('mt') != (str(p), mt):
        try: d = json.loads(p.read_text(encoding='utf-8-sig')).get('zuordnung', {})
        except Exception: d = {}
        _BGZ['mt'] = (str(p), mt); _BGZ['d'] = {_ud.normalize('NFKC', str(k)).lower(): str(v) for k, v in d.items() if v}
    return _BGZ['d'].get(_ud.normalize('NFKC', str(name)).lower(), name)

_ACB_CUES = {}      # Pfad -> {cue klein: Laenge}   (ueber alle Szenen geteilt: dasselbe Figuren-ACB wird sonst fuer jedes Skript neu gelesen)
_ACB_NAMES = {}     # (Ordner, Sheet) -> {cue klein: WAV-Nummer}
_CHC_SHEETS = {}    # Ordner -> Namen der Figuren-ACBs

class _VoiceLen:
    """Stimmlaenge je Cue-Name (s): Szenen-ACB (adv/<stem>) bzw. Figuren-ACB (chc/<figur>); Ersatz: Laenge der schon umgewandelten WAV."""
    def __init__(self, stem):
        self.stem = stem; self.c = {}
    def _acb(self, path):
        if path in _ACB_CUES: return _ACB_CUES[path]
        if path not in self.c:
            try:
                from acblen import cue_lengths
                pp = Path(path)
                if not pp.exists() and pp.parent.exists():      # Gross-/Kleinschreibung (Windows ignoriert sie, die Cloud-Kopie nicht)
                    pp = next((q for q in pp.parent.iterdir() if q.name.lower() == pp.name.lower()), pp)
                self.c[path] = {k.lower(): x for k, x in cue_lengths(str(pp)).items()} if pp.exists() else {}      # Cue-Namen: Gross-/Kleinschreibung egal
            except Exception:
                self.c[path] = {}
            r = self.c.pop(path)
            if r: _ACB_CUES[path] = r      # leere Ergebnisse (ACB noch nicht geholt) werden nicht gemerkt
            return r
        return self.c[path]
    def get(self, v, default=None):
        """Stimmenlaenge = Cue-Laenge aus dem ACB (Spieldaten); das Spiel wartet auf das Wiedergabeende der ganzen Cue (isEndVoice). Keine Messung an der WAV."""
        if not v: return default
        return self.cue(v, default)
    def _sheet_cue(self, v):
        """Cue im vom Skript genannten Cue-Sheet (ACB in sound/native/adv bzw. chc), Gross-/Kleinschreibung egal; Rueckgabe (Sheet, Cue-Name im ACB) oder None.
        Fehlt dem Skript-Cue nur der Anhang (z. B. _01), gilt der EINE Cue des Sheets, der so beginnt."""
        sh = _SHEET_OF.get((self.stem.lower(), v.lower()))
        if not sh: return None
        for d in ('adv', 'chc'):
            f = _res() / 'sound/native' / d / (sh + '.acb.bytes')
            if f.exists() or (f.parent.exists() and any(q.name.lower() == f.name for q in f.parent.iterdir())):
                ac = self._acb(f)
                if v.lower() in ac: return sh, v.lower()
                vv = [q for q in ac if q.startswith(v.lower() + '_')]
                if len(vv) == 1: return sh, vv[0]
        return None
    def _fix(self, v):
        """Skript-Tippfehler im Figuren-Cue (Gross-/Kleinschreibung, Leerzeichen, doppelte/fehlende Unterstriche, Vollbreite-Zeichen, falsche Ziffernzahl, fehlendes 'chc_', ein Buchstabe falsch/fehlt/zuviel):
        gesucht wird das Figuren-ACB (Dateiliste resource/sound/native/chc), dessen Name sich hoechstens in EINEM Zeichen unterscheidet (nur wenn eindeutig), und die Cue gleicher Nummer darin. Fehlt eines davon, gibt es keinen Ersatz (None)."""
        import re as _re, unicodedata as _ud
        if not v or v.lower().startswith('voice_'): return None
        k = ('fix', v)
        if k in self.c: return self.c[k]
        r = None
        try:
            c = _re.sub(r'_+', '_', _re.sub(r'\s+', '', _ud.normalize('NFKC', v))).lower()
            c = _re.sub(r'_ver\d+$', '', c)        # Skript haengt teils _verN an; Cue ohne Anhang gilt, wenn es ihn im ACB gibt (unten auch umgekehrt)
            m = _re.match(r'^(.*?)_?(\d+)$', c)
            if m:
                if '_sheets' not in self.c:
                    d = _res() / 'sound/native/chc'
                    if str(d) not in _CHC_SHEETS:
                        _CHC_SHEETS[str(d)] = {q.name[:-len('.acb.bytes')].lower() for q in d.iterdir() if q.name.lower().endswith('.acb.bytes')} if d.exists() else set()
                    self.c['_sheets'] = _CHC_SHEETS[str(d)]
                sh = self.c['_sheets']; base = m.group(1)
                if not base.startswith('chc'): base = 'chc_' + base
                cand = [base] if base in sh else [x for x in sh if _lev1(base, x)]
                if len(cand) != 1:      # Namensteil fehlt vorne (chc_yukimura -> chc_sanada_yukimura, chc_chulainn -> chc_cu_chulainn): genau ein ACB endet auf diesen Namen
                    cand = [x for x in sh if x.endswith('_' + base[4:])]
                if len(cand) != 1:      # doppeltes Namenswort (chc_siegfried_siegfried) oder belegte Namensabweichung (_SHEET_ALIAS)
                    b2 = _SHEET_ALIAS.get(base) or '_'.join(w for i, w in enumerate(base.split('_')) if i == 0 or w != base.split('_')[i - 1])
                    cand = [b2] if b2 in sh else []
                if len(cand) == 1:
                    ac = self._acb(_res() / 'sound/native/chc' / (cand[0] + '.acb.bytes'))
                    cue = '%s_%04d' % (cand[0], int(m.group(2)))
                    if cue in ac: r = cue
                    else:
                        vv = [q for q in ac if q.startswith(cue + '_ver')]
                        if len(vv) == 1: r = vv[0]
        except Exception:
            r = None
        self.c[k] = r
        return r
    def sheet_of(self, v):
        """Cue-Sheet (ACB-Name ohne Endung), in dem die Stimme liegt: Figuren-Stimme (chc_...) nach Reparatur von Skript-Tippfehlern (_fix), sonst das vom Skript genannte Sheet (sonst die Szene).
        Die Szenen-ACB heisst nicht immer wie das Skript (cs_claudette_01 nutzt cs_claudette_legend_01)."""
        import re as _re
        if _re.match(r"^\s*chc", v, _re.I):
            f = (self._fix(v) or v).lower()
            return _re.sub(r"_\d{4}(?:_ver\d+)?$", "", f) if _re.search(r"_\d{4}(?:_ver\d+)?$", f) else _re.sub(r"_?\d+$", "", f)
        return _SHEET_OF.get((self.stem.lower(), v.lower())) or self.stem.lower()
    def _namen(self, ordner, sheet):
        """Cue-Name -> WAV-Nummer des ACB (geteilter Zwischenspeicher)."""
        import acbcues
        k = (ordner, sheet)
        if k not in _ACB_NAMES:
            r = {a.lower(): b for a, b in (acbcues.name_map(_res() / 'sound/native' / ordner / (sheet + '.acb.bytes')) or {}).items()}
            if not r: return r
            _ACB_NAMES[k] = r
        return _ACB_NAMES[k]
    def wav(self, v):
        w = self._wav0(v)
        if w is None:
            f = self._fix(v)
            if f and f != v.lower(): w = self._wav0(f)
        return w
    def _wav0(self, v):
        import re as _re
        try:
            if v.startswith('chc_'):
                acb = _re.sub(r'_\d{4}$', '', v).lower()
                n = self._namen('chc', acb).get(v.lower()); f = ROOT / 'Sound/sound/native/chc' / f"{acb}_{n}.wav"
                return f if n and f.exists() else None
            adv = ROOT / 'Sound/sound/native/adv'
            sc_ = self._sheet_cue(v)
            if sc_ and not sc_[0].startswith('chc'):
                n = self._namen('adv', sc_[0]).get(sc_[1]); f = adv / f"{sc_[0]}_{n}.wav"
                if n and f.exists(): return f
            nm_ = self._namen('adv', self.stem.lower())         # Cue-NAME aus dem ACB der Szene ist massgeblich (Nummern gelten je Figur, nicht je Szene!)
            if nm_:
                n = nm_.get(v.lower()); f = adv / f"{self.stem}_{n}.wav"
                return f if n and f.exists() else None
            m = _re.search(r'_(\d{4})_\d\d$', v)        # Notloesung ohne ACB: Nummer (nur eindeutig, wenn nur eine Figur spricht)
            cm = json.loads((adv / (self.stem + '.cues.json')).read_text(encoding='utf8'))
            n = str(int(m.group(1))); f = adv / f"{self.stem}_{cm.get(n, n)}.wav"
            return f if m and n in cm and f.exists() else None
        except Exception:
            return None
    def fehlt_im_acb(self, v):
        """True, wenn der Szenen-Cue (voice_...) im ACB des Spiels NACHWEISLICH nicht vorkommt: das Cue-Sheet (laut Skript, sonst die Szene) liegt vor und ist lesbar, der Cue steht weder dort noch im ACB der Figuren-Geschichte, und es gibt keine Ersatz-WAV.
        Das Spiel startet die Stimme nur mit ManagedAudio.Play (= CriAtomExPlayer.Start, 0x2464d38) und fragt dann IsPlayAdvVoice -> ManagedAudio.IsPlaying (0x2464e20: Status == PLAYING, 0x244ef7c): ein unbekannter Cue wird nie PLAYING, isEndVoice (0x2516760) ist sofort wahr -> die Zeile laeuft stumm mit normaler Textzeit, kein Fehler. Ohne ACB (noch nicht geholt) oder bei unlesbarem ACB: False (dann bleibt es beim Abbruch). Nur fuer Cues, die Eric in Stumme_Cues.json freigegeben hat (stumme_erlaubt)."""
        if not v or v.lower().startswith('chc') or v.lower() not in stumme_erlaubt(self.stem): return False      # nur die in Stumme_Cues.json freigegebenen Cues
        try:
            sh = self.sheet_of(v)
            ac = self._acb(_res() / 'sound/native/adv' / (sh + '.acb.bytes'))
            if not ac or v.lower() in ac or any(q.startswith(v.lower() + '_') for q in ac): return False
            return self.cue(v) is None and self.wav(v) is None
        except Exception:
            return False
    def cue(self, v, default=None):
        if not v: return default
        import re as _re, wave as _w
        if v.startswith('chc_'):
            r = self._acb(_res() / 'sound/native/chc' / (_re.sub(r'_\d{4}$', '', v).lower() + '.acb.bytes')).get(v.lower())
            if r: return r
            f = self._fix(v)
            return self.cue(f, default) if f and f != v.lower() else default
        sc_ = self._sheet_cue(v)
        if sc_:
            r = self._acb(_res() / 'sound/native' / ('chc' if sc_[0].startswith('chc') else 'adv') / (sc_[0] + '.acb.bytes')).get(sc_[1])
            if r: return r
        r = self._acb(_res() / 'sound/native/adv' / (self.stem.lower() + '.acb.bytes')).get(v.lower())
        if r: return r
        # Szenen-ACB nennt den Cue nicht: der Cue-Name selbst (voice_s<N>_<Figur>_<Nr>_<Nr>) benennt die Figuren-Geschichte (cs_<Figur>_0<N>); nur gueltig, wenn genau dieser Cue-Name darin steht
        mm = _re.match(r'voice_s(\d)_(.+)_\d{4}_\d\d$', v)
        if mm:
            r = self._acb(_res() / 'sound/native/adv' / ('cs_%s_0%s.acb.bytes' % (mm.group(2).lower(), mm.group(1)))).get(v.lower())
            if r: return r
        f = self._fix(v)
        if f and f != v.lower(): return self.cue(f, default)
        m = _re.search(r'_(\d{4})_\d\d$', v)
        if m:
            try:
                adv = ROOT / 'Sound/sound/native/adv'; cm = json.loads((adv / (self.stem + '.cues.json')).read_text(encoding='utf8'))
                n = str(int(m.group(1))); f = adv / f"{self.stem}_{cm.get(n, n)}.wav"
                if n in cm and f.exists():
                    w = _w.open(str(f)); d = w.getnframes() / w.getframerate(); w.close(); return d
            except Exception:
                pass
        return default

def cue_len(stem):
    return _VoiceLen(stem)

@functools.lru_cache(None)
def eff_dur(name):
    """Laenge der Spine-Effektanimation Nr. 0 (Export/Spine/effectspine/adventure/<name>/<name>_skeletondata). Sie bestimmt NUR, wie lange ein nicht-schleifender Effekt sichtbar ist;
    das Skript wartet nicht darauf (Beleg EFF_ABLAUF). Fehlt Skeleton/Animation, gibt es keine Schaetzung (Abbruch statt Ersatzwert)."""
    d = ROOT / 'Spine/effectspine/adventure' / name / (name + '_skeletondata')
    from evidence import NichtBelegt
    try:
        out = _anims(str(d), name)
        return float(out[0].split(':')[1])
    except Exception:
        raise NichtBelegt('No data evidence: effect animation length of %s not readable (skeleton/animation missing) - no substitute value' % name)

_EFFTYP = None
def effekt_typ(name):
    """AdvEffectTypeList (MonoBehaviour in resources.assets, nach effect_types.json): Art (0 Spine, 1 Shuriken, 2 Prefab), Zauber-Material, Ebene hinten/vorn. Unbekannter Name = Spiel spielt nichts ab (IsPlayableEffectAnimation) -> hier Abbruch."""
    global _EFFTYP
    if _EFFTYP is None:
        _EFFTYP = {e['effect']: e for e in json.load(open(HERE / 'effect_types.json', encoding='utf-8'))}
    if name not in _EFFTYP:
        raise LayoutNichtBelegt('Effect %s is not in the AdvEffectTypeList - behaviour without evidence, no clip is created' % name)
    return _EFFTYP[name]

def effekt_bekannt(nm):
    try: effekt_typ(nm); return True
    except LayoutNichtBelegt: return False

def _mahou(nm):
    try: return bool(effekt_typ(nm).get('mahou'))
    except LayoutNichtBelegt: return False

def _kind2(nm):
    try: return effekt_typ(nm)['kind'] == 2
    except LayoutNichtBelegt: return False

_PREFAB = {}
_UI_GL = [os.environ.get('LEGECLO_UI_GL', '1') != '0']      # (LEGECLO_UI_GL=0 schaltet ab) # UI-Prefab-Effekte im GPU-Weg (ui_shader_gl); wird bei einem GPU-Fehler fuer den Rest des Prozesses abgeschaltet
def prefab_effekt(name, voll=False):
    """UI-Prefab-Effekt (AdvEffectType.Kind 2) aus resource/battle/map/effect/<name>/<name>.prefab (ui_shader: Shader-Programm + Material aus der Spieldatei). voll=False nur pruefen (kleines Bild)."""
    import ui_shader
    k = (name, voll)
    if k not in _PREFAB:
        p = _res() / 'battle/map/effect' / name / (name + '.prefab')
        if not p.exists(): raise LayoutNichtBelegt('Effect %s: prefab missing (%s) - no clip is created' % (name, p))
        try:
            _PREFAB[k] = ui_shader.PrefabEffekt(p) if voll else ui_shader.pruefen(p)
        except ui_shader.NichtUmgesetzt as ex:
            raise LayoutNichtBelegt('Effect %s: %s - no clip is created' % (name, ex))
    return _PREFAB[k]

_EPF = {}
def event_prefab(name):
    """Animated event illustration of PREFAB_PLAY (event_prefab.py), read from the game files; the unpacked skeletons are kept in Export/Spine/event_prefab."""
    import event_prefab as EP
    k = (str(_res()), str(ROOT), name)
    if k not in _EPF:
        if any(q[:2] != k[:2] for q in _EPF): _EPF.clear()      # Watch: other scene, other temporary export folder
        try:
            p = EP.EventPrefab(_res(), name, ROOT / 'Spine/event_prefab')
            for l in p.layers:
                if l['kind'] == 'spine' and l['anim'] not in anim_names(l['dir'], l['stem']): l['anim'] = ''      # SkeletonGraphic.Initialize: name empty or unknown -> no animation is set, the setup pose stays
            _EPF[k] = p
        except EP.NichtUmgesetzt as ex: _EPF[k] = ex
    if isinstance(_EPF[k], Exception): raise LayoutNichtBelegt('Event picture %s: %s - no clip is created' % (name, _EPF[k]))
    return _EPF[k]

_LINIEN = ('ae_shuutyuusen_white_all', 'ae_shuutyuusen_black_all')      # speed lines, evidence PARTIKEL_LINIEN
_SHURIKEN = ('ae_sunaarashi_all', 'ae_yuki_all', 'ae_fubuki_all')      # sandstorm, snow, blizzard, evidence PARTIKEL_SHURIKEN
_STAGE_DOTS = {}
def stage_particles(name):
    """Particle effect of the stage (AdvEffectType.Kind 1), see stage_particles.py."""
    import stage_particles as SP
    if name not in _STAGE_DOTS:
        try: _STAGE_DOTS[name] = SP.Effect(_res(), name, bool(effekt_typ(name).get('ui')))
        except (SP.NichtUmgesetzt, SP.EP.NichtUmgesetzt) as ex: raise LayoutNichtBelegt('Effect %s: %s - no clip is created' % (name, ex))
    return _STAGE_DOTS[name]

def mahou_pruefen(nm_, ty_):
    """Zauber-Effekt (AdvEffectType._spineMahouEffectType): Spiel spielt das Skelett ae_mahou_hatsudou_blue mit Material-Farbe (Beleg MAHOU_FARBE, s. magic_colour.py); abweichende Daten = Abbruch."""
    import magic_colour as MF
    if ty_['kind'] != 0 or ty_.get('mat') not in MF.FARBEN: raise LayoutNichtBelegt('Effect %s: magic effect with kind %s / material %s without evidence - no clip is created' % (nm_, ty_['kind'], ty_.get('mat')))
    try: MF.pruefen(_res(), ty_['mat'])
    except Exception as ex: raise LayoutNichtBelegt('Effect %s: magic colour without evidence (%s) - no clip is created' % (nm_, ex))

def effekt_skelett(nm_):
    """Name des Spine-Skeletts, das das Spiel fuer den Effekt spielt (Zauber-Effekte: ae_mahou_hatsudou_blue, sonst der Effektname)."""
    try: ty_ = effekt_typ(nm_)
    except LayoutNichtBelegt: return nm_
    if ty_.get('mahou'):
        import magic_colour as MF
        return MF.SKELETT
    return nm_

def effekt_pruefen(nm_, ty_):
    """Alle Effektarten pruefen; nur Spine (0) und UI-Prefab (2), vorn und hinten, sind umgesetzt."""
    if ty_['kind'] not in (0, 1, 2): raise LayoutNichtBelegt('Effect %s: kind %s not implemented' % (nm_, ty_['kind']))
    if ty_['mahou']: mahou_pruefen(nm_, ty_)
    if ty_['kind'] == 2: prefab_effekt(nm_)
    if ty_['kind'] == 1: stage_particles(nm_)

def _usm_bytes(src):
    """CRID-Daten eines Films aus resource (TextAsset im Unity-Buendel oder rohe Datei)."""
    raw = None
    try:
        import UnityPy
        for o in UnityPy.load(str(src)).objects:
            if o.type.name == 'TextAsset':
                b = o.get_raw_data(); i = b.find(b'CRID')
                if i >= 0: raw = b[i:]; break
    except Exception:
        raw = None
    if raw is None:
        b = Path(src).read_bytes(); i = b.find(b'CRID'); raw = b[i:] if i >= 0 else None
    return raw

def _ffprobe():
    """ffprobe: only from Tools (first-start setup, 17.12.)."""
    return _paths.tool('ffprobe')

def _usm_info(name):
    """Originallaenge des Films (s) direkt aus der Spieldatei resource/adv/movie/<name>.usm*: Anzahl der Video-Bilder / Bildrate des USM-Containers (ffprobe zaehlt die Pakete, es wird nichts umkodiert).
    Das Spiel wartet bis zum Filmende (isPlayMovie), also Bilder/Bildrate. Ergebnis je Film in Export/Video/adv/movie_voll/_laengen.json gemerkt (Schluessel: Dateigroesse der Quelle). None, wenn nicht ermittelbar."""
    import shutil, tempfile
    src = next(iter(sorted((_res() / 'adv/movie').rglob(name + '.usm*'))), None)
    if src is None: return None
    sz = src.stat().st_size
    cf = ROOT / 'Video/adv/movie_voll' / '_laengen.json'
    try: cache = json.loads(cf.read_text(encoding='utf8'))
    except Exception: cache = {}
    e = cache.get(name)
    if e and e[0] == sz and e[1] > 0 and e[2] > 0: return int(e[1]), int(e[2]), int(e[3])
    raw = _usm_bytes(src)
    if raw is None: return None
    fp = _ffprobe()
    if not fp: return None
    with tempfile.TemporaryDirectory() as td:
        u = Path(td) / 'in.usm'; u.write_bytes(raw)
        r = subprocess.run([fp, '-v', 'error', '-count_packets', '-select_streams', 'v:0', '-show_entries', 'stream=nb_read_packets,r_frame_rate', '-of', 'default=nw=1', str(u)], capture_output=True, text=True)
    kv = dict(l.split('=', 1) for l in r.stdout.split() if '=' in l)
    try:
        n = int(kv['nb_read_packets']); a_, b_ = kv['r_frame_rate'].split('/'); a_, b_ = int(a_), int(b_)
    except Exception:
        return None
    if n <= 0 or a_ <= 0 or b_ <= 0: return None
    cache[name] = [sz, n, a_, b_]
    try:
        cf.parent.mkdir(parents=True, exist_ok=True); cf.write_text(json.dumps(cache), encoding='utf8')
    except Exception: pass
    return n, a_, b_

def _usm_len(name):
    r = _usm_info(name)
    return r[0] * r[2] / r[1] if r else None

def film_roh(name):
    """Film aus der ROHEN Spieldatei (resource/adv/movie/<name>.usm*: MPEG-1, ca. 100 Mbit/s) als nahezu verlustfreie Arbeitskopie Export/Video/adv/movie_roh/<name>.mp4 (H.264 CRF 6, alle Bilder, Zeitstempel/Bildrate wie in der Spieldatei).
    Grund: die normale Umwandlung (Export/Video/adv/movie/<name>.mp4, ca. 9 Mbit/s) und movie_voll (CRF 18) sind schon verlustbehaftet; wird daraus noch einmal kodiert, addieren sich Rauschen und Blockartefakte (Messung: Endergebnis 41,0 dB statt 43,0 dB gegenueber dem Original bei gleicher Zeit).
    Die Kopie entsteht einmal je Film (Schluessel: Groesse der Quelle); stimmt die Bilderzahl nicht mit dem USM ueberein oder fehlt ffmpeg/ffprobe/resource, gibt es None und es bleibt bei der bisherigen mp4 (nichts wird geschaetzt)."""
    import tempfile
    try:
        src = next(iter(sorted((_res() / 'adv/movie').rglob(name + '.usm*'))), None)
        if src is None: return None
        info = _usm_info(name)
        if not info: return None
        n = int(info[0]); sz = src.stat().st_size
        d = ROOT / 'Video/adv/movie_roh'; dst = d / (name + '.mp4'); side = d / (name + '.json')
        try: ok = dst.exists() and dst.stat().st_size > 0 and json.loads(side.read_text(encoding='utf8')) == [sz, n, 1]      # 1 = pictures copied one by one (0.1.20)
        except Exception: ok = False
        if ok: return dst
        fp = _ffprobe()
        import shutil
        ff = _paths.tool('ffmpeg')
        if not ff and fp:
            for q in (Path(fp).with_name('ffmpeg.exe'), Path(fp).with_name('ffmpeg')):
                if q.exists(): ff = str(q); break
        if not fp or not ff: return None
        raw = _usm_bytes(src)
        if raw is None: return None
        d.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(d)) as td:
            u = Path(td) / 'in.usm'; u.write_bytes(raw); o = Path(td) / 'out.mp4'
            subprocess.run([ff, '-y', '-v', 'error', '-i', str(u), '-an', '-frames:v', str(n), '-fps_mode', 'passthrough', '-c:v', 'libx264', '-crf', '6', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', str(o)], check=True)
            r = subprocess.run([fp, '-v', 'error', '-count_packets', '-select_streams', 'v:0', '-show_entries', 'stream=nb_read_packets', '-of', 'default=nw=1:nk=1', str(o)], capture_output=True, text=True)
            if int((r.stdout.split() or ['0'])[0]) != n: return None      # Bilderzahl muss genau der der Spieldatei entsprechen
            os.replace(str(o), str(dst))
        side.write_text(json.dumps([sz, n, 1]), encoding='utf8')
        return dst
    except Exception:
        return None

@functools.lru_cache(None)
def movie_timing(name):
    """Zeitraster eines Films aus der SPIELDATEI (USM: Anzahl Bilder, Bildrate): Bild j steht bei j/Bildrate, nach n Bildern beginnt die Schleife.
    Die umgewandelte mp4 hat teils unregelmaessige Zeitstempel (Bilder weggelassen) und eine daraus abgeleitete falsche Bildrate -> nur ihre Bildreihenfolge zaehlt, nie ihre Zeitstempel.
    Gibt (fps, n) zurueck; ohne lesbare Spieldaten kein Ersatzwert (FilmLaengeFehlt)."""
    r = None
    try: r = _usm_info(name)
    except Exception: r = None
    if not r or r[0] <= 0 or r[1] <= 0 or r[2] <= 0:
        raise FilmLaengeFehlt('Movie %s: frame count/frame rate not readable from resource/adv/movie - no clip is created without evidence' % name)
    return r[1] / float(r[2]), int(r[0])


@functools.lru_cache(None)
def movie_len(name):
    """Originallaenge eines Films (s): aus der Spieldatei (resource/adv/movie, Bilder/Bildrate, _usm_len); sonst aus Export/Video/adv/movie_voll/<name>.mp4 (volle Laenge ohne die 30-s-Schleife der normalen Umwandlung).
    Ist beides nicht lesbar, gibt es keinen Ersatzwert (Abbruch statt 0 s): FilmLaengeFehlt."""
    try:
        d = _usm_len(name)
        if d and d > 0: return float(d)
    except Exception:
        pass
    p = ROOT / 'Video/adv/movie_voll' / (name + '.mp4')
    try:
        if not p.exists(): raise OSError('File missing')
        c = cv2.VideoCapture(str(p)); d = c.get(cv2.CAP_PROP_FRAME_COUNT) / max(c.get(cv2.CAP_PROP_FPS), 1); c.release()
        if d > 0: return float(d)
    except Exception:
        pass
    raise FilmLaengeFehlt('Movie %s: length readable neither from resource/adv/movie (ffprobe/USM) nor from Export/Video/adv/movie_voll - in the game the script waits until the movie ends, no clip is created' % name)

def _fig_by_voice(voice, ids):
    """Figur (aus den gezeigten) zum Stimmnamen, z. B. voice_tuto4_jeanne_0002_01 -> st_jeanne, chc_ammon_0003 -> st_ammon.
    Mehrere Treffer (z. B. 'mizugi' steckt in mehreren Figurennamen): der mit den meisten passenden Zeichen gewinnt, bei Gleichstand keiner (nicht raten)."""
    toks = [x for x in voice.lower().split('_') if len(x) >= 4 and not x.isdigit()]
    best = []; bs = 0
    for cid in sorted(ids):
        try: c = find_char(cid)
        except Exception: c = None
        if not c: continue
        sc_ = sum(len(tk) for tk in toks if tk in c['stem'].lower())
        if sc_ > bs: bs, best = sc_, [cid]
        elif sc_ == bs and sc_ > 0: best.append(cid)
    return best[0] if len(best) == 1 else None


CARD_MIT_KARTE = False      # Die Kapitelkarte gehoert zur Quest-Intro-Seite (QuestIntroAdv), nicht zur Szene (Skript/ADV); ihr Titeltext ist Serverdatum und steht in keiner Spieldatei -> Szene beginnt mit StartAdv, Karte wird nicht gerendert (keine Quelle ausserhalb der Spieldateien)
JINGLE_CUE = 'se_jingle_0001'      # QuestIntroAdvPageBehaviour.OnEnterTitleCallState: AlterAdx2Manager.PlaySe("se_jingle_0001") beim Start der Kapitelkarte (Cue-Blatt se_jingle.acb)

def card_len():
    """Dauer der Kapitelkarte = Laenge des Animator-Clips QuestIntroTitleCall (QuestIntroTitleCall.IsPlaying = Animator-Zustand normalizedTime < 1; danach OnEnterPrepareAdvState -> StartAdv): erst die Karte, DANN das Abenteuer."""
    import json
    from evidence import NichtBelegt
    d = _card_dir()
    try: v = float(json.loads((d / 'clip.json').read_text(encoding='utf-8'))['stop'])
    except Exception: v = 0.0
    if v <= 0: raise NichtBelegt('No data evidence: length of the chapter card clip (chapter_card_data/clip.json) not readable - no substitute value')
    return v

def battle_sound(cue):
    """Sound of a battle effect: cue of se_bui.acb -> (WAV file, length in s); without evidence no clip is created."""
    from evidence import NichtBelegt
    import acbcues
    try: n, _, ln = acbcues.one_shot(_res() / 'sound/native/se/se_bui.acb.bytes', cue)
    except (ValueError, OSError, TypeError, KeyError) as ex: raise NichtBelegt('No data evidence: battle sound %s (se_bui.acb: %s) - no clip' % (cue, ex))
    return ROOT / ('Sound/sound/native/se/se_bui_%d.wav' % n), ln


def unit_sound(cue, sheets):
    """Sound of a movement of a small character: the first loaded sheet (sound/native/chb) that has the cue -> (WAV file, acbcues.battle_cue) or None = silent, as in the game."""
    from evidence import NichtBelegt
    import acbcues
    for sh in sheets:
        p = _res() / 'sound/native/chb' / (sh + '.acb.bytes')
        try: r = acbcues.battle_cue(p, cue)
        except (ValueError, OSError, TypeError, KeyError) as ex: raise NichtBelegt('No data evidence: sound %s (%s.acb: %s) - no clip' % (cue, sh, ex))
        if r: return ROOT / ('Sound/sound/native/chb/%s_%d.wav' % (sh, r['n'])), r
    return None


def jingle_wav(cue=JINGLE_CUE):
    """Kartenton: Cue 'se_jingle_0001' aus se_jingle.acb -> (WAV-Datei, Laenge in s); fehlt ein Beleg, wird kein Clip erzeugt"""
    from evidence import NichtBelegt
    import acbcues, acblen
    acb = _res() / 'sound/native/se/se_jingle.acb.bytes'
    nm = acbcues.name_map(acb) or {}
    ln = {}
    try: ln = acblen.cue_lengths(acb)
    except Exception: pass
    f = ROOT / ('Sound/sound/native/se/se_jingle_%s.wav' % nm.get(cue, '?'))
    if cue not in nm or cue not in ln or not f.exists():
        raise NichtBelegt('No data evidence: card sound %s (se_jingle.acb / WAV) not readable - no clip' % cue)
    return f, ln[cue]


def _card_dir():
    """Ordner mit den aus den Spieldateien gelesenen Kartendaten (programs/story/chapter_card_data; sonst <Export>/Kapitelkarte)"""
    for d in (HERE / 'chapter_card_data', ROOT / 'Chapter card'):
        if (d / 'tree.json').exists(): return d
    return None

def _chapter_of(path):
    m = re.search(r'sc_main(\d+)_', Path(path).name)
    return int(m.group(1)) if m else 1


class _NoLen:
    def get(self, v, default=None): return default
    def fehlt_im_acb(self, v): return False      # ohne Stimmendaten (lengths=False) wird nichts ueber Cues entschieden

# AdvCharacterPositionUtility (.cctor): Platz (AdvDispPosKind 0-8) -> Canvas-Einheiten (x rechts, y oben), Mitte des Bildes = (0,0)
def _effpos(a3, nm_):
    """Effekt-Lage: Platz-Nr. (GetPosition) oder Koordinate (x, y) aus EFFECT_ANIMATION_COORDINATE (Tuple)."""
    if isinstance(a3, tuple): return a3
    if not str(a3).lstrip('-').isdigit(): raise LayoutNichtBelegt('Effect %s: place %s unknown' % (nm_, a3))
    return SLOTPOS.get(int(a3), (0.0, 0.0))      # AdvCharacterPositionUtility.GetPosition (0x2803260) gives Vector2.zero for a place it does not know: scripts use 9 for effects over the whole picture (evidence EFFEKT_PLATZ)


SLOTPOS = {0: (-300.0, 300.0), 1: (0.0, 300.0), 2: (300.0, 300.0), 3: (-300.0, 0.0), 4: (0.0, 0.0), 5: (300.0, 0.0), 6: (-480.0, -305.0), 7: (0.0, -300.0), 8: (480.0, -305.0)}

def move_sim(cur, tgt, frames):
    """AdvAnimationController.setMove/move (float32): Geschwindigkeit = (Ziel - Ist) / Frames je Achse, je Aufruf Position += Geschwindigkeit; eine Achse ist fertig,
    wenn sie das Ziel erreicht/ueberschritten hat (dann = Ziel); fertig, wenn beide Achsen fertig. frames == 0 oder Ziel == Ist: sofort, ohne Animation.
    Rueckgabe: Liste (x, y) je Aufruf (leer = keine Animation, kein Warten)."""
    f32 = np.float32
    if cur == tgt: return []
    if frames <= 0: return [tgt]
    # AdvAnimationController.setMove: sofortiges Setzen nur bei frames == 0; sonst Animation
    n = f32(frames); sx = f32(f32(tgt[0]) - f32(cur[0])) / n; sy = f32(f32(tgt[1]) - f32(cur[1])) / n
    x = f32(cur[0]); y = f32(cur[1]); out = []
    for _ in range(100000):
        x = f32(x + sx); y = f32(y + sy)
        rx = (f32(tgt[0]) <= x) if sx > 0 else (f32(tgt[0]) >= x)
        ry = (f32(tgt[1]) <= y) if sy > 0 else (f32(tgt[1]) >= y)
        if rx: x = f32(tgt[0])
        if ry: y = f32(tgt[1])
        out.append((float(x), float(y)))
        if rx and ry: break
    return out

def slide_sim(x0, width, frame, freq):
    """AdvAnimationController.setSlide/slide (float32): Geschwindigkeit = Breite / max(Frames,1) (zuerst nach rechts), Grenzen = Start -/+ Breite/2, Umkehr
    bei Erreichen/Ueberschreiten der Grenze (ohne Begrenzen der Position); Zaehler wie bei AdvShakeControl (Nulldurchgang durch den Startwert); Ende bei
    Frequenz <= Zaehler, Position = Start. Rueckgabe: x je Aufruf (letzter Eintrag = Start)."""
    f32 = np.float32
    start = f32(x0); w = f32(width); speed = w / max(f32(frame), f32(1.0)); lo = start - w * f32(0.5); hi = start + w * f32(0.5); x = start; cnt = 0; out = []
    for _ in range(100000):
        old = x; new = f32(old + speed)
        if (old > start and new <= start) or (old <= start and new >= start) or (old == start and new < start): cnt += 1
        if new <= lo or new >= hi: speed = -speed
        if freq <= cnt: out.append(float(start)); break
        x = new; out.append(float(new))
    return out


def jump_sim(y0, hoehe, frames):
    """AdvAnimationController.setJump/jump (float32, Spielcode): Geschwindigkeit = -(Hoehe / Frames) * 2 (Frames = max(Frames,1), als uint); je Aufruf
    steigt y um -Geschw. bis Start + Hoehe (dann = Obergrenze, Abstieg), danach faellt y um Geschw. bis <= Start (dann = Start, fertig) - eine Dreieckskurve,
    kein Sinus. Ein neuer Sprung wird ignoriert, solange noch einer laeuft (Merker +0x14) und bei Hoehe 0. Rueckgabe: Versatz y - Start (Canvas-Einheiten,
    +y = oben) je Aufruf; der letzte Eintrag ist 0."""
    f32 = np.float32
    if hoehe <= 0: return []
    fr = f32(int(max(f32(frames), f32(1.0)))); h = f32(hoehe); sp = (-h / fr) + (-h / fr)
    start = f32(y0); top = start + h; y = start; fall = False; out = []
    for _ in range(100000):
        d = f32(sp * f32(1.0))
        if not fall:
            y = f32(y - d)
            if not (y < top): y = top; fall = True
        else:
            y = f32(y + d)
            if not (start < y): y = start; out.append(float(y - start)); break
        out.append(float(y - start))
    return out


class ZoomSim:
    """AdvZoomControl (libil2cpp 0x25fd88c setZoom, 0x25fd94c resetZoom, 0x25fc9e4 main; float32, je Spielframe): Anzeige (Skala, x, y) = (1, 0, 0) am Anfang.
    setZoom wird ignoriert, solange ein Zoom laeuft (IsZoom); resetZoom, solange ein Reset laeuft (IsInResetZoom). Zoom und Reset laufen nebeneinander: je Frame
    erst der Zoom (Anzeige += Zuwachs, am Ende Anzeige = Ziel), dann der Reset (Anzeige += Zuwachs, am Ende Anzeige = (1, 0, 0)). Zuwachs = (Ziel - Anzeige) / max(Frames, 1) zum Zeitpunkt des Befehls.
    Je Aktivierung ein 'czoom'-Ereignis mit track[j-1] = (x, y, Skala) nach Frame j (sichtbar ab t + j/60)."""
    def __init__(self, ev):
        self.f = np.float32; self.ev = ev; self.sc = self.f(1.0); self.x = self.f(0.0); self.y = self.f(0.0)
        self.iz = False; self.ir = False; self.ta = 0.0; self.k = 0; self.trk = None
    def active(self): return self.iz or self.ir
    def _start(self, t):
        if not self.active():
            self.ta = t; self.k = 0; self.trk = []; self.ev.append(dict(t=t, k='czoom', track=self.trk))
    def advance(self, t):
        while self.active() and self.ta + (self.k + 1) / float(UPDATE_FPS) <= t + 1e-6: self.step()
    def now(self): return self.ta + self.k / float(UPDATE_FPS)
    def set_zoom(self, t, x, y, sc, frames):
        f = self.f
        if self.iz: return
        self._start(t)
        n = f(int(max(f(frames), f(1.0)))); self.zt = (f(x), f(y), f(sc))
        self.zinc = (f(f(self.zt[0] - self.x) / n), f(f(self.zt[1] - self.y) / n), f(f(self.zt[2] - self.sc) / n)); self.zn = int(n); self.zc = 0; self.iz = True
    def reset(self, t, frames):
        f = self.f
        if self.ir: return
        self._start(t)
        n = f(int(max(f(frames), f(1.0))))
        self.rinc = (f(f(0.0 - self.x) / n), f(f(0.0 - self.y) / n), f(f(1.0 - self.sc) / n)); self.rn = int(n); self.rc = 0; self.ir = True
    def step(self):
        f = self.f; self.k += 1
        if self.iz:
            self.x = f(self.x + self.zinc[0]); self.y = f(self.y + self.zinc[1]); self.sc = f(self.sc + self.zinc[2]); self.zc += 1
            if not (self.zn > self.zc): self.iz = False; self.zc = 0; self.x, self.y, self.sc = self.zt
        if self.ir:
            self.x = f(self.x + self.rinc[0]); self.y = f(self.y + self.rinc[1]); self.sc = f(self.sc + self.rinc[2]); self.rc += 1
            if not (self.rn > self.rc): self.ir = False; self.rc = 0; self.x = f(0.0); self.y = f(0.0); self.sc = f(1.0)
        self.trk.append((float(self.x), float(self.y), float(self.sc)))
    def wait(self, reset):
        """Flag 0: das Skript wartet, bis isEndZoomCommand (!IsZoom) bzw. isEndResetZoomCommand (!IsInResetZoom) true ist; Rueckgabe: Zeit danach."""
        while (self.ir if reset else self.iz): self.step()
        return self.now()


def shake_offsets(width, frame, freq):
    """AdvShakeControl (Spielcode, Frame fuer Frame, float32): setShake: Geschwindigkeit = Breite / max(Frames,1), Grenze = Breite/2, Start 0.
    progressShake: Versatz += Geschwindigkeit; am Ende der Grenze Umkehr (Dreieckswelle); Zaehler +1 beim ersten Aufruf und bei jedem Nulldurchgang
    (alt > 0 und neu <= 0; alt <= 0 und neu >= 0; alt == 0 und neu < 0 - landet der Versatz genau auf 0, zaehlt er doppelt); Ende, wenn Frequenz <= Zaehler (Position wird zurueckgesetzt). Rueckgabe: Versatz (Canvas-Einheiten,
    +y = oben / +x = rechts) nach jedem Aufruf; der letzte Eintrag ist 0 (Ausgangsposition)."""
    f32 = np.float32
    speed = f32(width) / max(f32(frame), f32(1.0)); limit = f32(width) * f32(0.5); off = f32(0.0); cnt = 0; out = []
    for _ in range(100000):
        old = off; off = f32(off + speed * f32(1.0))
        if speed < 0:
            if off <= -limit: off = -limit; speed = -speed
        elif speed != 0:
            if off >= limit: off = limit; speed = -speed
        if (old > 0 and off <= 0) or (old <= 0 and off >= 0) or (old == 0 and off < 0): cnt += 1
        if freq <= cnt: out.append(0.0); break
        out.append(float(off))
    return out


WAHL = {}      # Spielerwahl je Szene (Skriptname -> [Index je Auswahlmenue]); story_build --wahl, Watch je Variante
# Video ohne Spielerwahl (Festlegung Eric 16.12., KEIN Spielwert): Menue wie im Spiel einblenden (auswahl_bild), MENUE_VIDEO_S Sekunden stehen lassen,
# dann Wahl MENUE_VIDEO_WAHL (erste Option) - die Wartezeit kommt im Spiel vom Spieler, die Geschichte laeuft danach in beiden Zweigen wieder zusammen.
MENUE_VIDEO_S = 3.0
MENUE_VIDEO_WAHL = 0


def skript_ablauf(path, wahl=None):
    """Ausgefuehrte Datensaetze (Indizes in parse()-Reihenfolge) + Auswahlmenues, laut Skript-VM (script_vm.py, Belege dort); None = Skript ohne VM-Befehle."""
    import script_vm as V
    d, h, r, p = parse(path)
    if not V.hat_vm(d): return None
    auto = wahl is None; w_ = [] if auto else list(wahl)
    while True:
        try: aus, men, R = V.ablauf(d, w_, lambda v: S(d, p, v)); break
        except V.WahlFehlt as ex:
            if not auto: raise LayoutNichtBelegt('%s - choice missing' % ex)
            w_.append(MENUE_VIDEO_WAHL)      # Video: feste Wahl (s. MENUE_VIDEO_WAHL)
        except V.VMFehler as ex: raise LayoutNichtBelegt('Script VM: %s - no clip is created' % ex)
    for m_ in men: m_['auto'] = auto
    if len(R) != len(r) or any(R[i][1] == 0 and R[i][2] != r[i][0] for i in range(len(r))):
        raise LayoutNichtBelegt('Script VM: records do not match the script reader - no clip is created')
    return aus, men


FLOAT_ARGS = {('CAMERA_ZOOM', 2), ('SE_START', 2), ('BGM_START', 3)}
def number_bits(v):
    """Whole number of a script (argument type 1) as float32 bits, the form in which the arguments in FLOAT_ARGS are used here. The game reads them with getInstructionArgumentAtNumberF64
    -> AdvEVSCCommandWork.getEvaluationAtNumberF64 (0x260a784): type 0 (whole number) is converted (scvtf), so 2 means 2.0. Before, the bits of the whole number were taken for a float (nearly 0):
    zoom by 2 or 3 became a zoom to nothing, volume 1 became silent."""
    return struct.unpack('<i', struct.pack('<f', float(v)))[0]


def compile_script(path, lengths=True, wahl=None):
    """Alle Ops nach Namen; Komageki (Kampfkarte) uebersprungen inkl. angrenzender WAIT_WORK; Filme = weisser Platzhalter.
    Skripte mit Systembefehlen (Spruenge/Auswahlmenue): nur die laut Skript-VM ausgefuehrten Befehle, Spielerwahl aus wahl bzw. WAHL[Skriptname]."""
    d, h, r, p = parse(path)
    recs = [(nm_, [S(d, p, v) if t == 3 else number_bits(v) if t == 1 and (nm_, i_) in FLOAT_ARGS else v for i_, (t, v) in enumerate(a)]) for nm_, a in ((OPN[op - 29] if 0 <= op - 29 < len(OPN) else str(op), a) for op, a in r)]
    _vm = skript_ablauf(path, wahl if wahl is not None else WAHL.get(Path(path).stem))
    if _vm is not None:
        _men = {m_['index']: m_ for m_ in _vm[1]}
        recs = [(recs[i][0], list(recs[i][1]) + ([_men[i]['auto'], _men[i]['wahl'], _men[i]['texte']] if i in _men else [])) for i in _vm[0]]
    if __import__("os").environ.get("DUMP"): [print(i, n, str(v)[:90]) for i,(n,v) in enumerate(recs[:400])]
    fv_last = [None]; last_end = 0.0; vext = 0.0; ev = []; t = 0.0; pend = {}; pst = {}; prev = ''; CL = cue_len(Path(path).stem) if lengths else _NoLen()
    pbg = None; mk_plan = {}; mk_act = set(); fpat = {}; eff_open = {}; kg_pend = 0.0; shake_end = 0.0; jump_end = {}; gray_c = {}; zs = ZoomSim(ev); cpos = {}; spk_map = {}; tbp = None; seen = set(); tb_seen = False; newfig = []; vis = set(); litset = set(); PURE = True; GENERIC = ('???', '？？？', '')      # Sprechername -> Figur-ID (aus TALK_BRIGHTNESS gelernt), TB seit der letzten Zeile, gezeigte Figuren
    if CARD_MIT_KARTE and any(n_ == 'OPEN_EPISODE' for n_, _ in recs) and _card_dir() is not None and re.match(r'sc_main\d+_', Path(path).name):      # Kapitelkarte laeuft VOR dem Abenteuer (QuestIntroAdv: TitleCall-Zustand, dann PrepareAdv/StartAdv): Skriptzeit 0 = Kartenende
        ev.append(dict(t=0.0, k='card', chapter=_chapter_of(path))); ev.append(dict(t=0.0, k='jingle', cue=JINGLE_CUE)); t = card_len()
    kmg_scene = any(n_ == 'ALTER_KOMAGEKI' and v_ and v_[0] == 'REAL_BATTLE' for n_, v_ in recs)      # Kampfkarten-Szene = Starter mit isKomageki 1 (AdvManager.IsKomageki)
    for nm, v in recs:
        if nm == 'ALTER_KOMAGEKI':
            ev.append(dict(t=t, k='kg', cmd=v[0], a=list(v[1:])))
            # Warten (procCommand_UserInstructionKomageki): nur REFLECT (und PLAY_BATTLE) warten, bis alle Eintraege von AlterKomagekiCommand._isEndCommandList true sind.
            # Offene Eintraege legen nur CHARA_LOAD (Ladevorgang, LADEZEIT = 0) und CHARA_MOVE an (true beim Ende des Linear-Tweens, Dauer GetExecutionTime(ms)/1000 s).
            # CAMERA_MOVE, PLAY_EFFECT, CHARA_OUT, CHARA_ANIME, CHARA_DIR, CHARA_IN legen keinen offenen Eintrag an -> kein Warten.
            if v[0] == 'CHARA_MOVE': kg_pend = max(kg_pend, t + v[4] / 1000.0)
            elif v[0] == 'REFLECT': t = max(t, kg_pend)
            elif v[0] == 'PLAY_BATTLE': raise LayoutNichtBelegt('PLAY_BATTLE (battle in the battle card) has no evidence')
            prev = nm; continue      # Kampfkarte: Befehle mit Skriptzeit (Darstellung: komageki.py); Zeit laeuft nur ueber WAIT_WORK/BLACK_IN usw.
        if vext and nm != 'MESSAGE_WINDOW_DISP_SWITCH': t += vext; vext = 0.0
        if nm == 'BG_DISP': pbg = bg_zuordnung(v[0])      # (BG): AdvCommandExecution.bgDispRegistration -> AdvStageScreen.setBgChangeTexture merkt nur die ID (libil2cpp 0x25fe9a0); der Hintergrund wechselt erst beim naechsten DISP_EXECUTION (executionChangeTexture 0x25fd9ec -> AdvBG.setChangeTexture mit Frames/Uebergang)
        elif nm == 'CHARA_FACE_PATTERN': fpat[v[0]] = int(v[1]); ev.append(dict(t=t, k='op', name=nm, args=v))      # (Figur, Muster-Nr): AdvBehaviourCharacterObjectManager.AddOrUpdateCharacterFacePatternId; wirkt erst beim naechsten CHARA_DISP_REGISTRATION (CharacterDispRegistration liest GetCharacterFacePatternIdValue, Standard 0); kein Warten
        elif nm == 'CHARA_DISP_REGISTRATION' and kmg_scene and int(v[3]) in (6, 8):      # Komageki + Platz 6/8: procCommand_UserInstructionCharaDispRegistration (0x238b750) setzt nach der Registrierung AdvCommandExecution.setAlphaMask(Figur, 99 = alpha_LRU, Fuellung 1,0, 0 Frames) (IsKomageki und IsBattleAdvPosition = Platz 6 oder 8, 0x238b8f8-0x238b924) -> Plan wie CHARA_MASK; ein spaeteres CHARA_MASK derselben Figur ersetzt ihn
            pend[v[0]] = dict(expr=int(v[2]), pos=int(v[3]), z=int(v[5]), flip=int(v[4]), x=float(v[6]) if len(v) > 6 else 0.0, model=int(v[1]), fpat=fpat.get(v[1], 0))
            mk_plan[v[0]] = (99, 1.0)
        elif nm == 'CHARA_DISP_REGISTRATION': pend[v[0]] = dict(expr=int(v[2]), pos=int(v[3]), z=int(v[5]), flip=int(v[4]), x=float(v[6]) if len(v) > 6 else 0.0, model=int(v[1]), fpat=fpat.get(v[1], 0))      # (talkCharaId, charaID, faceID, dispPos, directionType, priority, distance): charaDispRegistratio (libil2cpp 0x2516af8); Skript-ID (talkCharaId) steuert Sprecher/Aus/Bewegung, das Modell kommt aus charaID (Arg 2); Gesichtsmuster je charaID (AddOrUpdateCharacterFacePatternId)
        elif nm == 'DISP_EXECUTION':
            anim = int(v[0]); fr_ = ms2fr(v[1]); ms = fr_ / float(UPDATE_FPS); nowait = len(v) > 2 and int(v[2]) != 0      # 3. Argument != 0: Skript wartet nicht (procCommand_UserInstructionDispExecution)
            if pbg is not None:      # Hintergrundwechsel: AdvBGAnimationController.StartTransition kennt nur Typ 1-9 (0 und 10-17: ProgressReplacementTransitionNone = sofort)
                old_ = next((e_['name'] for e_ in reversed(ev) if e_['k'] == 'bg'), 'ab_997_black')      # Start-Hintergrund der Szene = ab_997_black (story_build)
                if fr_ > 0 and anim == 3: raise LayoutNichtBelegt('Background transition type 3 (FlipOver) has no evidence: behind the shrinking background the camera colour of the ADV scene appears (cameras ClearFrameBuffer black/white, Main Camera ...) - which one is active is not certain; no clip is created')
                if fr_ > 0 and 2 <= anim <= 9:      # deckende, vollflaechige Hintergruende noetig: durchsichtig (ab_999_clear) oder Episodenbilder (ab_ep_*, andere Groesse) -> nicht belegt
                    for n_ in (old_, pbg):
                        if n_ == 'ab_999_clear' or n_.startswith('ab_ep_'): raise LayoutNichtBelegt('Background transition type %d with a transparent/episode background (%s) has no evidence - no clip is created' % (anim, n_))
                ev.append(dict(t=t, k='bg', name=pbg, trans=anim, fade=(fr_ / float(UPDATE_FPS) if (2 <= anim <= 9 or anim == 1) and fr_ > 0 else 0.0))); pbg = None
            for cid, st in pend.items(): ev.append(dict(t=t, k='show', id=cid, anim=anim, dur=ms if ms > 0 else 0.0, **st)); cpos[cid] = SLOTPOS.get(int(st['pos']), (0.0, 0.0))      # Anfangsposition = Platz (AdvCharacter.setInitData: GetPosition)
            seen.update(pend); newfig += [c_ for c_ in pend if c_ not in newfig]
            for c_ in pend:      # Masken-Plaene der registrierten Figuren (setAlphaMask vor der Anzeige) wirken mit der Anzeige; eine schon sichtbare Figur mit Maske, die neu registriert wird, ohne neuen Plan: Verhalten nicht belegt
                if c_ in mk_plan:
                    ev.append(dict(t=t, k='cmask', id=c_, kind=mk_plan[c_][0], rate=mk_plan[c_][1]))
                    if mk_plan[c_][1] > 0: mk_act.add(c_)
                    else: mk_act.discard(c_)
                elif c_ in vis and c_ in mk_act:      # schon sichtbare Figur mit Maske wird neu registriert, ohne neues CHARA_MASK: AdvCharacterManager.dispCharacter (0x2512838) findet die AdvCharacter und ruft setInitData(Daten, true) (0x250fe4c): setzt Position/Spiegelung/Farbe (1,1,1,1) neu und AdvCharacterView.setAlphaMaskFillAmount(0) (0x280c52c) -> Maske weg (Beleg CHARA_MASKE)
                    ev.append(dict(t=t, k='cmask', id=c_, kind=0, rate=0.0)); mk_act.discard(c_)
            mk_plan = {}
            nw_ = [c_ for c_ in pend if c_ not in vis]; vis.update(pend)
            if PURE:
                if nw_ and tb_seen: litset.update(nw_); ev.append(dict(t=t, k='speaker', ids=sorted(litset & vis)))      # nach einem TALK_BRIGHTNESS: neue Figur startet hell, die uebrigen bleiben wie sie sind
            elif nw_: ev.append(dict(t=t, k='speaker', ids=nw_))      # nur ausserhalb des Beleg-Modus (PURE ist fest True): Aufnahme-Beobachtung, kein Code-Beleg - wird nicht benutzt
            for sl_, (nm_, pr_) in pst.items(): ev.append(dict(t=t, k='still', slot=sl_, name=nm_, prio=pr_))
            pst = {}; pend = {}; t += 0.0 if nowait else ms
        elif nm == 'CHARA_OUT':      # Argumente (Figur, Typ, ms, Distanz, Flag): Flag != 0 = Skript wartet nicht (procCommand_UserInstructionCharaOut / AddWaitExec)
            mk_act.discard(v[0]); vis.discard(v[0]); fr_ = ms2fr(v[2]); ev.append(dict(t=t, k='hide', id=v[0], anim=int(v[1]), dur=fr_ / float(UPDATE_FPS), dist=float(v[3]) if len(v) > 3 else 0.0))
            if not (len(v) > 4 and int(v[4]) != 0): t += fr_ / float(UPDATE_FPS)
        elif nm == 'CHARA_MASK':
            # (Figur, Richtung, Fuellung, ms, Flag): procCommand_UserInstructionSetAlphaMask -> AdvStageScreen.setAlphaMask (libil2cpp 0x25fedc4): Figur REGISTRIERT (m_CharaInitData, noch nicht angezeigt) -> Plan
            # (SetAlphaMaskParam, Schritt Warten), den executionChangeTexture (0x25fd9ec) beim DISP_EXECUTION auf Ablauf setzt und AdvStageScreen.main (0x25fc558) anwendet; sonst
            # AdvCharacterManager.setAlphaMask (0x2515238): Figur in einer der 3 Listen gefunden -> AdvAnimationController.setAlphaMask, NICHT gefunden -> Rueckkehr ohne Wirkung (0x25152c8).
            # Richtung (AdvMaskDirectionType): 0 LEFT = alpha_L, 1 BOTH = alpha_LR, 2 RIGHT = alpha_R, 99 UPPER = alpha_LRU (makeAdvAlphaMaskImageAssetDataPath 0x2803528 + cctor 0x280361c); Rate = clamp(Fuellung,0,1).
            kd_ = int(v[1]); fr_ = ms2fr(v[3]); rt_ = min(1.0, max(0.0, float(v[2])))
            if kd_ not in (0, 1, 2, 99): raise LayoutNichtBelegt('CHARA_MASK: direction %d is not an AdvMaskDirectionType (0/1/2/99) - no clip is created' % kd_)
            if fr_ > 0: raise LayoutNichtBelegt('CHARA_MASK with duration %d ms: the course of the mask fill (AdvCharacterAnimationController.alphamask) has no evidence - no clip is created' % int(v[3]))
            if v[0] in pend: mk_plan[v[0]] = (kd_, rt_)
            elif v[0] in vis:
                ev.append(dict(t=t, k='cmask', id=v[0], kind=kd_, rate=rt_))
                if rt_ > 0: mk_act.add(v[0])
                else: mk_act.discard(v[0])
        elif nm == 'ALTER_CHANGE_CHARA_ATTACHMENT': ev.append(dict(t=t, k='attach', id=v[0], pat=int(v[1])))
        elif nm == 'TALK_BRIGHTNESS': tbp = [x for x in v if x]; tb_seen = True; litset = set(tbp); ev.append(dict(t=t, k='speaker', ids=tbp))
        elif nm == 'WAIT_WORK': t += ms2fr(v[0]) / float(UPDATE_FPS)      # (ms): procCommand_UserInstructionWaitWork -> changeMillisecToFrame (Round(ms/1000*60), libil2cpp 0x238aef0) -> waitWork(Frames); wartet ganze Frames
        elif nm == 'DISP_EXECUTION' and False: pass
        elif nm == 'MESSAGE_WINDOW_DISP_SWITCH':
            ev.append(dict(t=t, k='win', on=bool(v[0])))
            if not v[0] and vext: t += vext; vext = 0.0
            t += WIN_ANIM if v[0] else 0.0
        elif nm in ('COLOR_OUT', 'COLOR_IN'):      # (ms, R, G, B, Alpha %, Flag): procCommand_UserInstructionColorFadeOut/In (0x2390308 / 0x2390104) -> startFadeOutColor/InColor (0x251821c / 0x25181c4) -> AdvStageScreen.startFadeIn/OutColorArrange: Farbe = Wert/255, maxAlpha = Alpha/100 -> AdvFadeView.playShowing/HidingAnimation (wie BLACK_/WHITE_, belege BLENDE); Flag != 0 = kein Warten
            fr_ = ms2fr(v[0]); d_ = fr_ / float(UPDATE_FPS); c3_ = np.array([np.float32(int(x_)) / np.float32(255.0) for x_ in v[1:4]], np.float32)
            pv_ = _fv_alpha(fv_last[0], t) if fv_last[0] else 0.0
            ev_c = dict(t=t, k='cover', col=c3_, dir=('out' if nm.endswith('OUT') else 'in'), dur=d_, wipe=False, fv=True, n=fr_, prev=pv_, mx=float(np.float32(int(v[4])) / np.float32(100.0)), col0=_fv_col(fv_last[0], t) if pv_ > 0 else c3_); fv_last[0] = ev_c; ev.append(ev_c)
            if not (int(v[5] if len(v) > 5 else 0) != 0): t += d_
        elif nm in ('BLACK_OUT', 'WHITE_OUT', 'COLOR_OUT_H', 'BLACK_IN', 'WHITE_IN', 'COLOR_IN_H'):      # (ms, Flag[, ...]): Frames = Round(ms*60/1000); Flag != 0 = Skript wartet nicht (procCommand_UserInstructionBlackOut)
            fr_ = ms2fr(v[0]); d_ = fr_ / float(UPDATE_FPS); wipe_ = nm.startswith('COLOR_')
            col_ = (0.0 if int(v[1]) == 1 else 1.0) if wipe_ else (1.0 if nm.startswith('WHITE') else 0.0)      # COLOR_*_H (ms, Farbnr, Flag): playMoveShowingAnimation: Farbnr 1 = schwarz, sonst weiss
            ev_c = dict(t=t, k='cover', col=col_, dir=('out' if '_OUT' in nm else 'in'), dur=d_, wipe=wipe_)
            if not wipe_:      # BLACK_/WHITE_: AdvFadeView-Modell (_fv_alpha); prev = zuletzt geschriebene Deckkraft zu diesem Zeitpunkt
                pv_ = _fv_alpha(fv_last[0], t) if fv_last[0] else 0.0
                ev_c.update(fv=True, n=fr_, prev=pv_, col0=_fv_col(fv_last[0], t) if pv_ > 0 else col_); fv_last[0] = ev_c
            ev.append(ev_c)
            if not (int(v[2] if wipe_ else (v[1] if len(v) > 1 else 0)) != 0): t += d_
        elif nm == 'MOVIE_PLAY':
            # (Film, Art[, Flag]): procCommand_UserInstructionMoviePlay (libil2cpp 0x238d860): Art = AdvMovieKind (0 OneShot, 1 Loop, 2 OneShotSkippable); spielt der Film, endet der Befehl sofort bei Art 1 (Schleife)
            # bzw. bei Flag != 0; bei Art 0/2 mit Flag 0 wartet das Skript, bis isPlayMovie false ist (= Filmende, volle Laenge). Fehlendes Argument liest 0 (getInstructionArgumentAtNumberS64: kein Argument -> 0)
            if len(v) < 2 or int(v[1]) not in (0, 1, 2): raise LayoutNichtBelegt('MOVIE_PLAY %s: kind %s outside the range with evidence (0/1/2) - no clip is created' % (v[0], v[1:2]))
            fl_ = int(v[2]) if len(v) > 2 else 0
            ev.append(dict(t=t, k='movie', name=v[0], loop=int(v[1]), wait=(int(v[1]) in (0, 2) and fl_ == 0)))
            if int(v[1]) in (0, 2) and fl_ == 0 and lengths: t += movie_len(v[0])
        elif nm == 'STOP_MOVIE': ev.append(dict(t=t, k='movie_stop'))
        elif nm == 'PREFAB_PLAY': ev.append(dict(t=t, k='prefab', name=str(v[0]))); t += 1.0 / UPDATE_FPS      # (name): 0x238ff24 starts it in the first call and is finished in the next one
        elif nm == 'PREFAB_STOP': ev.append(dict(t=t, k='prefab_stop'))      # 0x2390038: finished at once
        elif nm == 'STILL_DISP_REGISTRATION': pst[str(v[0])] = (v[1], int(v[2]) if len(v) > 2 else 0)      # (Platz, Standbild, Prioritaet): AdvCommandExecution.stillDispRegistratio(id, still, dispPos=0, directionType=0, priority=Arg 3) (libil2cpp 0x238f26c); gleiche Platz-ID ueberschreibt (StillInitData-Dictionary set_Item); hoehere Prioritaet liegt oben (resetSetPriority sortiert aufsteigend, 0x26036c4), bei gleicher Prioritaet das zuerst angelegte unten
        elif nm == 'STILL_OUT':      # (Platz, Frames, Flag): AdvStillManager.stillOut(Frames); in allen Skripten 0 Frames (sofort) - Ausblendzeit > 0 ist nicht umgesetzt
            if len(v) > 1 and int(v[1]) != 0: raise LayoutNichtBelegt('STILL_OUT with fade-out time %s ms is not implemented - no clip is created' % v[1])
            ev.append(dict(t=t, k='stillout', slot=str(v[0])))
        elif nm == 'STILL_DELETE': ev.append(dict(t=t, k='stillout', slot=str(v[0])))      # (Platz): AdvStillManager.deleteStill -> AdvStill.release + RemoveAt, sofort ohne Ausblenden, Skript wartet nicht
        elif nm == 'VOICE_START':      # (Cue-Sheet, Cue, Flag): AdvCommandExecution.voiceStart; Flag 0 = Skript wartet, bis isPlayVoice false (Stimme zu Ende), sonst kein Warten; Text/Untertitel gibt es dazu nicht
            note_sheet(Path(path).stem, v[0], v[1]); vl_ = CL.get(v[1])
            if lengths and vl_ is None: raise LayoutNichtBelegt("Voice length (ACB cue) not found: %s" % v[1])
            ev.append(dict(t=t, k='voice', cue=v[1], len=vl_ or 0.0))
            if int(v[2]) == 0 and vl_: t += math.ceil(vl_ * UPDATE_FPS - 1e-9) / float(UPDATE_FPS)
        elif nm == 'VOICE_STOP':      # (Cue): AdvCommandExecution.voiceStop, sofort, Skript wartet nicht; kuerzt eine noch laufende Stimme
            for e_ in reversed(ev):
                if e_['k'] == 'voice' and e_['cue'] == v[0]:
                    if t < e_['t'] + e_['len']: e_['cut'] = t - e_['t']
                    break
        elif nm in ('DARK_EFFECT_ON', 'DARK_EFFECT_OFF'):      # (ms, Flag): AdvDarkEffectView, Frames = changeMillisecToFrame; Flag != 0 = Skript wartet nicht
            fr_ = ms2fr(v[0]); on_ = nm.endswith('_ON')
            ev.append(dict(t=t, k='dark', on=on_, frames=fr_, prev=_last_dark(ev, 'dark', t)))      # OFF without ON before: AdvDarkEffectView.playHidingAnimation (0x280d4cc) runs all the same, opacity 1 - k/n from the first update on; before that the value written last, 0 at the start (ctor 0x280d94c)
            if int(v[1]) == 0: t += fr_ / float(UPDATE_FPS)
        elif nm in ('BLACK_FRAME_ON', 'BLACK_FRAME_OFF'):      # (ms, Flag): AdvStageScreen.startShow/HideBlackFrame -> AdvBlackFrameView.playShowing/HidingAnimation (Frames = changeMillisecToFrame, Farbe weiss); Flag != 0 = Skript wartet nicht
            fr_ = ms2fr(v[0]); on_ = nm.endswith('_ON')
            ev.append(dict(t=t, k='bframe', on=on_, frames=fr_, prev=_last_dark(ev, 'bframe', t)))      # OFF without ON before: as for the dark effect (AdvBlackFrameView.playHidingAnimation 0x2809de8, ctor 0x280a4c8)
            if int(v[1]) == 0: t += fr_ / float(UPDATE_FPS)
        elif nm == 'GRAY_SCALE':      # (Ebene, Typ, Staerke, ms, Flag): procCommand_UserInstructionSetGrayScale (libil2cpp 0x238ea30) -> AdvGrayScaleManager.setGrayScale (Typ sofort, Fuellwert linear ueber Frames = changeMillisecToFrame, Frames 0 = sofort); Ebene 3 = alle drei Ebenen
            # Flag 0: das Skript wartet, bis isEndGrayScale (bei Ebene 3 alle drei Ebenen) true ist, Flag != 0: kein Warten
            if int(v[0]) not in (0, 1, 2, 3) or int(v[1]) not in (0, 1) or not math.isfinite(float(v[2])): raise LayoutNichtBelegt('GRAY_SCALE: arguments %s outside the range with evidence (layer 0-3, type 0/1)' % (v,))      # Staerke > 1 ist erlaubt: der Manager laeuft bis zum Wert, AdvBGView/AdvStillView/AdvCharacterView.setGrayScaleParam klemmen die Anzeige auf 0..1
            fr_ = ms2fr(v[3]); ramps_ = {}; wait_ = 0
            for lay_ in ((0, 1, 2) if int(v[0]) == 3 else (int(v[0]),)):
                g_ = gray_c.get(lay_); prev_ = 0.0 if g_ is None else (g_['fill'] if not g_['vals'] else (g_['vals'][min(int(math.floor((t - g_['t']) * UPDATE_FPS + 1e-6)), len(g_['vals'])) - 1] if int(math.floor((t - g_['t']) * UPDATE_FPS + 1e-6)) >= 1 else g_['prev']))
                vals_ = gray_sim(prev_, float(v[2]), fr_)
                gray_c[lay_] = dict(t=t, fill=float(v[2]), vals=vals_, prev=prev_); ramps_[lay_] = dict(prev=prev_, vals=vals_); wait_ = max(wait_, len(vals_))
            ev.append(dict(t=t, k='gray', target=int(v[0]), typ=int(v[1]), fill=float(v[2]), ramps=ramps_))
            if int(v[4]) == 0 and wait_: t += wait_ / float(UPDATE_FPS)
        elif nm == 'SHAKE':      # (Platz, Richtung, Breite, ms, Frequenz, Flag): AdvEventScriptCtrl.procCommand_UserInstructionShake -> AdvShakeControl (Frames = changeMillisecToFrame, Dreieckswelle, s. shake_offsets)
            plc_ = int(v[0]); dir_ = int(v[1]); offs_ = shake_offsets(float(v[2]), ms2fr(v[3]), int(v[4]))
            if plc_ == 0 and dir_ in (0, 1) and t >= shake_end - 1e-9:      # AdvShakeControl.setShake ignoriert einen neuen Aufruf, solange noch geschuettelt wird (Merker +0x18)
                ev.append(dict(t=t, k='shake', place=plc_, dir=dir_, offs=offs_)); shake_end = t + len(offs_) / float(UPDATE_FPS)
                if int(v[5]) == 0: t = shake_end      # Flag 0 = Skript wartet bis AdvShakeControl.isEndShakeCommand (Schuetteln beendet); Flag != 0 = kein Warten
            elif plc_ == 1: ev.append(dict(t=t, k='shake', place=plc_, dir=dir_, offs=offs_))      # Platz 1 = Textfenster (AdvWindow): nicht Teil des Bildes (Text kommt als Untertitel), Skript wartet nie (AdvCommandExecution.isEndShake: Platz != 0 -> sofort fertig)
        elif nm == 'OPEN_EPISODE':      # (ms, Flag): AdvCommandExecution.openEpisode -> AdvUISceneBGManagerTask.reqFadeIn(Frames) = UIFade-Ebene ausblenden (BGKind DispOff, Prioritaet 115). Die Ebene beginnt mit Alpha 0 (AdvUISceneBGView.initialize), Ziel 0: Dauer = max(|Alpha-Aenderung| * Frames, 1) = 1 Frame (AdvUISceneBGView.setDisp 0x2604d90) -> kein sichtbarer Effekt; Flag 0 = Skript wartet bis isEndOpenEpisode (isFadeMove)
            ev.append(dict(t=t, k='op', name=nm, args=v))
            if int(v[1]) == 0: t += 1.0 / UPDATE_FPS
        elif nm == 'CLOSE_EPISODE':      # (ms, Flag): AdvCommandExecution.closeEpisode -> stopVoiceAll + AdvUISceneBGManagerTask.reqFadeOut(Frames) = UIFade-Ebene einblenden (BGKind UIFade, Prioritaet 115, Sprite ui/common/bg/fade_screen = ganz schwarz, 1136x640 auf Bildschirmgroesse); Alpha 0 -> 1 linear ueber Frames (AdvUISceneBGView.setDisp/updateFrame: +1 Frame je Update); Flag 0 = Skript wartet bis isEndCloseEpisode
            for e_ in ev:      # stopVoiceAll: noch laufende Stimmen (VOICE_START ohne Warten) enden hier
                if e_['k'] == 'voice' and t < e_['t'] + e_['len'] and e_.get('cut', 1e9) > t - e_['t']: e_['cut'] = t - e_['t']
            ev.append(dict(t=t, k='op', name=nm, args=v))
            fr_ = ms2fr(v[0])
            if fr_ > 0: ev.append(dict(t=t, k='cover', col=0.0, dir='out', dur=fr_ / float(UPDATE_FPS), wipe=False))
            if int(v[1]) == 0: t += fr_ / float(UPDATE_FPS)
        elif nm in ('CHARA_MOVE', 'CHARA_SLIDE'):      # CHARA_MOVE (Figur, x, y, ms, Flag): absolute Position in Canvas-Einheiten (setMove); CHARA_SLIDE (Figur, Breite, ms, Frequenz, Flag): waagerechtes Zittern (setSlide); Flag 0 = Skript wartet
            cid_ = v[0]
            if cid_ in cpos and cid_ in vis:      # AdvCharacterManager sucht die Figur; nicht vorhanden -> Befehl wirkungslos
                if nm == 'CHARA_MOVE':
                    trk_ = move_sim(cpos[cid_], (float(v[1]), float(v[2])), ms2fr(v[3]))
                    if trk_: cpos[cid_] = trk_[-1]
                else:
                    sl_ = slide_sim(cpos[cid_][0], float(v[1]), ms2fr(v[2]), int(v[3]))
                    trk_ = [(x_, cpos[cid_][1]) for x_ in sl_]
                    if trk_: cpos[cid_] = trk_[-1]
                if trk_:
                    ev.append(dict(t=t, k='cmove', id=cid_, track=trk_))
                    if int(v[4]) == 0 and not (nm == 'CHARA_MOVE' and ms2fr(v[3]) <= 0): t += len(trk_) / float(UPDATE_FPS)      # wartet bis isEndMove/isEndCharaSlide (Animation beendet); ms = 0: Position sofort gesetzt, keine Animation
        elif nm == 'CHARA_ACTION_JUMP':      # (Figur, Hoehe, ms, Flag): AdvAnimationController.setJump/jump; Flag 0 = Skript wartet bis isEndJump (Sprung beendet)
            cid_ = v[0]
            if cid_ in cpos and cid_ in vis and t >= jump_end.get(cid_, -1.0) - 1e-9:      # laeuft noch ein Sprung, wird der neue ignoriert
                trk_ = jump_sim(cpos[cid_][1], float(v[1]), ms2fr(v[2]))
                if trk_:
                    ev.append(dict(t=t, k='cjump', id=cid_, track=trk_)); jump_end[cid_] = t + len(trk_) / float(UPDATE_FPS)
                    if int(v[3]) == 0: t = jump_end[cid_]
        elif nm in ('CAMERA_ZOOM', 'CAMERA_ZOOM_RESET'):      # CAMERA_ZOOM (x, y, Skala als float32-Bits, ms, Flag) / CAMERA_ZOOM_RESET (ms, Flag): AdvZoomControl.setZoom/resetZoom (ZoomSim, auch bei laufendem Zoom/Reset: ignoriert bzw. nebeneinander); Flag 0 = Skript wartet bis zum Ende (Zoom bzw. Reset)
            zs.advance(t)
            if nm == 'CAMERA_ZOOM':
                zs.set_zoom(t, float(v[0]), float(v[1]), struct.unpack('<f', struct.pack('<i', int(v[2])))[0], ms2fr(v[3])); fl_ = v[4]
            else:
                zs.reset(t, ms2fr(v[0])); fl_ = v[1]
            if int(fl_) == 0: t = max(t, zs.wait(nm == 'CAMERA_ZOOM_RESET'))
        elif nm == 'FILE_PRELOAD': ev.append(dict(t=t, k='op', name=nm, args=v))      # laedt nur vor (Ladezeit im Video = 0)
        elif nm in ('BGM_START', 'BGM_STOP', 'SE_START'): ev.append(dict(t=t, k='audio', op=nm, args=v))
        elif nm == 'SE_STOP': ev.append(dict(t=t, k='audio', op=nm, args=v))      # (Name, Ausblendzeit ms): procCommand_UserInstructionSeStop -> AdvCommandExecution.seStop, Rueckgabe sofort 1 = Befehl fertig; die ms sind nur die Ausblendzeit des Tons, das Skript wartet NICHT (libil2cpp 0x238cf70; SE_START/BGM_START/BGM_STOP ebenso)
        elif nm == 'CHARA_DELETE':      # (talkCharaId): AdvCommandExecution.charaDelete -> AdvStageScreen.deleteCharacter (0x25fe348) -> AdvCharacterManager.deleteCharacter (0x251397c): Figur suchen, aus der Liste entfernen, AdvCharacter.release - sofort, ohne Ausblenden; Befehl gibt 1 zurueck (kein Warten)
            if v[0] in pend: raise LayoutNichtBelegt('CHARA_DELETE of a character that is only registered (not shown yet) %s: effect on the registration without evidence - no clip is created' % v[0])
            if v[0] in vis:
                mk_act.discard(v[0]); vis.discard(v[0]); ev.append(dict(t=t, k='hide', id=v[0], anim=0, dur=0.0, dist=0.0, deleted=True))      # deleted: AdvCharacter released (no object left)
        elif nm == 'BRANCH_DISP':      # Watch (Wahl gegeben): Zeitleiste ohne Wartezeit, der Player haelt hier bis zur Wahl; Video (keine Wahl): Menue MENUE_VIDEO_S sichtbar, dann feste Wahl
            du_ = MENUE_VIDEO_S if v[-3] else 0.0
            ev.append(dict(t=t, k='branch', texte=v[-1], wahl=v[-2], dur=du_)); t += du_      # Auswahlmenue (skript_vm: BranchDisp sofort fertig, BRANCH_RESULT wartet auf die Wahl): Zeitleiste der gewaehlten Variante laeuft hier weiter, die Wartezeit kommt vom Spieler
        elif nm == 'EFFECT_ANIMATION_DELETE': pass      # (uniqueId): handler ruft AdvCommandDelegate.DeleteAnimation(uniqueId) und gibt 1 zurueck; die Standard-Aktion ist leer (0x2713004: ret) und set_DeleteAnimation (0x2712d60) wird nirgends aufgerufen -> keine Wirkung, kein Warten
        elif nm in ('CHARA_EFFECT_ANIMATION', 'EFFECT_ANIMATION_COORDINATE'):      # (uniqueId, Effekt, Pose, Platz, Schleife, zOrder, Flag) bzw. COORDINATE (uniqueId, Effekt, Pose, x, y, Schleife, zOrder, Flag): animationPosition = (x, y) statt GetPosition(Platz) (0x238fba0 vs 0x238e060), sonst gleicher Ablauf:
            if nm == 'EFFECT_ANIMATION_COORDINATE': v = [v[0], v[1], v[2], (float(v[3]), float(v[4])), v[5], v[6], v[7] if len(v) > 7 else 0]      # AdvBehaviourCommandDelegate.PlayAnimation startet den Effekt und ruft den Skript-Rueckruf SOFORT danach auf -> das Skript wartet nie auf das Effektende (Flag egal)
            for o_ in eff_open.pop(v[0], []): o_['stop'] = min(o_.get('stop', 1e9), t)      # PlaySpineEffect stoppt zuerst einen laufenden Effekt mit gleicher uniqueId (StopEffectControllerNode)
            if not effekt_bekannt(str(v[1])): ev.append(dict(t=t, k='op', name=nm, args=v))      # name not in the AdvEffectTypeList (two scripts use the display name): PlayEffectAnimation (0x2bbed5c) returns at once when IsPlayableEffectAnimation (0x2bbee84) is false -> nothing is drawn, the script goes on
            else: e_ = dict(t=t, k='effect', args=v, loop=int(v[4]) != 0, uid=v[0]); ev.append(e_); eff_open.setdefault(v[0], []).append(e_)
            if (int(v[6]) if len(v) > 6 else 0) == 0: t += 1.0 / UPDATE_FPS      # procCommand_UserInstructionEffectAnimationPlay (0x238e060): Zustand 0 startet, setzt Zustand 1 und gibt bei Flag (7. Arg) == 0 nicht 'fertig' zurueck; der sofort aufgerufene Rueckruf setzt den Zustand weiter, fertig meldet erst der naechste Aufruf = 1 Update (1 Frame); Flag != 0 = sofort fertig
        elif nm == 'EFFECT_ANIMATION_STOP':      # (uniqueId, Nr, Flag): StopEffectAnimation -> EffectController.Stop (AnimationEffect.Stop: GameObject.SetActive(false)) + RemoveEffectNode, danach sofort Rueckruf (kein Warten)
            # 2. Argument (Nr) wird im Spielcode nicht gelesen: StopAnimationParams.Nr ist in AdvBehaviourEffectAnimationManager.StopEffectAnimation (libil2cpp 0x2bc00a0) unbenutzt, jeder Wert wirkt gleich
            for o_ in eff_open.pop(v[0], []): o_['stop'] = min(o_.get('stop', 1e9), t)
            if (int(v[2]) if len(v) > 2 else 0) == 0: t += 1.0 / UPDATE_FPS      # 0x238e410: gleiche Zustandsmaschine, Flag (3. Arg) == 0 -> 1 Update bis 'fertig'
        elif nm == 'READ_MESSAGE':
            if t - last_end > 0.05 and last_end > 0: t += LINE_PAD      # Fenster zu/auf nach einer Pause
            nm_ = v[0].replace("<name></name>", "the captain")
            if tbp is not None:
                if len(tbp) == 1 and nm_ not in GENERIC: spk_map[nm_] = tbp[0]            # gelernt: dieser Name = diese Figur ('???' steht fuer wechselnde Figuren -> nie lernen)
            else:      # ohne TALK_BRIGHTNESS: der Zustand bleibt (neu erschienene Figur hell, s. DISP_EXECUTION); nur wenn Stimme/Name eindeutig zu einer sichtbaren Figur passt, leuchtet der Sprecher
                cid_ = None if PURE else _fig_by_voice(v[5] if len(v) > 5 else '', vis) or (spk_map.get(nm_) if nm_ not in GENERIC and spk_map.get(nm_) in vis else None)
                if cid_:
                    if nm_ not in GENERIC and nm_ != 'the captain': spk_map[nm_] = cid_
                    ev.append(dict(t=t, k='speaker', ids=[cid_]))
            tbp = None; newfig = []
            text = v[1].replace("<name></name>", "the captain")
            if len(v) > 5 and v[5] and not v[4]: v = list(v[:5]) + ['']      # Cue-Sheet leer: AdvVoiceDataParam.CanPlayedVoice (0x260373c) verlangt Sheet UND Cue ungleich leer, AdvMessage.PlayVoice (0x251ba80) spielt dann nichts -> Text ohne Stimme (4 Stellen: cs_amaterasu_shogatsu_01, cs_poseidon_03 u.a.)
            if len(v) > 5 and v[4] and v[5] and v[4].lower().startswith(v[5].lower() + '_') and re.fullmatch(r'chc_\w+', v[5], re.I) and re.fullmatch(r'\d{4}(?:_\d\d)?', v[4][len(v[5]) + 1:]):
                v = list(v[:4]) + [v[5], v[4]]      # Sheet und Cue im Skript vertauscht (cs_choukaku_01: Sheet 'chc_sildra_0015', Cue 'chc_sildra'): der 'Sheet'-Name ist ein Cue des 'Cue'-Sheets -> getauscht gelesen; fehlt der Cue danach im ACB, bricht die Laenge unten ab
            if len(v) > 5: note_sheet(Path(path).stem, v[4], v[5])
            stumm_ = ''
            if len(v) > 5 and v[5] and CL.fehlt_im_acb(v[5]):      # Cue steht im Skript, aber nicht im ACB (cs_sariel_mizugi_03: Zeile 57 verweist auf ..._0037_01, ACB hat 0001-0036): Beleg STIMME_CUE_FEHLT
                stumm_ = v[5]; v = list(v[:5]) + ['']
            vl = CL.get(v[5]) if len(v) > 5 else None
            dur = (CHAR_FRAMES * len(text) + AUTO_FRAMES) / float(UPDATE_FPS)      # Schreibmaschine + Auto-Wartezeit (AdvMessage.SetDisplayText / readMessageByAuto)
            if lengths and len(v) > 5 and v[5] and vl is None: raise LayoutNichtBelegt("Voice length (ACB cue) not found: %s" % v[5])
            if vl: dur = max(dur, math.ceil(vl * UPDATE_FPS - 1e-9) / float(UPDATE_FPS))      # Befehl endet erst, wenn Text UND Stimme fertig sind (AdvCommandExecution.isEndVoice); Pruefung je Frame
            ev.append(dict(t=t, k='text', spk=v[0].replace("<name></name>", "the captain"), text=text, dur=dur, voice=v[5] if len(v) > 5 else '', **(dict(stumm=stumm_) if stumm_ else {}))); t += dur; last_end = t
        prev = nm
    while zs.active(): zs.step()      # laufende Zoom/Reset-Verlaeufe bis zum Ende berechnen
    if not lengths:      # Pruefungen (Checkliste, Holen) laufen ohne Stimmenlaengen: dieselbe Regel wie oben (Cue nachweislich nicht im ACB -> stumme Zeile), damit sie keine nicht existierende Stimme verlangen
        CL2 = _VoiceLen(Path(path).stem)
        for e in ev:
            if e['k'] == 'text' and e['voice'] and CL2.fehlt_im_acb(e['voice']): e['stumm'] = e['voice']; e['voice'] = ''
    return ev, t

def _u_fertig(t0, dur, t):
    n = int(round(dur * UPDATE_FPS))
    return n <= 0 or int(math.floor((t - t0) * UPDATE_FPS + 1e-6)) >= n

class LayoutNichtBelegt(RuntimeError):
    pass


class FilmLaengeFehlt(LayoutNichtBelegt):
    pass


def _top_still(stills):
    """Oberstes Standbild: hoechste Prioritaet, bei Gleichstand das spaeter angelegte (AdvStillManager.resetSetPriority: aufsteigend sortiert, stabil)."""
    return max(stills.values(), key=lambda x: (x[1], x[2]))[0]


def benoetigte_belege(ev, kg_on):
    """Welche nicht belegten Werte braucht diese Szene? (aus den Skript-Ereignissen)"""
    n = set()
    k_ = {e['k'] for e in ev}
    if 'show' in k_: n |= {'K', 'Y0'}
    if kg_on and any(e['k'] == 'show' and e['pos'] in (6, 8) for e in ev) and any(e.get('cmd') == 'REAL_BATTLE' for e in ev): n.add('KAMPFKARTE_PLATZ')
    for e in ev:
        if e['k'] == 'bg' and e.get('fade'): n.add('BG_UEBERGANG')
        elif e['k'] == 'bg' and not (e['name'] in ('ab_997_black', 'ab_998_white', 'ab_999_clear') or e['name'].startswith('ab_ep_')): pass
        elif e['k'] == 'show' and e['anim'] not in (0, 12, 13): n.add('ANIM_EIN')
        elif e['k'] == 'hide' and e['anim'] not in (0, 2, 8, 9, 11, 15, 16, 17): n.add('ANIM_AUS')
        elif e['k'] == 'cover' and e.get('wipe'): n.add('BLENDE_WIPE')
        elif e['k'] == 'effect': n |= ({'EFFEKT_PREFAB', 'EFF_ABLAUF'} if _kind2(str(e['args'][1])) else ({'EFFEKT_PLATZ', 'EFF_ABLAUF', 'PARTIKEL_SCHNEE' if str(e['args'][1]) == 'ae_yuki_all' else 'PARTIKEL_SHURIKEN'} if str(e['args'][1]) in _SHURIKEN else ({'EFFEKT_PLATZ', 'EFF_ABLAUF', 'PARTIKEL_LINIEN'} if str(e['args'][1]) in _LINIEN else ({'EFFEKT_PLATZ', 'EFF_ABLAUF', 'K', 'MAHOU_FARBE'} if _mahou(str(e['args'][1])) else {'EFFEKT_PLATZ', 'EFF_ABLAUF', 'K'}))))
        elif e['k'] == 'card': n.add('KAPITELKARTE')
        elif e['k'] == 'branch': n.add('AUSWAHL_MENUE')
        elif e['k'] == 'prefab': n.add('EVENT_PREFAB')
        elif e['k'] == 'text': n |= {'TEXTZEIT', 'VOICE_GAP'}
        elif e['k'] == 'czoom': n.add('KAMERA_ZOOM')
        elif e['k'] == 'kg':
            n.add('KOMAGEKI_KARTE')
    return n


_DK = {}
def _last_dark(ev, kind, t):
    """Opacity of the dark effect / black frame written last before a new command at time t (0 = never switched on)."""
    return dark_factor(next((e for e in reversed(ev) if e['k'] == kind), None), t)
def dark_factor(e, t):
    """Deckkraft-Faktor (0..1) der Abdunklung zur Zeit t (AdvDarkEffectView.updateAnimation: linear je Spiel-Frame; Frames 0 = sofort)."""
    if e is None: return 0.0
    fi = int(math.floor((t - e['t']) * UPDATE_FPS + 1e-6)); n = e['frames']
    if n > 0 and fi < 1 and 'prev' in e: return e['prev']      # first update only in the picture after the command
    pr = 1.0 if n <= 0 else min(1.0, max(0, fi) / float(n))
    return pr if e['on'] else (1.0 - pr if pr < 1.0 else 0.0)
def dark_overlay(H, W):
    """Schwarzes Bild dark_effect (Alpha oben..unten, Datei dark_effect.json) auf Bildgroesse gestreckt -> Alpha je Zeile."""
    if not _DK:
        import json as _j
        _DK['a'] = np.asarray(_j.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dark_effect.json'), encoding='utf-8'))['dark_effect_alpha_top_to_bottom'], dtype=np.float32) / 255.0
    a = _DK['a']; v = (np.arange(H, dtype=np.float32) + 0.5) / H * len(a) - 0.5
    return np.interp(v, np.arange(len(a), dtype=np.float32), a)[:, None, None]
def dark_overlay_off(H, W, oy):
    """dark_overlay mit der Buehne um oy Bildpunkte senkrecht verschoben (DarkEffectNode haengt unter AdvMaskView): ausserhalb des verschobenen Bildschirm-Rechtecks Deckkraft 0."""
    if oy == 0.0: return dark_overlay(H, W)
    return dark_overlay_2d(H, 1, 0.0, oy)[:, :1, None]      # gleiche Kantenbehandlung (Flaechenanteil) wie dark_overlay_2d
def dark_overlay_2d(H, W, ox, oy):
    """Abdunklung (H x W Deckkraft) mit der Buehne um (ox, oy) Bildpunkte verschoben: Zeilenverlauf wie dark_overlay_off, ausserhalb des verschobenen
    Bildschirm-Rechtecks 0, an den Kanten Flaechenanteil des Bildpunkts (Spalten und Zeilen)."""
    a = _DK.get('a')
    if a is None: dark_overlay(H, W); a = _DK['a']
    yc = np.arange(H, dtype=np.float32) + 0.5 - oy
    r = np.interp(yc / H * len(a) - 0.5, np.arange(len(a), dtype=np.float32), a).astype(np.float32)
    y = np.arange(H, dtype=np.float32); ry = np.clip(np.minimum(y + 1, oy + H) - np.maximum(y, oy), 0.0, 1.0)
    x = np.arange(W, dtype=np.float32); cx = np.clip(np.minimum(x + 1, ox + W) - np.maximum(x, ox), 0.0, 1.0)
    return (r * ry)[:, None] * cx[None, :]
def _os_env(k, d):
    return os.environ.get(k, d)
_BF = {}
_CM = {}; _CM_DONE = {}; _CM_RATE = {}
class MaskField:
    """Soft edge of one character: k = (1 - mask) x rate. The graphics card calculates it from the small mask picture (raster_gl), the processor uses array(), which is kept while the character stands still."""
    def __init__(self, cm, ox, oy, pxu, H, W): self.kind, self.rate = cm; self.ox, self.oy, self.pxu, self.H, self.W = float(ox), float(oy), float(pxu), H, W

    def texture(self): return cmask_texture(self.kind)

    def array(self):
        k = (self.kind, self.rate, self.ox, self.oy, self.pxu, self.H, self.W); m = _CM_RATE.get(k)
        if m is None:
            m = 1.0 - cmask_field(self.kind, self.ox, self.oy, self.H, self.W, self.pxu)[..., 0]; m *= self.rate
            if len(_CM_RATE) >= 8: _CM_RATE.pop(next(iter(_CM_RATE)), None)
            _CM_RATE[k] = m
        return m


def mask_rate(cm, pp, H, W): return MaskField(cm, pp['cx'] + pp['dx'], H / 2.0 + pp['cy_slot'] + pp['dy'], pp['PXU'], H, W)


def cmask_texture(kind):
    """Alpha of the mask picture (640 x 1136, 0 .. 1)."""
    if not _CM:
        import json as _j
        _CM['d'] = _j.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'chara_mask.json'), encoding='utf-8'))
    d = _CM['d']; tw, th = int(d['breite']), int(d['hoehe'])
    def _un(r):
        o = []
        for i in range(0, len(r), 2): o += [r[i]] * r[i + 1]
        return np.asarray(o, dtype=np.float32) / 255.0
    key = ('t', kind)
    if key not in _CM:
        if kind == 99: _CM[key] = np.stack([_un(d['LRU']['zeilen'][i]) for i in d['LRU']['index']])
        else: _CM[key] = np.tile(_un(d[{0: 'L', 1: 'LR', 2: 'R'}[kind]])[None, :], (th, 1))
    return _CM[key]


def cmask_field(kind, ox, oy, H, W, pxu, rt=(1920.0, 1080.0)):
    """Alpha der Masken-Textur (alpha_L/LR/R/LRU, 1136x640 Texel, Datei chara_mask.json) je Bildpunkt (H,W,1). Das Maskenbild wird im Shader mit den UV des RenderTexture-Bildes der Figur
    (RawImage, Mitte/Anker 0.5, Position 0/0 im View) abgetastet, es wird also auf das ganze RenderTexture-Bild gespannt, nicht in Texelgroesse gelegt. Dieses Bild ist die 1920x1080-RT der
    Figur (Kamera Ortho 5, 108 px/Einheit), gezeigt mit 1,5 Bildpunkten je RT-Punkt (= der Figurenmassstab K aus der Spielcode-Kette, in der Aufnahme bestaetigt): rt = (1920, 1080) in
    Canvas-Einheiten x pxu. [14.12.] Frueher stand hier 1136x640 Einheiten in Texelgroesse (Streifen 1,5 px/Texel) - das war falsch (Aufnahme sc_main1_2: Streifen ca. 2,4-2,5 px/Texel).
    View-Ursprung (ox, oy) in Pixeln = Bildmitte + Platzposition; ausserhalb des Bildes 1 (keine Wirkung). Bilineare Abtastung (Texelmitten)."""
    tex = cmask_texture(kind); th, tw = tex.shape; kx = (kind, ox, oy, H, W, pxu, rt); m = _CM_DONE.get(kx)
    if m is not None: return m
    sx_ = rt[0] * pxu / tw; sy_ = rt[1] * pxu / th      # Bildpunkte je Maskentexel (Maske auf das RT-Bild gespannt)
    xs = (np.arange(W, dtype=np.float32) + 0.5 - (ox - rt[0] * pxu / 2.0)) / sx_      # Texel-Koordinate (Pixelmitte)
    ys = (np.arange(H, dtype=np.float32) + 0.5 - (oy - rt[1] * pxu / 2.0)) / sy_
    inx = (xs >= 0) & (xs <= tw); iny = (ys >= 0) & (ys <= th)
    x0 = np.clip(np.floor(xs - 0.5).astype(np.int64), 0, tw - 1); x1 = np.clip(x0 + 1, 0, tw - 1); fx = np.clip(xs - 0.5 - x0, 0.0, 1.0)
    y0 = np.clip(np.floor(ys - 0.5).astype(np.int64), 0, th - 1); y1 = np.clip(y0 + 1, 0, th - 1); fy = np.clip(ys - 0.5 - y0, 0.0, 1.0)
    fx = fx.astype(np.float32); fy = fy.astype(np.float32); t_ = tex if kind == 99 else tex[:1]; row = t_[:, x0] * (1 - fx) + t_[:, x1] * fx; row[:, ~inx] = 1.0      # first along the rows of the mask (640 rows), then between them
    import raster_soft; l_ = raster_soft.lib()
    if kind != 99: m = np.empty((H, W), np.float32); m[:] = row[0]      # every row of this mask is the same
    elif l_ is None: m = row[y0]; m *= (1 - fy)[:, None]; b_ = row[y1]; b_ *= fy[:, None]; m += b_
    else: g_ = [np.ascontiguousarray(row, np.float32), y0.astype(np.int32), y1.astype(np.int32), fy]; m = np.empty((H, W), np.float32); l_.soft_between(g_[0].ctypes.data, W, H, *(z.ctypes.data for z in g_[1:]), m.ctypes.data)
    m[~iny] = 1.0
    m = m[..., None]; m.flags.writeable = False
    if len(_CM_DONE) >= 8: _CM_DONE.pop(next(iter(_CM_DONE)), None)
    _CM_DONE[kx] = m      # a character that stands still needs the same field in every picture
    return m

def bframe_rows(H, W):
    """Schwarzer Rahmen (Sprite black_frame, Image.Type Sliced, Datei black_frame.json): Deckkraft je Bildzeile (H,1,1) und Farbe. Rahmen = Bildschirmhoehe 720 Canvas-Einheiten
    (AdvBlackFrameView.initialize: setSize(max(Basisbreite, Geraetebreite), GetScreenSize().y = referenceResolution.y 720)), mittig; Sliced: oberer/unterer Rand je 81 Einheiten (Sprite-Rand / (Sprite-PPU / referencePixelsPerUnit 100) = 1),
    Mitte gestreckt; Textur bilinear (Texelmitten)."""
    if not _BF:
        import json as _j
        d = _j.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'black_frame.json'), encoding='utf-8'))
        _BF['d'] = d; _BF['a'] = np.asarray(d['alpha_oben_nach_unten'], dtype=np.float32) / 255.0
    d = _BF['d']; a = _BF['a']; th = float(d['hoehe']); bt = float(d['rand_oben']); bb = float(d['rand_unten']); Hf = BLENDE_REF_H
    PXU = min(W / 1280.0, H / 720.0); y0 = H / 2.0 - Hf / 2.0 * PXU
    yu = ((np.arange(H, dtype=np.float32) + 0.5) - y0) / PXU
    tc = np.where(yu < bt, yu, np.where(yu > Hf - bb, th - (Hf - yu), bt + (yu - bt) / (Hf - bt - bb) * (th - bt - bb)))
    al = np.interp(tc - 0.5, np.arange(a.shape[0], dtype=np.float32), a)
    al = np.where((yu < 0) | (yu > Hf), 0.0, al).astype(np.float32)
    return al[:, None, None], np.asarray(d['rgb'], dtype=np.float32) / 255.0
GRAY_W = np.array([0.3, 0.6, 0.1], dtype=np.float32)       # Luminanz-Gewichte im Shader (GLES3-Code Adventure/AdvUIImageAlphaMaskShader)
GRAY_DARK = 0.04                                            # AdvUIImageAlphaMask.setMaterialGrayScaleType: _GrayscaleDarkness (beide Typen)
GRAY_STRENGTH = {0: 0.05, 1: 0.12}                          # _GrayscaleStrength: Typ 0 GrayScale / 1 Sepia


def gray_sim(cur, tgt, frames):
    """AdvGrayScaleManager.setGrayScale/main (libil2cpp 0x2519320 / 0x251960c, float32): Geschwindigkeit = (Ziel - Ist) / Frames, je Spielframe Ist += Geschwindigkeit;
    Geschwindigkeit > 0: fertig, sobald Ziel <= Ist; sonst fertig, sobald Ziel >= Ist (dann Ist = Ziel). Frames 0: sofort. Rueckgabe: Liste der Fuellwerte je Spielframe (letzter = Ziel)."""
    f32 = np.float32
    if frames <= 0: return []
    cur = f32(cur); tgt = f32(tgt); sp = f32(tgt - cur) / f32(frames); out = []
    for _ in range(100000):
        cur = f32(cur + sp * f32(1.0))
        if sp > 0:
            if tgt <= cur: out.append(float(tgt)); break
        elif not (tgt < cur): out.append(float(tgt)); break
        out.append(float(cur))
    return out

def gray_regular(img, typ, fill):
    """AdvBGView/AdvStillView (Image, Blend SrcAlpha/OneMinusSrcAlpha): Shader-Formel auf undurchsichtiges Bild (RGB 0..1)."""
    if fill <= 0: return img
    S = GRAY_STRENGTH[int(typ)]; L = np.maximum((img[..., :3] * GRAY_W).sum(-1) - GRAY_DARK, 0.0)
    G = np.stack([np.minimum(L + S, 1.0), L, np.maximum(L - S, 0.0)], -1)
    return (G * fill + img[..., :3] * (1.0 - fill)).astype(img.dtype)


def mask_gray(fr, sp, tone, a, k, gray):
    """Character with soft edge and grey/sepia over the picture fr. Fragment program of Adventure/AdvUIImageAlphaMaskRenderTextureShader (resources.assets): first the mask (colour x (opacity - k),
    transparency min(1, 1 - figure x opacity + k)), then the grey from this masked colour with 1 - transparency as its opacity. k = (1 - mask) x rate."""
    c = sp[..., 3:4]; p = sp[..., :3] * tone * c * np.maximum(0.0, a - k); w = np.minimum(1.0, 1.0 - c * a + k)
    return gray_premult(p, 1.0 - w, gray[0], gray[1]) + fr * w


def gray_premult(p, c, typ, fill):
    """AdvCharacterView (RawImage Render-Textur, Blend One/SrcAlpha, Textur-Alpha = Durchlaessigkeit): p = vormultiplizierte Farbe, c = Deckkraft; Ergebnis vormultipliziert."""
    if fill <= 0: return p
    S = GRAY_STRENGTH[int(typ)]; L = np.maximum((p * GRAY_W).sum(-1, keepdims=True) - GRAY_DARK, 0.0)
    G = np.concatenate([np.minimum(L + S * c, 1.0), L, np.maximum(L - S * c, 0.0)], -1)
    return (G * fill + p * (1.0 - fill)).astype(p.dtype)


def behind_stage(name):
    """Colour behind the stage (R, G, B), where the moved stage leaves a strip of the picture free: the background colour of the camera that clears the screen.
    Events: scenes QuestIntroAdv / QuestOutroAdv (level8, level9; loaded alone, LoadSceneMode.Single 0x2672f28), Main Camera, solid colour 49/77/121; the pages UIQuestIntroAdv / UIQuestOutroAdv have no picture.
    Main and sub story: played by the Story Theater (AlbumPlayerPageBehaviour.Setup 0x289957c closes the page background) in the scene MyPage (level7): Main Camera clears only the depth,
    ClearFrameBuffer clears with white. The black camera prefab of the same name is never created (ClearFrameBuffer.Create 0x285c630 has no caller)."""
    if name.startswith('sc_event'): return (49 / 255.0, 77 / 255.0, 121 / 255.0)
    if name.startswith(('sc_main', 'sc_sub')): return (1.0, 1.0, 1.0)
    raise LayoutNichtBelegt('Scene %s: the moved stage leaves a strip of the picture free, the colour behind it has no evidence for this kind of scene - no clip is created' % name)


def switch_after(s):
    """How long a thread that wants to go on waits before it asks the running one for Python's lock (normally 5 ms).
    Windows: never below 1 ms. Python cuts the time to whole milliseconds there (condvar.h: (DWORD)(us/1000)), and 0 means that every waiting thread asks without a pause: on one processor core they took the time from the thread they were waiting for, and the picture stood still for seconds."""
    sys.setswitchinterval(max(s, 0.001) if os.name == 'nt' else s)


def quiet_thread():
    """The calling thread prepares things in advance: it gives way to the drawing (matters with one or two processor cores: a batch of poses is as much work as a whole picture).
    Not on Windows: measured without any gain there, and while another program kept the core busy, a thread with lower priority held Python's lock for up to 1 s without getting on."""
    if os.name != 'nt':
        try: os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
        except Exception: pass  # noqa: BLE001  (then with the same priority as before)


class _Voraus:
    """A job that is calculated in advance by one of a few permanent threads: starting a new one held up the drawing by up to 67 ms."""
    __slots__ = ('job', 'fertig', 'los')
    FAEDEN = 3; queue_ = None; lock_ = threading.Lock()
    def __init__(self, job): self.job = job; self.fertig = threading.Event(); self.los = threading.Lock()
    def start(self):
        c = _Voraus
        if c.queue_ is None:
            with c.lock_:
                if c.queue_ is None:
                    q = queue.SimpleQueue()
                    for _ in range(c.FAEDEN): threading.Thread(target=c._lauf, args=(q,), daemon=True, name='legeclo-ahead').start()
                    c.queue_ = q
        c.queue_.put(self)
    @staticmethod
    def _lauf(q):
        quiet_thread()
        while True:
            v = q.get()
            if v.los.acquire(False):
                try: v.job()
                except Exception as ex: print('Note: calculation in advance failed: %s: %s' % (type(ex).__name__, ex), flush=True)      # noqa: BLE001  (the drawing thread calculates it itself and reports the error)
                finally: v.job = None; v.fertig.set()
            del v      # nothing keeps a finished scene alive
    def join(self, timeout=None): self.fertig.wait(timeout)
    def holen(self):
        """Drawing thread: wait for the result - but a job that has not begun yet is dropped, the caller calculates it at once instead of waiting for the ones before it."""
        if self.los.acquire(False): self.job = None; self.fertig.set()
        else: self.fertig.wait()


FILM_HEAD = 5      # first pictures of a looping film that stay in the memory: time to wind the file back (30 to 50 ms, longer on a slow disk) without holding up the drawing
FILM_LOOP = 240      # a loop of at most so many pictures stays in the memory as a whole while it is running, if there is room (_film_keep): from the second round on nothing is read or enlarged again
def _film_keep(one, n):
    """How many pictures of a looping film with n pictures of `one` bytes stay in the memory: all, or only the beginning. At most a sixth of the free memory, 600 MB (LEGECLO_LOOPS_MB = another limit)."""
    try: room = int(os.environ['LEGECLO_LOOPS_MB'])
    except (KeyError, ValueError):
        import hardware; room = min(600, hardware.free_mb() // 6)
    return n if n <= FILM_LOOP and one * n <= room << 20 else FILM_HEAD
class FilmBild:
    """Film picture in its own size (B G R), which the graphics card enlarges (raster_gl.Compositor.begin_film)."""
    __slots__ = ('im',)
    def __init__(self, im): self.im = im
class Scene:
    def __init__(self, path, bg0='ab_997_black', pruefen=False, wahl=None):
        self.name = Path(path).stem; self.bg0 = bg0; self.wahl = wahl; self.ev, self.total = compile_script(path, wahl=wahl); self.chars = {}; self.cache = {}; self.bgc = {}; self._voraus = {}; self._stapel_ab = {}
        kg = [e for e in self.ev if e['k'] == 'kg']; self.kg = None
        self.battle = any(e.get('cmd') == 'REAL_BATTLE' for e in kg)
        if kg:
            import komageki
            self.kg = komageki.Komageki(sys.modules[__name__], Path(path).stem, kg); self.kg.vorpruefung()
        import evidence, commands
        d_, h_, r_, p_ = parse(path)
        _vm = skript_ablauf(path, wahl if wahl is not None else WAHL.get(self.name))
        self.befehle = sorted({commands.befehlsname(r_[i_][0], OPN) for i_ in (_vm[0] if _vm is not None else range(len(r_)))} | ({'END'} if _vm is not None else set()))      # mit Skript-VM: nur ausgefuehrte Benutzerbefehle (Systembefehle/Werte rechnet skript_vm)
        self.nicht_behandelt, self.stufe, bel_ = commands.pruefe_befehle(self.befehle)      # Befehlsregister: unbekannter/nicht umgesetzter Befehl sperrt die Szene (nie still ueberspringen)
        self.offen = sorted(evidence.offen_liste(benoetigte_belege(self.ev, bool(kg)) | bel_))
        for e_ in self.ev:
            if e_['k'] == 'prefab': event_prefab(e_['name'])      # particles, unknown materials, ... stop here already
        for e_ in self.ev:      # Effekt-Art/-Ebene aus AdvEffectTypeList: nicht umgesetzte Arten sperren die Szene schon bei der Pruefung
            if e_['k'] != 'effect': continue
            nm_ = str(e_['args'][1]); ty_ = effekt_typ(nm_)
            effekt_pruefen(nm_, ty_)
        if pruefen:
            if self.nicht_behandelt and not evidence.NAEHERUNG:
                raise evidence.NichtBelegt('Command(s) not implemented: ' + ', '.join(self.nicht_behandelt))
            evidence.braucht(*self.offen)        # Regel: ohne Datenbeleg kein Clip (LEGECLO_APPROXIMATE=1 nur zum Annaehern)
    def vorwaermen(self, faeden=6):
        """Echtzeit (Watch): was beim ersten Auftreten Zeit kostet, vorab laden - Figuren-Texturen, Hintergruende (auch ganz, fuer Versatz/Uebergaenge), Standbilder.
        Dieselben Lade-Funktionen wie beim Zeichnen, nur frueher; Fehler werden hier nicht gemeldet (sie kommen beim Zeichnen wie bisher)."""
        from concurrent.futures import ThreadPoolExecutor
        jobs = []
        for e in self.ev:
            if e['k'] == 'show': jobs.append((self.char, e.get('model', e.get('id'))))
            elif e['k'] == 'bg' and e.get('name'): jobs += [(self.bg, e['name']), (self.bg_full, e['name'])] + ([(lambda n_: self._bg_off8(n_, (0.5, 0.5)), e['name'])] if any(x['k'] in ('shake', 'czoom') for x in self.ev) else [])
            elif e['k'] == 'still' and e.get('name'): jobs.append((self.still8, e['name']))
            elif e['k'] == 'prefab': jobs.append((lambda n_: event_prefab(n_).base8(P['W'], P['H']), e['name']))
            elif e['k'] == 'effect' and len(e['args']) > 1:
                try:
                    if effekt_typ(str(e['args'][1]))['kind'] == 0: jobs.append((self._effekt_laden, effekt_skelett(str(e['args'][1]))))
                except Exception: pass  # noqa: BLE001
        jobs = list(dict.fromkeys(jobs))
        def _eins(j):
            try: j[0](j[1])
            except Exception: pass  # noqa: BLE001
        with ThreadPoolExecutor(max_workers=faeden) as ex_: list(ex_.map(_eins, jobs))
        import sys as _sys
        if getattr(self, '_vorausladen', False):
            switch_after(0.0005)      # real time: threads that prepare poses give way to the drawing thread 10 times faster than usual
            for k in range(6): self.vorausschauen(k * 0.1)      # the first half second
            for th_ in list(self._voraus.values()): th_.join(5.0)
        if self.kg is not None:
            try: self.kg.prepare(self.total)
            except Exception: pass  # noqa: BLE001  (reported while drawing, as before)
        for e in self.ev:      # snow and sand are already falling when they begin: calculate that now
            if e['k'] == 'effect' and len(e['args']) > 3 and effekt_typ(str(e['args'][1])).get('kind') == 1:
                try: a_ = self._stage_dots(e, e['t'], P['W'], P['H']); a_[0].prepare(a_[2])
                except Exception: pass  # noqa: BLE001
        self._weather_start()
        for e in self.ev:      # open the film files now, not when the film starts
            if e['k'] == 'movie': _eins((self._mv_meta, e))
        return len(jobs)
    def _weather_start(self):
        """Weather of a battle card as it is at the start of the scene."""
        try:
            w_ = self.kg._weather(P['W'], P['H']) if self.kg is not None else None
            for y in (w_.sys if w_ else ()): y.at(0.0, w_.seed)
        except Exception: pass  # noqa: BLE001
    def _kam_zeiten(self):
        """Times at which frame8 would compare the camera zoom of the graphics card with the processor (the first zoom, then every clearly different one, at most 4). Tried before the scene, none is left for the
        playback: one trial draws a whole picture the slow way (100 to 270 ms)."""
        cz = [e for e in self.ev if e['k'] == 'czoom']; zk = []; out = []
        for n, e in enumerate(cz):
            end = cz[n + 1]['t'] if n + 1 < len(cz) else self.total
            for i, (x, y, z) in enumerate(e['track']):
                t = e['t'] + (i + 1) / 60.0
                if len(zk) >= 4 or t >= end: break
                if (abs(z - 1.0) > 1e-6 or x or y) and all(abs(z - q) > 0.05 for q in zk): zk.append(z); out.append(t + 1e-4)
        return out
    def gpu_vorwaermen(self):
        """Echtzeit: geladene Figuren- und Effekt-Texturen schon auf die Grafikkarte legen (im Zeichenfaden aufrufen; dieselben Texturen wie beim ersten Zeichnen)."""
        if getattr(self, '_mvex', None) is None and any(e['k'] == 'movie' for e in self.ev):
            self._film_thread()
            try:      # all film files open, the beginning of the first film read
                l_ = [self._mv_meta(e) for e in self.ev if e['k'] == 'movie']
                if l_[0]['cap'] and l_[0]['n'] > 0:
                    w_, h_ = (int(l_[0]['cap'].get(q)) for q in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT)); card_ = self._film_card(w_, h_)
                    self._film_note = 'films: %dx%d, %g pictures per second, enlarged by the %s' % (w_, h_, l_[0]['fps'], 'graphics card' if card_ else 'processor')
                    if card_: raster_gl.get_comp(P['W'], P['H']).begin_film(np.zeros((h_, w_, 3), np.uint8))      # program and textures now, not with the first film picture
                    self._mvex.submit(self._film_head, l_[0], 0)
            except Exception: pass  # noqa: BLE001  (reported when the film is drawn, as before)
        try:
            import raster_gl as RG
            RG._init()
            for c in list(self.chars.values()):
                if isinstance(c, dict):
                    for k_ in ('tex_img', 'tex'):
                        if isinstance(c.get(k_), np.ndarray): RG._texture(c[k_])
            cp_ = RG.get_comp(P['W'], P['H']); cp_.vorwaermen()      # alle Zeichenprogramme einmal (Treiber uebersetzt sie sonst beim ersten Gebrauch, z. B. Grau/Maske mitten in der Szene)
            for n_ in dict.fromkeys([self.bg0] + [e['name'] for e in self.ev if e['k'] == 'bg' and e.get('name')]):      # backgrounds and stills too, each on its own: a missing one is reported when it is drawn, as before
                try: cp_.keep_bg(n_, self.bg(n_))
                except Exception: pass  # noqa: BLE001
            for n_ in dict.fromkeys(e['name'] for e in self.ev if e['k'] == 'still' and e.get('name')):
                try:
                    im_ = self.still8(n_)
                    if im_ is not None: cp_.keep_u8('still:' + n_, im_)
                except Exception: pass  # noqa: BLE001
        except Exception: pass  # noqa: BLE001
        seen_ = set(); dt_ = 1.0 / max(1.0, float(P['SPR_FPS'])); probe_ = []      # Probebilder: je Spine-Effekt zu seinem Beginn und je erstmals auftretender Figur/Pose-Variante (Modell, Kleidung, Animation) - alles, was beim ersten Zeichnen einmalig anfaellt (Puffer, Texturen), ist dann erledigt
        for e in self.ev:
            te_ = e['t'] + dt_
            if e['k'] == 'prefab': probe_.append(te_); continue
            if e['k'] == 'effect' and len(e['args']) > 1 and ('eff', str(e['args'][1])) not in seen_:
                seen_.add(('eff', str(e['args'][1]))); probe_.append(te_); continue
            try:
                st_ = self.state(te_); neu_ = False
                for cid_, s_ in list(st_['ch'].items()):
                    mid_ = s_.get('model', cid_); att_ = st_['att'].get(cid_, 0)
                    try: an_ = self.anim_name(mid_, s_['expr'], s_.get('fpat', 0))
                    except Exception: an_ = None  # noqa: BLE001
                    if (mid_, att_, an_) not in seen_: seen_.add((mid_, att_, an_)); neu_ = True
                if neu_: probe_.append(te_)
            except Exception: pass  # noqa: BLE001
        probe_ = self._kam_zeiten() + probe_      # camera zoom: trial against the CPU picture now, not during playback
        self._probe_t = list(probe_)
        self._probe_n = len(probe_); t_p0 = time.perf_counter()
        for te_ in probe_[:200]:
            try: Scene.frame8(self, te_)
            except Exception: pass  # noqa: BLE001
        self._weather_start()      # the sample pictures have moved it on
        self._probe_s = time.perf_counter() - t_p0; self._ruhe = (None, None)
    def char(self, i):
        if i not in self.chars:
            c = find_char(i)
            if c: c['tex_img'] = cv2.cvtColor(_imread(c['tex'], cv2.IMREAD_UNCHANGED), cv2.COLOR_BGRA2RGBA); c['names'] = anim_names(c['dir'], c['stem']); c['pat'] = face_gruppen(c['names'])
            self.chars[i] = c
        return self.chars[i]
    def bg(self, name):
        if name not in self.bgc:
            W, H = P['W'], P['H']
            if name in ('ab_997_black', 'ab_999_clear'): fr = np.zeros((H, W, 3), np.float32)
            elif name == 'ab_998_white': fr = np.ones((H, W, 3), np.float32)
            else:
                dd = next(iter(sorted((ROOT / "Bild/adv/back").glob(name + "*"))), None)
                im = cv2.cvtColor(_imread(str(dd / (dd.name + ".png"))), cv2.COLOR_BGR2RGB)
                if name.startswith('ab_ep_'):
                    self.bgc[name] = cv2.resize(im, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255; return self.bgc[name]
                sw, sh = int(round(P['BGW'] * P['BGZ'])), int(round(P['BGH'] * P['BGZ'])); im = cv2.resize(im, (sw, sh), interpolation=cv2.INTER_AREA)
                x0, y0 = (sw - W) // 2, (sh - H) // 2; fr = im[y0:y0 + H, x0:x0 + W].astype(np.float32) / 255
            self.bgc[name] = fr
        return self.bgc[name]
    def bg_full(self, name):
        """Ganzes Hintergrundbild (AdvBGView-Wurzel 1500x845 Einheiten = sw x sh px; m_Image liegt auf der Wurzel), unbeschnitten."""
        k = ('full', name)
        if k not in self.bgc:
            sw, sh = int(round(P['BGW'] * P['BGZ'])), int(round(P['BGH'] * P['BGZ']))
            if name in ('ab_997_black',): im = np.zeros((sh, sw, 3), np.float32)
            elif name == 'ab_998_white': im = np.ones((sh, sw, 3), np.float32)
            else:
                dd = next(iter(sorted((ROOT / "Bild/adv/back").glob(name + "*"))), None)
                im = cv2.resize(cv2.cvtColor(_imread(str(dd / (dd.name + ".png"))), cv2.COLOR_BGR2RGB), (sw, sh), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
            self.bgc[k] = im
        return self.bgc[k]
    def bg_trans(self, old, new, typ, p):
        """Hintergrundwechsel Typ 4-9 (AdvBGAnimationController.ReplaceTransition*): alles linear ueber dieselben Frames (Anteil p). Image-Fuellung auf der Wurzel (setMaskFillParam = Image.fillMethod/fillOrigin), Verschiebung der Wurzel um getSize (1500 x 845 Einheiten).
        4 WipeH: neu Links-Fuellung 0->1, alt Rechts-Fuellung 1->0; 5 WipeV: neu Oben 0->1, alt Unten 1->0; 6 SlideInH: neu startet um eine Breite links, Links-Fuellung 0->1; 7 SlideInV: neu startet eine Hoehe oben, Unten-Fuellung 0->1;
        8 SlideOutH: alt (oben) fliegt eine Breite nach rechts, Links-Fuellung 1->0; 9 SlideOutV: alt fliegt eine Hoehe nach unten, Oben-Fuellung 1->0."""
        W, H = P['W'], P['H']; o_, n_ = self.bg_full(old), self.bg_full(new); sh, sw = o_.shape[:2]; x0, y0 = (sw - W) // 2, (sh - H) // 2
        def put(dst, src, dx, dy, c0, c1, r0, r1):      # Quelle (Spalten c0:c1, Zeilen r0:r1) um (dx,dy) verschoben in dst kopieren, am Bildrand beschnitten
            a, b = max(0, c0 + dx), min(sw, c1 + dx); u, v = max(0, r0 + dy), min(sh, r1 + dy)
            if a < b and u < v: dst[u:v, a:b] = src[u - dy:v - dy, a - dx:b - dx]
        if typ == 4: out = o_.copy(); put(out, n_, 0, 0, 0, int(round(p * sw)), 0, sh)
        elif typ == 5: out = o_.copy(); put(out, n_, 0, 0, 0, sw, 0, int(round(p * sh)))
        elif typ == 6: out = o_.copy(); put(out, n_, -int(round(sw * (1 - p))), 0, 0, int(round(p * sw)), 0, sh)
        elif typ == 7: n = int(round(p * sh)); out = o_.copy(); put(out, n_, 0, -int(round(sh * (1 - p))), 0, sw, sh - n, sh)
        elif typ == 8: out = n_.copy(); put(out, o_, int(round(p * sw)), 0, 0, int(round((1 - p) * sw)), 0, sh)
        elif typ == 9: out = n_.copy(); put(out, o_, 0, int(round(p * sh)), 0, sw, 0, int(round((1 - p) * sh)))
        else: raise LayoutNichtBelegt('Background transition type %d without evidence' % typ)
        return out[y0:y0 + H, x0:x0 + W]
    def menue_bild(self, e):
        """Auswahlmenue (vormultipliziertes RGBA, gemerkt je Texte/Groesse)."""
        k = (tuple(e['texte']), P['W'], P['H']); c = self.__dict__.setdefault('_menue_c', {})
        if k not in c:
            import choice_menu_image as AB
            c[k] = np.ascontiguousarray(AB.bild(list(e['texte']), P['W'], P['H']), np.float32)
            if AB.fehlende_zeichen(): print('Note choice menu: characters without a glyph in the game font left out: %s' % ' '.join('U+%04X' % ord(x) for x in AB.fehlende_zeichen()), flush=True)
        return c[k]
    def card_frame(self, e, an):
        import chapter_card as CC
        if getattr(self, '_card', None) is None:
            self._card = CC.Card(_card_dir(), P['W'], P['H']); self._card.text_pos = CC.DEFAULT_TEXT_POS; self._card_last = (None, None)
        key = round(an * 600)
        if self._card_last[0] != key:
            ch, ti = CC.chapter_texts(e['chapter'])
            self._card_last = (key, self._card.frame_pm(an, ch, ti or "").copy())
        return self._card_last[1]
    def state(self, t):
        """Zustand zur Zeit t: Hintergrund, Figuren (expr,pos,z,alpha,dx,dy,dim), Text, Fenster"""
        bgx = None; bg = self.bg0; ch = {}; spk = None; text = None; win = False; cover = None; ov = None; stills = {}; stills_seq = []; mv = None; att = {}; gray = {}; dark = None; bf = None; cm = {}; prefab = None
        for e in self.ev:
            if e['t'] > t: break
            k = e['k']
            if k == 'bg':
                bgx = (bg, (t - e['t']) / e['fade'], e.get('trans', 1)) if e.get('fade') and t - e['t'] < e['fade'] else None      # Typ 1 (FadeIn): neuer BG blendet linear von Alpha 0 auf 1 ueber den alten (AdvBGAnimationController.ReplaceTransitionFadeIn -> AdvColorController, Anteil = verstrichene Frames / Frames)
                bg = e['name']
            elif k == 'cmask': cm[e['id']] = (e['kind'], e['rate'])
            elif k == 'show':
                cm.pop(e['id'], None); pv_ = ch.get(e['id']); ao_ = 0.0      # Animationsuhr: neue Figur startet bei 0; eine schon sichtbare Figur (erneutes CHARA_DISP_REGISTRATION) spielt die neue Animation auf der bisherigen Animationszeit weiter
                if pv_ and pv_['hide'] is None and pv_.get('model') == e.get('model', e['id']): ao_ = self.anim_weiter(pv_, e['t'])      # AnimationAvatar.PlayAnimation(Muster, Ausdruck) 0x2692fb8: Zeit = TrackEntry.AnimationTime der laufenden Animation; nach SetAnimation(Loop, mixDuration 0) wird trackTime der neuen += diese Zeit (libil2cpp 0x2693048 / 0x2693134, TrackEntry.trackTime = 0x88)
                ch[e['id']] = dict(expr=e['expr'], model=e.get('model', e['id']), fpat=e.get('fpat', 0), pos=e['pos'], z=e['z'], t0=e['t'], anim=e['anim'], dur=e['dur'], hide=None, x=e.get('x', 0.0), a0=e['t'], ao=ao_)
                if pv_ and not (pv_['hide'] or {}).get('deleted') and pv_.get('model') == ch[e['id']]['model'] and not (0 < int(e['expr']) <= 13) and self._muster_weg(ch[e['id']]['model']):
                    # 16.12.: undefined FaceType on the pattern path: AnimationAvatar.GetAnimationNameByFacePatternAndType 0x26931c8 (Enum.IsDefined(FaceType) false -> LogError, returns the
                    # 'not found' value) and PlayAnimation(facePattern, faceType, ..) 0x2692fb8 (name == that value -> LogError, return: no SetAnimation, no SetDecorationPattern) ->
                    # the running animation (name and clock) stays; position/slot/fade of the re-registration still apply. Also after CHARA_OUT: AdvCharacterManager.dispCharacter 0x2512838 finds
                    # the same AdvCharacter in the other list (characterOut/isEndCharaOut only fade + reconnectCharacterToAnotherList 0x2512d84, no release), so its animation kept running.
                    # A new character (or one released by CHARA_DELETE) with an undefined face stays a blocker.
                    ch[e['id']].update(expr=pv_['expr'], fpat=pv_.get('fpat', 0), a0=pv_['a0'], ao=pv_['ao'])
            elif k == 'hide' and e['id'] in ch: ch[e['id']]['hide'] = e
            elif k == 'attach': att[e['id']] = e['pat']
            elif k == 'dark': dark = e
            elif k == 'bframe': bf = e
            elif k == 'gray':
                for lay_ in ((0, 1, 2) if e['target'] == 3 else (e['target'],)):      # AdvGrayScaleManager: Typ sofort, Fuellwert je Ebene linear zum Ziel (gray_sim), bleibt bis zum naechsten Befehl
                    rp_ = e['ramps'][lay_]['vals']; fi_ = int(math.floor((t - e['t']) * UPDATE_FPS + 1e-6))
                    gv_ = e['fill'] if not rp_ else (rp_[min(fi_, len(rp_)) - 1] if fi_ >= 1 else e['ramps'][lay_]['prev'])
                    gray[lay_] = (e['typ'], min(1.0, max(0.0, gv_)))      # Anzeige klemmt auf 0..1 (setGrayScaleParam, libil2cpp 0x2809374/0x280c3f0/0x2815ba8)
            elif k == 'speaker': spk = e['ids']
            elif k == 'text': text = e if t < e['t'] + e['dur'] else text
            elif k == 'win': win = e['on']
            elif k == 'cover': cover = e
            elif k == 'prefab': prefab = e
            elif k == 'prefab_stop': prefab = None
            elif k == 'movie': mv = e; ov = ('movie', e)
            elif k == 'movie_stop':
                mv = None
                if ov and ov[0] == 'movie': ov = ('still', _top_still(stills)) if stills else None
            elif k == 'still':
                seq_ = stills[e['slot']][2] if e['slot'] in stills else len(stills_seq); stills_seq.append(e['slot'])
                stills[e['slot']] = (e['name'], e.get('prio', 0), seq_); ov = ('still', _top_still(stills))
            elif k == 'stillout':
                stills.pop(e['slot'], None)
                if ov and ov[0] == 'still': ov = ('still', _top_still(stills)) if stills else (('movie', mv) if mv else None)
        return dict(bg=bg, bgx=bgx, ch=ch, spk=spk, text=text, win=win, cover=cover, ov=ov, att=att, gray=gray, dark=dark, bf=bf, cmask=cm, prefab=prefab)
    @staticmethod
    def _cover(im):
        W, H = P['W'], P['H']; k = max(W / im.shape[1], H / im.shape[0])
        sw, sh = int(round(im.shape[1] * k)), int(round(im.shape[0] * k)); im = cv2.resize(im, (sw, sh), interpolation=cv2.INTER_AREA)
        x0, y0 = (sw - W) // 2, (sh - H) // 2
        return cv2.cvtColor(im[y0:y0 + H, x0:x0 + W], cv2.COLOR_BGR2RGB).astype(np.float32) / 255
    @staticmethod
    def _cover8(im, four=False):
        """wie _cover, aber 8-Bit-RGB (fuer den GPU-Weg: keine Float-Umrechnung des Vollbilds); four: R G B 255, what the drawing by the processor needs (one conversion instead of two)"""
        W, H = P['W'], P['H']; k = max(W / im.shape[1], H / im.shape[0])
        sw, sh = int(round(im.shape[1] * k)), int(round(im.shape[0] * k)); im = cv2.resize(im, (sw, sh), interpolation=cv2.INTER_AREA)
        x0, y0 = (sw - W) // 2, (sh - H) // 2
        return np.ascontiguousarray(cv2.cvtColor(im[y0:y0 + H, x0:x0 + W], cv2.COLOR_BGR2RGBA if four else cv2.COLOR_BGR2RGB))
    def still8(self, name):
        key = 'u8:' + name
        if key not in self.bgc:
            d = ROOT / 'Bild/adv/still' / name
            f = next(iter(sorted(d.glob('*.png'))), None) if d.exists() else None
            self.bgc[key] = self._cover8(_imread(str(f))) if f else None
        return self.bgc[key]
    def still(self, name):
        if name not in self.bgc:
            d = ROOT / 'Bild/adv/still' / name
            f = next(iter(sorted(d.glob('*.png'))), None) if d.exists() else None
            self.bgc[name] = self._cover(_imread(str(f))) if f else None
        return self.bgc[name]
    def movie_path(self, name):
        if os.environ.get('LEGECLO_MOVIE_RAW', '1') != '0':      # Rohquelle (USM) statt der verlustbehafteten mp4-Umwandlung, siehe film_roh
            pr = film_roh(name)
            if pr: return pr
        pv = ROOT / 'Video/adv/movie_voll' / (name + '.mp4')
        if pv.exists(): return pv
        for base in (ROOT / 'Video', ROOT):
            p = next(iter(base.rglob(name + '.mp4')), None) if base.exists() else None
            if p: return p
        return None
    def _mv_lesen(self, m, idx):
        """Bild idx der Film-Datei lesen (immer vom Anfang gezaehlt; Suchen nach Bildnummer ist bei unregelmaessigen Zeitstempeln der mp4 nicht bildgenau). Aendert pos/raw - nur ein Aufrufer gleichzeitig."""
        if idx == m['pos'] and m['raw'] is not None: return
        if idx < m['pos']:      # forwards it only goes on from here, that is never more work than from the beginning
            m['cap'].set(cv2.CAP_PROP_POS_FRAMES, 0); m['pos'] = -1
        while m['pos'] < idx - 1: m['cap'].grab(); m['pos'] += 1
        ok, im = m['cap'].read(); m['pos'] = idx
        if ok: m['raw'] = im; m['last'] = None; m['last8'] = None
    def _mv_job(self, m, idx):
        with m['lock']:      # the film thread may be reading the beginning of this film while the viewer jumps to it
            self._mv_lesen(m, idx)
            if m['raw'] is None: return None
            if m['last8'] is None: m['last8'] = FilmBild(m['raw']) if self._film_card(*m['raw'].shape[1::-1]) else self._cover8(m['raw'], raster_gl is not None and raster_gl.soft is not None)
            return m['last8']
    def _film_card(self, w, h):
        """True: the graphics card enlarges film pictures of this size itself; larger ones are made smaller by the processor as before."""
        return raster_gl is not None and _gl_ok[0] and raster_gl.soft is None and hasattr(raster_gl, 'Compositor') and hasattr(raster_gl.Compositor, 'begin_film') and w <= P['W'] and h <= P['H'] and _os_env('LEGECLO_FILM_CARD', '1') != '0'
    def _film_thread(self):
        """The thread that reads the next film picture in advance. Made before the scene begins (gpu_vorwaermen): starting it with the first film held the picture up for 30 ms."""
        from concurrent.futures import ThreadPoolExecutor
        self._mvex = ThreadPoolExecutor(max_workers=1); self._mvex.submit(int)
        switch_after(0.0001)      # Hauptlauf haelt in den OpenGL-Aufrufen die GIL; der Decoder-Thread soll sie nach jedem cv2-Aufruf sofort zurueckbekommen (Standard 5 ms -> kein Ueberlappen)
    def _film_head(self, m, idx):
        """Film thread: all pictures of the beginning that are still missing, not only the next one: the drawing may skip some. Returns picture idx."""
        if not m['cap'] or m['n'] <= 0: return None
        for i in range(min(FILM_HEAD, m['ng'])):
            if i not in m['head']:
                r = self._mv_job(m, i)
                if r is None: break
                m['head'][i] = r
        return m['head'].get(idx)
    def _film_nr(self, mv, t):
        """Number of the film picture shown at time t (None = no film)."""
        m = self._mv_meta(mv)
        if not m['cap'] or m['n'] <= 0: return None
        idx = int(math.floor(max(0.0, t - mv['t']) * m['fps'] + 1e-6))      # Bildrate aus der Spieldatei; +1e-6: (k/60)*60 ergab oft 0,99999 -> ein Bild zu frueh
        return idx % m['ng'] if mv.get('loop', 1) else min(idx, m['ng'] - 1)      # Film = die ersten ng Bilder der mp4
    def movie_frame(self, mv, t, u8=False):
        """Filmbild zur Zeit t (Schleife bei loop=1, sonst letztes Bild halten); sequentiell dekodiert (schnell). u8=True: 8-Bit-RGB statt Float (GPU-Weg); dabei wird das naechste Bild schon im Hintergrund gelesen und umgerechnet (Decoder-Thread)"""
        m = self._mv_meta(mv)
        if not m['cap'] or m['n'] <= 0: return None
        idx = self._film_nr(mv, t); loop = mv.get('loop', 1)
        if u8:
            if m['c8'] is not None and m['c8'][0] == idx: return m['c8'][1]      # dasselbe Bild nochmal (Film langsamer als die Ausgabe): ohne den Decoder anzufassen
            if getattr(self, '_mv_now', None) is not m:      # another film: only the running one keeps pictures
                if getattr(self, '_mv_now', None) is not None: self._mv_now['head'].clear()
                self._mv_now = m; after = [e for e in self.ev if e['k'] == 'movie' and e['t'] > mv['t'] and e['name'] != mv['name']][:1]      # the film after this one: its beginning is read as soon as this one runs
                try: self._mv_next = self._mv_meta(after[0]) if after else None
                except Exception: self._mv_next = None      # noqa: BLE001  (reported when that film begins)
            pf = m['pf']; r = m['head'].get(idx)
            if r is not None: pass      # a loop begins anew: the thread winds the file back meanwhile
            elif pf is not None and pf[0] == idx: r = pf[1].result()      # im Hintergrund schon fertig
            else:
                if pf is not None: pf[1].result()      # Decoder frei machen
                r = m['head'].get(idx)
                if r is None: r = self._mv_job(m, idx)
            if r is None: m['pf'] = None; return None
            m['c8'] = (idx, r)
            if m['keep'] is None: m['keep'] = _film_keep(r.im.nbytes if isinstance(r, FilmBild) else r.nbytes, m['ng'])
            if loop and idx < m['keep']: m['head'].setdefault(idx, r)
            nx = (idx + 1) % m['ng'] if loop else min(idx + 1, m['ng'] - 1)
            while nx in m['head'] and nx != idx: nx = (nx + 1) % m['ng'] if loop else min(nx + 1, m['ng'] - 1) if nx < m['ng'] - 1 else idx      # the next one that has to be read
            if nx != idx and (m['pf'] is None or m['pf'][0] != nx):
                if getattr(self, '_mvex', None) is None: self._film_thread()
                m['pf'] = (nx, self._mvex.submit(self._film_head if loop and nx < FILM_HEAD else self._mv_job, m, nx))
            nm = getattr(self, '_mv_next', None)
            if nm is not None and getattr(self, '_mvex', None) is not None: self._mv_next = None; self._mvex.submit(self._film_head, nm, 0)
            return r
        if m['pf'] is not None: m['pf'][1].result(); m['pf'] = None      # Decoder erst frei, dann CPU-Weg
        with m['lock']:
            self._mv_lesen(m, idx)
            if m['raw'] is None: return None
            if m['last'] is None: m['last'] = self._cover(m['raw'])
            return m['last']
    def hidden_slots(self, cid, pat):
        """Slots, die das Spiel fuer das Dekorationsmuster `pat` ausblendet (FacialExpressionDataAsset: enabled=0 oder leerer Attachment-Name)."""
        key = ('hid', cid, pat)
        if key in self.chars: return self.chars[key]
        out = None
        f = next((q for q in (U / 'Spine_Test/Deko' / f"{cid:09d}.asset", _res() / 'characters' / f"{cid:09d}" / 'avatar/standing/facialexpressiondataasset.asset') if q.exists()), None)      # 17.12.: the resource folder in use (was fixed to <root>/com.dmm.johren.ntk.legeclo)
        if f:
            try:
                import UnityPy
                for o in UnityPy.load(str(f)).objects:
                    if o.type.name == 'MonoBehaviour':
                        for di in o.read_typetree()['data']['decorationInfoList']:
                            if di['decorationPatternType'] == pat:
                                out = [x['slotName'] for x in di['slotInfoArray'] if (not x['enabled'] or not x['activeAttachmentName']) and not x['slotName'].startswith('face_')]    # Gesichts-Slots steuert die Animation selb
                                self.chars[('show', cid, pat)] = [x['slotName'] + '=' + x['activeAttachmentName'] for x in di['slotInfoArray'] if x['enabled'] and x['activeAttachmentName'] and not x['slotName'].startswith('face_')]    # Muster setzt das Attachment des Slots (Pose-Skript laesst animationsgesteuerte Slots aus)st
            except Exception as ex: print('FacialExpressionDataAsset not readable:', f.name, ex, flush=True)
        if out is None:
            print('Note: no decoration data for', cid, '- equipment slots (AT_*) stay hidden (assumption)', flush=True)
            out = ['AT_*']
        self.chars[key] = out
        return out
    def shown_attachments(self, cid, pat):
        self.hidden_slots(cid, pat)
        return self.chars.get(('show', cid, pat), [])
    def _film_deckt(self, st, t, W, H, fast=False):
        """16.12.: True if a film is playing and nothing that the engine draws over the film is visible (no character, no Kampfkarte, every active effect a finished
        one-shot Spine effect). Evidence: the film is drawn under MoviePlayNode, a sibling AFTER MaskViewRoot and AnimationEffectNode in ButtonZoomContent (AdventureMainView prefab),
        and is not in the AdvZoomControl list (MaskViewRoot + AnimationEffectNode + AdvFadeRoot) nor the SHAKE target (MaskViewRoot): with nothing else visible the picture is the
        plain, unzoomed and unshaken film frame (the fade root above it is still zoomed). Used by frame/frame8 and engine_blocker_scan (one rule)."""
        ov = st['ov']
        if not ov or ov[0] == 'still': return False
        if self.kg is not None and self.kg.active(t): return False
        for cid in st['ch']:
            if self._char_params(st, cid, t, False, W, H) is not None: return False
        for e in self.ev:
            if e['k'] != 'effect' or len(e['args']) <= 3 or t < e['t'] or t >= e.get('stop', 1e9): continue
            nm_ = str(e['args'][1]); typ_ = effekt_typ(nm_)
            if typ_['kind'] != 0 or e['loop'] or isinstance(e['args'][3], tuple): return False
            if t - e['t'] < eff_dur(effekt_skelett(nm_)): return False
        return self._film_da(ov[1]) if fast else self.movie_frame(ov[1], t) is not None      # fast (pre-check): same answer without decoding a picture
    def _film_da(self, mv):
        """17.12.: cheap form of 'movie_frame(mv, t) is not None' for the pre-check (engine_blocker_scan): the film file opens and has frames - movie_frame returns
        None only without a file or with 0 frames (its setup also refuses an mp4 shorter than the game's frame count, FilmLaengeFehlt). Decoding every checked
        frame (16.12. version) took minutes for scenes with films, so Watch hung before playback."""
        m = self._mv_meta(mv)
        return bool(m['cap']) and m['n'] > 0
    def _mv_meta(self, mv):
        """Film file data of a MOVIE event (opened once per film, shared by movie_frame and _film_da)."""
        key = 'mv:' + mv['name']
        if key not in self.bgc:
            p = self.movie_path(mv['name']); cap = cv2.VideoCapture(str(p)) if p else None
            fps_, n_ = movie_timing(mv['name']); cnt_ = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) if cap else 0
            if cap and cnt_ < n_: raise FilmLaengeFehlt('Movie %s: mp4 has only %d frames, the game file %d - assignment without evidence, no clip is created' % (mv['name'], cnt_, n_))
            self.bgc[key] = dict(cap=cap, fps=fps_, n=cnt_, ng=n_, pos=-1, last=None, raw=None, last8=None, pf=None, c8=None, head={}, keep=None, lock=threading.RLock())
        return self.bgc[key]
    def _muster_weg(self, cid):
        """True if the model has several face patterns (anim_name uses the pattern path GetAnimationNameByFacePatternAndType)."""
        c = self.char(cid); return bool(c) and len(c.get('pat') or []) > 1
    def anim_name(self, cid, expr, fpat=0):
        c = self.char(cid)
        if not c: raise LayoutNichtBelegt('Scene %s: character %s: skeleton or texture not found - no clip is created' % (self.name, cid))
        names = c['names']; pat = c.get('pat') or []
        if fpat:
            if fpat >= len(pat) or not (0 < expr <= 13) or not pat[fpat][expr - 1]: raise LayoutNichtBelegt('Character %s: face pattern %d / expression %d does not exist in the skeleton - no clip is created' % (cid, fpat, expr))
            an = pat[fpat][expr - 1]
        elif len(pat) > 1:
            if not (0 < expr <= 13) or not pat[0][expr - 1]: raise LayoutNichtBelegt('Character %s: expression %d is missing in pattern 0 - no clip is created' % (cid, expr))
            an = pat[0][expr - 1]
        else: an = names[expr - 1] if 0 < expr <= len(names) else names[1]
        return an
    def anim_weiter(self, s, t):
        """Animationszeit der laufenden Animation einer sichtbaren Figur zur Zeit t (Spine-Loop: trackTime % Dauer) = Startzeit der naechsten Animation."""
        c = self.char(s.get('model')); an = self.anim_name(s.get('model'), s['expr'], s.get('fpat', 0)); tt = s['ao'] + (t - s['a0'])
        d_ = anim_dauern(c['dir'], c['stem']).get(an, 0.0)
        return tt % d_ if d_ > 0 else tt
    def _fps(self):
        """Poses per second. A preview has a value of its own (pose_fps): the shared SPR_FPS belongs to the scene being prepared and changes while the preview is running."""
        return float(getattr(self, 'pose_fps', None) or P['SPR_FPS'])
    def _umlauf(self, c, an):
        """Real time: number of pictures after which a looping animation repeats itself (its length is a whole number of pictures), otherwise 0. The poses of one round are
        then used again; before, every round of a scene was calculated anew (the main load of the processor while a figure stood on the stage)."""
        if not getattr(self, '_vorausladen', False): return 0
        n = anim_dauern(c['dir'], c['stem']).get(an, 0.0) * self._fps(); return int(round(n)) if n >= 1 and abs(n - round(n)) < 1e-3 else 0
    def sprite(self, cid, expr, tt, att=0, fpat=0):
        c = self.char(cid); hide = self.hidden_slots(cid, att + 1); show = self.shown_attachments(cid, att + 1)    # Spiel: Muster = gespeicherte ID + 1 (AdvPattern01 = Standard)
        an = self.anim_name(cid, expr, fpat)
        return self._pose_at(c, cid, an, att, tt, hide, show)
    def _pose_at(self, c, cid, an, att, tt, hide, show):
        fi = int(tt * self._fps() + 1e-6); um_ = self._umlauf(c, an); fi = fi % um_ if um_ else fi; key = (cid, an, fi, att)       # SPR_FPS = Bildrate des Videos (Spiel: Spine laeuft fluessig mit der Bildrate)
        if key not in self.cache and _POSE_ALT:      # bisheriger Ablauf woertlich (nur fuer den Gleichheitstest, LEGECLO_POSE_OLD=1)
            n_ = STACK; fps_ = self._fps()
            for j, d_ in enumerate(pose_daten([c['dir'], c['stem'], an, ','.join('%.5f' % ((fi + j) / fps_) for j in range(n_))], dict(os.environ, STORY_HIDE=','.join(hide), STORY_SHOW=','.join(show)))): self.cache[(cid, an, fi + j, att)] = d_
        if key not in self.cache:
            b_ = (fi // STACK) * STACK if getattr(self, '_vorausladen', False) else fi      # Echtzeit: Stapel an festen Grenzen (STACK), damit Vorausrechnen und Abruf denselben Stapel meinen
            th_ = self._voraus.pop((cid, an, b_, att), None)
            if th_ is not None: th_.holen()      # genau dieser Stapel wird schon im Voraus gerechnet
            if key not in self.cache: self._pose_stapel(c, cid, an, att, b_, hide, show)
        if getattr(self, '_vorausladen', False): self.__dict__.setdefault('_pose_used', {})[(cid, an, att, (fi // STACK) * STACK)] = time.perf_counter()
        if getattr(self, '_vorausladen', False):      # Echtzeit (Watch): naechsten Stapel im Hintergrund rechnen, damit kein Bild auf die Posen warten muss
            st_ = (fi // STACK) * STACK; nb_ = st_ + STACK if not um_ or st_ + STACK < um_ else 0; nk_ = (cid, an, nb_, att)
            if fi - st_ >= 8:
                if nk_ in self.cache: self._pose_used[(cid, an, att, nb_)] = time.perf_counter()      # needed next: trim_poses leaves it (in a long loop it is the one not used for the longest time)
                elif nk_ not in self._voraus: self._im_voraus(nk_, self._pose_stapel, c, cid, an, att, nb_, hide, show)
        return self.cache[key]
    @staticmethod
    def _prefab_skeleton(l):
        """(skeleton, key) of a figure layer of an event picture for the pose cache."""
        import event_prefab as EP
        return dict(dir=l['dir'], stem=l['stem'], convert=functools.partial(EP.EventPrefab.slots, l)), ('prefab', l['dir'], l['pma'], l['again'], l['rot'], l['flip'])
    def _prefab_layers(self, e, t, W, H, p=None):
        """Event picture at time t, from back to front: ('base', 8-bit picture), ('picture', premultiplied RGBA, name of the texture or None) or ('figure', pose, texture, scale, x, y)."""
        if abs(W / H - 16.0 / 9.0) > 0.01: raise LayoutNichtBelegt('Event picture %s: only 16:9 is implemented (AdjustScale = 1), not %d x %d - no clip is created' % (e['name'], W, H))
        p = p or event_prefab(e['name']); tt = max(0.0, t - e['t']); k = min(W / 1280.0, H / 720.0); im, n = p.base8(W, H); yield ('base', im, e['name'])
        for i in range(n, len(p.layers)):
            l = p.layers[i]
            if l.get('flow'): yield ('base', l['flow'].at(tt, W, H), None); continue      # moving picture, covers everything below
            if l['kind'] == 'shader': yield ('shader', p, i, tt); continue      # Image with the program of its material
            if l['kind'] == 'particles': yield ('picture', l['view'].picture(tt, W, H, zlib.crc32(('%s|%.4f|%s' % (self.name, e['t'], e['name'])).encode()) & 0x7fffffff), None); continue
            if l['kind'] == 'image': yield ('picture', p.picture_at(i, tt, W, H), None if l['moved'] else 'prefab:%s:%d' % (e['name'], i)); continue
            c, key = self._prefab_skeleton(l); d = self._pose_at(c, key, l['anim'], 0, tt if l['anim'] else 0.0, [], [])
            if d.get('clip'): raise LayoutNichtBelegt('Event picture %s: figure %s uses a clipping mask - not implemented, no clip is created' % (e['name'], l['stem']))
            yield ('figure', d, l['tex'], l['scale'] * k, W / 2 + l['x'] * k, H / 2 - l['y'] * k)
    def trim_poses(self, keep=None, idle=10.0):
        """Real time (Watch): forget the pose batches (STACK poses each) not used for the longest time; needed again, they are calculated again. Without this a long scene fills the memory.
        keep = number of batches that stay in any case; None = 192 (3072 poses), fewer if they are larger than POSE_BYTES together, but at least 64."""
        u = self.__dict__.setdefault('_pose_used', {}); now = time.perf_counter(); size = self.__dict__.setdefault('_pose_bytes', {})
        if keep is None:
            if len(u) <= 64: return 0
            keep = 0; full = 0
            for _, k in sorted(((v, k) for k, v in list(u.items())), key=lambda x: -x[0]):
                full += size.get(k, 0)
                if keep >= 192 or keep >= 64 and full > POSE_BYTES: break
                keep += 1
        if len(u) <= keep: return 0
        old = sorted(((v, k) for k, v in list(u.items())), key=lambda x: x[0])[:len(u) - keep]; n = 0
        for v, k in old:
            if now - v < idle: break
            u.pop(k, None); size.pop(k, None); cid, an, att, b = k; n += 1; self._voraus.pop((cid, an, b, att), None)      # also the entry of a failed job: it may be tried again
            for j in range(STACK): self.cache.pop((cid, an, b + j, att), None)
            if self._stapel_ab.get((cid, an, att)) == b: self._stapel_ab.pop((cid, an, att), None)
        return n
    def _packed(self, d):
        """Real time: prepare the pose for the graphics card here (background thread), so that the drawing thread only has to send it."""
        if getattr(self, '_vorausladen', False) and raster_gl is not None and d.get('draw'): d['_g'] = raster_gl.pack(d)
        return d
    def _pose_stapel(self, c, cid, an, att, fi, hide, show):
        """STACK Posen ab Bild fi rechnen und merken (wie bisher; im Voraus nur fuer die Echtzeit-Wiedergabe)."""
        n_ = STACK; fps_ = self._fps(); um_ = self._umlauf(c, an)
        if um_: n_ = max(1, min(n_, um_ - fi))
        for j, d_ in enumerate(pose_daten([c['dir'], c['stem'], an, ','.join('%.5f' % ((fi + j) / fps_) for j in range(n_))], dict(os.environ, STORY_HIDE=','.join(hide), STORY_SHOW=','.join(show)))): self.cache[(cid, an, fi + j, att)] = self._packed(c['convert'](d_) if 'convert' in c else d_)
        if not hasattr(self, '_stapel_ab'): self._stapel_ab = {}
        self._stapel_ab[(cid, an, att)] = fi
        if getattr(self, '_vorausladen', False):
            self.__dict__.setdefault('_pose_used', {})[(cid, an, att, fi)] = time.perf_counter()
            self.__dict__.setdefault('_pose_bytes', {})[(cid, an, att, fi)] = sum(_pose_bytes(self.cache.get((cid, an, fi + j, att))) for j in range(n_))
    def _im_voraus(self, key, job, *args):
        """Real time: run the job in the background. The entry in _voraus can be waited for from the first moment and goes away by itself when the job is done (its result is in the cache then), so
        that the same poses can be calculated in advance again after trim_poses. The entry of a failed job stays: no endless attempts; the drawing thread takes it out, calculates and reports the error."""
        def _tun():
            job(*args)
            if self._voraus.get(key) is v: self._voraus.pop(key, None)
        v = _Voraus(_tun)
        if self._voraus.setdefault(key, v) is not v: return
        try: v.start()
        except BaseException: self._voraus.pop(key, None); v.fertig.set(); raise
    def vorausschauen(self, t):
        """Echtzeit (Watch): Posen, die zur spaeteren Zeit t gebraucht werden (Figuren, Spine-Effekte), schon jetzt im Hintergrund rechnen - gleiche Rechnung, nur frueher."""
        try: st = self.state(t)
        except Exception: return  # noqa: BLE001
        for cid, s in list(st['ch'].items()):
            try:
                mid = s.get('model', cid); c = self.char(mid)
                if not c: continue
                att = st['att'].get(cid, 0); hide = self.hidden_slots(mid, att + 1); show = self.shown_attachments(mid, att + 1); an = self.anim_name(mid, s['expr'], s.get('fpat', 0))
                fi = int((s['ao'] + (t - s['a0'])) * self._fps() + 1e-6); um_ = self._umlauf(c, an); fi = fi % um_ if um_ else fi; b_ = (fi // STACK) * STACK; k = (mid, an, b_, att)
                if k not in self._voraus and k not in self.cache: self._im_voraus(k, self._pose_stapel, c, mid, an, att, b_, hide, show)
            except Exception: pass  # noqa: BLE001
        for l in (event_prefab(st['prefab']['name']).layers if st['prefab'] else ()):
            if l['kind'] != 'spine' or not l['anim']: continue
            c, key = self._prefab_skeleton(l); fi = int((t - st['prefab']['t']) * self._fps() + 1e-6); um_ = self._umlauf(c, l['anim']); fi = fi % um_ if um_ else fi; b_ = (fi // STACK) * STACK; k = (key, l['anim'], b_, 0)
            if k not in self._voraus and k not in self.cache: self._im_voraus(k, self._pose_stapel, c, key, l['anim'], 0, b_, [], [])
        try:      # verschobener Hintergrund (Schuetteln/Zoom-Rand) fuer die spaetere Zeit
            if not st['ov'] and not st['bgx']:
                V = self._versatz(st, t, P['W'], P['H'])
                if V['om']:
                    ob = V['ob']; ok_ = (st['bg'], float(ob[0]), float(ob[1])); oc_ = self.__dict__.setdefault('_off_cache', {}); vk_ = ('off',) + ok_
                    if vk_ not in self._voraus and ok_ not in oc_:
                        def _job(ok_=ok_, ob=ob, oc_=oc_):
                            u8_ = self._bg_off8(ok_[0], ob)
                            with _OFF_LOCK: oc_[ok_] = u8_
                        self._im_voraus(vk_, _job)
        except Exception: pass  # noqa: BLE001
        for e in self.ev:
            if e['k'] != 'effect' or len(e['args']) <= 3 or not (e['t'] <= t < e.get('stop', 1e9)): continue
            try:
                if effekt_typ(str(e['args'][1]))['kind'] != 0: continue      # only Spine effects have poses
                sk_ = effekt_skelett(str(e['args'][1])); c = self._effekt_laden(sk_)
                if not c: continue
                d_eff = eff_dur(sk_); tt_ = t - e['t']      # the same time as in _effekt_gpu/_effekt_eins: a loop starts again, a single effect has an end
                if e['loop']: tt_ = tt_ % d_eff
                elif tt_ >= d_eff: continue
                fps_ = max(24.0, float(P['SPR_FPS'])); fi = int(tt_ * fps_ + 1e-6); b_ = (fi // 12) * 12; k = ('eff', sk_, b_)
                if k not in self._voraus and k not in self.cache: self._im_voraus(k, self._effekt_stapel, c, sk_, b_)
            except Exception: pass  # noqa: BLE001
    def vorausschauen_hinten(self, t):
        """Echtzeit: vorausschauen(t) in einem eigenen Faden (hoechstens einer gleichzeitig) - der Zeichenfaden wartet nie darauf."""
        self._vs_ziel = t      # 16.12.: ein dauerhafter Faden statt je Bild einen neuen zu starten (Thread.start wartete unter Last bis 43 ms)
        ev_ = getattr(self, '_vs_ev', None)
        if ev_ is None:
            ev_ = self._vs_ev = threading.Event(); w_ = weakref.ref(self); weakref.finalize(self, ev_.set).atexit = False      # the thread does not keep the scene alive and ends with it
            def _lauf():
                quiet_thread()
                while True:
                    ev_.wait(); ev_.clear(); sc_ = w_()
                    if sc_ is None or getattr(sc_, '_vs_ende', False): return
                    try: sc_.vorausschauen(sc_._vs_ziel)
                    except Exception: pass  # noqa: BLE001
                    del sc_
            threading.Thread(target=_lauf, daemon=True).start()
        ev_.set()
    def vorausschauen_ende(self):
        """Real time: the scene is over, the thread of vorausschauen_hinten ends."""
        self._vs_ende = True; ev_ = getattr(self, '_vs_ev', None)
        if ev_ is not None: ev_.set()
        ex_ = getattr(self, '_mvex', None)
        if ex_ is not None: ex_.shutdown(wait=True, cancel_futures=True); self._mvex = None      # at most one film picture is still being read; afterwards nothing holds the film files any more (Windows does not delete open ones)
        for m in [getattr(self, '_mv_now', None), getattr(self, '_mv_next', None)] + [v for k, v in list(self.bgc.items()) if str(k).startswith('mv:') and isinstance(v, dict)]:
            if m is None: continue
            m['head'].clear(); m['raw'] = m['last'] = m['last8'] = m['c8'] = m['pf'] = None
            if m['cap']: m['cap'].release()
        self._mv_now = self._mv_next = None
    def _effekt_stapel(self, c, name, fi):
        n_ = 12; fps_ = max(24.0, float(P['SPR_FPS']))
        for j, d_ in enumerate(pose_daten([c['dir'], c['stem'], c['an'], ','.join('%.5f' % ((fi + j) / fps_) for j in range(n_))])): self.cache[('eff', name, fi + j)] = self._packed(d_)
    def _effekt_laden(self, name):
        """Skelett + Textur eines Spine-Effekts laden (gemerkt); Abbruch, wenn etwas fehlt."""
        k = ('eff', name)
        if k not in self.chars:
            d = ROOT / 'Spine/effectspine/adventure' / name / (name + '_skeletondata'); png = None
            for q in (d / (name + '.png'), ROOT / 'Bild/effectspine/adventure' / name / (name + '_skeletondata') / (name + '.png'), U / 'Effekt_Test' / (name + '.png')):      # 16.12.: Textur aus der Umwandlung (Bild/) VOR Effekt_Test - Effekt_Test enthaelt falsch dekodierte BC7-Texturen (ae_zangeki bis 155 Stufen daneben)
                if q.exists(): png = q; break
            if png is None and ROOT.exists(): png = next(iter(ROOT.rglob(name + '.png')), None)
            if not d.exists() or png is None:
                raise LayoutNichtBelegt('Effect %s: skeleton or texture not found - the effect would be invisible in the video, no clip is created' % name)
            else:
                self.chars[k] = dict(dir=str(d), stem=name, an=(anim_names(str(d), name) or ['animation'])[0], tex=cv2.cvtColor(_imread(str(png), cv2.IMREAD_UNCHANGED), cv2.COLOR_BGRA2RGBA))
        return self.chars[k]
    def effect(self, name, tt):
        """Spine-Effekt (Export/Spine/effectspine/adventure/<name>): Pose zur Zeit tt oder None, wenn Daten/Textur fehlen."""
        k = ('eff', name)
        if k not in self.chars:
            d = ROOT / 'Spine/effectspine/adventure' / name / (name + '_skeletondata'); png = None
            for q in (d / (name + '.png'), ROOT / 'Bild/effectspine/adventure' / name / (name + '_skeletondata') / (name + '.png'), U / 'Effekt_Test' / (name + '.png')):      # 16.12.: Textur aus der Umwandlung (Bild/) VOR Effekt_Test - Effekt_Test enthaelt falsch dekodierte BC7-Texturen (ae_zangeki bis 155 Stufen daneben)
                if q.exists(): png = q; break
            if png is None and ROOT.exists(): png = next(iter(ROOT.rglob(name + '.png')), None)
            if not d.exists() or png is None:
                raise LayoutNichtBelegt('Effect %s: skeleton or texture not found - the effect would be invisible in the video, no clip is created' % name)
            else:
                self.chars[k] = dict(dir=str(d), stem=name, an=(anim_names(str(d), name) or ['animation'])[0], tex=cv2.cvtColor(_imread(str(png), cv2.IMREAD_UNCHANGED), cv2.COLOR_BGRA2RGBA))
        c = self.chars[k]
        if not c: return None
        fi = int(tt * max(24.0, P['SPR_FPS']) + 1e-6); key = ('eff', name, fi)      # Effekte im Raster der Bildrate (mind. 24/s)
        if key not in self.cache and getattr(self, '_vorausladen', False):      # nur Echtzeit (Watch): feste 12er-Grenzen, im Voraus gerechneter Stapel wird abgewartet
            b_ = (fi // 12) * 12; th_ = self._voraus.pop(('eff', name, b_), None)
            if th_ is not None: th_.holen()
            if key not in self.cache: self._effekt_stapel(c, name, b_)
        if key not in self.cache:
            n_ = 12; fps_ = max(24.0, float(P['SPR_FPS']))
            for j, d_ in enumerate(pose_daten([c['dir'], c['stem'], c['an'], ','.join('%.5f' % ((fi + j) / fps_) for j in range(n_))])): self.cache[('eff', name, fi + j)] = self._packed(d_)
        return c, self.cache[key]
    def motion(self, cid, t0, t, slot=4):
        """Versatz gegenueber dem Platz (x, y in Pixeln, y nach unten) aus CHARA_MOVE/CHARA_SLIDE (Positionsverlauf je Spiel-Frame, s. move_sim/slide_sim)
        und CHARA_ACTION_JUMP [id, Hoehe, ms, ..] (Sprung hoch und zurueck; mehrere zur selben Zeit laufen nacheinander)."""
        W, H = P['W'], P['H']; PXU = min(W / 1280.0, H / 720.0)
        sx0, sy0 = SLOTPOS.get(int(slot), (0.0, 0.0)); px, py = sx0, sy0; jy = 0.0
        for e in self.ev:
            if e['t'] > t: break
            if e['t'] < t0: continue
            if e['k'] == 'cmove' and e['id'] == cid:
                fi = int(math.floor((t - e['t']) * UPDATE_FPS + 1e-6)); tr = e['track']
                if fi >= 1: px, py = tr[min(fi, len(tr)) - 1]
            elif e['k'] == 'cjump' and e['id'] == cid:
                fi = int(math.floor((t - e['t']) * UPDATE_FPS + 1e-6)); tr = e['track']
                if fi >= 1 and fi <= len(tr): jy = -float(tr[fi - 1]) * PXU
        return (px - sx0) * PXU, -(py - sy0) * PXU + jy

    def camera(self, t):
        """Kamera zur Zeit t: (Skala, x, y) in Canvas-Einheiten (AdvZoomControl: Anzeige je Spielframe, s. ZoomSim); nach Ende bleibt der Endwert bis zum naechsten Befehl."""
        cur = (1.0, 0.0, 0.0)
        for e in self.ev:
            if e['t'] > t: break
            if e['k'] != 'czoom': continue
            fi = int(math.floor((t - e['t']) * UPDATE_FPS + 1e-6)); tr = e['track']
            if fi >= 1: x_, y_, s_ = tr[min(fi, len(tr)) - 1]; cur = (s_, x_, y_)
        return cur

    def zoom_rand(self, t, W, H):
        """True, wenn der gezoomte Ausschnitt ueber den gerechneten Bildbereich hinausreicht und der Buehnenversatz (_versatz) den Fall nicht abdeckt."""
        if not self._zoom_rand_alt(t, W, H): return False
        st = self.state(t); V = self._versatz(st, t, W, H); return not V['om'] and not (V['wide'] and self._wide_ok(st, t))

    def _zoom_rand_alt(self, t, W, H):
        """Alte Regel: gezoomter Ausschnitt ueber den gerechneten Bildbereich hinaus (gueltiger Bereich = Buehne, ggf. um die Schuettel-Verschiebung verschoben)."""
        zk, zx, zy = self.camera(t)
        if not (abs(zk - 1.0) > 1e-6 or zx or zy): return False
        PXZ = min(W / 1280.0, H / 720.0); PXU_ = PXZ; cxp = W / 2 + zx * PXZ; cyp = H / 2 - zy * PXZ
        sdx, sdy = self.schuettel_px(t, W, H)
        shx, shy = sdx / zk, sdy / zk
        x0, x1, y0, y1 = max(0.0, shx), min(float(W), W + shx), max(0.0, shy), min(float(H), H + shy)      # Bereich, in dem die verschobene Buehne Bildpunkte hat
        return cxp - W / (2 * zk) < x0 - 1e-6 or cxp + W / (2 * zk) > x1 + 1e-6 or cyp - H / (2 * zk) < y0 - 1e-6 or cyp + H / (2 * zk) > y1 + 1e-6

    def _cam_tz(self, t):
        """Verschiebung der Buehne durch den Zoom (localPosition von MaskViewRoot nach applyMatrixToGameObject) in Canvas-Einheiten (+y oben): GetZoomMatrix p' = Skala*(p - (x, y)) -> (-Skala*x, -Skala*y)."""
        zk, zx, zy = self.camera(t)
        return (zk, zx, zy), (-zk * zx, -zk * zy)

    def _zoom_schritt(self, t):
        """True, wenn im Spielbild zur Zeit t ein Zoom-/Reset-Uebergang laeuft (AdvZoomControl.main schreibt dann Position + Skala)."""
        for z in self.ev:
            if z['k'] != 'czoom' or z['t'] > t: continue
            if 1 <= int(math.floor((t - z['t']) * UPDATE_FPS + 1e-6)) <= len(z['track']): return True
        return False

    def _zoom_schritt_nach(self, ta, t):
        """True, wenn ein Zoom-/Reset-Uebergang im Spielbild ta (zoom.main laeuft nach shake.main) oder spaeter bis t (einschliesslich) geschrieben hat."""
        for z in self.ev:
            if z['k'] != 'czoom' or z['t'] > t: continue
            n_ = len(z['track']); fz = min(int(math.floor((t - z['t']) * UPDATE_FPS + 1e-6)), n_); fa = max(int(math.floor((ta - z['t']) * UPDATE_FPS + 1e-6)) - 1, 0)
            if fz >= 1 and fz > fa: return True
        return False

    def buehne_d(self, t):
        """Versatz der Buehne (MaskViewRoot.localPosition) gegenueber der Zoom-Position zur Zeit t, Canvas-Einheiten (x rechts, y oben).
        Beleg (libil2cpp): je Spielbild laeuft erst das Skript (AdvEventScriptCtrl.main 0x238acd4: EventScriptCtrl.main, danach AdvCommandExecution.main -> AdvStageScreen.main 0x25fc2dc),
        in AdvStageScreen.main: AdvZoomControl.premain (0x25fc738; bei laufendem Zoom/Reset Standardmatrix setzen), ..., AdvShakeControl.main (0x25faeb8), AdvZoomControl.main (0x25fc9e4).
        SHAKE: setShake (0x25fb0a8) merkt sich beim Befehl die aktuelle localPosition B (0x25fb100, Stand nach dem vorigen Spielbild); progressShake setzt je Bild localPosition = B + Versatz
        (letzter Eintrag 0 = B). AdvZoomControl.main schreibt nur in Bildern eines Uebergangs (Flag 0x20/0x22) per applyMatrixToGameObject (0x2803e04: set_localPosition absolut) -> ueberschreibt
        den Schuettel-Wert desselben Bildes. Danach schreibt niemand: die Position bleibt, bis der naechste Uebergang schreibt."""
        m_ = self.__dict__.setdefault('_bd_memo', {})
        if t in m_: return m_[t]
        r_ = self._buehne_d(t)
        if len(m_) > 200000: m_.clear()
        m_[t] = r_
        return r_

    def _buehne_d(self, t):
        if self._zoom_schritt(t): return (0.0, 0.0)
        e = None
        for e_ in self.ev:
            if e_['k'] != 'shake' or e_['place'] != 0 or e_['t'] > t: continue
            if int(math.floor((t - e_['t']) * UPDATE_FPS + 1e-6)) >= 1: e = e_
        if e is None: return (0.0, 0.0)
        k = int(math.floor((t - e['t']) * UPDATE_FPS + 1e-6)); n = len(e['offs'])
        db = self.buehne_d(e['t'])      # Stand beim Befehl (fi 0) relativ zur damaligen Zoom-Position
        c0, tz0 = self._cam_tz(e['t']); c1, tz1 = self._cam_tz(t); gleich = c0 == c1
        if k <= n:
            o_ = e['offs'][k - 1]; ox, oy = (0.0, o_) if e['dir'] == 0 else (o_, 0.0)
            if gleich: return (db[0] + ox, db[1] + oy)
            return (tz0[0] + db[0] + ox - tz1[0], tz0[1] + db[1] + oy - tz1[1])
        if self._zoom_schritt_nach(e['t'] + n / float(UPDATE_FPS), t): return (0.0, 0.0)      # nach dem Zuruecksetzen auf B hat ein Zoom-Uebergang neu geschrieben
        if gleich: return db
        return (tz0[0] + db[0] - tz1[0], tz0[1] + db[1] - tz1[1])

    def schuettel_px(self, t, W, H):
        """(sdx, sdy) in Bildpunkten (y nach unten) aus buehne_d."""
        d = self.buehne_d(t); PXU_ = min(W / 1280.0, H / 720.0)
        return (d[0] * PXU_ if d[0] else 0.0, -d[1] * PXU_ if d[1] else 0.0)

    def _bg_off8(self, name, o):
        """_bg_off als fertiges 8-Bit-Bild (gerundet wie beim Hochladen)."""
        W, H = P['W'], P['H']
        if name[:7] not in ('ab_997_', 'ab_998_', 'ab_999_') and not name.startswith('ab_ep_'):      # inside the picture: moved with 8 bit numbers (10 times faster, at most one step of 255 away)
            full = self.bg_full(name); sh, sw = full.shape[:2]; ax, ay = (sw - W) // 2 - o[0], (sh - H) // 2 - o[1]
            if ax >= -1e-6 and ay >= -1e-6 and ax + W <= sw + 1e-6 and ay + H <= sh + 1e-6:
                k = 'full8:' + name
                if k not in self.bgc: self.bgc[k] = np.ascontiguousarray((np.clip(full, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8))
                return np.ascontiguousarray(cv2.warpAffine(self.bgc[k], np.float32([[1, 0, -ax], [0, 1, -ay]]), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE))
        return np.ascontiguousarray((np.clip(self._bg_off(name, o), 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8))
    def _off8(self, name, o):
        """_bg_off8, remembered: the tables of a shake repeat themselves."""
        oc_ = self.__dict__.setdefault('_off_cache', {}) if _os_env('LEGECLO_BGOFF_CACHE', '1') != '0' else {}; ok_ = (name, float(o[0]), float(o[1]))
        th_ = self._voraus.pop(('off',) + ok_, None)
        if th_ is not None: th_.holen()      # Echtzeit: wird schon im Voraus gerechnet
        with _OFF_LOCK: u8_ = oc_.pop(ok_, None)
        if u8_ is None: u8_ = self._bg_off8(name, o)
        with _OFF_LOCK:
            oc_[ok_] = u8_
            while len(oc_) > (96 if getattr(self, '_vorausladen', False) else 24): oc_.pop(next(iter(oc_)))      # hoechstens 24 (Echtzeit 96) Bilder merken (zuletzt benutzte bleiben)
        return u8_
    def _bg_off(self, name, o):
        """Hintergrund wie bg(name), aber die ganze Buehne um o = (x, y) Bildpunkte verschoben (Inhalt wandert um +o): sichtbar wird der Rand des
        Hintergrundbilds (AdvBGView-Wurzel 1500x845 Einheiten, bg_full). Ragt der Ausschnitt ueber das Hintergrundbild hinaus: Abbruch (dort waere nichts belegt)."""
        W, H = P['W'], P['H']
        if name in ('ab_997_black', 'ab_999_clear'): return np.zeros((H, W, 3), np.float32)
        if name == 'ab_998_white': return np.ones((H, W, 3), np.float32)
        if name.startswith('ab_ep_'): raise LayoutNichtBelegt('Scene %s: episode picture %s with a moved stage - size/edge without evidence, no clip is created' % (self.name, name))
        full = self.bg_full(name); sh, sw = full.shape[:2]
        x0, y0 = (sw - W) // 2, (sh - H) // 2; ax, ay = x0 - o[0], y0 - o[1]      # Bildpunkt u der Ausgabe zeigt Hintergrund-Bildpunkt u + ax
        if ax < -1e-6 or ay < -1e-6 or ax + W > sw + 1e-6 or ay + H > sh + 1e-6:
            return cv2.warpAffine(full, np.float32([[1, 0, -ax], [0, 1, -ay]]), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=behind_stage(self.name))
        if float(ax).is_integer() and float(ay).is_integer(): return full[int(ay):int(ay) + H, int(ax):int(ax) + W].copy()
        return cv2.warpAffine(full, np.float32([[1, 0, -ax], [0, 1, -ay]]), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    def _wide_ok(self, st, t):
        """Camera zoomed out beyond the picture (scale below 1): implemented for background and characters."""
        return not (st['ov'] or st['bgx'] or st['prefab'] or self.kg is not None and self.kg.active(t) or any(v[1] > 0 for v in st['gray'].values()) or dark_factor(st['dark'], t) > 0
                    or str(st['bg']).startswith('ab_ep_') or any(e['k'] == 'effect' and len(e['args']) > 3 and e['t'] <= t < e.get('stop', 1e9)
                    and (effekt_typ(str(e['args'][1]))['kind'] != 0 or e['loop'] or t - e['t'] < eff_dur(effekt_skelett(str(e['args'][1])))) for e in self.ev))      # finished one-shot effects show nothing

    def _wide_map(self, t, V, W, H):
        """(scale, x, y): point p of the stage -> scale x p + (x, y) on the screen (AdvZoomControl.GetZoomMatrix), shaking included."""
        zk, zx, zy = self.camera(t); k = min(W / 1280.0, H / 720.0); return zk, W / 2 + zk * (V['sh'][0] - (W / 2 + zx * k)), H / 2 + zk * (V['sh'][1] - (H / 2 - zy * k))

    def _wide_bg(self, st, m, W, H):
        """Background as large as it is (1500 x 845 units), behind it the colour behind the stage."""
        n = st['bg']
        if n in ('ab_997_black', 'ab_998_white'): full = np.full((int(845 * H / 720), int(1500 * W / 1280), 3), 0.0 if n == 'ab_997_black' else 1.0, np.float32)
        elif n == 'ab_999_clear': raise LayoutNichtBelegt('Scene %s: transparent background with the camera zoomed out - no clip is created' % self.name)
        else: full = self.bg_full(n)
        z, x, y = m; h, w = full.shape[:2]
        return cv2.warpAffine(full, np.float32([[z, 0, x - z * ((w - W) // 2)], [0, z, y - z * ((h - H) // 2)]]), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=behind_stage(self.name))

    @staticmethod
    def _wide_char(pp, m, H):
        """Place and size of a character (_char_params) on the screen."""
        z, x, y = m; return dict(pp, sc=pp['sc'] * z, ox=pp['ox'] * z + x, oy=pp['oy'] * z + y, PXU=pp['PXU'] * z, cx=(pp['cx'] + pp['dx']) * z + x, dx=0.0, cy_slot=(H / 2.0 + pp['cy_slot'] + pp['dy']) * z + y - H / 2.0, dy=0.0)

    def _stage_wide(self, st, t, dim_all, V, W, H):
        """Stage with the camera zoomed out: every layer is drawn in its final size, so that what lies beside the 1280 x 720 picture is there."""
        m = self._wide_map(t, V, W, H); fr = self._wide_bg(st, m, W, H)
        for cid in sorted(st['ch'], key=lambda q: st['ch'][q]['z']):
            pp = self._char_params(st, cid, t, dim_all, W, H)
            if pp is None: continue
            pp = self._wide_char(pp, m, H); sp = DRAW(pp['data'], pp['tex'], H, W, pp['sc'], pp['ox'], pp['oy']); c = sp[..., 3:4]; a = pp['a']; cm = st['cmask'].get(cid)
            k = mask_rate(cm, pp, H, W).array()[..., None] if cm and cm[1] > 0 else 0.0
            fr = sp[..., :3] * pp['tone'] * c * np.maximum(0.0, a - k) + fr * np.minimum(1.0, 1.0 - c * a + k)
        return fr

    def _versatz(self, st, t, W, H):
        """Buehnenversatz statt Bildverschiebung: Schuetteln und Zoom-Rand werden gerechnet, indem alle Buehnen-Ebenen (Hintergrund aus dem ganzen 1500x845-Bild, hintere Effekte,
        Abdunklung, Figuren) um o verschoben gezeichnet werden. Beleg: AdvMaskView-Maske ist nur bei Masken-Uebergaengen an (setMask 0x2813230), die Buehne wird sonst nicht auf 1280x720 beschnitten.
        Rueckgabe dict: ob = Versatz der Buehne (px), of = Versatz der vorderen Effekte (nur Zoom-Ausgleich, nicht geschuettelt), sh = Schuettel-Verschiebung wie frueher,
        om = Versatz-Weg aktiv, alt = alter Weg (Bildverschiebung mit schwarzem Rand bzw. Rand-Abbruch), weil eine Ebene den Versatz nicht kennt."""
        sdx, sdy = self.schuettel_px(t, W, H); zk, zx, zy = self.camera(t); cam_ = abs(zk - 1.0) > 1e-6 or bool(zx) or bool(zy)
        shx, shy = (sdx / zk, sdy / zk) if cam_ else (sdx, sdy)
        ozx = ozy = 0.0; geht = True
        if cam_:
            PXZ = min(W / 1280.0, H / 720.0); cxp = W / 2 + zx * PXZ; cyp = H / 2 - zy * PXZ; hw, hh = W / (2 * zk), H / (2 * zk)
            for c_, h_, n_, k_ in ((cxp, hw, W, 0), (cyp, hh, H, 1)):
                lo_, hi_ = c_ - h_, c_ + h_
                if lo_ < -1e-6 and hi_ > n_ + 1e-6: geht = False      # Ausschnitt groesser als das Bild (Skala < 1)
                elif lo_ < -1e-6: v_ = -lo_
                elif hi_ > n_ + 1e-6: v_ = n_ - hi_
                else: v_ = 0.0
                if geht:
                    if k_ == 0: ozx = v_
                    else: ozy = v_
        ob = (ozx + shx, ozy + shy); of = (ozx, ozy)
        r = dict(ob=ob, of=of, sh=(shx, shy), om=False, alt=False, wide=not geht)
        if not geht or ob == (0.0, 0.0) and of == (0.0, 0.0): return r
        kg_on = self.kg is not None and self.kg.active(t) and cam_      # SHAKE during a battle card: only the stage (MaskViewRoot: characters, back effects) moves, the map stands still. The command (0x238ca5c) does not ask
        # for IsKomageki, and the map is drawn by a camera of its own (UIAlbumPlayerPage > KomagekiGroup > 3d > SimulationMapCamera), outside MaskViewRoot. A battle card with camera zoom does not occur.
        nein = (not geht) or bool(st['ov']) or kg_on or (st['bgx'] and st['bgx'][2] not in (1, 2))
        nein = nein or str(st['bg']).startswith('ab_ep_') or (st['bgx'] and str(st['bgx'][0]).startswith('ab_ep_'))
        if nein: r['alt'] = True
        else: r['om'] = True
        return r

    def shake_zoom_grund(self, t):
        """Frueher: Abbruch bei SHAKE + Zoom-Uebergang (Reihenfolge nicht belegt). Seit 15.12. belegt und in buehne_d umgesetzt -> immer None (Funktion bleibt fuer aeltere Aufrufer)."""
        return None

    def _effekte(self, fr, t, W, H, hinten):
        for e in self.ev:
            if e['k'] != 'effect' or len(e['args']) <= 3 or t < e['t'] or t >= e.get('stop', 1e9): continue
            fr = self._effekt_eins(fr, e, t, W, H, hinten)
        return fr
    def _effekte_gpu(self, comp, t, W, H, hinten):
        """Effekte der Ebene im GPU-Weg, in Skript-Reihenfolge: Spine-Effekte direkt als Sprite (wie Figuren, Blend normal/additiv je Slot), alles andere (Prefab, Partikel, Zauber-Farbe) als Hybrid (Auslesen, CPU, Hochladen)"""
        for e in self.ev:
            if e['k'] != 'effect' or len(e['args']) <= 3 or t < e['t'] or t >= e.get('stop', 1e9): continue
            r = self._effekt_gpu(e, t, W, H, hinten)
            if r[0] == 'skip': continue
            _h0 = time.perf_counter()
            if r[0] == 'dots': r[1].draw(comp, *r[2:]); self._hy('Effect particles', _h0); continue
            if r[0] == 'prefab' and getattr(comp, 'soft', False):      # processor draws alone: the same program through soft.c (shader_soft)
                import ui_shader, shader_soft
                try: shader_soft.draw_prefab(prefab_effekt(r[1], True), t - e['t'], comp, P['BGZ'] * W / P['W'], r[2]); self._hy('Effect prefab (processor)', _h0); continue
                except ui_shader.NichtUmgesetzt: r = ('cpu',)
            if r[0] == 'prefab':      # UI-Prefab: dasselbe DXBC-Pixelprogramm wie auf der CPU, nach GLSL uebersetzt (ui_shader_gl); Vorbereitung vor dem Zeichnen, bei Ablehnung CPU-Weg (gleiche Meldung wie bisher)
                try:
                    import ui_shader_gl; ui_shader_gl.draw(prefab_effekt(r[1], True), t - e['t'], comp, P['BGZ'] * W / P['W'], r[2]); self._hy('Effect prefab (GPU)', _h0); continue
                except Exception as ex_:
                    if not isinstance(ex_, LayoutNichtBelegt) and ex_.__class__.__name__ != 'NichtUmgesetzt':
                        _UI_GL[0] = False; print('[Time] note: prefab effect not possible on the GPU (%s: %s) - CPU way' % (type(ex_).__name__, ex_), flush=True)
                r = ('cpu',)
            if r[0] == 'cpu':
                comp.begin_f(np.ascontiguousarray(self._effekt_eins(comp.read_f(), e, t, W, H, hinten), np.float32)); self._hy('Effect CPU (prefab/particles/magic colour)', _h0)
            else:
                a_ = (r[0], r[1], H, W, r[2], r[3], r[4]); comp.sprite(a_[0], a_[1], a_[4], a_[5], a_[6], 1.0, 1.0, ('effekt',)); comp.clamp01(); self._hy('Effect Spine (GPU)', _h0)
    def _effekt_gpu(self, e, t, W, H, hinten):
        """GPU-Weg (frame8): ('skip',) = Effekt hier nicht aktiv/auf anderer Ebene, ('cpu',) = nur auf der CPU (Prefab, Partikel, Zauber-Farbe), sonst (daten, textur, scale, ox, oy) fuer Compositor.sprite - gleiche Pruefungen/Abbrueche wie _effekt_eins"""
        nm_ = str(e['args'][1]); typ_ = effekt_typ(nm_); _eo = getattr(self, '_eo', (0.0, 0.0))
        effekt_pruefen(nm_, typ_)
        if bool(typ_['back']) != hinten: return ('skip',)
        if typ_['kind'] == 2 and not isinstance(e['args'][3], tuple) and _UI_GL[0]: return ('prefab', nm_, _eo)
        if typ_['kind'] == 1: return ('dots',) + self._stage_dots(e, t, W, H)
        if typ_['kind'] != 0 or (typ_['kind'] == 2 and isinstance(e['args'][3], tuple)): return ('cpu',)
        sk_ = effekt_skelett(nm_); d_eff = eff_dur(sk_); tt_ = t - e['t']
        if e['loop']: tt_ = tt_ % d_eff
        elif tt_ >= d_eff: return ('skip',)
        r_ = self.effect(sk_, tt_)
        if not r_: return ('skip',)
        c_, d_ = r_; sc_ = P['K'] * H / 1080.0
        if typ_['mahou']:      # Zauber-Farbe wie in _effekt_eins
            import magic_colour as MF
            d_ = dict(d_, _g=None, draw=[dict(q_, blend=0) for q_ in d_['draw']], farbe=MF.params(typ_['mat']))
        sx_, sy_ = _effpos(e['args'][3], nm_); PXU_e = min(W / 1280.0, H / 720.0)
        return (d_, c_['tex'], sc_, W / 2 + sx_ * PXU_e + _eo[0], H / 2 - sy_ * PXU_e + _eo[1])
    def _stage_dots(self, e, t, W, H):
        """Particle effect of the stage at time t: (effect, time, start value, points per unit, x, y of its middle)"""
        import stage_particles as SP
        nm_ = str(e['args'][1]); eo = getattr(self, '_eo', (0.0, 0.0)); x, y = _effpos(e['args'][3], nm_); u = min(W / 1280.0, H / 720.0)
        return stage_particles(nm_), t - e['t'], SP.seed_fuer(self.name, e['t'], nm_), SP.UNIT * u, W / 2 + x * u + eo[0], H / 2 - y * u + eo[1]
    def _effekt_eins(self, fr, e, t, W, H, hinten):
        if True:
            nm_ = str(e['args'][1]); typ_ = effekt_typ(nm_); _eo = getattr(self, '_eo', (0.0, 0.0))
            effekt_pruefen(nm_, typ_)
            if bool(typ_['back']) != hinten: return fr      # Ebene: hinten (AnimationEffectBackNode in AdvMaskView: ueber BG, unter Abdunklung/Standbild/Figuren) oder vorn (AnimationEffectNode ueber allen)
            if typ_['kind'] == 2 and isinstance(e['args'][3], tuple): raise LayoutNichtBelegt('Effect %s: UI prefab with coordinate (EFFECT_ANIMATION_COORDINATE) - position of the prefab without evidence - no clip is created' % nm_)
            if typ_['kind'] == 2:      # UI-Prefab: ohne eigene Dauer, aktiv von CHARA_EFFECT_ANIMATION bis EFFECT_ANIMATION_STOP (AnimationEffect.Stop = SetActive(false)); Mitte der Effekt-Ebene (1500 x 845 Einheiten x BGZ)
                fr = np.ascontiguousarray(fr, np.float32); prefab_effekt(nm_, True).draw(t - e['t'], fr, P['BGZ'] * W / P['W'], _eo); return fr      # 16.12.: stage offset like Spine effects (EffectTypeCasePrefab 0x2bbf23c -> PlayPrefabEffect under frontGo/backGo = the same effect nodes)
            if typ_['kind'] == 1:      # snow, blizzard, sandstorm, speed lines: stage_particles.py
                a_ = self._stage_dots(e, t, W, H); f_ = a_[0]; return f_.on_float(np.ascontiguousarray(fr, np.float32), f_.todo(*a_[1:], W, H))
            sk_ = effekt_skelett(nm_); d_eff = eff_dur(sk_); tt_ = t - e['t']
            if e['loop']: tt_ = tt_ % d_eff
            elif tt_ >= d_eff: return fr
            r_ = self.effect(sk_, tt_)
            if r_:
                c_, d_ = r_; sc_ = P['K'] * H / 1080.0
                if typ_['mahou']:      # Zauber-Farbe: alle Slots normal gemischt, Farbe je Bildpunkt wie ColorConvert-HSV (magic_colour.py)
                    import magic_colour as MF
                    d_ = dict(d_, draw=[dict(q_, blend=0) for q_ in d_['draw']], farbe=MF.params(typ_['mat']))
                sx_, sy_ = _effpos(e['args'][3], nm_); PXU_e = min(W / 1280.0, H / 720.0)      # Spiel: animationPosition = AdvCharacterPositionUtility.GetPosition(Platz) = Lage des RawImage im Front-Objekt; Effekt-Ursprung = Mitte der Render-Textur (Position (0,0,0), Skalierung 1)
                sp = DRAW(d_, c_['tex'], H, W, sc_, W / 2 + sx_ * PXU_e + _eo[0], H / 2 - sy_ * PXU_e + _eo[1])
                fr = np.clip(fr * (1 - sp[..., 3:4]) + sp[..., :3], 0, 1)
        return fr
    def _char_params(self, st, cid, t, dim_all, W, H):
        """Zeichenwerte einer Figur zur Zeit t (Modell, Einblenden/Ausblenden, Bewegung, Platz, Helligkeit) - gemeinsam fuer den CPU-Weg (frame) und den GPU-Weg (frame8); None = nicht sichtbar."""
        s = st['ch'][cid]; mid = s.get('model', cid); c = self.char(mid)      # Modell = charaID, Steuerung = talkCharaId
        if not c:
            if s['hide'] and _u_fertig(s['hide']['t'], s['hide']['dur'], t): return None      # Figur ist schon wieder weg: nichts zu zeichnen
            raise LayoutNichtBelegt('Scene %s: character %s: skeleton or texture not found - the character would be invisible in the video, no clip is created' % (self.name, mid))
        a = 1.0; dx = 0.0; dy = 0.0
        PXU = min(W / 1280.0, H / 720.0)      # CanvasScaler 1280x720 (Expand): Pixel je Canvas-Einheit
        def _u(t0, dur):      # Fortschritt in ganzen Spiel-Frames (60/s), linear (AdvFadeView / setMove)
            n = int(round(dur * UPDATE_FPS))
            return 1.0 if n <= 0 else min(1.0, int(math.floor((t - t0) * UPDATE_FPS + 1e-6)) / float(n))
        u = _u(s['t0'], s['dur'])
        if s['anim'] in (12, 13):      # FadeSlideIn: Alpha linear, Start = Zielposition -/+ Skript-Distanz (ReplaceTransitionSlideInHorizontal), linear
            a = u; off = s.get('x', 0.0) * PXU * (1 - u)
            dx += -off if s['anim'] == 12 else off
        if s['hide']:
            h_ = s['hide']; hu = _u(h_['t'], h_['dur'])
            if hu >= 1: return None
            ty_ = h_['anim']; dist_ = h_.get('dist', 0.0) * PXU * hu
            if ty_ in (0, 2, 15, 16, 17): a *= 1 - hu      # FadeOut / FadeSlideOut: Alpha linear; Typ 8/9/11 (SlideOut) ohne Ausblenden
            if ty_ in (8, 15): dx -= dist_                  # setCharaOutEffect: Typen 8/15 nach links
            elif ty_ in (11, 16): dx += dist_               # Typen 11/16 nach rechts
            elif ty_ in (9, 17): dy += dist_                # Typen 9/17 nach unten
        mx, my = self.motion(cid, s['t0'], t, s['pos']); dx += mx; dy += my
        data = self.sprite(mid, s['expr'], s['ao'] + (t - s['a0']), st['att'].get(cid, 0), s.get('fpat', 0)); bx, by = data['bones']['center_face' if self.battle else 'center_adv']      # AdvBehaviour._isKomageki: Ankerknochen center_face (GetRenderTextureForCharacter 0x2bc43a4), sonst center_adv
        sc = P['K'] * H / 1080.0; cx = W / 2 + SLOTPOS.get(int(s['pos']), (0.0, 0.0))[0] * min(W / 1280.0, H / 720.0); cy_slot = -SLOTPOS.get(int(s['pos']), (0.0, 0.0))[1] * min(W / 1280.0, H / 720.0)
        _co = getattr(self, '_co', (0.0, 0.0))
        if _co != (0.0, 0.0): cx += _co[0]; cy_slot += _co[1]      # Buehnenversatz (Schuetteln/Zoom-Rand): ganze Buehne verschoben, s. _versatz
        tone = 1.0 if (st['spk'] is None or cid in st['spk']) and not dim_all else P['DIM']      # TALK_BRIGHTNESS ohne Figur (Gedanken/Erzaehler) = alle gedimmt; vor dem ersten Befehl = alle hell
        # Platz-Hoehe: AdvCharacterPositionUtility (Reihe oben +300, Mitte 0, unten -300/-305 Einheiten)
        return dict(s=s, a=a, dx=dx, dy=dy, cx=cx, cy_slot=cy_slot, PXU=PXU, data=data, tex=c['tex_img'], sc=sc, ox=cx - bx * sc + dx, oy=P['Y0'] * H / 1080.0 - by * sc + dy + cy_slot, tone=tone)
    def _stage_frame(self, st, t, dim_all, W, H, masks):
        """Stage of Scene.frame: background, still/movie/battle card, effects, characters, shake and camera zoom (everything below black frame and fades)."""
        fd_ = self._film_deckt(st, t, W, H)
        if (st['ov'] or (self.kg is not None and self.kg.active(t) and not self._versatz(st, t, W, H)['om'])) and self.schuettel_px(t, W, H) != (0.0, 0.0) and not fd_:
            raise LayoutNichtBelegt('Scene %s: SHAKE together with still/movie/battle card - edge/interaction without evidence from game data, no clip is created' % self.name)
        V = self._versatz(st, t, W, H); om = V['om']; ob = V['ob']      # Buehnenversatz (Schuetteln/Zoom-Rand), s. _versatz
        if V['wide'] and self._wide_ok(st, t): return self._stage_wide(st, t, dim_all, V, W, H)
        fr = self._bg_off(st['bg'], ob) if om else self.bg(st['bg']).copy()
        if st['bgx']:
            ob_, p_, ty_ = st['bgx']
            if om: fr = self._bg_off(ob_, ob) * (1.0 - p_) + fr * p_      # om nur bei Typ 1/2
            else: fr = self.bg(ob_) * (1.0 - p_) + fr * p_ if ty_ in (1, 2) else self.bg_trans(ob_, st['bg'], ty_, p_)      # 1/2: Ueberblendung alt -> neu; 4-9: Wischen/Schieben
        if self.kg is not None and self.kg.active(t) and (st['bg'] == 'ab_999_clear' or not any(e['k'] == 'bg' and self.kg.start <= e['t'] <= t for e in self.ev)):
            fr = self.kg.frame(t)       # Kampfkarte statt Hintergrund (bis zum naechsten deckenden BG_DISP; ab_999_clear = durchsichtig, Karte bleibt sichtbar)
        gy = st['gray']; gbg = gy.get(1, (0, 0.0)); gch = gy.get(0, (0, 0.0)); gst = gy.get(2, (0, 0.0))
        if gbg[1] > 0:
            if self.kg is not None and self.kg.active(t): raise LayoutNichtBelegt('Scene %s: GRAY_SCALE on the background during the battle card - layer without evidence, no clip is created' % self.name)
            fr = gray_regular(fr, gbg[0], gbg[1])      # AdvBGView: Farbfilter auf dem Hintergrund
        if om: self._eo = ob
        fr = self._effekte(fr, t, W, H, True)      # hintere Effekte (AnimationEffectBackNode): Reihenfolge in AdvMaskView = BGViewRoot, AnimationEffectBackNode, DarkEffectNode, AdvStillViewRoot, AdvCharacterViewRoot
        dk = dark_factor(st['dark'], t)
        if dk > 0:      # Abdunklung: ueber Hintergrund, unter Standbild/Figuren (AdvMaskView-Reihenfolge)
            if self.kg is not None and self.kg.active(t): raise LayoutNichtBelegt('Scene %s: DARK_EFFECT during the battle card - layer without evidence, no clip is created' % self.name)
            if st['ov'] and st['ov'][0] != 'still': raise LayoutNichtBelegt('Scene %s: DARK_EFFECT during a movie - layer of the movie without evidence, no clip is created' % self.name)
            if om and ob[0] != 0.0: fr = fr * (1.0 - dark_overlay_2d(H, W, ob[0], ob[1])[..., None] * dk)      # waagerechter Versatz: Streifen ohne Abdunklung am Rand
            else: fr = fr * (1.0 - (dark_overlay_off(H, W, ob[1]) if om else dark_overlay(H, W)) * dk)
        if st['ov']:
            if gst[1] > 0 and st['ov'][0] != 'still': raise LayoutNichtBelegt('Scene %s: GRAY_SCALE on the still layer during a movie - layer of the movie without evidence, no clip is created' % self.name)
            im = self.still(st['ov'][1]) if st['ov'][0] == 'still' else self.movie_frame(st['ov'][1], t)
            if im is not None: fr = gray_regular(im, gst[0], gst[1]).copy() if gst[1] > 0 else im.copy()      # AdvStillView: Farbfilter auf dem Standbild
        self._eo = (0.0, 0.0); self._co = ob if om else (0.0, 0.0)
        for cid in sorted(st['ch'], key=lambda q: st['ch'][q]['z']):
            pp = self._char_params(st, cid, t, dim_all, W, H)
            if pp is None: continue
            s = pp['s']; a = pp['a']; dx = pp['dx']; dy = pp['dy']; cx = pp['cx']; cy_slot = pp['cy_slot']; PXU = pp['PXU']
            sp = DRAW(pp['data'], pp['tex'], H, W, pp['sc'], pp['ox'], pp['oy'])
            tone = 1.0 if (st['spk'] is None or cid in st['spk']) and not dim_all else P['DIM']   # TALK_BRIGHTNESS ohne Figur (Gedanken/Erzaehler) = alle gedimmt; vor dem ersten Befehl = alle hell
            mon_ = bool(st['cmask'].get(cid)) and st['cmask'][cid][1] > 0
            if gch[1] > 0 and mon_: fr = mask_gray(fr, sp, tone, a, (1.0 - cmask_field(st['cmask'][cid][0], cx + dx, H / 2.0 + cy_slot + dy, H, W, PXU)) * st['cmask'][cid][1], gch)
            elif gch[1] > 0:      # AdvCharacterView (Render-Textur-Shader): Farbfilter auf vormultiplizierter Farbe, Deckkraft = Alpha x Einblendung
                cov_ = sp[..., 3:4] * a; pm_ = gray_premult(sp[..., :3] * tone * cov_, cov_, gch[0], gch[1]); fr = pm_ + fr * (1 - cov_)
            elif mon_:      # AdvUIImageAlphaMask (RenderTexture-Shader, Blend One/SrcAlpha): k = (1-m)*Rate; RGB = Figur(vormultipliziert)*Farbe*(Deckkraft - k), Alpha = min(1, 1 - Figur*Deckkraft + k)
                mk_ = cmask_field(st['cmask'][cid][0], cx + dx, H / 2.0 + cy_slot + dy, H, W, PXU) ; k_ = (1.0 - mk_) * st['cmask'][cid][1]
                cov_ = sp[..., 3:4]; fr = sp[..., :3] * tone * cov_ * np.maximum(0.0, a - k_) + fr * np.minimum(1.0, 1.0 - cov_ * a + k_)
            else:
                fr = fr * (1 - sp[..., 3:4] * a) + sp[..., :3] * tone * sp[..., 3:4] * a
            masks[cid] = sp[..., 3] > 0.95
        self._co = (0.0, 0.0)
        sdx, sdy = (0.0, 0.0) if (om or fd_) else self.schuettel_px(t, W, H)      # Versatz-Weg: Schuetteln steckt schon in ob      # Schuetteln (SHAKE Platz 0): AdvShakeControl (Ziel = m_MaskViewRootGameObject, AdvStageScreen.createCamera 0x25fbd2c..) setzt localPosition = Ausgangsposition + Versatz in Canvas-Einheiten x 1,5 px; Zusammenspiel mit Zoom-Uebergaengen s. buehne_d; die vordere Effekt-Ebene (AnimationEffectNode) ist Geschwister von MaskViewRoot und wird NICHT geschuettelt (Blenden/Kapitelkarte auch nicht)
        zk, zx, zy = self.camera(t); cam_ = abs(zk - 1.0) > 1e-6 or bool(zx) or bool(zy)
        shx = shy = 0.0      # Verschiebung der Buehne (MaskViewRoot) vor dem Zoom, in Bildpunkten der ungezoomten Buehne
        if sdx or sdy:
            if st['ov'] or (self.kg is not None and self.kg.active(t)):
                raise LayoutNichtBelegt('Scene %s: SHAKE together with still/movie/battle card - edge/interaction without evidence from game data, no clip is created' % self.name)
            if cam_:
                gr_ = self.shake_zoom_grund(t)
                if gr_: raise LayoutNichtBelegt('Scene %s: %s - no clip is created' % (self.name, gr_))
                shx, shy = sdx / zk, sdy / zk      # localPosition der Buehne steht im Elternraum (nicht mitskaliert): Bildschirmversatz = Versatz; vor dem Zoom gerechnet = Versatz / Skala
            else: shx, shy = sdx, sdy
            fr = cv2.warpAffine(fr, np.float32([[1, 0, shx], [0, 1, shy]]), (W, H), borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
        if om: self._eo = V['of']
        fr = self._effekte(fr, t, W, H, False)      # vordere Effekte (AnimationEffectNode, nicht geschuettelt, aber mitgezoomt)
        self._eo = (0.0, 0.0)
        if cam_:            # Kamera-Zoom (AdvZoomControl.GetZoomMatrix: Matrix = Skala * Verschiebung(-Blickpunkt) um die Mitte des MaskViewRoot): p' = Skala * (p - (x, y)), Einheiten x 1,5 px
            PXZ = min(W / 1280.0, H / 720.0)
            if st['ov'] and st['ov'][0] != 'still' and not fd_: raise LayoutNichtBelegt('Scene %s: camera zoom together with a movie - the movie layer (MoviePlayNode, sibling of MaskViewRoot) is not one of the zoomed layers, the interaction has no evidence from game data, no clip is created' % self.name)
            cxp = W / 2 + zx * PXZ; cyp = H / 2 - zy * PXZ
            if not om and not fd_ and self._zoom_rand_alt(t, W, H): raise LayoutNichtBelegt('Scene %s: camera zoom shows an area outside the picture - edge without evidence from game data, no clip is created' % self.name)
            cxc, cyc = (cxp + V['of'][0], cyp + V['of'][1]) if om else (cxp, cyp)      # Mitte des Ausschnitts im (verschobenen) Arbeitsbild; Blenden-Umkehr unten nutzt weiter cxp
            if not fd_:      # film covers the zoomed layers: film frame stays as it is (fade root below is still zoomed)
                M = np.float32([[zk, 0, W / 2 - zk * cxc], [0, zk, H / 2 - zk * cyc]])
                fr = cv2.warpAffine(fr, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        return fr

    def frame(self, t, dim_all=False):
        W, H = P['W'], P['H']; st = self.state(t); masks = {}; self._eo = (0.0, 0.0); self._co = (0.0, 0.0)
        zk, zx, zy = self.camera(t); cxp = W / 2 + zx * min(W / 1280.0, H / 720.0)
        if st['prefab']:      # PREFAB_PLAY: covers stage, effects and movie completely (checked when loading), not zoomed, not shaken; black frame and fades lie above it
            for l_ in self._prefab_layers(st['prefab'], t, W, H):
                if l_[0] == 'base': fr = l_[1].astype(np.float32) / 255.0
                elif l_[0] == 'shader': l_[1].shader_at(l_[2], l_[3]).draw(l_[3], fr, min(W / 1280.0, H / 720.0))
                else:
                    sp = l_[1] if l_[0] == 'picture' else DRAW(l_[1], l_[2], H, W, l_[3], l_[4], l_[5]); fr = np.clip(fr * (1 - sp[..., 3:4]) + sp[..., :3], 0, 1)
        else: fr = self._stage_frame(st, t, dim_all, W, H, masks)
        bfk = dark_factor(st['bf'], t) if st['bf'] else 0.0
        if bfk > 0:      # BLACK_FRAME: eigene Canvas (Sortierung Basis*256 + 2) ueber der Buehne (BG/Figuren/Standbild/Effekte), unter Blende (3) und Textfenster (4)
            if self.kg is not None and self.kg.active(t) and not st['prefab']: raise LayoutNichtBelegt('Scene %s: BLACK_FRAME during the battle card - layer without evidence, no clip is created' % self.name)
            # during a movie: BlackFrameNode lies above PrefabViewRoot, and that above MoviePlayNode (evidence EVENT_PREFAB, SCHWARZRAHMEN) -> the frame lies over the film
            al_, col_ = bframe_rows(H, W); al_ = al_ * bfk
            fr = fr * (1.0 - al_) + col_ * al_
        cv = st['cover']
        if cv is not None:
            u = min(1.0, (t - cv['t']) / max(0.001, cv['dur']))
            if cv.get('wipe'):      # COLOR_OUT_H / COLOR_IN_H: AdvFadeView.playMoveShowing/HidingAnimation (Geometrie aus Code/Prefab, siehe blende_alpha())
                a_row = blende_alpha(u, cv['dir'] == 'out', W)
                if abs(zk - 1.0) > 1e-6 or zx or zy:      # AdvStageScreen.createCamera: AdvFadeRootView steht in der Zusatzliste von AdvZoomControl.initialize -> wird mit derselben Matrix wie die Buehne gezoomt (Mitte = Bildmitte); Zoom-Rand wurde oben schon geprueft (sichtbarer Bereich liegt im Bild)
                    xo_ = ((np.arange(W, dtype=np.float32) - W / 2.0) / zk + cxp).astype(np.float32)      # Bildspalte x' zeigt Spalte x_o der ungezoomten Blende (Umkehr von x' = zk*(x_o - cxp) + W/2)
                    a_row = np.interp(xo_, np.arange(W, dtype=np.float32), a_row).astype(np.float32)
                a = np.repeat(a_row[None, :, None], H, 0)
            else:
                if cv.get('fv'): a = _fv_alpha(cv, t)      # BLACK_/WHITE_ OUT/IN: AdvFadeView (evidence.py BLENDE)
                else:
                    a = u
                    if cv['dir'] == 'in': a = 1 - a
            fr = fr * (1 - a) + (_fv_col(cv, t) if cv.get('fv') else cv['col']) * a
        for e in self.ev:                       # Auswahlmenue im Video (AdvUIView-Knoepfe, auswahl_bild)
            if e['k'] == 'branch' and e['dur'] > 0 and e['t'] <= t < e['t'] + e['dur']:
                pm = self.menue_bild(e); fr = fr * (1 - pm[..., 3:4]) + pm[..., :3]
        for e in self.ev:                       # Kapitelkarte (Prefab-Animation, ueber allem)
            if e['k'] == 'card' and e['t'] <= t < e['t'] + card_len():
                pm = self.card_frame(e, t - e['t'])      # Animationszeit = Zeit seit Kartenstart; Ausblenden/Schwarz steckt im Clip selbst
                fr = fr * (1 - pm[..., 3:4]) + pm[..., :3]
        return fr, st, masks

    def _nein(self, grund):
        """GPU-Weg greift nicht: Grund merken (fuer Diagnose), None zurueckgeben."""
        self._gl_nein = grund
        return None

    def _ruhe_key(self, st, t, V, dk, bfk, zk, zx, zy):
        """S1 Bild-Wiederholung: Schluessel des Bildinhalts, wenn zur Zeit t NICHTS zeitabhaengig ist (keine sichtbare Figur, kein Effekt, keine Kampfkarte; Film: dasselbe Filmbild,
        kein Hintergrund-Uebergang, keine laufende Blende/Kapitelkarte); sonst None. Gleicher Schluessel wie beim vorigen Bild -> dasselbe Bild (bitgleich, s. frame8)."""
        if st['prefab'] or st['bgx']: return None
        ov = st['ov']; ov = repr(ov) if not ov or ov[0] == 'still' else ('film', ov[1]['name'], ov[1]['t'], self._film_nr(ov[1], t))      # a film shows most of its pictures twice (30 of its own per second)
        if self.kg is not None and self.kg.active(t): return None
        if self._eff_aktiv(t, True) or self._eff_aktiv(t, False): return None
        cv = st['cover']; cvk = None
        if cv is not None:
            if cv.get('fv'): cvk = ('fv', repr(_fv_col(cv, t)), float(_fv_alpha(cv, t)))      # what is drawn, so a fade that has ended is a still picture too
            elif cv.get('wipe') or min(1.0, (t - cv['t']) / max(0.001, cv['dur'])) < 1.0: return None
            else: cvk = (cv['t'], cv['dir'], repr(cv['col']), cv.get('mx'))
        for cid in st['ch']:      # a character that has gone stays in the list
            if self._char_params(st, cid, t, False, P['W'], P['H']) is not None: return None
        for e in self.ev:
            if e['k'] == 'card' and e['t'] <= t < e['t'] + card_len(): return None
            if e['k'] == 'branch' and e['dur'] > 0 and e['t'] <= t < e['t'] + e['dur']: return None
        return (st['bg'], ov, repr(sorted(st['gray'].items())), float(dk), float(bfk), cvk, float(zk), float(zx), float(zy), V['ob'], V['of'], V['om'], self.schuettel_px(t, P['W'], P['H']), P['W'], P['H'])

    def _eff_aktiv(self, t, hinten):
        """True, wenn zur Zeit t ein Effekt der Ebene (hinten/vorn) laeuft - der laeuft auf der CPU (Hybrid, siehe frame8)"""
        for e in self.ev:
            if e['k'] == 'effect' and len(e['args']) > 3 and e['t'] <= t < e.get('stop', 1e9):
                if bool(effekt_typ(str(e['args'][1]))['back']) == hinten: return True
        return False

    def _hy(self, kind, a0):
        """Diagnose: Zeit einzelner Schritte im GPU-Weg (CPU-Hybrid-Schritte, Film lesen, GPU fertig + auslesen), je Art summiert; story_build gibt sie je Abschnitt aus"""
        d = self.__dict__.setdefault('_hyb', {}); r = d.setdefault(kind, [0, 0.0]); r[0] += 1; r[1] += time.perf_counter() - a0

    def cpu_picture(self, comp, t):
        """The picture of Scene.frame (way for the cases in which frame8 returns None) in the compositor, with the text box of Watch and Translate, which Scene.frame does not know."""
        comp.begin_f(np.ascontiguousarray(self.frame(t)[0], np.float32)); w = getattr(self, '_text_window', None); st = w.at(t) if w is not None else None
        if st is not None: w.draw(comp, st)
        self._ruhe = (None, None)      # the compositor holds this picture now: frame8 may not take a still picture from before for shown
        return comp

    def frame8(self, t, dim_all=False):
        """GPU-Weg: fertiges Bild als 8-Bit-RGB-bytes (oberste Zeile zuerst), Reihenfolge und Formeln wie Scene.frame (raster_gl.Compositor).
        Auf der Grafikkarte: Hintergrund, Standbild/Film, Graustufe/Sepia (Hintergrund, Standbild, Figur), Abdunklung, Figuren (auch mit Maske), Schuetteln, Kamera-Zoom, BLACK_FRAME, Blenden (auch Wisch-Blende), Kapitelkarte.
        Was nur auf der CPU gerechnet wird (Hintergrund-Uebergaenge, Kampfkarte, Effekte, Figuren mit Farbdaten), wird als Hybrid eingeschoben: Arbeitsbild auslesen -> CPU-Schritt -> wieder hochladen; der Rest bleibt auf der GPU.
        None nur, wenn Scene.frame fuer diesen Fall mit Abbruch antwortet (LayoutNichtBelegt: der Aufrufer nimmt frame() und bekommt dort dieselbe Meldung), bei fehlendem OpenGL und bei nicht bestandener Kamera-Probe."""
        if raster_gl is None or not _gl_ok[0] or not hasattr(raster_gl, 'get_comp'): return self._nein('no OpenGL')
        self._gl_nein = None
        W, H = P['W'], P['H']; _h0 = time.perf_counter(); st = self.state(t); pf = st['prefab']
        if pf: st = dict(st, ov=None, ch={}, bgx=None, gray={}, dark=None, cmask={}, bg='ab_997_black')      # nothing of the stage is visible below the event picture (Scene.frame)
        ov = st['ov']; self._hy('State (script)', _h0)
        kg_on = self.kg is not None and self.kg.active(t) and not pf
        gy = st['gray']; gbg = gy.get(1, (0, 0.0)); gch = gy.get(0, (0, 0.0)); gst = gy.get(2, (0, 0.0))
        dk = dark_factor(st['dark'], t)
        bfk = dark_factor(st['bf'], t) if st['bf'] else 0.0
        film = bool(ov) and ov[0] != 'still'
        # Faelle, in denen Scene.frame mit Abbruch antwortet -> GPU-Weg gibt None (frame() meldet den Grund)
        if gbg[1] > 0 and kg_on: return self._nein('Grey on background + battle card (stops in frame)')
        if dk > 0 and (kg_on or film): return self._nein('Darkening + battle card/movie (stops in frame)')
        if ov and gst[1] > 0 and film: return self._nein('Grey on still layer + movie (stops in frame)')
        if bfk > 0 and kg_on: return self._nein('BLACK_FRAME + battle card (stops in frame)')
        self._eo = (0.0, 0.0); self._co = (0.0, 0.0)
        V = self._versatz(st, t, W, H) if not pf else dict(om=False, ob=(0.0, 0.0), of=(0.0, 0.0), wide=False); wide = self._wide_map(t, V, W, H) if V['wide'] and self._wide_ok(st, t) else None; om = V['om']; ob = V['ob']      # Buehnenversatz (Schuetteln/Zoom-Rand), s. _versatz
        zk, zx, zy = self.camera(t); kam = None; zoomed = abs(zk - 1.0) > 1e-6 or bool(zx or zy); fd = False
        if film and not pf and (zoomed or om or V['wide'] or self.schuettel_px(t, W, H) != (0.0, 0.0)) and self._film_deckt(st, t, W, H, fast=True):      # the film covers everything that is shaken and zoomed (as in _stage_frame): it stays as it is
            if zoomed and st['cover'] is not None and st['cover'].get('wipe'): return self._nein('Movie + camera zoom + wipe')      # only the wipe is zoomed: CPU way
            fd = True; om = False; wide = None; V = dict(V, om=False, wide=False, ob=(0.0, 0.0), of=(0.0, 0.0)); ob = V['ob']
        tw_ = self._text_window.at(t) if getattr(self, '_text_window', None) is not None and not dim_all else None
        rk_ = self._ruhe_key(st, t, V, dk, bfk, zk, zx, zy) if (not dim_all and _os_env('LEGECLO_REPEAT_FRAME', '1') != '0') else None
        if rk_ is not None: rk_ = rk_ + (tw_, self._text_window.opacity if tw_ else None)
        if rk_ is not None and getattr(self, '_ruhe', (None, None))[0] == rk_:
            self._hy('Frame repeated (S1)', time.perf_counter()); return self._ruhe[1]
        if pf and (abs(zk - 1.0) > 1e-6 or zx or zy) and st['cover'] is not None and st['cover'].get('wipe'): return self._nein('Event picture + camera zoom + wipe')      # only the wipe is zoomed: CPU way
        if not pf and not fd and zoomed:      # Kamera-Zoom auf der GPU (nur wenn Scene.frame ihn ebenfalls ohne Abbruch rechnet und die Probe unten bestanden ist)
            import os as _os
            if _os.environ.get('LEGECLO_CAMERA_GPU', '1') == '0': return self._nein('Camera')
            if getattr(self, '_kam_ok', None) is False: return self._nein('Camera (GPU trial not passed)')
            if film: return self._nein('Camera + movie')
            PXZ = min(W / 1280.0, H / 720.0); cxp = W / 2 + zx * PXZ; cyp = H / 2 - zy * PXZ
            if not om and wide is None and (cxp - W / (2 * zk) < -1e-6 or cxp + W / (2 * zk) > W + 1e-6 or cyp - H / (2 * zk) < -1e-6 or cyp + H / (2 * zk) > H + 1e-6): return self._nein('Camera (edge)')      # Scene.frame bricht hier ab (kein Clip)
            kam = (zk, cxp, cyp)
        sdx, sdy = (0.0, 0.0) if pf or fd else self.schuettel_px(t, W, H)      # Schuetteln wie in frame (buehne_d)
        if om and ov: return self._nein('Shake + still/movie/battle card (stops in frame)')
        if om or wide: sdx = sdy = 0.0      # Versatz-Weg: Schuetteln steckt schon in ob
        shx = shy = 0.0
        if sdx or sdy:
            if ov or kg_on: return self._nein('Shake + still/movie/battle card (stops in frame)')
            if kam:
                gr_ = self.shake_zoom_grund(t)
                if gr_: return self._nein('Shake + zoom (stops in frame)')
                shx, shy = sdx / kam[0], sdy / kam[0]
            else: shx, shy = sdx, sdy
        comp = raster_gl.get_comp(W, H)
        # ---- Grundbild ------------------------------------------------------------------------------------------------------------
        im8 = None; okey = None
        if ov:      # Standbild/Film im Vollbild ersetzt den Hintergrund (wie in frame); gibt es kein Bild, bleibt der Hintergrund
            if ov[0] == 'still': im8 = self.still8(ov[1]); okey = 'still:' + ov[1]
            else: _h0 = time.perf_counter(); im8 = self.movie_frame(ov[1], t, u8=True); self._hy('Reading movie', _h0)
        if pf:
            for l_ in self._prefab_layers(pf, t, W, H):
                if l_[0] == 'base': comp.begin_u8('prefab:' + l_[2] if l_[2] else None, l_[1]); continue
                if l_[0] == 'picture': comp.overlay_pm(l_[1], l_[2])
                elif l_[0] == 'shader': l_[1].shader_draw(l_[2], l_[3], comp)
                else: comp.sprite(l_[1], l_[2], l_[3], l_[4], l_[5], 1.0, 1.0, ('effekt',))
                comp.clamp01()
        elif im8 is not None:
            if isinstance(im8, FilmBild): comp.begin_film(im8.im)
            else: comp.begin_u8(okey, im8)
            if gst[1] > 0: comp.gray(GRAY_STRENGTH[int(gst[0])], gst[1])
        else:
            kg_bg = kg_on and (st['bg'] == 'ab_999_clear' or not any(e['k'] == 'bg' and self.kg.start <= e['t'] <= t for e in self.ev))
            if wide:
                key_ = (st['bg'], wide, W, H)
                if getattr(self, '_wide_last', (None,))[0] != key_: self._wide_last = (key_, np.ascontiguousarray((np.clip(self._wide_bg(st, wide, W, H), 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)))
                comp.begin_u8(None, self._wide_last[1])
            elif om and not kg_bg:      # verschobene Buehne: Hintergrund aus dem ganzen Bild (CPU-Ausschnitt), Ueberblendung Typ 1/2 auf der CPU
                _h0 = time.perf_counter()
                if st['bgx']:
                    p_ = float(min(1.0, max(0.0, st['bgx'][1]))); comp.begin_u8(None, cv2.addWeighted(self._off8(st['bgx'][0], ob), 1.0 - p_, self._off8(st['bg'], ob), p_, 0.0))      # both pictures with 8 bit numbers like the moved background without a fade
                else:      # 16.12.: gleiche Verschiebung (Schuettel-Tabellen wiederholen sich) -> fertiges 8-Bit-Bild wiederverwenden (dieselben Bytes, nur nicht neu gerechnet)
                    comp.begin_u8(None, self._off8(st['bg'], ob))
                self._hy('Background moved', _h0)
            elif st['bgx'] and not kg_bg and st['bgx'][2] in (1, 2): comp.begin(st['bgx'][0], self.bg(st['bgx'][0])); comp.blend_bg(st['bg'], self.bg(st['bg']), st['bgx'][1])      # Typ 1/2: Ueberblendung auf der GPU (wie fr = alt*(1-p) + neu*p)
            elif kg_bg: _h0 = time.perf_counter(); self.kg.draw(comp, t); self._hy('Battle card', _h0)      # map, effects, characters and weather directly in the picture
            elif st['bgx']:      # Hybrid: Hintergrund-Uebergang wird auf der CPU gerechnet und als Grundbild hochgeladen
                _h0 = time.perf_counter(); ob_, p_, ty_ = st['bgx']; fr = self.bg(st['bg'])
                fr = self.bg(ob_) * (1.0 - p_) + fr * p_ if ty_ in (1, 2) else self.bg_trans(ob_, st['bg'], ty_, p_)
                comp.begin_f(np.ascontiguousarray(fr, np.float32)); self._hy('Background transition', _h0)
            else: comp.begin(st['bg'], self.bg(st['bg']))
            if gbg[1] > 0: comp.gray(GRAY_STRENGTH[int(gbg[0])], gbg[1])
            if om: self._eo = ob
            if self._eff_aktiv(t, True): self._effekte_gpu(comp, t, W, H, True)
            self._eo = (0.0, 0.0)      # hintere Effekte (Spine auf der GPU, Prefab/Partikel/Zauber-Farbe Hybrid)
            if dk > 0 and om and ob[0] != 0.0:      # waagerechter Versatz: 2D-Deckkraft als CPU-Schritt (Hybrid)
                _h0 = time.perf_counter(); f_ = comp.read_f(); comp.begin_f(np.ascontiguousarray(f_ * (1.0 - dark_overlay_2d(H, W, ob[0], ob[1])[..., None] * dk), np.float32)); self._hy('Darkening moved (CPU)', _h0)
            elif dk > 0: comp.cover_lines(0.0, (dark_overlay_off(H, W, ob[1]) if om else dark_overlay(H, W))[:, 0, 0] * dk, 1)
        # ---- Figuren ----------------------------------------------------------------------------------------------------------------
        self._co = ob if om else (0.0, 0.0)
        for cid in sorted(st['ch'], key=lambda q: st['ch'][q]['z']):
            _h0 = time.perf_counter(); pp = self._char_params(st, cid, t, dim_all, W, H); self._hy('Character pose (CPU)', _h0)
            if pp is None: continue
            if wide: pp = self._wide_char(pp, wide, H)
            cm = st['cmask'].get(cid); mon = bool(cm and cm[1] > 0)
            args = (pp['data'], pp['tex'], H, W, pp['sc'], pp['ox'], pp['oy'])
            extra = None
            if gch[1] > 0 and mon:
                extra = ('maskgray', mask_rate(cm, pp, H, W), GRAY_STRENGTH[int(gch[0])], gch[1])
            elif gch[1] > 0: extra = ('gray', GRAY_STRENGTH[int(gch[0])], gch[1])
            elif mon:      # AdvUIImageAlphaMask: k = (1 - Maske) x Rate je Bildpunkt (Maske auf das RT-Bild gespannt, s. cmask_field)
                extra = ('mask', mask_rate(cm, pp, H, W))
            _h0 = time.perf_counter(); comp.sprite(args[0], args[1], args[4], args[5], args[6], pp['a'], pp['tone'], extra); self._hy('Drawing character (GPU)', _h0)
        self._co = (0.0, 0.0)
        if shx or shy: comp.shift(shx, shy)
        if om: self._eo = V['of']
        if not pf and self._eff_aktiv(t, False): self._effekte_gpu(comp, t, W, H, False)      # vordere Effekte
        self._eo = (0.0, 0.0)
        if kam and not wide: comp.zoom(kam[0], kam[1] + V['of'][0], kam[2] + V['of'][1]) if om else comp.zoom(*kam)
        if bfk > 0:      # BLACK_FRAME ueber der Buehne, unter Blende und Textfenster
            al_, col_ = bframe_rows(H, W); comp.cover_lines(col_, al_[:, 0, 0] * bfk, 1)
        cv = st['cover']
        if cv is not None and cv.get('wipe'):      # COLOR_OUT_H / COLOR_IN_H: gleiche Spaltendeckkraft wie Scene.frame (blende_alpha + Kamera-Umkehr), nur auf der GPU gemischt (Compositor.cover_cols)
            u_ = min(1.0, (t - cv['t']) / max(0.001, cv['dur']))
            cov_row = blende_alpha(u_, cv['dir'] == 'out', W)
            if kam:
                xo_ = ((np.arange(W, dtype=np.float32) - W / 2.0) / kam[0] + kam[1]).astype(np.float32)
                cov_row = np.interp(xo_, np.arange(W, dtype=np.float32), cov_row).astype(np.float32)
            comp.cover_cols(cv['col'], cov_row)
        elif cv is not None:
            if cv.get('fv'): a = _fv_alpha(cv, t)
            else:
                a = min(1.0, (t - cv['t']) / max(0.001, cv['dur']))
                if cv['dir'] == 'in': a = 1 - a
            comp.cover(_fv_col(cv, t) if cv.get('fv') else cv['col'], float(a))
        if tw_ is not None: self._text_window.draw(comp, tw_)      # Watch: the game's text box (canvas order: above the fades, below menu and chapter card)
        for e in self.ev:      # Kapitelkarte (Prefab-Animation, ueber allem)
            if e['k'] == 'branch' and e['dur'] > 0 and e['t'] <= t < e['t'] + e['dur']: comp.overlay_pm(self.menue_bild(e))
            if e['k'] == 'card' and e['t'] <= t < e['t'] + card_len(): comp.overlay_pm(np.ascontiguousarray(self.card_frame(e, t - e['t']), np.float32))
        if getattr(self, '_direct', False):      # Watch, picture goes straight to the window (window_gl.py): the finished picture stays on the graphics card; the camera trial below has already run while warming up
            self._ruhe = (rk_, comp) if rk_ is not None else (None, None); return comp
        _h0 = time.perf_counter(); out = comp.finish(getattr(self, '_asynchron', False)); self._hy('GPU finish + read back', _h0)
        if kam:      # Probe: die ersten Kamerabilder (und jedes mit deutlich anderem Zoom, hoechstens 4) werden gegen den CPU-Weg (Scene.frame) verglichen; weicht der GPU-Zoom ab, bleibt diese Szene beim CPU-Weg
            pr_ = getattr(self, '_kam_probe', [])
            if len(pr_) < 4 and all(abs(zk - q) > 0.05 for q in pr_):
                if tw_ is not None:      # the trial compares the stage only: Scene.frame knows no text box, with the box every trial failed and the scene lost its box
                    box_, self._text_window, self._ruhe = self._text_window, None, (None, None)
                    try: r_ = self.frame8(t, dim_all)
                    finally: self._text_window, self._ruhe = box_, (None, None)
                    return r_ if r_ is None else self.frame8(t, dim_all)
                _h0 = time.perf_counter(); f_ = self.frame(t, dim_all)[0]; self._hy('Camera trial (CPU picture)', _h0); c8 = np.clip(f_ * 255.0 + 0.5, 0, 255).astype(np.uint8); g8 = np.frombuffer(out.holen() if hasattr(out, 'holen') else out, np.uint8).reshape(H, W, 3)
                d_ = np.abs(g8.astype(np.int16) - c8.astype(np.int16)); mx_ = int(d_.max()); mn_ = float(d_.mean()); px_ = d_.max(2); few_ = float((px_ > 3).mean()); far_ = float((px_ > 24).mean())
                # Graphics cards round texture positions differently: single points at edges may differ. A wrong zoom or place shows in many points (measured: 0.2 % wrong zoom = 16 % of the points above 3 levels and 0.35 % above 24; rounding by 1/16 point = 0.6 % and none).
                good_ = mn_ <= 0.6 and few_ <= 0.05 and far_ <= 0.0005; self._kam_probe = pr_ + [zk]
                self._kam_note = getattr(self, '_kam_note', []) + ['camera zoom %.3f at %.2f s: %s (largest difference %d levels, mean %.3f, points above 3 levels %.3f %%, above 24 levels %.3f %%)' % (zk, t, 'graphics card' if good_ else 'DEVIATION, processor draws the zoomed pictures', mx_, mn_, few_ * 100, far_ * 100)]
                print('[Camera trial] t=%.2f s zoom %.3f: GPU against CPU max %d levels, mean %.3f -> %s' % (t, zk, mx_, mn_, 'GPU zoom is used' if good_ else 'DEVIATION, CPU way'), flush=True)
                if not good_: self._kam_ok = False; return self._nein('Camera (GPU trial not passed)')
        self._ruhe = (rk_, out) if rk_ is not None else (None, None)
        return out
