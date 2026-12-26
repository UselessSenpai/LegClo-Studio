"""Moving picture of an event illustration: Image with the material shader Techcross/Effect/UVEffect (background of mo_event07_01 and mo_event07_02, event 16).

Evidence: the pixel program of the game (D3D11, in the material's bundle) for the keywords of the material, read with ui_shader.shader_programs/decode_dxbc:
  q = (uv - P.xy) * 0.5 / A.yz + 0.5 + time * P.zw;  d = 2 * distortion(q) - 1;  k = 0.5 * cos(A.w * time) + 0.5;  o = (d.r + d.g + d.b) * k * A.x / 3;  colour = picture(uv + o * mask(uv).b) * vertex colour
  with P = _PositionParameterDistortion, A = _AddParameterDistortion; the picture is the texture of the Image's sprite (UI: CanvasRenderer sets _MainTex).
Flow computes this in a form that is fast enough for playing; it accepts only exactly this program (compared instruction by instruction). reference() runs the program of the game itself (ui_shader.run_ps) for comparison.
_Time is the time since the start of the game in the original; as for the other effects (ui_shader) it starts with the picture here."""
import os
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np
import ui_shader as U

_PROGRAM = [
    ('add', 'r0.xy v2.xyxx -cb0,19.xyxx'), ('mul', 'r0.xy r0.xyxx (0.5,0.5,0,0)'), ('div', 'r0.xy r0.xyxx cb0,21.yzyy'), ('add', 'r0.xy r0.xyxx (0.5,0.5,0,0)'), ('mad', 'r0.xy cb1,0.yyyy cb0,19.zwzz r0.xyxx'),
    ('sample', 'r0.xyzw r0.xyxx t1.xyzw s2.xxxx'), ('mad', 'r0.xyz r0.xyzx (2,2,2,0) (-1,-1,-1,0)'), ('mul', 'r0.w cb0,21.wwww cb1,0.yyyy'), ('sincos', 'null.xxxx r0.w r0.wwww'), ('mad', 'r0.w r0.wwww (0.5,0.5,0.5,0.5) (0.5,0.5,0.5,0.5)'),
    ('mul', 'r0.xy r0.wwww r0.xyxx'), ('add', 'r0.x r0.yyyy r0.xxxx'), ('mad', 'r0.x r0.zzzz r0.wwww r0.xxxx'), ('mul', 'r0.x r0.xxxx cb0,21.xxxx'), ('mul', 'r0.x r0.xxxx (0.333333,0.333333,0.333333,0.333333)'),
    ('sample', 'r1.xyzw v2.xyxx t0.xyzw s1.xxxx'), ('mad', 'r0.xy r0.xxxx r1.zzzz v2.xyxx'), ('sample', 'r0.xyzw r0.xyxx t2.xyzw s0.xxxx'), ('mul', 'o0.xyzw r0.xyzw v1.xyzw'), ('ret', '')]


_POOL = []
def _pool():
    if not _POOL: _POOL.append(ThreadPoolExecutor(max(1, min(8, os.cpu_count() or 1))))
    return _POOL[0]


def _text(o):
    if o['ty'] == 'imm': return '(%s)' % ','.join('%.6g' % float(np.uint32(x).view(np.float32)) for x in o['imm'])
    return ('-' if o['neg'] else '') + ('|' if o['abs'] else '') + o['ty'] + ','.join(str(i) for i in o.get('idx', [])) + '.' + ''.join('xyzw'[k] for k in o.get('swz', []))


