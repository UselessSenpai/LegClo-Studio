"""Drawing by the processor alone (soft/soft.c): same interface and same picture as raster_gl.Compositor, for computers without a usable graphics card.
The orders of a picture are collected and carried out at the end, in strips shared between all processor cores."""
__version__ = "0.1.9"
import ctypes as C
import os
import platform
import threading
from pathlib import Path

import cv2
import numpy as np

import raster_gl

D = Path(__file__).resolve().parent / 'soft'
BG, MIXBG, FLOAT, FULL, SPRITE, COVER, ROWS, COLS, OVER, GRAY, CLAMP, ZOOM, SHIFT = range(1, 14); PROG = 15
ONE = 16320.0
_RUN = threading.Lock()      # the threads of the library work on one picture at a time (scene and character page)
_L = None; _why = ''; _TEX = {}; _TURNED = {}; _COMP = {}; _BG = {}


def _avx2():
    """Does processor and system support AVX2? (otherwise the version for older processors)"""
    try:
        if os.name == 'nt': return bool(C.windll.kernel32.IsProcessorFeaturePresent(40))      # PF_AVX2_INSTRUCTIONS_AVAILABLE
        return ' avx2 ' in Path('/proc/cpuinfo').read_text()
    except Exception:      # noqa: BLE001
        return False


def names():
    a = platform.machine().lower(); e = '.dll' if os.name == 'nt' else '.so'
    if a in ('arm64', 'aarch64'): return ['soft_arm64' + e]
    return (['soft_avx2' + e] if _avx2() else []) + ['soft_ssse3' + e]


def lib():
    """The drawing library, or None (reason in why())"""
    global _L, _why
    if _L is not None or _why: return _L
    if os.name == 'nt' and platform.machine().lower() in ('amd64', 'x86_64') and not C.windll.kernel32.IsProcessorFeaturePresent(38):      # PF_SSE4_2_INSTRUCTIONS_AVAILABLE
        _why = 'processor without SSE4.2'; return None
    for n in names():
        try:
            l = C.CDLL(str(D / n)); P = C.c_void_p; I = C.c_int; F = C.c_double
            l.soft_new.restype = P; l.soft_new.argtypes = [I, I]; l.soft_free.argtypes = l.soft_drop.argtypes = [P]; l.soft_run.argtypes = [P, P, I, I, P]; l.soft_op.argtypes = [P, I, P, P, I]; l.soft_full.restype = P; l.soft_full.argtypes = [P]
            l.soft_texture.argtypes = [P, I, I, P]; l.soft_sprite.argtypes = [P, P, I, P, P, I, P, P, I, I, F, F, I, F, F, P, P, I]
            l.soft_turned.restype = None; l.soft_turned.argtypes = [P, P, P]
            l.soft_dots.argtypes = [P, I, P, P, I]; l.soft_noise.restype = None; l.soft_noise.argtypes = [I, P, P, F, F, I, F, F, P, P]
            l.soft_patch.argtypes = [P, P, I, I, I, I, F, P]; l.soft_opaque.argtypes = [P, I, I, P]; l.soft_values.restype = None; l.soft_values.argtypes = [P, I, P, P]
            l.soft_quads.argtypes = [P, I, I, I, I, C.c_float, I, P, P]; l.soft_embers.argtypes = l.soft_embers16.argtypes = [P, P, C.c_float, C.c_float, I, I, I, I, P, P, P, C.c_float, P, P]; l.soft_embers16.restype = l.soft_sparks.restype = l.soft_between.restype = None; l.soft_sparks.argtypes = [I, P, P, P, P, I, I, C.c_float, C.c_float, P, P, P, C.c_float, P, P]; l.soft_between.argtypes = [P, I, I, P, P, P, P]
            l.soft_lens.argtypes = [P, I, P, I, I, I]; l.soft_samples.restype = None; l.soft_samples.argtypes = [P, I]
            if l.soft_version() != 8: raise OSError('wrong version')
            l.threads = l.soft_threads(int(os.environ.get('LEGECLO_THREADS') or os.cpu_count() or 1)); _L = l; l.name = n; return l
        except (OSError, AttributeError) as ex: _why += '%s: %s; ' % (n, ex)
    return None


def why(): return _why


def _p(a): return a.ctypes.data


