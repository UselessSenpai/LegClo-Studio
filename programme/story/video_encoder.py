"""Choose the video encoder: on the first start, find out once which hardware encoder really works with this ffmpeg build and graphics card
(trial encoding, nothing assumed from the name) and remember the result in programme\\encoder_detection.json. Detection runs again when ffmpeg or the
graphics card changes. Order: NVENC (Nvidia) > AMF (AMD) > QSV (Intel) > libx264 (CPU). Override: set LEGECLO_ENCODER=x264 (or force nvenc/amf/qsv).
The picture before encoding is the same for every encoder (same rgb24 -> yuv420p conversion in ffmpeg); only the compression differs."""
import json, os, shutil, subprocess, time
from pathlib import Path
RESULT_FILE = Path(__file__).resolve().parent.parent / 'encoder_detection.json'
CANDIDATES = [('nvenc', 'h264_nvenc', ['-preset', 'p4']), ('amf', 'h264_amf', []), ('qsv', 'h264_qsv', [])]


def _gpu():
    if os.name != 'nt': return ''
    try:
        return subprocess.run(['powershell', '-NoProfile', '-Command', '(Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name + " " + $_.DriverVersion }) -join "; "'],
                              capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:  # noqa: BLE001
        return ''


def _ffmpeg_key(ff):
    p = shutil.which(ff) or ff
    try: st = os.stat(p); return '%s|%d|%d' % (p, st.st_size, int(st.st_mtime))
    except OSError: return p


def _probe(ff, enc, extra):
    """Trial with exactly the arguments used later (both presets): an older card can refuse single settings."""
    why = ''
    for small in (False, True):
        r = subprocess.run([ff, '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=1280x720:rate=30', '-frames:v', '30', *arguments(enc, 20, small), '-f', 'null', '-'], capture_output=True, text=True, timeout=60)
        l = r.stderr.strip().splitlines() or ['']; why = next((x for x in l if 'required' in x.lower() or 'driver' in x.lower() or 'not supported' in x.lower()), l[-1])[:200]
        if r.returncode != 0: return False, why
    return True, why


def detect(ff='ffmpeg', force=False, log=print):
    """Returns dict(choice='nvenc'|'amf'|'qsv'|'x264', gpu=..., trials={...})."""
    forced = os.environ.get('LEGECLO_ENCODER', '').strip().lower()
    if forced == 'auto': forced = ''
    if forced in ('x264', 'libx264', 'cpu'): return dict(choice='x264', gpu='', trials={}, reason='LEGECLO_ENCODER')
    key = _ffmpeg_key(ff); gpu = None
    if not force and RESULT_FILE.exists():
        try:
            d = json.loads(RESULT_FILE.read_text(encoding='utf-8'))
            if d.get('ffmpeg') == key:
                gpu = _gpu()
                if d.get('gpu') == gpu:
                    if forced and forced != d['choice'] and forced in d.get('trials', {}) and d['trials'][forced][0]: d = dict(d, choice=forced)
                    return d
        except Exception:  # noqa: BLE001
            pass
    gpu = _gpu() if gpu is None else gpu; trials = {}; choice = 'x264'
    for k, enc, extra in CANDIDATES:
        try: trials[k] = _probe(ff, k, extra)
        except Exception as ex: trials[k] = (False, str(ex)[:160])  # noqa: BLE001
        if trials[k][0] and choice == 'x264': choice = k
    if forced in trials and trials[forced][0]: choice = forced
    d = dict(ffmpeg=key, gpu=gpu, choice=choice, trials=trials, date=time.strftime('%Y-%m-%d %H:%M:%S'))
    try: RESULT_FILE.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding='utf-8')
    except OSError: pass
    log('Encoders of the graphics card (%s): %s' % (gpu or '?', ', '.join('%s %s' % (k, 'ok' if v[0] else 'no') for k, v in trials.items())))
    return d


def arguments(choice, crf, small=False):
    """ffmpeg arguments for the video stream. crf = quality level (0 = lossless -> always libx264)."""
    if choice == 'nvenc' and crf > 0:
        return ['-c:v', 'h264_nvenc', '-preset', ('p6' if small else 'p4'), '-tune', 'hq', '-rc', 'vbr', '-cq', str(crf), '-b:v', '0', '-pix_fmt', 'yuv420p']
    if choice == 'amf' and crf > 0:
        return ['-c:v', 'h264_amf', '-quality', ('quality' if small else 'balanced'), '-rc', 'cqp', '-qp_i', str(crf), '-qp_p', str(crf), '-qp_b', str(crf), '-pix_fmt', 'yuv420p']
    if choice == 'qsv' and crf > 0:
        return ['-c:v', 'h264_qsv', '-preset', ('slower' if small else 'medium'), '-global_quality', str(crf), '-pix_fmt', 'nv12']
    return ['-c:v', 'libx264', '-crf', str(crf), '-preset', ('medium' if small else 'veryfast'), '-pix_fmt', 'yuv420p']


def start_detection(log=print):
    """At program start (Studio, Watch), in the background: find ffmpeg like the Studio does and detect the encoder (trials only on the first start or after ffmpeg/graphics changed)."""
    import threading

    def run():
        try:
            import sys
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
            import studio_core as core
            ff = shutil.which('ffmpeg') or next((str(Path(d) / 'ffmpeg.exe') for d in core.tool_dirs() if (Path(d) / 'ffmpeg.exe').exists()), 'ffmpeg')
            d = detect(ff, log=log); log('Video encoder: libx264 (works on every processor)%s' % (', %s of the graphics card works too' % d['choice'] if d['choice'] != 'x264' else '') if os.environ.get('LEGECLO_ENCODER', '').strip().lower() in ('', 'x264') else 'Video encoder: %s' % d['choice'])
        except Exception as ex:  # noqa: BLE001
            log('Encoder detection failed: %s (story_build then uses libx264 or detects it itself)' % ex)
    threading.Thread(target=run, daemon=True).start()