class Flow:
    """At time t the picture in output size: at(t, W, H) -> 8-bit RGB. im = sprite of the Image (RGBA, 8 bit), rect = (centre x, centre y, width, height) in canvas units (1280 x 720)."""

    def __init__(self, env, material, im, rect):
        objs = {o.path_id: o for o in env.objects}; T = {}
        def tree(p):
            if p not in T: T[p] = objs[p].read_typetree()
            return T[p]
        pf = self.pf = U.PrefabEffekt.__new__(U.PrefabEffekt); pf._objs = objs; pf._T = tree; pf.name = 'event picture'; m = self.mat = pf._material(objs, tree, material, 'event picture'); sh = m['shader']
        kw = frozenset(k for k in m['kw'] if k in sh['keywords']); f = next((f for f in sh['frag'] if f['keywords'] == kw), None)
        if sh['name'] != 'Techcross/Effect/UVEffect' or f is None: raise U.NichtUmgesetzt('image material with shader %s' % sh['name'])
        self.prog = U.decode_dxbc(f['dxbc']); self.tab = f['params']
        if [(n, ' '.join(_text(o) for o in ops)) for n, sat, ops in self.prog['ins']] != _PROGRAM or any(sat for _, sat, _ in self.prog['ins']): raise U.NichtUmgesetzt('image material: other program of the shader UVEffect')
        reg = {n: r for n, (r, _s) in self.tab['texs'].items()}; blend = [int(m['floats'][sh['blend'][k]]) for k in (0, 2)]
        if reg != {'_EffectMaskTex': 0, '_DistortionTexture': 1, '_MainTex': 2} or blend != [5, 10] or int(m['floats']['_ColorMask']) != 15: raise U.NichtUmgesetzt('image material: other setting of the shader UVEffect')
        if any(m['tex'][n] is None or tuple(m['tex'][n][1]) != (1.0, 1.0, 0.0, 0.0) for n in reg): raise U.NichtUmgesetzt('image material with texture offset')
        mask, dist, main = (pf._texture(m['tex'][n][0]) for n in ('_EffectMaskTex', '_DistortionTexture', '_MainTex'))
        if (mask.wrapu, mask.wrapv, mask.filt, dist.wrapu, dist.wrapv, dist.filt, main.wrapu, main.wrapv, main.filt) != (1, 1, 1, 0, 0, 1, 1, 1, 1): raise U.NichtUmgesetzt('image material: other texture settings')
        self.rgba = im; self.mask = mask; self.main = U._Tex(im, 1, 1, 1); self.dist = dist; self.sum = (2.0 * dist.a[..., :3] - 1.0).sum(-1).astype(np.float32); self.rect = rect
        c = m['colors']; g = lambda n: [float(c[n][k]) for k in 'rgba']; self.P = g('_PositionParameterDistortion'); self.A = g('_AddParameterDistortion'); self._fix = {}
        x0, y0, x1, y1 = (int(v) for v in self._cut(1280.0, 720.0)); d = int(np.ceil(abs(self.A[0]) * max(im.shape[:2]))) + 2      # the colour may come from d points away
        if im[max(0, y0 - d):y1 + d, max(0, x0 - d):x1 + d, 3].min() != 255: raise U.NichtUmgesetzt('moving picture with transparent points')

    def _cut(self, W, H):
        """Visible part of the picture in its own points."""
        cx, cy, w, h = self.rect; ih, iw = self.rgba.shape[:2]
        if w < 1280.0 or h < 720.0 or abs(cx) > (w - 1280.0) / 2 + 0.01 or abs(cy) > (h - 720.0) / 2 + 0.01: raise U.NichtUmgesetzt('moving picture does not cover the screen')
        return (w / 2 - cx - 640) / w * iw, (h / 2 + cy - 360) / h * ih, (w / 2 - cx + 640) / w * iw + 1, (h / 2 + cy + 360) / h * ih + 1

    def _uv(self, W, H):
        cx, cy, w, h = self.rect; k = min(W / 1280.0, H / 720.0)
        return ((np.arange(W) + 0.5 - (W / 2 + cx * k - w * k / 2)) / (w * k)).astype(np.float32), (1.0 - (np.arange(H) + 0.5 - (H / 2 - cy * k - h * k / 2)) / (h * k)).astype(np.float32)

    @staticmethod
    def _line(q, n):
        """Linear sampling of a repeating texture along one axis: indices and weight."""
        p = np.mod(np.asarray(q, np.float64) * n - 0.5, n); i = np.floor(p).astype(np.int64); return i % n, (i + 1) % n, (p - i).astype(np.float32)

    def at(self, t, W, H):
        ih, iw = self.rgba.shape[:2]; dh, dw = self.sum.shape; P, A = self.P, self.A
        if (W, H) not in self._fix:
            u, v = self._uv(W, H); mm = self.mask.sample(np.tile(u, (H, 1)), np.tile(v[:, None], (1, W)))[..., 2]
            self._fix = {(W, H): (u, v, np.ascontiguousarray(mm), u * iw - 0.5, (1.0 - v) * ih - 0.5, self.rgba[..., :3].copy(), np.empty((H, W, 3), np.uint8))}; self._across = None
        u, v, mm, mx, my, rgb, out = self._fix[(W, H)]; N = 32
        if self._across is None or P[2]:
            i0, i1, fx = self._line((u - P[0]) * 0.5 / A[1] + 0.5 + t * P[2], dw); self._across = np.ascontiguousarray(self.sum[:, i0] * (1.0 - fx) + self.sum[:, i1] * fx, np.float32)
        j0, j1, fy = self._line(1.0 - ((v - P[1]) * 0.5 / A[2] + 0.5 + t * P[3]), dh); a = np.float32(A[0] / 3.0 * (0.5 * np.cos(A[3] * t) + 0.5)); s = self._across; wx, wy = np.float32(iw), np.float32(-ih)
        def part(y0):      # a few rows at a time: stays in the cache of the processor
            y1 = min(y0 + N, H); o = s[j0[y0:y1]]; o *= (1.0 - fy[y0:y1])[:, None]; b = s[j1[y0:y1]]; b *= fy[y0:y1, None]; o += b; o *= mm[y0:y1]; o *= a
            np.multiply(o, wx, out=b); b += mx; o *= wy; o += my[y0:y1, None]; cv2.remap(rgb, b, o, cv2.INTER_LINEAR, dst=out[y0:y1], borderMode=cv2.BORDER_REPLICATE)
        list(_pool().map(part, range(0, H, N))); return out.copy()

    def reference(self, t, W, H):
        """The same picture with the program of the game, instruction by instruction (slow)."""
        u, v = self._uv(W, H); uv = np.dstack([np.tile(u, (H, 1)), np.tile(v[:, None], (1, W))]).astype(np.float32)
        return U.run_ps(self.prog, self.pf._params(self.mat, self.prog, self.tab, t), {0: self.mask, 1: self.dist, 2: self.main}, uv, (1, 1, 1, 1), (H, W))[..., :3]
