"""Shared by the tests: paths, an invented Spine figure, stand-ins for game graphics. No game files are needed except the scripts in Data/Phone_Text."""
import math
import os
import random
import shutil
import struct
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent; PROGRAMS = REPO / "programs"; SCRIPTS = REPO / "Data" / "Phone_Text" / "scenario"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen"); sys.dont_write_bytecode = True
for p in (PROGRAMS, PROGRAMS / "story"):
    if str(p) not in sys.path: sys.path.insert(0, str(p))
WORK = Path(os.environ.get("LEGECLO_TEST_DIR") or Path(tempfile.gettempdir()) / "legeclo_tests"); WORK.mkdir(parents=True, exist_ok=True)


def figure(parts, bones, corners):
    """Folder with an invented Spine 3.8 skeleton c.skel/c.atlas: meshes bound to 3 bones each, 8 s loop 'idle', a third of the meshes change their shape."""
    d = WORK / ("figure_%d" % parts)
    if (d / "c.atlas").exists(): return str(d)
    rnd = random.Random(1); b = bytearray(); f = lambda x: b.extend(struct.pack(">f", x))
    def vi(n):
        while n > 127: b.append(n & 127 | 128); n >>= 7
        b.append(n)
    def s(t): e = t.encode(); vi(len(e) + 1); b.extend(e)
    i32 = lambda n: b.extend(struct.pack(">I", n & 0xffffffff))
    s("h"); s("3.8.99"); [f(x) for x in (0, 0, 1000, 1500)]; b.append(0)
    names = ["m%d" % i for i in range(parts)]; vi(parts); [s(n) for n in names]; vi(bones)
    for i in range(bones):
        s("root" if i == 0 else "center_adv" if i == 1 else "b%d" % i)
        if i: vi(max(0, (i - 1) // 2))
        [f(x) for x in (rnd.uniform(-20, 20), rnd.uniform(-60, 60), rnd.uniform(0, 90), 1, 1, 0, 0, 50)]; vi(0); b.append(0)
    vi(parts)
    for i in range(parts): s("s%d" % i); vi(rnd.randrange(bones)); i32(0xffffffff); i32(-1); vi(i + 1); vi(0)
    vi(0); vi(0); vi(0); vi(parts); side = math.ceil(corners ** .5)
    pts = [(k % side / (side - 1), k // side / max(1, (corners - 1) // side)) for k in range(corners)]; tris = [x for k in range(corners - side - 1) if k % side != side - 1 for x in (k, k + 1, k + side, k + 1, k + side + 1, k + side)]
    for i in range(parts):
        vi(i); vi(1); vi(i + 1); vi(0); b.append(2); vi(0); i32(0xffffffff); vi(corners)
        for u, v in pts: f(u); f(v)
        vi(len(tris)); [b.extend(struct.pack(">h", x)) for x in tris]; b.append(1); w = rnd.uniform(60, 260)
        for u, v in pts:
            vi(3)
            for q in (.5, .3, .2): vi(rnd.randrange(bones)); f((u - .5) * w); f((v - .5) * w); f(q)
        vi(4)
    vi(0); vi(0); vi(1); s("idle"); vi(0); vi(bones - 1); ease = lambda: (b.append(2), f(.25), f(0), f(.75), f(1))
    for i in range(1, bones):
        vi(i); vi(2)
        for kind in (0, 1):
            b.append(kind); vi(9)
            for k in range(9):
                f(float(k)); a = k * math.pi / 4 + i; [f(x) for x in ((6 * math.sin(a),) if kind == 0 else (4 * math.sin(a), 4 * math.cos(a)))]
                if k < 8: ease()
    vi(0); vi(0); vi(0); vi(1); vi(0); vi(parts // 3)
    for i in range(parts // 3):
        vi(i); vi(1); vi(i + 1); vi(5)
        for k in range(5):
            f(k * 2.0); vi(corners * 6); vi(0); [f(rnd.uniform(-3, 3)) for _ in range(corners * 6)]
            if k < 4: ease()
    vi(0); vi(0); d.mkdir(exist_ok=True); (d / "c.skel").write_bytes(b); t = ["", "c.png", "size: 2048,2048", "format: RGBA8888", "filter: Linear,Linear", "repeat: none"]
    for i in range(parts): t += ["m%d" % i, "  rotate: false", "  xy: %d, %d" % (i % 10 * 200, i // 10 * 200), "  size: 190, 190", "  orig: 190, 190", "  offset: 0, 0", "  index: -1"]
    (d / "c.atlas").write_text("\n".join(t) + "\n"); return str(d)


def engine():
    """story_render, with Node from the PATH if Tools has none."""
    import story_render as s
    if not Path(s.NODE).exists(): s.NODE = shutil.which("node") or s.NODE
    return s


def core(cpu=None):
    """raster_soft with the drawing library: on Windows the one of the repository, elsewhere built once with Zig. cpu = avx2, ssse3 or None (what this processor can do)."""
    import raster_soft as RS
    if os.name != "nt":
        import subprocess
        d = WORK / "soft"; src = PROGRAMS / "story" / "soft" / "soft.c"; d.mkdir(exist_ok=True)
        for n, m in (("avx2", "x86_64_v3"), ("ssse3", "x86_64_v2")):
            o = d / ("soft_%s.so" % n)
            if not o.exists() or o.stat().st_mtime < src.stat().st_mtime: subprocess.run([sys.executable, "-m", "ziglang", "cc", "-target", "x86_64-linux-gnu.2.17", "-mcpu=" + m, "-O3", "-fno-math-errno", "-shared", "-s", "-w", "-o", str(o), str(src), "-lpthread", "-lm"], check=True)
        RS.D = d
    if cpu: RS.names = lambda: ["soft_%s.%s" % (cpu, "dll" if os.name == "nt" else "so")]
    assert RS.lib() is not None, RS.why(); return RS


def script(name):
    """Script of a scene, unpacked."""
    p = WORK / "scripts" / (name + ".evsc")
    if not p.exists():
        from adv_text_english import text_von_buendel
        p.parent.mkdir(exist_ok=True); t = p.with_suffix(".%d" % os.getpid()); t.write_bytes(text_von_buendel(SCRIPTS / (name + ".evsc.bytes"))[3]); os.replace(t, p)
    return p


def names(): return sorted(p.name[:-len(".evsc.bytes")] for p in SCRIPTS.glob("*.evsc.bytes"))
