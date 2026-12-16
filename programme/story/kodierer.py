"""Video-Kodierer waehlen: beim ersten Start einmal erkennen, welcher Hardware-Kodierer mit dieser ffmpeg-Fassung und Grafikkarte wirklich laeuft
(Probe-Kodierung, keine Annahme aus dem Namen), Ergebnis in programme\\kodierer_erkennung.json merken. Neu erkannt wird, wenn sich ffmpeg oder die
Grafikkarte aendert. Reihenfolge: NVENC (Nvidia) > AMF (AMD) > QSV (Intel) > libx264 (CPU). Abschalten: set LEGECLO_KODIERER=x264 (oder nvenc/amf/qsv erzwingen).
Das Bild vor dem Kodieren ist bei allen Wegen gleich (gleiche Umrechnung rgb24 -> yuv420p in ffmpeg); nur die Kompression unterscheidet sich."""
import json, os, shutil, subprocess, time
from pathlib import Path
DATEI = Path(__file__).resolve().parent.parent / 'kodierer_erkennung.json'
KANDIDATEN = [('nvenc', 'h264_nvenc', ['-preset', 'p4']), ('amf', 'h264_amf', []), ('qsv', 'h264_qsv', [])]


def _gpu():
    if os.name != 'nt': return ''
    try:
        return subprocess.run(['powershell', '-NoProfile', '-Command', '(Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name + " " + $_.DriverVersion }) -join "; "'],
                              capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:  # noqa: BLE001
        return ''


def _schluessel(ff):
    p = shutil.which(ff) or ff
    try: st = os.stat(p); return '%s|%d|%d' % (p, st.st_size, int(st.st_mtime))
    except OSError: return p


def _probe(ff, enc, extra):
    r = subprocess.run([ff, '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=1280x720:rate=30', '-frames:v', '30', '-pix_fmt', 'yuv420p', '-c:v', enc, *extra, '-f', 'null', '-'],
                       capture_output=True, text=True, timeout=60)
    return r.returncode == 0, (r.stderr.strip().splitlines() or [''])[-1][:160]


def erkennen(ff='ffmpeg', neu=False, log=print):
    """Rueckgabe dict(wahl='nvenc'|'amf'|'qsv'|'x264', gpu=..., proben={...})."""
    zw = os.environ.get('LEGECLO_KODIERER', '').strip().lower()
    if zw == 'auto': zw = ''
    if zw in ('x264', 'libx264', 'cpu'): return dict(wahl='x264', gpu='', proben={}, grund='LEGECLO_KODIERER')
    key = _schluessel(ff); gpu = None
    if not neu and DATEI.exists():
        try:
            d = json.loads(DATEI.read_text(encoding='utf-8'))
            if d.get('ffmpeg') == key:
                gpu = _gpu()
                if d.get('gpu') == gpu:
                    if zw and zw != d['wahl'] and zw in d.get('proben', {}) and d['proben'][zw][0]: d = dict(d, wahl=zw)
                    return d
        except Exception:  # noqa: BLE001
            pass
    gpu = _gpu() if gpu is None else gpu; proben = {}; wahl = 'x264'
    for k, enc, extra in KANDIDATEN:
        try: proben[k] = _probe(ff, enc, extra)
        except Exception as ex: proben[k] = (False, str(ex)[:160])  # noqa: BLE001
        if proben[k][0] and wahl == 'x264': wahl = k
    if zw in proben and proben[zw][0]: wahl = zw
    d = dict(ffmpeg=key, gpu=gpu, wahl=wahl, proben=proben, datum=time.strftime('%Y-%m-%d %H:%M:%S'))
    try: DATEI.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding='utf-8')
    except OSError: pass
    log('Kodierer erkannt: %s (Grafik: %s; Proben: %s)' % (wahl, gpu or '?', ', '.join('%s %s' % (k, 'ok' if v[0] else 'nein') for k, v in proben.items())))
    return d


def argumente(wahl, crf, kleiner=False):
    """ffmpeg-Argumente fuer den Videostrom. crf = Qualitaetsstufe wie bisher (0 = verlustfrei -> immer libx264, wie bisher)."""
    if wahl == 'nvenc' and crf > 0:
        return ['-c:v', 'h264_nvenc', '-preset', ('p6' if kleiner else 'p4'), '-tune', 'hq', '-rc', 'vbr', '-cq', str(crf), '-b:v', '0', '-pix_fmt', 'yuv420p']
    if wahl == 'amf' and crf > 0:
        return ['-c:v', 'h264_amf', '-quality', ('quality' if kleiner else 'balanced'), '-rc', 'cqp', '-qp_i', str(crf), '-qp_p', str(crf), '-qp_b', str(crf), '-pix_fmt', 'yuv420p']
    if wahl == 'qsv' and crf > 0:
        return ['-c:v', 'h264_qsv', '-preset', ('slower' if kleiner else 'medium'), '-global_quality', str(crf), '-pix_fmt', 'nv12']
    return ['-c:v', 'libx264', '-crf', str(crf), '-preset', ('medium' if kleiner else 'veryfast'), '-pix_fmt', 'yuv420p']


def starte_erkennung(log=print):
    """Beim Programmstart (Studio, Watch) im Hintergrund: ffmpeg wie das Studio suchen und erkennen (nur beim ersten Mal bzw. nach Wechsel von ffmpeg/Grafik wird probiert)."""
    import threading

    def lauf():
        try:
            import sys
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
            import studio_core as core
            ff = shutil.which('ffmpeg') or next((str(Path(d) / 'ffmpeg.exe') for d in core.tool_dirs() if (Path(d) / 'ffmpeg.exe').exists()), 'ffmpeg')
            d = erkennen(ff, log=log); log('Video-Kodierer: %s' % d['wahl'])
        except Exception as ex:  # noqa: BLE001
            log('Kodierer-Erkennung fehlgeschlagen: %s (story_build nimmt dann libx264 oder erkennt selbst)' % ex)
    threading.Thread(target=lauf, daemon=True).start()
