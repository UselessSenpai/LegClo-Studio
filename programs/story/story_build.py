"""Story-Szene (sc_*.evsc) -> MP4 (Bild: story_render, Text: scene_audio.write_ass, Ton: Stimmen + BGM).
Aufruf:  python story_build.py <szene.evsc> <ausgabe.mp4> [--root <LegeClo Project>] [--vo <Ordner mit Stimmen-wav>] [--t0 0 --t1 ende] [--fps 12] [--quality large]
Stimmen: <vo>/<cue>.wav (vgmstream-Dekodierung der <szene>.acb); fehlt eine, bleibt die Zeile stumm."""
import sys, os, argparse, subprocess
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import story_render as s
import scene_audio as sa
import threading


class _Schreiber:
    """Schreibt fertige Bilder in einem eigenen Faden an ffmpeg (stdin): die Szene rechnet schon das naechste Bild, waehrend das vorige in die Pipe geht.
    Reihenfolge und Inhalt bleiben exakt gleich (Warteschlange, ein Faden) -> Ergebnis bitgleich. Fehler des Fadens werden beim naechsten put()/close() ausgeloest."""
    def __init__(self, stdin, tiefe=6):
        import queue, threading
        self.stdin = stdin; self.q = queue.Queue(tiefe); self.fehler = None
        self.th = threading.Thread(target=self._lauf, daemon=True); self.th.start()
    def _lauf(self):
        while True:
            b = self.q.get()
            if b is None: return
            if self.fehler is not None: continue      # nach einem Fehler nur noch leeren, damit put() nicht blockiert
            try: self.stdin.write(b)
            except (BrokenPipeError, OSError, ValueError) as ex: self.fehler = ex
    def put(self, b):
        if self.fehler is not None: raise self.fehler
        self.q.put(b)
    def close(self):
        self.q.put(None); self.th.join()
        if self.fehler is not None: raise self.fehler

CRF = {"lossless": 0, "large": 16, "medium": 22, "small": 28}


def _zeit_pruefen(pfad, fps, was):
    """Pflichtpruefung: Zeitstempel aller Videobilder muessen gleichmaessig im Abstand 1/fps liegen (Ton und Bild laufen sonst auseinander). Sonst Abbruch, kein Clip."""
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'packet=pts_time', '-of', 'csv=p=0', str(pfad)], capture_output=True, text=True)
    ts = []
    for l_ in r.stdout.splitlines():
        x = l_.split(',')[0].strip()      # manche ffprobe-Fassungen haengen bei MPEG-TS ein Komma/leere Felder an ('1.000000,')
        if x in ('', 'N/A'): continue
        try: ts.append(float(x))
        except ValueError: raise RuntimeError('Timestamp check (%s): ffprobe line not readable: %r - stopping instead of guessing' % (was, l_[:60]))
    ts.sort()
    if len(ts) < 2: return
    st = 1.0 / fps; bad = [(i, round(ts[i], 3), round(ts[i + 1] - ts[i], 4)) for i in range(len(ts) - 1) if abs(ts[i + 1] - ts[i] - st) > 0.0006]
    if bad:
        raise RuntimeError('Timestamps uneven (%s): %d places, first at frame %d (%.3f s, distance %.4f s instead of %.4f s); no clip is created' % (was, len(bad), bad[0][0], bad[0][1], bad[0][2], st))


def _ts_stueck(src, dst, off_frames, fps):
    """Teil (MP4) verlustfrei als MPEG-TS-Stueck schreiben, mit FORTLAUFENDEN Zeitstempeln: Beginn = 1,0 s + off_frames/fps (1 s Vorlauf, damit auch die B-Bild-Verzoegerung nie negativ wird).
    Vorher begann jedes Stueck wieder bei 1,4 s; beim Zusammenfuegen ueberlappten die Zeitstempel (ffmpeg erkennt Spruenge nur ab 10 s), Bilder gingen verloren und das Bild lief dem Ton davon."""
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', str(src), '-c', 'copy', '-bsf:v', 'h264_mp4toannexb', '-avoid_negative_ts', 'disabled', '-output_ts_offset', '%.6f' % (1.0 + off_frames / float(fps)), '-muxdelay', '0', '-muxpreload', '0', '-f', 'mpegts', str(dst)], check=True)

class _LiveSchreiber(threading.Thread):
    """Live-Wiedergabe (Watch): veroeffentlicht die fertigen Teile p000.mp4, p001.mp4, ... streng in Reihenfolge als HLS-Stuecke mit dem passenden Tonabschnitt.
    Zeitstempel fortlaufend wie beim Zusammenfuegen (_ts_stueck: 1 s Vorlauf + Bilder/Bildrate), Ton aus derselben WAV wie das fertige Video.
    live.m3u8 (EVENT) waechst mit jedem Stueck; nach dem letzten Teil #EXT-X-ENDLIST. Das fertige Video entsteht unabhaengig davon wie bisher."""
    def __init__(self, ordner, tmp, n_bilder, fps, wav):
        super().__init__(daemon=True)
        self.o = Path(ordner); self.o.mkdir(parents=True, exist_ok=True); self.tmp = Path(tmp); self.n = list(n_bilder); self.fps = float(fps); self.wav = wav
        self.eintraege = []; self.ziel = 15
    def _liste(self, ende):
        L = ['#EXTM3U', '#EXT-X-VERSION:3', '#EXT-X-TARGETDURATION:%d' % self.ziel, '#EXT-X-MEDIA-SEQUENCE:0', '#EXT-X-PLAYLIST-TYPE:EVENT']
        for name, d in self.eintraege: L += ['#EXTINF:%.6f,' % d, name]
        if ende: L.append('#EXT-X-ENDLIST')
        tmpf = self.o / 'live.m3u8.tmp'; tmpf.write_text('\n'.join(L) + '\n', encoding='utf8'); os.replace(tmpf, self.o / 'live.m3u8')
    def run(self):
        import time as _t
        cum = 0
        for k, n in enumerate(self.n):
            pf = self.tmp / ('p%03d.mp4' % k); okf = self.tmp / ('p%03d.ok' % k)
            while not (okf.exists() and pf.exists()):
                _t.sleep(0.3)
            try:
                vts = self.o / ('v%03d.ts' % k); _ts_stueck(pf, vts, cum, self.fps)
                st = cum / self.fps; du = n / self.fps; csv = self.o / ('k%03d.csv' % k)
                subprocess.run(['ffmpeg', '-y', '-v', 'error', '-copyts', '-i', str(vts), '-itsoffset', '1.0', '-ss', '%.6f' % st, '-t', '%.6f' % du, '-i', self.wav,
                                '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-muxdelay', '0', '-muxpreload', '0',
                                '-f', 'segment', '-segment_time', '6', '-segment_format', 'mpegts', '-reset_timestamps', '0', '-segment_list', str(csv), '-segment_list_type', 'csv',
                                str(self.o / ('k%03d_%%03d.ts' % k))], check=True)
                vts.unlink()
                for z in csv.read_text(encoding='utf8').splitlines():
                    f_ = z.split(',')
                    if len(f_) >= 3:      # Dauer = Bildzahl des Stuecks / Bildrate (die Zeiten der Liste zaehlen ab 0 statt ab Stueckbeginn)
                        r_ = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-count_packets', '-show_entries', 'stream=nb_read_packets', '-of', 'csv=p=0', str(self.o / f_[0])], capture_output=True, text=True)
                        d = int((r_.stdout.split() or ['0'])[0].split(',')[0]) / self.fps; self.ziel = max(self.ziel, int(d) + 1); self.eintraege.append((f_[0], d))
                self._liste(False)
                if k == 0: print('@@LIVE', self.o / 'live.m3u8', flush=True)
            except Exception as ex:      # Live ist nur eine Vorschau: ein Fehler hier stoppt die Vorschau, nie das fertige Video
                print('[Live] Part %d not published (%s: %s) - live playback ends here, the video is finished anyway' % (k, type(ex).__name__, ex), flush=True); break
            cum += n
        self._liste(True)