def _texture(tex):
    k = id(tex)
    if k not in _TEX:
        h, w = tex.shape[:2]; s = np.ascontiguousarray(tex); d = np.empty((w + 2) * (h + 2) * 4 + 64, np.uint8); _L.soft_texture(_p(s), w, h, _p(d))
        _TEX[k] = (d, w, h, tex); _TURNED[id(d)] = (np.zeros((w + 2) * (h + 2) * 4 + 64, np.uint8), np.zeros(((w + 65) // 64) * ((h + 65) // 64), np.uint8))      # parts lying across the texture: soft.c fills in the tiles it needs
    return _TEX[k]


def _rgbx(u8):
    return cv2.cvtColor(np.ascontiguousarray(u8), cv2.COLOR_RGB2RGBA)      # opacity 255; numpy needs 8 ms for this at 1920x1080, too much for films and moving backgrounds


def release():
    """Free figure textures and full-size pictures (scene finished)."""
    for c in _COMP.values(): c.last = None
    _TEX.clear(); _TURNED.clear(); _BG.clear(); _DOTS.clear(); _KEPT.clear()


class SoftCompositor:
    soft = True      # effects that need OpenGL programs take the way over the main memory

    def __init__(self, W, H):
        if lib() is None: raise RuntimeError('drawing library not available: ' + _why)
        self.W, self.H = W, H; self.j = _L.soft_new(W, H); self.refs = []; self.last = None
        if not self.j: raise MemoryError('not enough memory for the picture')

    def __del__(self):
        if getattr(self, 'j', None) and _L is not None: _L.soft_free(self.j); self.j = None

    def _op(self, op, arr=None, *f):
        v = (C.c_double * max(1, len(f)))(*f); self.refs.append(arr)
        if _L.soft_op(self.j, op, _p(arr) if arr is not None else None, v, len(f)): raise RuntimeError('too many drawing orders in one picture')

    def _start(self): _L.soft_drop(self.j); self.refs.clear()      # a new base picture covers everything drawn before

    def _flush(self, clip=None):
        """Carry out everything collected so far; the working picture then lies complete in memory."""
        with _RUN: _L.soft_run(self.j, None, 0, 1, (C.c_int * 4)(*clip) if clip else None)
        self.refs.clear()

    def samples(self, n):
        """Samples per picture point and direction of the figures: 2, or 1 on a processor that is too slow for 2."""
        _L.soft_samples(self.j, n)

    # ---- base picture ----
    def _bg(self, name, arr):
        if name not in _BG: _BG[name] = _rgbx((np.clip(arr, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8))
        return _BG[name]

    def keep_bg(self, name, arr): self._bg(name, arr)      # before the scene begins, as raster_gl.Compositor.keep_bg
    def keep_u8(self, key, u8):
        if key not in _BG: _BG[key] = _rgbx(u8)

    def begin(self, name, arr): self._start(); self._op(BG, self._bg(name, arr))
    def blend_bg(self, name, arr, p): self._op(MIXBG, self._bg(name, arr), float(min(1.0, max(0.0, p))))

    def begin_u8(self, key, u8):
        self._start()
        if key is None:      # film or moved background; a film shows each of its pictures twice
            if self.last is None or self.last[0] is not u8: self.last = (u8, u8 if u8.shape[2] == 4 else _rgbx(u8))
            self._op(BG, self.last[1]); return
        self.keep_u8(key, u8); self._op(BG, _BG[key])

    def begin_f(self, arr): self._start(); self._op(FLOAT, np.ascontiguousarray(arr, np.float32))

    # ---- figures ----
    def sprite(self, data, tex, scale, ox, oy, a, tone, extra=None):
        if not data['draw'] or a <= 0: return
        g = data.get('_g')
        if g is None: g = data['_g'] = raster_gl.pack(data)
        s = data.get('_s')
        if s is None: s = data['_s'] = np.array([[n, 1.0 if add else 0.0, *col] for (add, col), _, n in g[2]], np.float64).reshape(-1, 6)
        d, w, h, _ = _texture(tex); pw, ph = (data['pw'], data['ph']) if data.get('pw') and data.get('ph') else (w, h); mode = 0; mask = None; f = [0.0] * 12; hsv = 0; fp = data.get('farbe')
        if extra is not None:
            if extra[0] == 'effekt': mode = 3
            elif extra[0] == 'alone': mode = 4
            elif extra[0] == 'mask': mode = 1; mask = np.ascontiguousarray(extra[1].array(), np.float32)
            elif extra[0] == 'maskgray': mode = 5; mask = np.ascontiguousarray(extra[1].array(), np.float32); f[0] = float(extra[2]); f[1] = float(extra[3])      # first the soft edge, then the grey on its result
            else: mode = 2; f[0] = float(extra[1]); f[1] = float(extra[2])
        if fp:
            if mode in (2, 5): raise RuntimeError('magic colour and grey on one figure')
            hsv = 1; f[:9] = [float(x) for x in np.asarray(fp['M']).reshape(-1)[:9]]; f[9:] = [float(fp['a']), float(fp['b']), float(fp['s'])]
        z = _TURNED.get(id(d))
        if z is not None: _L.soft_turned(self.j, _p(z[0]), _p(z[1]))
        r = _L.soft_sprite(self.j, g[0], len(g[0]) // 16, g[1], _p(s), len(s), (C.c_double * 3)(scale, ox, oy), _p(d), w, h, float(pw), float(ph), mode, float(a), float(tone), _p(mask) if mask is not None else None, (C.c_double * 12)(*f), hsv)
        self.refs.append((d, mask, z, g, s))      # the library reads all of this when the picture is drawn
        if r: raise RuntimeError('figure could not be drawn (%d)' % r)

    # ---- whole picture ----
    def cover(self, col, a):
        if a <= 0: return
        c = np.broadcast_to(np.asarray(col, np.float32), (3,)); self._op(COVER, None, float(c[0]) * a, float(c[1]) * a, float(c[2]) * a, float(a))

    def cover_lines(self, col, a, axis):
        a = np.ascontiguousarray(np.asarray(a, np.float32).reshape(-1))
        if a.shape[0] != (self.W if axis == 0 else self.H): raise ValueError('Opacity row has %d values' % a.shape[0])
        if (a > 0).any(): self._op(COLS if axis == 0 else ROWS, a, *(float(x) for x in np.broadcast_to(np.asarray(col, np.float32), (3,))))

    def cover_cols(self, col, a_row): self.cover_lines(col, a_row, 0)
    def overlay_pm(self, arr4, key=None):
        """key: name of a picture that never changes; it is kept as 16 bit numbers."""
        if key is None: self._op(OVER, np.ascontiguousarray(arr4, np.float32)); return
        k = (key, self.W, self.H); a = _KEPT.get(k)
        if a is None:
            if arr4.min() < 0 or arr4.max() > 1.001: self._op(OVER, np.ascontiguousarray(arr4, np.float32)); return
            if len(_KEPT) >= 12: _KEPT.pop(next(iter(_KEPT)))
            a = _KEPT[k] = np.ascontiguousarray(np.rint(np.asarray(arr4, np.float32) * np.float32(ONE)).astype(np.int16))
        self.patch(a, 0, 0)
    def gray(self, strength, fill): self._op(GRAY, None, float(strength), float(fill))
    def patch(self, a, x, y, f=1.0, rows=None):
        """Finished piece (premultiplied, int16, 1.0 = ONE) at picture point x, y with opacity f; rows = opaque_rows(a): figures below are not drawn where nobody can see them."""
        self.refs.append((a, rows))
        if _L.soft_patch(self.j, _p(a), int(x), int(y), a.shape[1], a.shape[0], float(f), _p(rows) if rows is not None else None): raise RuntimeError('too many drawing orders in one picture')

    def fill(self, colour): self._start(); self._op(BG, _clear(self.W, self.H)); self.cover(colour, 1.0)      # one colour everywhere
    def program(self, order, keep):
        """Pixel program of the game (shader_soft.draw)."""
        self.refs.append((order, keep)); v = (C.c_double * 1)()
        if _L.soft_op(self.j, PROG, C.addressof(order), v, 0): raise RuntimeError('too many drawing orders in one picture')

    def quads(self, todo, sheet=0):
        """Particles (list of event_particles.visible) in their order, as raster_gl.Compositor.quads."""
        if not todo: return
        par = np.ascontiguousarray(todo.par); ts = {id(t): t for t in todo.tex}; ts = {k: _dot(t) for k, t in ts.items()}; at = {k: _p(t) for k, t in ts.items()}; tx = (C.c_void_p * len(todo))(*[at[id(t)] for t in todo.tex]); self.refs.append(ts)
        if _L.soft_dots(self.j, len(todo), _p(par), tx, sheet): raise RuntimeError('particles could not be drawn')

    def clamp01(self): self._op(CLAMP)
    def zoom(self, zk, cx, cy):
        w = self.W / 2.0 / zk + 2; h = self.H / 2.0 / zk + 2      # only the part the camera shows is drawn
        c = int(max(0, cx - w)), int(max(0, cy - h)), int(min(self.W, cx + w + 1)), int(min(self.H, cy + h + 1))
        if _L.soft_lens(self.j, ZOOM, (C.c_double * 3)(zk, cx, cy), 3, c[0], c[2]): self._flush(c); self._op(ZOOM, None, float(zk), float(cx), float(cy))
    def shift(self, shx, shy):
        if _L.soft_lens(self.j, SHIFT, (C.c_double * 2)(shx, shy), 2, 0, self.W): self._flush(); self._op(SHIFT, None, float(shx), float(shy))

    def read_f(self):
        self._flush(); a = np.ctypeslib.as_array(C.cast(_L.soft_full(self.j), C.POINTER(C.c_uint16)), (self.H, self.W, 4)); a = np.divide(cv2.cvtColor(a, cv2.COLOR_RGBA2RGB), np.float32(ONE), dtype=np.float32); self._op(FULL)      # never below 0
        return a

    def vorwaermen(self): pass

    def picture(self, out, bgr=True):
        """Finished picture, 4 bytes per point (B G R 255 or R G B 255), into the array out."""
        with _RUN: _L.soft_run(self.j, _p(out), int(bgr), 0, None)
        self.refs.clear()
        return out

    def finish(self, asynchron=False):
        o = self.picture(np.empty((self.H, self.W, 4), np.uint8), False)
        return np.ascontiguousarray(o[..., :3]).tobytes()


def draw(data, tex, H, W, scale, ox, oy, ss=2):
    """One figure alone like raster_gl.draw: premultiplied RGBA float32 (H, W, 4)."""
    c = get_comp(W, H); c._start(); c._op(BG, _clear(W, H)); c.sprite(data, tex, scale, ox, oy, 1.0, 1.0, ('alone',)); c._flush()
    return np.ctypeslib.as_array(C.cast(_L.soft_full(c.j), C.POINTER(C.c_int16)), (H, W, 4)).astype(np.float32) / np.float32(ONE)


_DOTS = {}; _KEPT = {}
def _dot(t):
    """Texture of a particle for soft_dots: 16 bit numbers (1.0 = ONE) with a border of one repeated point."""
    k = _DOTS.get(id(t))
    if k is None: k = _DOTS[id(t)] = (t, np.ascontiguousarray(np.pad(t, ((1, 1), (1, 1), (0, 0)), mode='edge').astype(np.int16) * 64))      # t is kept, so its id stays its own
    return k[1]


def opaque_rows(a):
    r = np.zeros((a.shape[0], 2), np.int32); _L.soft_opaque(_p(a), a.shape[1], a.shape[0], _p(r))
    return r


def _clear(W, H):
    k = ('clear', W, H)
    if k not in _BG: _BG[k] = np.zeros((H, W, 4), np.uint8)
    return _BG[k]


class Preview:
    """Character page of Watch: same interface as raster_gl.Preview."""
    def __init__(self, W, H, ss=2): self.c = SoftCompositor(W, H); self.W, self.H = W, H; self.clear = np.zeros((H, W, 4), np.uint8)

    def draw(self, data, tex, scale, ox, oy):
        c = self.c; c._start(); c._op(BG, self.clear); c.sprite(data, tex, scale, ox, oy, 1.0, 1.0, ('alone',)); o = c.picture(np.empty((2, self.H, self.W, 4), np.uint8), 2)
        return o[0].tobytes(), (o[1].tobytes() if o[1].any() else None)

    def release(self): self.c = None


def get_comp(W, H):
    if (W, H) not in _COMP: _COMP[(W, H)] = SoftCompositor(W, H)
    return _COMP[(W, H)]
