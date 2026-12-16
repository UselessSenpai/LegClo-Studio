#!/usr/bin/env python3
"""NUR MESSEN: welche Grafikkarte, welche Hardware-Kodierer hat ffmpeg (NVENC/AMF/QSV), wie schnell sind sie gegen libx264 (wie story_build) und wie nah ist das Bild
an der Quelle (SSIM). Quelle: ffmpeg-Testbild 1920x1080, 600 Bilder, ueber rohe Pixel wie im Renderer. Bericht: Berichte\\GPU_Kodierer_Test.txt"""
import os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
HERE = Path(__file__).resolve().parent


def ff():
    f = shutil.which('ffmpeg')
    if f: return f
    for r in (HERE / 'tools', HERE.parent.parent / 'Export-Tool' / 'tools'):
        h = next(iter(r.rglob('ffmpeg.exe')), None) if r.exists() else None
        if h: os.environ['PATH'] = str(h.parent) + os.pathsep + os.environ['PATH']; return str(h)
    sys.exit('ffmpeg nicht gefunden')


def main():
    F = ff(); L = ['GPU-Kodierer-Test  %s' % time.strftime('%Y-%m-%d %H:%M:%S'), 'ffmpeg: ' + F]
    try:
        g = subprocess.run(['powershell', '-NoProfile', '-Command', 'Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name + " | Treiber " + $_.DriverVersion }'], capture_output=True, text=True, timeout=60).stdout.strip()
        L.append('Grafik: ' + (g.replace('\n', ' ; ') or '?'))
    except Exception as ex: L.append('Grafik: ? (%s)' % ex)
    L.append('Kerne: %s' % os.cpu_count())
    enc = subprocess.run([F, '-hide_banner', '-encoders'], capture_output=True, text=True).stdout
    hw = [n for n in ('h264_nvenc', 'hevc_nvenc', 'av1_nvenc', 'h264_amf', 'hevc_amf', 'h264_qsv', 'hevc_qsv') if re.search(r'\s%s\s' % n, enc)]
    L.append('ffmpeg kennt: ' + (', '.join(hw) or 'keine Hardware-Kodierer')); L.append('')
    td = Path(tempfile.mkdtemp(prefix='legeclo_gpu_'))
    src = td / 'src.rgb'; N = 600; W, H = 1920, 1080
    subprocess.run([F, '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=%dx%d:rate=60' % (W, H), '-frames:v', str(N), '-f', 'rawvideo', '-pix_fmt', 'rgb24', str(src)], check=True)
    ref = td / 'ref.mkv'; subprocess.run([F, '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (W, H), '-r', '60', '-i', str(src), '-c:v', 'ffv1', '-pix_fmt', 'yuv420p', str(ref)], check=True)
    proben = [('libx264 veryfast crf16 (wie story_build "large")', ['-c:v', 'libx264', '-crf', '16', '-preset', 'veryfast', '-pix_fmt', 'yuv420p'])]
    for n in hw:
        if 'nvenc' in n: proben.append((n + ' p4 cq16', ['-c:v', n, '-preset', 'p4', '-rc', 'vbr', '-cq', '16', '-b:v', '0', '-pix_fmt', 'yuv420p']))
        elif 'amf' in n: proben.append((n + ' quality qp16', ['-c:v', n, '-quality', 'quality', '-rc', 'cqp', '-qp_i', '16', '-qp_p', '16', '-pix_fmt', 'yuv420p']))
        elif 'qsv' in n: proben.append((n + ' gq16', ['-c:v', n, '-global_quality', '16', '-pix_fmt', 'nv12']))
    L.append('%-50s %8s %8s %9s %s' % ('Kodierer', 'Bilder/s', 'ms/Bild', 'MB', 'SSIM zur Quelle'))
    for nm, args in proben:
        out = td / 'o.mp4'
        t0 = time.time()
        with open(src, 'rb') as fin:
            p = subprocess.run([F, '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (W, H), '-r', '60', '-i', '-', *args, str(out)], stdin=fin, capture_output=True, text=True)
        du = time.time() - t0
        if p.returncode != 0 or not out.exists():
            L.append('%-50s FEHLER: %s' % (nm, (p.stderr.strip().splitlines() or ['?'])[-1][:120])); continue
        r = subprocess.run([F, '-v', 'info', '-i', str(out), '-i', str(ref), '-lavfi', 'ssim', '-f', 'null', '-'], capture_output=True, text=True).stderr
        m = re.search(r'All:([0-9.]+)', r)
        L.append('%-50s %8.0f %8.2f %9.1f %s' % (nm, N / du, du * 1000 / N, out.stat().st_size / 1e6, m.group(1) if m else '?'))
        out.unlink()
    shutil.rmtree(td, ignore_errors=True)
    rep = HERE.parent / 'Berichte' / 'GPU_Kodierer_Test.txt'; rep.write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L)); print('Bericht:', rep)


if __name__ == '__main__':
    main()
