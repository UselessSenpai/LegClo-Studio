"""'Von Anfang an': Schnipsel (Story bis zum Uebergang, endet schwarz) + Belohnungsszene (normale Produktion) zu einem Video.
Aufruf: join_beginning.py <schnipsel.mp4> <belohnung.mp4> <ziel.mp4> <sub_mode>
Uebergang wie im Skript: Schnipsel endet nach BLACK_OUT (schwarz), die Belohnungsszene wird 0,5 s aus Schwarz eingeblendet (BLACK_IN 500).
Untertitel: Schnipsel-.ass + Belohnungs-.ass (um die Schnipsel-Dauer verschoben) -> je nach sub_mode .ass / .srt / eingebettet; burn: beide schon im Bild."""
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent.parent))
import utf8fix  # noqa
import json, re, subprocess, sys
from pathlib import Path

FADE_IN = 0.5


def probe(p):
    o = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate:format=duration",
                                   "-of", "json", str(p)], capture_output=True, text=True).stdout or "{}")
    v = next((s for s in o.get("streams", []) if s.get("codec_type") == "video"), {})
    a = any(s.get("codec_type") == "audio" for s in o.get("streams", []))
    n, d = (v.get("r_frame_rate", "30/1").split("/") + ["1"])[:2]
    return dict(w=v.get("width", 1920), h=v.get("height", 1080), fps=float(n) / float(d or 1), dur=float(o.get("format", {}).get("duration", 0)), audio=a)


def _t(x):
    h, m, s = x.split(":"); return int(h) * 3600 + int(m) * 60 + float(s)


def _ts(t):
    cs = int(round(max(0.0, t) * 100))      # erst auf Hundertstel runden: sonst entsteht bei x,996 s die ungueltige Zeit 0:00:60.00
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs % 6000 / 100:05.2f}"


def _playres(lines):
    x = y = None
    for l in lines:
        m = re.match(r"\s*PlayRes([XY]):\s*(\d+)", l)
        if m:
            if m.group(1) == "X": x = int(m.group(2))
            else: y = int(m.group(2))
    return x, y


def _relayout(B, W, H):
    """Untertitel der Belohnungsszene (PlayRes 1280x720, Schriftgroesse/Position fuer dieses Bild) fuer das Bild W x H neu setzen: gleiche Zeilen und Zeiten,
    Layout aus scene_audio.write_ass (Anteile der Bildgroesse wie in den reinen H-Szenen; derselbe Schreiber wie im Schnipsel)."""
    import scene_audio as SA, tempfile
    ev = []; name = {}
    for l in B:
        if not l.startswith("Dialogue:"):
            continue
        f = l[len("Dialogue:"):].split(",", 9)
        if len(f) != 10:
            continue
        st, a, b, body = f[3].strip(), _t(f[1].strip()), _t(f[2].strip()), f[9]
        if st == "Name":
            name[(round(a, 2), round(b, 2))] = body.split("}", 1)[-1]
        elif st == "Text":
            txt = body.split("}", 1)[-1].replace("\\N", " ")
            ev.append(dict(t0=a, t1=b - 0.15, speaker=name.get((round(a, 2), round(b, 2)), ""), text=txt))
    with tempfile.TemporaryDirectory() as d:
        pth = Path(d) / "b.ass"
        SA.write_ass(pth, ev, 0.0, W=W, H=H, k=H / 720.0)
        return pth.read_text(encoding="utf-8-sig").splitlines()