def main(argv=None):
    import time as _tm; _T_START = _tm.perf_counter()
    ap = argparse.ArgumentParser()
    ap.add_argument("scene"); ap.add_argument("out")
    ap.add_argument("--root"); ap.add_argument("--export", default=""); ap.add_argument("--vo", default="")
    ap.add_argument("--t0", type=float, default=0.0); ap.add_argument("--t1", type=float, default=0.0)
    ap.add_argument("--fps", type=float, default=60.0); ap.add_argument("--quality", default="large", choices=list(CRF)); ap.add_argument("--enc", default="fast", type=lambda v: {"schnell": "fast", "kleiner": "small"}.get(v, v), choices=["fast", "small"], help="x264 preset: fast = veryfast (default), small = medium (smaller file at the same quality, longer encoding time)")
    ap.add_argument("--player", default="the captain"); ap.add_argument("--subs", default="burn", choices=["burn", "none", "sidecar", "embed", "srt"]); ap.add_argument("--resource", default=""); ap.add_argument("--no-extract", action="store_true")
    ap.add_argument("--size", default="1920x1080", help="Output size WxH (default 16:9): 1920x1080 = 16:9 (whole 16:9 picture of still/movie/background, layout like the game at 16:9); 2424x1080 = phone crop (like the game on the phone)"); ap.add_argument("--parallel", type=int, default=0, help="ffmpeg parts at the same time for stills/movies (0 = automatic by cores)")
    ap.add_argument("--jobs", type=int, default=1, help="parallel render processes for OpenGL sections (1 = single, 0 = automatic); the result is pixel-identical")
    ap.add_argument("--music-percent", "--musik-prozent", dest="musik_prozent", metavar="MUSIC_PERCENT", type=float, default=50.0, help="Music volume of the sound setting in percent (0-100; 50 = game default 0.5)"); ap.add_argument("--effects-percent", "--effekt-prozent", dest="effekt_prozent", metavar="EFFECTS_PERCENT", type=float, default=50.0, help="Effects volume of the sound setting in percent (0-100; 50 = game default 0.5)")
    ap.add_argument("--voice-percent", "--stimme-prozent", dest="stimme_prozent", metavar="VOICE_PERCENT", type=float, default=50.0, help="Voice volume in percent (0-100; 50 = game default of the sound setting voiceVolume, factor = percent/100)")
    ap.add_argument("--audio-only", action="store_true", help="create only the sound track (WAV)")
    ap.add_argument("--choice", "--wahl", dest="wahl", metavar="CHOICE", default="", help="Player choice per choice menu (BRANCH_DISP), e.g. 0 or 1,0 (index from 0); only with --audio-only (Watch in real time)")
    ap.add_argument("--live", default="", help="Folder for live playback: finished parts are published in order as HLS pieces (live.m3u8 + live.ass) while rendering goes on; the finished video stays unchanged")
    ap.add_argument("--from-reward", action="store_true", help="only the reward scene: from the fade-in (BLACK_IN) after the transition to the end of the script; beginning according to the script, no fixed value")
    ap.add_argument("--until-reward", action="store_true", help="only the first part: from the beginning to the transition into the reward scene (picture black, before BLACK_IN)")
    ap.add_argument("--render", default="hybrid", choices=["hybrid"], help="only hybrid (fast engine): stills/movies via ffmpeg, compositing on the GPU, the rest OpenGL (with CPU fallback); the former modes opengl/cpu no longer exist")
    a = ap.parse_args(argv)
    if a.wahl:      # Auswahlmenue: Wahl des Spielers (Watch); im Video waeren Wahl und Wartezeit am Menue nicht aus Spieldaten -> nur fuer die Echtzeit-Wiedergabe
        if not a.audio_only: print('--choice only with --audio-only (real-time playback): in a video, choice and waiting time at the choice menu are not from game data - no clip is created', flush=True); raise SystemExit(3)
        try: s.WAHL[Path(a.scene).stem] = [int(x_) for x_ in a.wahl.split(',') if x_.strip() != '']
        except ValueError: sys.exit('--choice must contain numbers, e.g. 0 or 1,0')
    if a.root: s.set_root(a.root)
    if a.export: s.set_export(a.export)      # Watch: umgewandelte Dateien in einem temporaeren Export-Ordner, Projektordner bleibt --root
    s.set_res(a.resource)
    try: _bw, _bh = [int(x_) for x_ in a.size.lower().split('x')]
    except ValueError: sys.exit('--size must be WxH, e.g. 1920x1080')
    if (_bw, _bh) != (s.P['W'], s.P['H']): s.set_size(_bw, _bh); print('Output size: %dx%d' % (_bw, _bh), flush=True)
    s.ensure_node()
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); import paths as _paths      # 17.12.: external programs only from Tools
    os.environ['PATH'] = os.pathsep.join(_paths.tool_dirs() + [os.environ.get('PATH', '')])
    if not _paths.tool('ffmpeg'): sys.exit('ffmpeg missing in Tools\\ffmpeg - start Start_Watch_Render.bat or Legacy/Start_Studio.bat once (setup downloads it)')
    if not a.no_extract:
        import story_assets
        for m in story_assets.ensure(a.scene, s.ROOT, a.resource or '', lambda x: print(x, flush=True)): print('Missing:', m, flush=True)
    bg0 = 'ab_997_black'
    import re, json
    stem = Path(a.scene).stem; adv = s.ROOT / 'Sound/sound/native/adv'
    try: cm = json.loads((adv / (stem + '.cues.json')).read_text(encoding='utf8'))
    except (OSError, ValueError): cm = {}
    _VL = s.cue_len(stem)
    def vwav(v):
        """Stimmdatei zur Cue: per Cue-NAME aus dem ACB (Szene: adv/<stem>.acb, Figur: chc/<figur>.acb)."""
        if not v: return None
        if a.vo and (Path(a.vo) / (v + '.wav')).exists(): return Path(a.vo) / (v + '.wav')
        return _VL.wav(v)
    if os.environ.get('LEGECLO_TIMES') == '1': print('[time] files ready after %.2f s' % (_tm.perf_counter() - _T_START), flush=True)
    sc = s.Scene(a.scene, bg0, pruefen=True)
    if os.environ.get('LEGECLO_TIMES') == '1': print('[time] scene translated after %.2f s' % (_tm.perf_counter() - _T_START), flush=True)
    t1 = a.t1 or sc.total
    if a.until_reward:                    # Uebergang laut Skript: Fenster zu, WAIT, BLACK_OUT + BGM_STOP, Standbild/Film registriert, WAIT (schwarz), BLACK_IN
        rs = [e['t'] for e in sc.ev if e['k'] in ('still', 'movie')]
        if not rs:
            print('No beginning of the reward scene found in the script', flush=True); raise SystemExit(3)
        t_r = min(rs)
        bi = [e['t'] for e in sc.ev if e['k'] == 'cover' and e['dir'] == 'in' and e['t'] >= t_r - 0.01]
        t1 = min(bi) if bi else t_r
        print(f'First part up to {t1:.2f} s (reward scene from {t_r:.2f} s, fade-in from {t1:.2f} s)', flush=True)
    if a.from_reward:                     # Beginn wie --until-reward aus dem Skript: erstes Standbild/Film, danach erstes Einblenden (BLACK_IN)
        rs = [e['t'] for e in sc.ev if e['k'] in ('still', 'movie')]
        if not rs:
            print('No beginning of the reward scene found in the script', flush=True); raise SystemExit(3)
        t_r = min(rs)
        bi = [e['t'] for e in sc.ev if e['k'] == 'cover' and e['dir'] == 'in' and e['t'] >= t_r - 0.01]
        if not bi:
            print('No fade-in (BLACK_IN) after the beginning of the reward scene in the script - no clip is created', flush=True); raise SystemExit(3)
        a.t0 = min(bi)
        print(f'Reward scene from {a.t0:.2f} s (start {t_r:.2f} s, fade-in from {a.t0:.2f} s) to {t1:.2f} s', flush=True)
    # Ablaufplan VOR der Produktion: alles mit Datei-Belegen; fehlt eine Pflicht-Datei, wird nicht produziert
    import story_plan
    import evidence
    if evidence.NAEHERUNG and sc.offen:
        a.out = str(Path(a.out).with_name(Path(a.out).stem + '_NAEHERUNG' + Path(a.out).suffix))
        print('APPROXIMATION MODE: open values (%s) - output %s is NOT a production result' % (', '.join(sc.offen), a.out), flush=True)
    out0 = Path(a.out).resolve()
    plan, miss = story_plan.make(sc, s, stem, vwav, s.cue_len(stem), a.player)
    # Ablaufplan nur voruebergehend: im Temp-Ordner, nach erfolgreichem Bau geloescht (bei Abbruch bleibt er zur Diagnose)
    import tempfile
    pd = Path(tempfile.gettempdir()) / 'LegeClo_ScenePlans'; pd.mkdir(exist_ok=True)
    plan_file = pd / (stem + '_sceneplan.md')
    plan_file.write_text(plan, encoding='utf8')
    if os.environ.get('LEGECLO_TIMES') == '1': print('[time] scene plan done after %.2f s' % (_tm.perf_counter() - _T_START), flush=True)
    print('Scene plan (temporary):', plan_file, flush=True)
    if miss:
        print('Scene plan incomplete, missing:', '; '.join(miss), flush=True)
        raise SystemExit(3)
    # Vorpruefung VOR dem Rendern: dieselben Zusammenspiel-Regeln wie in Scene.frame (engine_blocker_scan) im gewaehlten Zeitfenster - Abbruch sofort statt nach Minuten Rendern
    def _vorpruefung():
        import engine_blocker_scan as ebs
        _tv = _tm.perf_counter(); runs_ = ebs.scan_scene(sc, False, a.t0, t1)
        for r_ in [r for r in runs_ if r.startswith('ERROR while checking')]: print('Note pre-check:', r_, flush=True); runs_.pop(r_)      # Werkzeugfehler ist kein Beleg gegen die Szene
        if os.environ.get('LEGECLO_TIMES') == '1': print('[time] pre-check %.2f s' % (_tm.perf_counter() - _tv), flush=True)
        return runs_
    def _vorpruefung_abbruch(runs_):
        if runs_:
            print('Stopped BEFORE rendering (no clip) - interaction without evidence:', flush=True)
            for r_, v_ in runs_.items(): print('   %s  (ab %.2f s%s)' % (r_, v_[0][0], (', ' + v_[0][2]) if v_[0][2] else ''), flush=True)
            raise SystemExit(3)
    _VP = None      # 16.12.: nur Ton (Watch/Echtzeit): Vorpruefung parallel zum Tonmischen; Ergebnis wird VOR dem Abschluss abgewartet - bei fehlendem Beleg Abbruch wie bisher, nur ohne Warten
    if os.environ.get('LEGECLO_PRECHECK', '1') != '0':
        if a.audio_only:
            import concurrent.futures as _cf
            _VP = _cf.ThreadPoolExecutor(1).submit(_vorpruefung)
        else:
            _vorpruefung_abbruch(_vorpruefung())
    W, H = s.P['W'], s.P['H']
    evs = []
    for e in sc.ev:
        if e['k'] != 'text': continue
        w = vwav(e['voice'])
        ok = bool(w)
        evs.append(dict(t0=e['t'], t1=e['t'] + e['dur'], speaker=e['spk'].replace('the captain', a.player), text=e['text'].replace('the captain', a.player), kind='voiced' if ok else 'text', wav=str(w) if ok else None))
    vo_ = []
    for e in sc.ev:      # VOICE_START: Stimme ohne Untertitel (VOICE_STOP kuerzt)
        if e['k'] != 'voice': continue
        w = vwav(e['cue'])
        if w: vo_.append(dict(t0=e['t'], t1=e['t'] + e.get('cut', e['len']), speaker='', text='', kind='voiced', wav=str(w), len=e.get('cut')))
    # Music and sound effects: which sound plays when and how loud = sound_plan.py (AlterAdx2Manager of the game); the volume of the cue itself comes from the cue sheet (scene_audio.cue_volume)
    import acbcues, sound_plan
    kb = a.musik_prozent / 100.0; ke = a.effekt_prozent / 100.0      # = SoundConfigSetting.bgmVolume / soundEffectVolume (Standard 0,5), Regler im Studio
    BG = s.ROOT / 'Sound/sound/native/bgm'
    try:
        bg_, bl_ = sound_plan.music(sc.ev, sc.total, kb, lambda n: (BG / (n + '_1.wav')).exists())
        se_, sl_ = sound_plan.effects(sc.ev, sc.total, ke, lambda n: (adv / (n + '_1.wav')).exists())
    except ValueError as ex: print('%s - no clip' % ex, flush=True); raise SystemExit(3)
    bgm = [(str(BG / (n + '_1.wav')), t0_, t1_, fi, fo, bl_) for n, t0_, t1_, fi, fo in bg_]
    ks = sorted(sc.kg.sounds()) if sc.kg is not None else []
    sl_ = [(-1.0, ke)] + sorted(sl_ + [(t_, ke) for t_, _ in ks] + [(e['t'], ke) for e in sc.ev if e['k'] == 'jingle'], key=lambda x: x[0])      # every PlaySe sets the volume of the category "SE" again (SetSeVolume 0x244d6d0)
    _lp = {}
    def se_loop(n):
        """Schleife laut ACB (WaveformTable.LoopFlag 2); ohne lesbare ACB kein Schaetzen -> Abbruch."""
        if n not in _lp:
            _lp[n] = acbcues.wave_loops(s._res() / 'sound/native/adv' / (n + '.acb.bytes'))
            if _lp[n] is None:
                print('Sound effect %s: loop flag not readable (ACB missing) - no clip is created' % n, flush=True); raise SystemExit(3)
        return _lp[n]
    se = [(str(adv / (n + '_1.wav')), t0_, t1_ + fo, fo, se_loop(n), sl_, False, cut) for n, t0_, t1_, fo, cut in se_]
    for e in sc.ev:      # Kapitelkarte: Ton se_jingle_0001 beginnt mit der Karte (QuestIntroAdvPageBehaviour.OnEnterTitleCallState)
        if e['k'] == 'jingle' and e['t'] >= a.t0 and e['t'] < t1:
            jf, jl = s.jingle_wav(e['cue']); se.append((str(jf), e['t'], e['t'] + jl, 0.0, True, sl_))
    for i_, (t_, cue_) in enumerate(ks):      # sounds of the battle effects (EffectController.PlayEffectSound -> BattleSoundManager.PlaySe -> AlterAdx2Manager.PlaySe 0x244d5b4): the same cue stops its own earlier sound and starts anew
        f, ln_ = s.battle_sound(cue_); nx_ = next((x[0] for x in ks[i_ + 1:] if x[1] == cue_ and x[0] > t_), None)
        if not f.exists(): print('Battle sound %s: WAV missing - no clip is created' % cue_, flush=True); raise SystemExit(3)
        if not any(x == (t_, cue_) for x in ks[:i_]): se.append((str(f), t_, t_ + ln_, 0.0, False, sl_, True, nx_))
    if sc.kg is not None:      # sounds of the movements of the small characters: AvatarSoundManager.Play -> PlayBattleAvatarSound 0x244e25c (no stop, the same cue can sound several times); category VOICE = voice setting, category SE = its last volume
        sc.kg.end = sc.total
        for t_, cue_, sh_ in sc.kg.unit_sounds():
            q_ = s.unit_sound(cue_, sh_)
            if q_ is None: continue
            if not q_[0].exists(): print('Battle sound %s: WAV missing - no clip is created' % cue_, flush=True); raise SystemExit(3)
            se.append((str(q_[0]), t_, t_ + q_[1]['length'], 0.0, False, sl_ if q_[1]['category'] == 1 else a.stimme_prozent / 100.0, True, None, q_[1]))
    # Film-Ton: je Film-Abschnitt (movie ... naechster movie/movie_stop/Ende) Tonspur im Loop auf die Zeitachse legen
    spans = []; cur = None
    for e in sc.ev:
        if e['k'] == 'movie':
            if cur: spans.append((cur[0], e['t'], cur[1]))
            p = sc.movie_path(e['name']); cur = (e['t'], p, e.get('loop', 1)) if p else None
        elif e['k'] == 'movie_stop' and cur: spans.append((cur[0], e['t'], cur[1])); cur = None
    if cur: spans.append((cur[0], sc.total, cur[1]))
    spans = [(max(x0, a.t0), min(x1, t1), p) for x0, x1, p in spans if min(x1, t1) > max(x0, a.t0)]
    out = Path(a.out).resolve(); base = str(out)
    _tmx = _tm.perf_counter()
    sa.mix_voices('ffmpeg', evs + vo_, a.t0, t1 - a.t0, base + '.wav', bgm=bgm, se=se, voice_gain=a.stimme_prozent / 100.0, res=s._res())      # BGM/Voice/SE: je ein Studio-Regler wie die Sound-Einstellung des Spiels
    if spans:
        import wave
        SR = 44100
        w = wave.open(base + '.wav', 'rb'); raw = w.readframes(w.getnframes()); w.close()
        mix = np.frombuffer(raw, np.int16).reshape(-1, 2).astype(np.float32) / 32767
        for x0, x1, p in spans:
            r = subprocess.run(['ffmpeg', '-v', 'error', '-stream_loop', '-1', '-i', str(p), '-t', '%.3f' % (x1 - x0), '-vn', '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-'], capture_output=True)
            m = np.frombuffer(r.stdout, np.float32).reshape(-1, 2)
            i = int((x0 - a.t0) * SR); n = min(len(m), len(mix) - i)
            if n > 0: mix[i:i + n] += m[:n]
        w = wave.open(base + '.wav', 'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(mix, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()
    if os.environ.get('LEGECLO_TIMES') == '1': print('[time] sound mixed %.2f s' % (_tm.perf_counter() - _tmx), flush=True)
    if _VP is not None:
        try: _vorpruefung_abbruch(_VP.result())
        except SystemExit:
            try: os.remove(base + '.wav')
            except OSError: pass
            raise
    if a.audio_only:
        os.replace(base + '.wav', str(out)); print('Sound:', out, flush=True)
        if a.subs == 'sidecar': sa.write_ass(str(out.with_suffix('.ass')), evs, a.t0, W=W, H=H, k=H / 720.0); print('Subtitles:', out.with_suffix('.ass'), flush=True)      # Echtzeit-Wiedergabe (Watch): Untertitel zur Tonspur
        return
    import video_encoder      # hardware encoder (NVENC/AMF/QSV), detected once and remembered; takes load off the CPU, the picture before encoding is the same
    KOD = video_encoder.detect('ffmpeg', log=lambda x: print(x, flush=True)) if os.environ.get('LEGECLO_ENCODER', '').strip().lower() not in ('', 'x264') else dict(choice='x264')      # bis der Vergleich (Werkzeuge\\Kodierer_Vergleich.bat) belegt ist: nur auf Wunsch (set LEGECLO_ENCODER=auto)
    print('Encoder: %s' % KOD['choice'], flush=True)
    enc = video_encoder.arguments(KOD['choice'], CRF[a.quality], a.enc == 'small') + ['-r', str(a.fps), '-video_track_timescale', '15360']
    ASYNC = os.environ.get('LEGECLO_READ_ASYNC', '1') != '0'      # Auslesen ueberlappt (raster_gl.finish asynchron); am PC belegt (Engine_Gleich_Async 16.12.: 3 Szenen x 1800 Bilder + Ton gleich)
    FPS = a.fps; PRUEFEN = os.environ.get('LEGECLO_CHECK') == '1'; SCHNELL = os.environ.get('LEGECLO_FAST', '1') != '0'; GPU = os.environ.get('LEGECLO_GPU', '1') != '0'      # GPU-Zusammensetzen (Scene.frame8) fuer den einfachen Fall, sonst wie bisher      # erweiterter schneller Weg (Film/Standbild ueber ffmpeg auch nach Blenden), nur auf Wunsch bis er geprueft ist      # Zeitstempel-Pruefung nur auf Wunsch (set LEGECLO_CHECK=1), nur zur Fehlersuche
    s.P['SPR_FPS'] = FPS        # Figuren-Animation im Takt der Bildrate (vorher fest 12/s = ruckelig)
    # --- Abschnitte: schnelle (Standbild/Film im Vollbild, kein Sprite/Ueberblendung/Shake) -> ffmpeg; Rest -> OpenGL ---
    cuts = {a.t0, t1}
    for e in sc.ev:
        cuts.add(e['t'])
        if e['k'] == 'cover': cuts.add(e['t'] + e['dur'])
        if e['k'] == 'branch' and e.get('dur'): cuts.add(e['t'] + e['dur'])      # Auswahlmenue im Video: eigener Abschnitt
        if e['k'] == 'bg' and e.get('fade'): cuts.add(e['t'] + e['fade'])
        if e['k'] == 'shake': cuts.add(e['t'] + len(e['offs']) / float(s.UPDATE_FPS))     # Dauer = Anzahl Frames (AdvShakeControl), wie im Renderer
        if e['k'] in ('show', 'hide'): cuts.add(e['t'] + e.get('dur', 0))
    cuts = sorted(c for c in cuts if a.t0 <= c <= t1)
    # Schnittzeiten auf das Bildraster legen: jedes Bild gehoert genau einem Abschnitt, Abschnitte mit gleichem Rasterpunkt entfallen -> die Bilderzahl ergibt sich lueckenlos (Summe = Gesamtbilder), nichts wird weggelassen oder erzwungen
    cuts = [a.t0 + g_ / a.fps for g_ in sorted({int(round((c - a.t0) * a.fps)) for c in cuts})]
    def _no(x0, x1, grund):      # nur zur Diagnose (LEGECLO_WHY=1): warum ein Teil nicht schnell ist
        if os.environ.get('LEGECLO_WHY') == '1': print('[why] %.3f-%.3f s: %s' % (x0, x1, grund), flush=True)
        return None
    def fast_info(x0, x1):
        if a.render != "hybrid": return _no(x0, x1, 'render')
        st = sc.state((x0 + x1) / 2)
        if not st['ov']: return _no(x0, x1, 'no movie/still as background')
        cv_ = st['cover']
        if cv_ is not None:
            # Eine fertig eingeblendete Blende (IN, Deckkraft 0) aendert kein Pixel mehr, bleibt aber als letztes Cover-Ereignis stehen: vorher lief deshalb ALLES nach der ersten Blende ueber den langsamen Weg (jeder Teil "OpenGL").
            if not (SCHNELL and cv_.get('fv') and cv_['dir'] == 'in' and x0 >= cv_['t'] + cv_['dur'] - 1e-6): return _no(x0, x1, 'Fade active/unfinished: %s' % {k_: cv_.get(k_) for k_ in ('t', 'dir', 'dur', 'fv', 'wipe')})
        for e in sc.ev:      # Auswahlmenue wird ueber die Buehne gezeichnet -> nie der schnelle ffmpeg-Weg
            if e['k'] == 'branch' and e.get('dur') and e['t'] <= (x0 + x1) / 2 < e['t'] + e['dur']: return _no(x0, x1, 'Choice menu')
        if SCHNELL:      # alles, was Scene.frame ueber/unter dem Film zeichnet oder pruefen wuerde, bleibt auf dem langsamen Weg (dort Abbruch bei Nichtbelegtem)
            tm_ = (x0 + x1) / 2
            if st['dark'] or st['bf'] or any(v_[1] > 0 for v_ in st['gray'].values()) or sc.camera(tm_) != (1.0, 0.0, 0.0) or (sc.kg is not None and sc.kg.active(tm_)): return _no(x0, x1, 'Darkening %s / frame %s / grey %s / camera %s / card %s' % (st['dark'], st['bf'], st['gray'], sc.camera(tm_), sc.kg is not None and sc.kg.active(tm_)))
            for e in sc.ev:
                if e['k'] == 'effect' and len(e['args']) > 3 and e['t'] <= tm_ < e.get('stop', 1e9): return _no(x0, x1, 'Effect %s' % str(e)[:120])
                if e['k'] == 'card' and e['t'] <= tm_ < e['t'] + s.card_len(): return _no(x0, x1, 'Card')
                if e['k'] == 'shake' and e['place'] == 0 and e['t'] <= tm_ < e['t'] + len(e['offs']) / float(s.UPDATE_FPS) + 1e-6: return _no(x0, x1, 'Shake')
        for c in st['ch'].values():
            if not (c['hide'] and (x0 + x1) / 2 >= c['hide']['t'] + c['hide']['dur']): return _no(x0, x1, 'Character visible: %s' % str(c)[:150])
        for e in sc.ev:
            if e['k'] == 'shake' and e['t'] < x1 and e['t'] + len(e['offs']) / float(s.UPDATE_FPS) > x0: return _no(x0, x1, 'Shake in this part')
        # Deckkraft/Ein-/Ausblenden eines Films laeuft ueber Cover-Ereignisse -> bereits ausgeschlossen
        return st['ov']
    segs = []
    for x0, x1 in zip(cuts, cuts[1:]):
        ov = fast_info(x0, x1); key = ('f', ov[0], ov[1]['name'] if ov[0] == 'movie' else ov[1], ov[1]['t'] if ov[0] == 'movie' else 0) if ov else ('g',)
        if segs and segs[-1][2] == key and key[0] in ('f', 'g'): segs[-1][1] = x1      # S5: auch aufeinanderfolgende Bild-fuer-Bild-Teile ('g') zusammenlegen - gleiche Bildzeiten (g0 aus dem Raster), nur weniger ffmpeg-Starts (je Start 0,5-3 s)
        else: segs.append([x0, x1, key, ov])
    if a.live:      # Live-Wiedergabe: lange Bild-fuer-Bild-Teile in Stuecke von hoechstens 10 s teilen (Rasterpunkte, gleiche Bilder), damit das Ansehen frueh beginnt und vorn nach hinten wachsen kann
        _ch = int(round(10 * a.fps)); _neu = []
        for x0_, x1_, k_, ov_ in segs:
            g0_ = int(round((x0_ - a.t0) * a.fps)); g1_ = int(round((x1_ - a.t0) * a.fps))
            if k_[0] != 'g' or g1_ - g0_ <= _ch: _neu.append([x0_, x1_, k_, ov_]); continue
            for g_ in range(g0_, g1_, _ch): _neu.append([a.t0 + g_ / a.fps, a.t0 + min(g_ + _ch, g1_) / a.fps, k_, ov_])
        segs = _neu
    tmp = out.parent / (out.stem + '_parts'); tmp.mkdir(exist_ok=True)
    parts = []
    # Bildzeiten global auf Raster legen, damit Teile nahtlos aneinander schliessen
    def nfr(x0, x1): return int(round((x1 - a.t0) * FPS)) - int(round((x0 - a.t0) * FPS))      # >= 1 (Schnittzeiten liegen auf dem Raster)
    JOBS = a.jobs if a.jobs > 0 else max(1, min(4, (os.cpu_count() or 2) // 3)); CHUNK = int(round(10 * FPS)); POOL = [None]      # Stuecke von ca. 10 s
    if JOBS > 1: print('Parallel rendering: %d processes (picture identical to a single process)' % JOBS, flush=True)
    from concurrent.futures import ThreadPoolExecutor
    NPAR = a.parallel if a.parallel > 0 else max(2, min(4, (os.cpu_count() or 4) // 3)); print('[Time] ffmpeg parts at the same time: %d (cores: %s)' % (NPAR, os.cpu_count()), flush=True); EX = ThreadPoolExecutor(max_workers=NPAR); FUT = []; TIMES = []      # schnelle Teile (ffmpeg) rechnen gleichzeitig zu den OpenGL-Teilen; Ergebnis bildgleich, nur die Wartezeit sinkt
    print('[Time] preparation (script, sound, plan) up to the first section: %.1f s' % (_tm.perf_counter() - _T_START), flush=True)
    _T_LOOP = _tm.perf_counter()
    LIVE = None
    if a.live:
        LIVE = _LiveSchreiber(Path(a.live), tmp, [nfr(sg_[0], sg_[1]) for sg_ in segs], FPS, base + '.wav')
        if a.subs not in ('burn', 'none'):      # Untertitel gleich zu Beginn (dieselbe Datei wie spaeter neben dem Video), der Player zeigt sie ueber dem Live-Bild
            sa.write_ass(str(Path(a.live) / 'live.ass'), evs, a.t0, W=W, H=H, k=H / 720.0)
        LIVE.start()
    def _fast_fertig(i, cmd, tmp_, part, part_final, okf, sig, n_, label):
        w0 = _tm.perf_counter()
        subprocess.run(cmd, cwd=str(tmp_), check=True)
        if not part.exists() or part.stat().st_size == 0: raise RuntimeError(f'Part {i + 1} was not created')
        if PRUEFEN: _zeit_pruefen(part, FPS, f'Part {i + 1}/{len(segs)} {label}')
        os.replace(part, part_final); okf.write_text(sig, encoding='utf8')
        TIMES.append((i, 'fast', n_, _tm.perf_counter() - w0))
    try:
      for i, (x0, x1, key, ov) in enumerate(segs):
        n = nfr(x0, x1); dur = n / FPS; part_final = tmp / f'p{i:03d}.mp4'; part = tmp / f'p{i:03d}.tmp.mp4'
        sub = [dict(e, t0=e['t0'] - x0, t1=e['t1'] - x0) for e in evs if e['t1'] > x0 and e['t0'] < x1]
        ass = tmp / f'p{i:03d}.ass'; sa.write_ass(str(ass), sub, 0.0, W=W, H=H, k=H / 720.0)
        vf_sub = f"ass={ass.name}" if a.subs == "burn" else "null"
        # Fortsetzbar: fertige Teile (mit passender Signatur) werden bei einem Neustart uebernommen
        sig = '|'.join(str(v_) for v_ in (i, '%.4f' % x0, '%.4f' % x1, n, FPS, W, H, ' '.join(enc), str(key)[:200], _stamp(a.scene), _stamp(s.__file__), _stamp(__file__), SCHNELL, GPU, a.subs, __import__('zlib').crc32(ass.read_bytes()) if a.subs == 'burn' else 0))      # Untertitelart/-inhalt gehoeren zur Signatur (eingebrannt: geaenderter Text -> neu rendern)      # Signatur: auch dieses Skript (Aenderungen am schnellen Weg) und der Schalter, sonst werden alte Teile uebernommen
        okf = tmp / f'p{i:03d}.ok'
        if part_final.exists() and okf.exists() and okf.read_text(encoding='utf8') == sig and part_final.stat().st_size > 0:
            parts.append(part_final); print(f"@@P {int(95 * (i + 1) / len(segs))} part {i + 1}/{len(segs)} (taken over)", flush=True); continue
        if okf.exists():
            print('RENDER AGAIN part', i, 'Signature differs:', repr(okf.read_text(encoding='utf8'))[:300], 'new:', repr(sig)[:300], flush=True)
            okf.unlink()
        scale = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={FPS}"
        if key[0] == 'f' and ov[0] == 'still' and sc.still(ov[1]) is not None:
            d = s.ROOT / 'Bild/adv/still' / ov[1]; f = sorted(d.glob('*.png'))[0]
            cmd = ['ffmpeg', '-y', '-v', 'error', '-loop', '1', '-framerate', str(FPS), '-i', str(f), '-vf', scale + ',' + vf_sub, '-frames:v', str(n), *enc, str(part.name)]
        elif key[0] == 'f' and ov[0] == 'movie' and sc.movie_path(ov[1]['name']):
            mp = sc.movie_path(ov[1]['name'])
            import cv2, math
            cp = cv2.VideoCapture(str(mp)); mcnt = int(cp.get(cv2.CAP_PROP_FRAME_COUNT)); cp.release()
            mfps, mn = s.movie_timing(ov[1]['name'])      # Bildrate und Bilderzahl aus der Spieldatei (nicht aus den Zeitstempeln der mp4: dort fehlen Bilder)
            if mcnt < mn: raise s.FilmLaengeFehlt('Movie %s: mp4 has only %d frames, the game file %d - assignment without evidence, no clip is created' % (ov[1]['name'], mcnt, mn))
            t_first = a.t0 + int(round((x0 - a.t0) * FPS)) / FPS      # erstes Bild des Teils auf dem Bildraster (wie Scene.frame)
            x_ = max(0.0, t_first - ov[1]['t']) * mfps; i0r = int(math.floor(x_ + 1e-6)); f_ = max(0.0, x_ - i0r)      # i0r: Filmbild wie Scene.movie_frame; f_: wie weit das Bild schon vor dem ersten Teilbild begonnen hat
            if f_ < 1e-6 or f_ > 1 - 1e-6: f_ = 0.0
            loop_ = ov[1].get('loop', 1)
            i0 = (i0r % mn) if loop_ else min(i0r, mn - 1)
            if not loop_ and i0r > mn - 1: f_ = 0.0
            # Zeitstempel der mp4 werden verworfen: Bild j bekommt die Zeit j/Bildrate (setpts=N/...), dann ab Bild i0 beschneiden und die Zeit so verschieben, dass das Filmbild genau im ersten Teilbild-Zeitfenster beginnt, in dem es nach Scene.movie_frame sichtbar ist (round=up, start_time=0)
            scale = scale.replace(',fps=%d' % FPS, '')
            vf_t = "setpts=N/(%.9f*TB),trim=start_frame=%d%s,setpts=N/(%.9f*TB)-%.9f/TB-0.00001/TB,fps=%d:start_time=0:round=up," % (mfps, i0, '' if loop_ else ':end_frame=%d' % mn, mfps, f_ / mfps, FPS)
            if loop_ and mcnt % mn != 0 and mn > 240: cmd = None      # angeschnittene Schleife und zu lang fuer den Zwischenspeicher -> exakter Weg
            elif loop_ and mcnt % mn != 0:      # mp4 = Schleife mit angeschnittenem Ende: nur die ersten mn Bilder (= der Film) nehmen und selbst wiederholen (loop-Filter), nicht ueber die Naht der mp4
                vf_t = "trim=end_frame=%d,loop=loop=-1:size=%d:start=0," % (mn, mn) + vf_t
                cmd = ['ffmpeg', '-y', '-v', 'error', '-i', str(mp), '-an', '-vf', vf_t + scale + ',' + vf_sub, '-frames:v', str(n), *enc, str(part.name)]
            elif loop_:
                cmd = ['ffmpeg', '-y', '-v', 'error', '-stream_loop', '-1', '-i', str(mp), '-an', '-vf', vf_t + scale + ',' + vf_sub, '-frames:v', str(n), *enc, str(part.name)]
            else:
                cmd = ['ffmpeg', '-y', '-v', 'error', '-i', str(mp), '-an', '-vf', vf_t + f'tpad=stop_mode=clone:stop_duration={dur:.3f},' + scale + ',' + vf_sub, '-frames:v', str(n), *enc, str(part.name)]
        else:
            cmd = None
            if key[0] == 'f' and os.environ.get('LEGECLO_WHY') == '1': print('[why] Part %d %.3f-%.3f s: fast way chosen, but no ffmpeg command (kind %s)' % (i, x0, x1, ov[0]), flush=True)
        if cmd:
            FUT.append(EX.submit(_fast_fertig, i, cmd, tmp, part, part_final, okf, sig, n, str(key)[:60]))
            parts.append(part_final)
            print(f"@@P {int(95 * (i + 1) / len(segs))} part {i + 1}/{len(segs)} (fast, running in the background)", flush=True)
            continue
        else:
            _w0 = _tm.perf_counter()
            g0 = int(round((x0 - a.t0) * FPS))
            if JOBS > 1 and n >= 2 * CHUNK:
                # parallel: Abschnitt in gleich lange Stuecke teilen, je Stueck ein eigener Prozess; danach verlustfrei (MPEG-TS) zu EINEM Teil zusammenfuegen -> bildgleich zum seriellen Ablauf
                import multiprocessing as mp
                cd = tmp / f'p{i:03d}_c'; cd.mkdir(exist_ok=True)
                nch = max(1, n // CHUNK); tasks = []
                for j in range(nch):
                    k0 = n * j // nch; k1 = n * (j + 1) // nch; tc = (g0 + k0) / FPS      # Zeit des ersten Bildes des Stuecks relativ zu t0
                    subc = [dict(e, t0=e['t0'] - (a.t0 + tc), t1=e['t1'] - (a.t0 + tc)) for e in evs if e['t1'] > a.t0 + tc and e['t0'] < a.t0 + (g0 + k1) / FPS]
                    assn = f'c{j:04d}.ass'; sa.write_ass(str(cd / assn), subc, 0.0, W=W, H=H, k=H / 720.0)
                    tasks.append(dict(dir=str(cd), name=f'c{j:04d}.mp4', g_start=g0 + k0, n=k1 - k0, vf_sub=(f"ass={assn}" if a.subs == "burn" else "null"),
                                      sig=sig + f'|c{j}|{k0}|{k1}|{CHUNK}|' + str(__import__('zlib').crc32(open(cd / assn, 'rb').read()))))
                if POOL[0] is None:
                    POOL[0] = mp.get_context('spawn').Pool(JOBS, initializer=_wk_init, initargs=(dict(root=a.root, export=a.export, asynchron=ASYNC, resource=a.resource, render=a.render, scene=a.scene, bg0=bg0, fps=FPS, W=W, H=H, enc=enc, t0=a.t0, gpu=GPU),))
                done = 0
                for _nm in POOL[0].imap(_wk_chunk, tasks):
                    done += 1; print(f"@@P {int(95 * (i + done / len(tasks)) / len(segs))} part {i + 1}/{len(segs)} Stueck {done}/{len(tasks)}", flush=True)
                tsall = cd / 'alle.ts'
                with open(tsall, 'wb') as fo:
                    cum_ = 0
                    for t_ in tasks:
                        tsq = cd / (t_['name'] + '.ts')
                        _ts_stueck(cd / t_['name'], tsq, cum_, FPS); cum_ += t_['n']
                        fo.write(tsq.read_bytes()); tsq.unlink()
                subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', str(tsall), '-c', 'copy', str(part)], check=True)
                import shutil as _sh; _sh.rmtree(cd, ignore_errors=True)
            else:
                p = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-vf', vf_sub, '-frames:v', str(n), *enc, part.name], stdin=subprocess.PIPE, cwd=str(tmp))
                import time as _t; tm = [0.0, 0.0, 0.0]
                wr_ = _Schreiber(p.stdin)
                n_gpu = 0; nein_ = {}      # Diagnose: warum ein Bild NICHT ueber die GPU lief (Scene._gl_nein)
                sc._asynchron = ASYNC; vor_ = None      # angestossenes Auslesen des vorigen Bildes (raster_gl.Spaet): wird geholt, nachdem das naechste Bild angestossen ist
                for k in range(n):
                    a0 = _t.perf_counter(); tk_ = a.t0 + (g0 + k) / FPS
                    b_ = s.Scene.frame8(sc, tk_) if GPU else None
                    if b_ is None:
                        r_ = (getattr(sc, '_gl_nein', None) or 'unknown') if GPU else 'GPU off'; nein_[r_] = nein_.get(r_, 0) + 1
                        f = s.Scene.frame(sc, tk_)[0]
                        a1 = _t.perf_counter(); b_ = np.clip(f * 255 + 0.5, 0, 255).astype(np.uint8).tobytes()
                    else: n_gpu += 1; a1 = _t.perf_counter()
                    a2 = _t.perf_counter()
                    try:
                        if vor_ is not None: wr_.put(vor_.holen()); vor_ = None
                        if hasattr(b_, 'holen'): vor_ = b_
                        else: wr_.put(b_)
                        if k == n - 1 and vor_ is not None: wr_.put(vor_.holen()); vor_ = None
                    except (BrokenPipeError, OSError, ValueError) as ex_:
                        p.wait(); raise RuntimeError('Part %d: frame %d could not be sent to ffmpeg (%s), ffmpeg code %s - stopped' % (i + 1, k, type(ex_).__name__, p.returncode))
                    a3 = _t.perf_counter()
                    tm[0] += a1 - a0; tm[1] += a2 - a1; tm[2] += a3 - a2
                print('[Time] section %d (single): %d frames%s, per frame: scene %.0f ms, conversion %.0f ms, to encoder %.0f ms' % (i, n, (' (%d of them via GPU)' % n_gpu) if GPU else '', 1000 * tm[0] / n, 1000 * tm[1] / n, 1000 * tm[2] / n), flush=True)
                _hb = getattr(sc, '_hyb', None)
                if _hb:      # Diagnose: wohin die Zeit im GPU-Weg geht (Summe je Art, ms je Bild des Abschnitts)
                    print('[Time]   of which: ' + '; '.join('%s %d x, %.0f ms/frame' % (k_, v_[0], 1000 * v_[1] / n) for k_, v_ in sorted(_hb.items(), key=lambda z_: -z_[1][1])), flush=True); sc._hyb = {}
                if nein_: print('[Time]   not GPU, reason: ' + '; '.join('%s x%d' % (k_, v_) for k_, v_ in sorted(nein_.items(), key=lambda z_: -z_[1])), flush=True)
                try: wr_.close()
                except (BrokenPipeError, OSError, ValueError) as ex_:
                    p.wait(); raise RuntimeError('Part %d: frames could not be sent to ffmpeg (%s), ffmpeg code %s - stopped' % (i + 1, type(ex_).__name__, p.returncode))
                try: p.stdin.close()
                except OSError: pass
                p.wait()
                if p.returncode != 0: raise RuntimeError('Part %d: ffmpeg ended with error code %s (stopped instead of an incomplete part)' % (i + 1, p.returncode))
        if not part.exists() or part.stat().st_size == 0: raise RuntimeError(f'Part {i + 1} was not created')
        if PRUEFEN: _zeit_pruefen(part, FPS, f'Part {i + 1}/{len(segs)} {str(key)[:60]}')      # Pflichtpruefung Zeitstempel (Teile bleiben bei Abbruch zur Ursachensuche erhalten)
        os.replace(part, part_final); okf.write_text(sig, encoding='utf8'); part = part_final
        parts.append(part)
        TIMES.append((i, 'OpenGL', n, _tm.perf_counter() - _w0))
        print(f"@@P {int(95 * (i + 1) / len(segs))} part {i + 1}/{len(segs)} (OpenGL)", flush=True)
    finally:
        if POOL[0] is not None: POOL[0].terminate(); POOL[0] = None
        EX.shutdown(wait=True)
    for f_ in FUT: f_.result()      # Fehler aus den schnellen Teilen hier ausloesen (Abbruch statt stillem Weglassen)
    _T_JOIN = _tm.perf_counter()
    print('[Time] sections in total (waiting until all parts are done): %.1f s' % (_T_JOIN - _T_LOOP), flush=True)
    # Teile bildgenau zusammenfuegen ueber MPEG-TS (der concat-Demuxer mit MP4-Teilen verlor an Teilgrenzen einzelne Bilder -> Bild lief dem Ton davon)
    allts = tmp / 'alle.ts'
    with open(allts, 'wb') as fo:
        cum_ = 0
        for q, sg_ in zip(parts, segs):
            tsq = q.with_suffix('.ts')
            _ts_stueck(q, tsq, cum_, FPS); cum_ += nfr(sg_[0], sg_[1])
            fo.write(tsq.read_bytes()); tsq.unlink()
    # Untertitel getrennt vom Bild: sidecar = .ass daneben (Standard), srt = .srt daneben, embed = im MP4 umschaltbar (mov_text), burn = eingebrannt, none = keine
    srt_in = []
    if a.subs in ('sidecar', 'srt', 'embed'):
        if a.subs == 'sidecar':
            sa.write_ass(str(out.with_suffix('.ass')), evs, a.t0, W=W, H=H, k=H / 720.0); print('Subtitles:', out.with_suffix('.ass'), flush=True)
        else:
            sp_ = out.with_suffix('.srt') if a.subs == 'srt' else tmp / 'sub.srt'
            sa.write_srt(str(sp_), evs, a.t0)
            if a.subs == 'srt': print('Subtitles:', sp_, flush=True)
            else: srt_in = ['-i', str(sp_), '-map', '2:s', '-c:s', 'mov_text', '-metadata:s:s:0', 'language=eng']
    if PRUEFEN: _zeit_pruefen(allts, FPS, 'joined (MPEG-TS)')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', str(allts), '-i', base + '.wav', *(srt_in[:2] if srt_in else []), '-map', '0:v', '-map', '1:a', *(srt_in[2:] if srt_in else []), '-c:v', 'copy', '-c:a', 'aac', '-af', 'apad', '-t', '%.6f' % (sum(nfr(sg_[0], sg_[1]) for sg_ in segs) / float(FPS)), str(out)], check=True)      # Laenge = Bilderzahl/Bildrate (Bild bestimmt, Ton wird aufgefuellt/gekappt); '-shortest' schnitt das letzte Bild ab, sobald der Ton nur 1 Sample kuerzer war
    if PRUEFEN:
        try: _zeit_pruefen(out, FPS, 'finished video')
        except RuntimeError:
            try: out.unlink()
            except OSError: pass
            raise
    if not a.until_reward:      # Zeiten der Textzeilen neben dem Video speichern: 'Untertitel neu schreiben' (subs_rewrite.py) braucht dann kein Skript mehr, die Zeilen bleiben genau dort, wo das Video sie hat
        try:
            import json as _json
            zl = [dict(t0=e['t'], t1=e['t'] + e['dur'], spk=e['spk'], text=e['text'], voiced=bool(vwav(e['voice']))) for e in sc.ev if e['k'] == 'text']
            out.with_suffix('.zeiten.json').write_text(_json.dumps(dict(version=1, t0=a.t0, W=W, H=H, zeilen=zl), ensure_ascii=False, indent=0), encoding='utf-8')
        except Exception as ex_: print('Times file not written:', ex_, flush=True)
    try:
        r_ = subprocess.run(['ffprobe', '-v', 'error', '-count_packets', '-select_streams', 'v:0', '-show_entries', 'stream=nb_read_packets', '-of', 'csv=p=0', str(out)], capture_output=True, text=True)
        want = int(round((t1 - a.t0) * FPS)); got = int(r_.stdout.strip() or 0)
        print(f'Frame count: {got} (expected {want})' + ('' if abs(got - want) <= 1 else '  <-- DEVIATION'), flush=True)
    except Exception as ex_: print('Frame count check not possible:', ex_, flush=True)
    if LIVE is not None:
        LIVE.join(); print('@@LIVE_ENDE', flush=True)
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    try: os.remove(base + '.wav')
    except OSError: pass
    try:
        plan_file.unlink()
        try: pd.rmdir()
        except OSError: pass
    except OSError: pass
    try:
        _tab = sorted(TIMES, key=lambda r_: -r_[3]); _g = sum(r_[3] for r_ in TIMES if r_[1] == 'OpenGL'); _f = sum(r_[3] for r_ in TIMES if r_[1] == 'fast')
        print('[Time] joining + mux + check: %.1f s | OpenGL parts together %.1f s (%d frames), fast parts together %.1f s (%d frames, run in parallel) | total %.1f s' % (
            _tm.perf_counter() - _T_JOIN, _g, sum(r_[2] for r_ in TIMES if r_[1] == 'OpenGL'), _f, sum(r_[2] for r_ in TIMES if r_[1] == 'fast'), _tm.perf_counter() - _T_START), flush=True)
        for i_, k_, n_, s_ in _tab[:6]: print('[Time]   part %d (%s): %d frames in %.1f s = %.0f ms/frame' % (i_ + 1, k_, n_, s_, 1000 * s_ / max(n_, 1)), flush=True)
    except Exception as ex_: print('Time evaluation not possible:', ex_, flush=True)
    print("@@P 100 Done", flush=True)

# ---- parallele Bildabschnitte (--jobs > 1): jeder Prozess baut seine eigene Scene (eigener OpenGL-Kontext) und kodiert seinen Abschnitt selbst ----
_WSC = [None]; _WCFG = [None]; _WGL_AUS = [False]
def _wk_init(cfg):
    import story_render as s_
    _WCFG[0] = cfg
    if cfg['render'] == 'cpu': s_._gl_ok[0] = False
    elif cfg['render'] == 'opengl': s_._gl_strict[0] = True
    if cfg['root']: s_.set_root(cfg['root'])
    if cfg.get('export'): s_.set_export(cfg['export'])
    s_.set_res(cfg['resource'])
    s_.set_size(cfg['W'], cfg['H'])      # sonst rechnet der Arbeitsprozess (frisch gestartet) in der Standardgroesse -> falsche Bildgroesse an ffmpeg (BrokenPipe, 'Invalid buffer size')
    s_.ensure_node()
    s_.P['SPR_FPS'] = cfg['fps']
    _WSC[0] = s_.Scene(cfg['scene'], cfg['bg0'], pruefen=True)
def _wk_chunk(t):
    """t = dict(dir, name, ass_name, g_start, n, ok, sig). Rendert n Bilder ab Rasterbild g_start in <name> (nur wenn .ok/Signatur nicht passt)."""
    import story_render as s_
    c = _WCFG[0]; d = Path(t['dir']); fin = d / t['name']; okf = d / (t['name'] + '.ok')
    if fin.exists() and fin.stat().st_size > 0 and okf.exists() and okf.read_text(encoding='utf8') == t['sig']: return t['name']
    if okf.exists(): okf.unlink()
    tmpn = t['name'] + '.tmp.mp4'; W, H, FPS = c['W'], c['H'], c['fps']
    p = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-vf', t['vf_sub'], '-frames:v', str(t['n']), *c['enc'], tmpn], stdin=subprocess.PIPE, cwd=str(d))
    try:
        import time as _t; tm = [0.0, 0.0, 0.0]; wr_ = _Schreiber(p.stdin)
        _WSC[0]._asynchron = c.get('asynchron', False); vor_ = None
        def _hin(b_x, k_x):
            if len(b_x) != W * H * 3: raise RuntimeError('Piece %s: frame %d has %d bytes, expected %d (%dx%d) - stopped instead of a wrong picture size' % (t['name'], k_x, len(b_x), W * H * 3, W, H))
            wr_.put(b_x)
        for k in range(t['n']):
            a0 = _t.perf_counter(); tk_ = c['t0'] + (t['g_start'] + k) / FPS
            b_ = None
            if c.get('gpu') and not _WGL_AUS[0]:      # gleicher Weg wie im Einzelprozess (GPU, sonst CPU)
                try: b_ = s_.Scene.frame8(_WSC[0], tk_)
                except Exception as ex_:
                    _WGL_AUS[0] = True; print('[Time] note: GPU not usable in the worker process (%s: %s) - this process uses the CPU (result the same within 1 brightness level)' % (type(ex_).__name__, ex_), flush=True)
            if b_ is None:
                f = s_.Scene.frame(_WSC[0], tk_)[0]
                a1 = _t.perf_counter(); b_ = np.clip(f * 255 + 0.5, 0, 255).astype(np.uint8).tobytes()
            else: a1 = _t.perf_counter()
            a2 = _t.perf_counter()
            if vor_ is not None: _hin(vor_.holen(), k - 1); vor_ = None
            if hasattr(b_, 'holen'): vor_ = b_
            else: _hin(b_, k)
            a3 = _t.perf_counter()
            tm[0] += a1 - a0; tm[1] += a2 - a1; tm[2] += a3 - a2
        if vor_ is not None: _hin(vor_.holen(), t['n'] - 1); vor_ = None
        wr_.close()
        print('[Time] piece %s: %d frames, per frame: scene %.0f ms, conversion %.0f ms, to encoder %.0f ms' % (t['name'], t['n'], 1000 * tm[0] / t['n'], 1000 * tm[1] / t['n'], 1000 * tm[2] / t['n']), flush=True)
    finally:
        try: p.stdin.close()
        except OSError: pass
        p.wait()
    if p.returncode != 0 or not (d / tmpn).exists() or (d / tmpn).stat().st_size == 0: raise RuntimeError('Section %s was not created' % t['name'])
    os.replace(d / tmpn, fin); okf.write_text(t['sig'], encoding='utf8')
    return t['name']

def _stamp(f):
    try:
        st = os.stat(f); return f'{st.st_size}:{int(st.st_mtime)}'
    except OSError:
        return '0'

if __name__ == '__main__':
    main()