def merge_ass(a_path, b_path, shift, out, W=1920, H=1080):
    """shift = Dauer des Schnipsels; Schnipsel-Untertitel werden darauf begrenzt (keine Ueberlappung mit der Belohnung -> keine doppelten Zeilen)."""
    """Styles beider Dateien (die der Belohnung mit Vorsilbe R_), Ereignisse der Belohnung um 'shift' verschoben.
    Die Belohnungs-Untertitel werden auf die PlayRes des Schnipsels gelegt (sonst stimmen Schriftgroesse und Position nicht: 1280x720 gegen 2424x1080)."""
    A = Path(a_path).read_text(encoding="utf-8-sig").splitlines() if Path(a_path).exists() else []
    B = Path(b_path).read_text(encoding="utf-8-sig").splitlines() if Path(b_path).exists() else []
    if not A:
        A = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
             "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    ax, ay = _playres(A); bx, by = _playres(B)
    if B and ax and ay and (bx, by) != (ax, ay):
        B = _relayout(B, ax, ay)
    bstyles = [l for l in B if l.startswith("Style:")]
    bev = []
    for l in B:
        if l.startswith("Dialogue:"):
            f = l[len("Dialogue:"):].split(",", 9)
            if len(f) == 10:
                f[1] = _ts(_t(f[1].strip()) + shift); f[2] = _ts(_t(f[2].strip()) + shift); f[3] = "R_" + f[3].strip()
                bev.append("Dialogue:" + ",".join(f))
    out_l = []
    sec = None
    for l in A:
        if l.startswith("["): sec = l.strip()
        if l.startswith("Dialogue:"):
            f = l[len("Dialogue:"):].split(",", 9)
            if len(f) == 10:
                t0, t1 = _t(f[1].strip()), _t(f[2].strip())
                if t0 >= shift - 0.05:
                    continue
                f[2] = _ts(min(t1, shift))
                l = "Dialogue:" + ",".join(f)
        out_l.append(l)
        if sec == "[V4+ Styles]" and l.startswith("Format:"):
            out_l += ["Style: R_" + s[len("Style:"):].strip() for s in bstyles]
    out_l += bev
    Path(out).write_text("\n".join(out_l) + "\n", encoding="utf-8")


def main():
    snip, rew, dst, mode = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), (sys.argv[4] if len(sys.argv) > 4 else "sidecar")
    for p in (snip, rew):
        if not p.exists():
            print(f"Fehlt: {p}", flush=True); sys.exit(3)
    a, b = probe(snip), probe(rew)
    W, H = a["w"], a["h"]
    fps = round(max(a["fps"], b["fps"]), 3)          # nie unter die Bildrate der Szenenclips (60) fallen
    print(f"Schnipsel {a['dur']:.2f} s + Belohnungsszene {b['dur']:.2f} s -> {dst.name}", flush=True)
    ins = ["-i", str(snip), "-i", str(rew)]
    fc = (f"[0:v]fps={fps},format=yuv420p,setsar=1[v0];"
          f"[1:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={fps},format=yuv420p,setsar=1,fade=t=in:st=0:d={FADE_IN}[v1];")
    a0 = "[0:a]" if a["audio"] else None
    a1 = "[1:a]" if b["audio"] else None
    if not a0:
        ins += ["-f", "lavfi", "-t", f"{a['dur']}", "-i", "anullsrc=r=48000:cl=stereo"]; a0 = f"[{ins.count('-i') - 1}:a]"
    if not a1:
        ins += ["-f", "lavfi", "-t", f"{b['dur']}", "-i", "anullsrc=r=48000:cl=stereo"]; a1 = f"[{ins.count('-i') - 1}:a]"
    fc += f"{a0}aresample=48000,aformat=channel_layouts=stereo[a0];{a1}aresample=48000,aformat=channel_layouts=stereo,afade=t=in:st=0:d={FADE_IN}[a1];"
    fc += "[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]"
    tmp = dst.with_suffix(".tmp.mp4")
    sub = []
    if mode in ("sidecar", "srt", "embed"):
        mass = dst.with_suffix(".ass") if mode == "sidecar" else dst.with_suffix(".tmp.ass")
        merge_ass(snip.with_suffix(".ass"), rew.with_suffix(".ass"), a["dur"], mass, W, H)
        if mode in ("srt", "embed"):
            srt = dst.with_suffix(".srt") if mode == "srt" else dst.with_suffix(".tmp.srt")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(mass), str(srt)], check=True)
            mass.unlink(missing_ok=True)
            if mode == "embed":
                sub = ["-i", str(srt)]
    cmd = ["ffmpeg", "-y", "-v", "error", *ins, *sub, "-filter_complex", fc, "-map", "[v]", "-map", "[a]"]
    if sub:
        cmd += ["-map", f"{ins.count('-i')}:s", "-c:s", "mov_text", "-metadata:s:s:0", "language=eng"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(tmp)]
    subprocess.run(cmd, check=True)
    tmp.replace(dst)
    for f in (dst.with_suffix(".tmp.srt"),):
        f.unlink(missing_ok=True)
    for v_ in (snip, rew):             # Teilvideos (Schnipsel, Belohnungsszene) sind nur voruebergehend
        for ext in (".mp4", ".ass", ".srt"):
            v_.with_suffix(ext).unlink(missing_ok=True)
    print("@@P 100 Fertig", flush=True)
    print(f"Fertig: {dst}", flush=True)


if __name__ == "__main__":
    main()
