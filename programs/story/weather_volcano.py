"""Weather of the volcano (battle/map/effect/ae_nxn_volcano_all): embers over the whole screen ('moya') and a dark gradient at the top ('Flash').

Evidence (prefab, bundles, data.unity3d):
- 'moya': Image without sprite (the whole rectangle, uv 0 to 1), colour alpha 94/255, material Sg_Boss02Effect with the shader 'Shader Graphs/Boss02Effect' (GLES source in the bundle, additive: source alpha, one).
  Only its first pass draws in a canvas (the second one is the ShadowCaster); all variants of the first pass have the same fragment program.
- 'Flash': sliced Image SP_Gradation_01 with the default material, black. The Animator of the prefab is switched off, so the colour stays as it is in the prefab.
- Order: the particles are in the sorting layer 'BackEffect' (2), the canvas of the battle ('2d/Canvas') is in the layer 'UI' (7): particles first, then moya, then Flash.
With a graphics card the source of the game itself runs; Embers.light is the same calculation for the processor and the reference and only accepts exactly this source."""
import ctypes, struct, zlib
import cv2
import numpy as np
import event_prefab as EP
import event_particles as EVP
from ui_shader import NichtUmgesetzt, _lz4, _pairs

SOURCE = 0x5a9f3ccb      # crc32 of the fragment program that light() repeats
LAYER = 2         # sorting layer of the particles, below the canvas


def _source(o):
    """(fragment program, blend factors) of the drawing pass."""
    t = o.read_typetree(); f = t['m_ParsedForm']; name = f['m_Name']
    if 9 not in t['platforms'] or len(f['m_SubShaders']) != 1: raise NichtUmgesetzt('Shader %s: structure' % name)
    ps = f['m_SubShaders'][0]['m_Passes']; tag = lambda p: dict(_pairs(p['m_State']['m_Tags']['tags'])).get('LIGHTMODE')
    if [tag(p) for p in ps] != ['FORWARDBASE', 'SHADOWCASTER']: raise NichtUmgesetzt('Shader %s: passes' % name)
    i = t['platforms'].index(9); b = bytes(t['compressedBlob']); a, n, m = t['offsets'][i][0], t['compressedLengths'][i][0], t['decompressedLengths'][i][0]; d = _lz4().decompress(b[a:a + n], uncompressed_size=m); src = set()
    for k in range(struct.unpack('<I', d[:4])[0]):
        o_, n, _z = struct.unpack('<III', d[4 + 12 * k:16 + 12 * k]); e = d[o_:o_ + n]; p = e.find(b'#ifdef VERTEX')
        if p < 0: continue
        vs, fs = e[p:].decode('latin-1').split('\x00')[0].split('#ifdef FRAGMENT', 1)
        if '_NoiseTexture' not in fs: continue      # ShadowCaster
        if 'vs_INTERP0 = in_TEXCOORD0;' not in vs or 'vs_INTERP1 = in_COLOR0;' not in vs: raise NichtUmgesetzt('Shader %s: vertex program' % name)
        src.add(fs[:fs.rindex('#endif')].strip())
    st = ps[0]['m_State']['rtBlend0']
    if len(src) != 1 or [(st[k]['val'], st[k]['name']) for k in ('srcBlend', 'destBlend', 'blendOp')] != [(5.0, '<noninit>'), (1.0, '<noninit>'), (0.0, '<noninit>')]: raise NichtUmgesetzt('Shader %s: variants or blending' % name)
    return src.pop()


def _hash(x, y):
    """The random number of the noise in the shader for whole numbers x, y."""
    f = np.float32; a = (x * f(12.9898005) + y * f(78.2330017)) * f(0.159154937); r = np.abs(a); r = r - np.floor(r); a = np.sin(np.where(a >= 0, r, -r) * f(6.28318548)) * f(43758.5469); return a - np.floor(a)


class Embers:
    def __init__(self, res, env, ext, img, w, h, k, W, H):
        """w, h = size of the rectangle in canvas units; k = points per unit."""
        p = img['m_Material']; b = EP._load(res, EP.bundle_of(res, ext[p['m_FileID'] - 1])); O = {o.path_id: o for o in b.objects}; m = O[p['m_PathID']].read_typetree(); q = m['m_Shader']; e = [x.path for x in next(iter(b.assets)).externals]
        sb = EP._load(res, EP.bundle_of(res, e[q['m_FileID'] - 1])); self.src = _source(next(o for o in sb.objects if o.path_id == q['m_PathID']))
        if zlib.crc32(self.src.encode()) != SOURCE: raise NichtUmgesetzt('shader of the embers: other program')
        s = m['m_SavedProperties']; self.f = _pairs(s['m_Floats']); self.c = {n: [float(v[x]) for x in 'rgba'] for n, v in _pairs(s['m_Colors']).items()}; t = _pairs(s['m_TexEnvs'])['_NoiseTexture']['m_Texture']; x = O[t['m_PathID']].read(); ts = x.m_TextureSettings
        if t['m_FileID'] or (ts.m_WrapU, ts.m_WrapV, ts.m_FilterMode, x.m_MipCount) != (0, 0, 1, 1): raise NichtUmgesetzt('texture of the embers')
        self.tex = np.ascontiguousarray(np.array(x.image.convert('RGBA'))[::-1]); c = img['m_Color']; self.col = [round(float(c[n]) * 255.0) / 255.0 for n in 'rgba']      # row 0 = v 0; colours of an Image have 8 bits
        self.W, self.H, self.w, self.h = W, H, w * k, h * k; self._st = None; self._gl = {}; self._mem = None

    def _still(self):
        """What does not depend on the time: uv of every point, texture there, shifted uv."""
        if self._st is None:
            f = np.float32; u = ((np.arange(self.W) + 0.5 - self.W / 2.0) / self.w + 0.5).astype(f); v = (0.5 - (np.arange(self.H) + 0.5 - self.H / 2.0) / self.h).astype(f); th, tw = self.tex.shape[:2]; mx, my = np.meshgrid(u * tw - f(0.5), v * th - f(0.5))
            t = cv2.remap(self.tex.astype(f) / f(255.0), mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP); s = f(self.f['_ScrollNoisePower']); self._st = (u, v, t, np.ascontiguousarray(t[..., 0] * s + u[None], f), np.ascontiguousarray(t[..., 1] * s + v[:, None], f)); self._ends = [f(q(z)) for z in self._st[3:] for q in (np.min, np.max)]
        return self._st

    def light(self, t, small=False):
        """(H, W, 3): what the embers add to the picture. The fragment program step by step. small (only with soft.c): (H, W, 4) as 16 bit numbers for SoftCompositor.patch."""
        f = np.float32; u, v, tx, su, sv = self._still(); umin, umax, vmin, vmax = self._ends; sx, sy = self.c['_ScrollSpeed'][:2]; dx, dy = f(t * sx), f(t * sy); n = f(self.f['_NoisePower']); aura = np.array(self.c['_AuraColor'], f); gain = f(self.col[3])
        if self.col[:3] != [1.0, 1.0, 1.0]: raise NichtUmgesetzt('colour of the embers')
        lat = []
        for scale, weight in ((n, 0.125), (n * f(0.5), 0.25), (n * f(0.25), 0.5)):      # noise in three sizes: a random number at every corner, smooth between them
            x0, y0 = int(np.floor((umin + dx) * scale)), int(np.floor((vmin + dy) * scale)); x1, y1 = int(np.floor((umax + dx) * scale)) + 2, int(np.floor((vmax + dy) * scale)) + 2
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1, dtype=f), np.arange(y0, y1 + 1, dtype=f)); lat.append((scale, f(weight), x0, y0, _hash(gx, gy)))
        def rows(a, b):
            q = np.zeros((b - a, self.W), f)
            for scale, weight, x0, y0, g in lat:
                m = []
                for s, d, o in ((su, dx, x0), (sv, dy, y0)): p = (s[a:b] + d) * scale; i = np.floor(p); p -= i; m.append(i - f(o) + p * p * (f(3.0) - f(2.0) * p))
                q += cv2.remap(g, m[0], m[1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) * weight
            al = np.minimum(q * aura[3], 1.0) * gain; out[a:b] = np.clip(q[..., None] * aura[:3], 0.0, 1.0) * al[..., None]; self._q[a:b] = q
        import raster_soft
        lib = raster_soft.lib()
        if not small: self._q = np.empty((self.H, self.W), f); out = np.zeros((self.H, self.W, 3), f)
        else:      # the same memory for every picture
            if self._mem is None: self._mem = (np.empty((self.H, self.W), f), np.empty((self.H, self.W, 4), np.int16))
            self._q, out = self._mem
        if lib is None: EVP.bands(self.H, rows)
        else:      # the same in soft/soft.c
            par = np.array([[z, w, x0, y0, g.shape[1]] for z, w, x0, y0, g in lat], np.float64); tb = [np.ascontiguousarray(g) for *_, g in lat]; tp = (ctypes.c_void_p * 3)(*[g.ctypes.data for g in tb])
            EVP.bands(self.H, lambda a, b: (lib.soft_embers16 if small else lib.soft_embers)(su.ctypes.data, sv.ctypes.data, float(dx), float(dy), self.W, a, b, 3, par.ctypes.data, tp, aura.ctypes.data, float(gain), self._q.ctypes.data, out.ctypes.data), 34)
        # sparks: one moving point per field of a 24 x 24 grid; only its close surroundings are bright
        lo, hi = self.f['_SparksMin'], self.f['_SparksMax']; r = 1.0 - lo; c = self.c['_SparksColor']; U, V = (u + dx) * f(24.0), (v + dy) * f(24.0); X, Y = np.meshgrid(np.arange(np.floor(U[0]) - 1, np.floor(U[-1]) + 2, dtype=f), np.arange(np.floor(V[-1]) - 1, np.floor(V[0]) + 2, dtype=f)); X, Y = X.ravel(), Y.ravel()
        def rnd(a, b): q = (X * f(a) + Y * f(b)) * f(0.159154937); p = np.abs(q); p -= np.floor(p); q = np.sin(np.where(q >= 0, p, -p) * f(6.28318548)); return q - np.floor(q)
        T = f(t * 4.0); PX = X + np.sin(T * rnd(47.6300011, 89.9800034)) * f(0.5) + f(0.5); PY = Y + np.cos(T * rnd(15.2700005, 99.4100037)) * f(0.5) + f(0.5); du, dv = (U[-1] - U[0]) / (self.W - 1), (V[0] - V[-1]) / (self.H - 1)
        if small:
            g = [np.ascontiguousarray(z, f) for z in (PX, PY, U, V, tx, aura, c)]; p = [z.ctypes.data for z in g]
            lib.soft_sparks(len(g[0]), *p[:4], self.W, self.H, float(lo), float(hi), *p[4:], float(gain), self._q.ctypes.data, out.ctypes.data); return out
        for px, py in zip(PX, PY):
            xa, xb = int(np.ceil((px - r - U[0]) / du)), int(np.floor((px + r - U[0]) / du)) + 1; ya, yb = int(np.ceil((V[0] - py - r) / dv)), int(np.floor((V[0] - py + r) / dv)) + 1; xa, xb, ya, yb = max(xa, 0), min(xb, self.W), max(ya, 0), min(yb, self.H)
            if xb <= xa or yb <= ya: continue
            d = np.sqrt((U[None, xa:xb] - px) ** 2 + (V[ya:yb, None] - py) ** 2); s = np.clip((1.0 - d - lo) / (hi - lo), 0.0, 1.0); s = (s * s * (3.0 - 2.0 * s))[..., None]; p = tx[ya:yb, xa:xb]; q = self._q[ya:yb, xa:xb, None]
            z = np.clip(q * aura + s * p * np.array(c, f), 0.0, None); z = np.minimum(z[..., :3], 1.0) * np.minimum(z[..., 3:] * gain, 1.0); o = out[ya:yb, xa:xb, :3]
            np.maximum(o, z, out=o)
        return out

    def draw(self, comp, t):
        """On the graphics card: the program of the game."""
        import moderngl
        ctx = comp.ctx; st = self._gl.get(id(ctx))
        if st is None:
            s = self.src.replace('#version 300 es', '#version 330').replace('#define HLSLCC_ENABLE_UNIFORM_BUFFERS 1', '#define HLSLCC_ENABLE_UNIFORM_BUFFERS 0').replace('#define UNITY_SUPPORTS_UNIFORM_LOCATION 1', '#define UNITY_SUPPORTS_UNIFORM_LOCATION 0')
            vs = '#version 330\nin vec2 p; uniform vec4 col; uniform vec2 half_; out vec4 vs_INTERP0; out vec4 vs_INTERP1;\nvoid main(){ gl_Position = vec4(p, 0.0, 1.0); vs_INTERP0 = vec4(p * half_ + 0.5, 0.0, 0.0); vs_INTERP1 = col; }'
            pr = ctx.program(vertex_shader=vs, fragment_shader=s); tx = ctx.texture(self.tex.shape[1::-1], 4, self.tex.tobytes()); tx.filter = (moderngl.LINEAR, moderngl.LINEAR); tx.repeat_x = tx.repeat_y = True; b = ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], 'f4').tobytes())
            for n in pr:
                if n.startswith('_') and n not in ('_Time', '_NoiseTexture'): v = self.f[n] if n in self.f else self.c[n]; pr[n].value = v if n in self.f else tuple(v[:pr[n].dimension])
            pr['col'].value = tuple(self.col); pr['half_'].value = (self.W / self.w / 2.0, self.H / self.h / 2.0); st = self._gl[id(ctx)] = (pr, tx, b, ctx.vertex_array(pr, [(b, '2f', 'p')]), ctx)
        out = comp.out; pr, tx = st[:2]; tx.use(0); pr['_NoiseTexture'].value = 0; pr['_Time'].value = (t / 20.0, t, t * 2.0, t * 3.0)
        out.use(); out.viewport = (0, 0, self.W, self.H); ctx.enable(moderngl.BLEND); ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE, moderngl.ZERO, moderngl.ONE); st[3].render(moderngl.TRIANGLE_STRIP); comp.clamp01()


class Pictures:
    """The two Images of the prefab, in the order of its objects."""
    def __init__(self, res, env, ext, root, k, W, H):
        O = {o.path_id: o for o in env.objects}; T = lambda p: O[p['m_PathID']].read_typetree(); top = next(o.read_typetree() for o in env.objects if o.type.name == 'RectTransform' and not o.read_typetree()['m_Father']['m_PathID']); kids = []
        v = lambda r, n: (round(r[n]['x'], 4), round(r[n]['y'], 4)); part = lambda g, n: next((O[c['component']['m_PathID']].read_typetree() for c in g['m_Component'] if O[c['component']['m_PathID']].type.name == n), None)
        for c in top['m_Children']: r = T(c); g = T(r['m_GameObject']); kids.append((g['m_Name'], g, r, part(g, 'MonoBehaviour')))
        a = part(T(top['m_GameObject']), 'Animator'); q = (0.0, 0.0, 0.0, 1.0); no = lambda w: NichtUmgesetzt('volcano weather: %s' % w)
        if [x[0] for x in kids] != ['moya', 'Flash', 'volcano_all'] or not all(x[1]['m_IsActive'] for x in kids) or a is None or a['m_Enabled']: raise no('structure of the prefab')
        (_, _, r, m), (_, _, s, f) = kids[:2]
        if any(tuple(x['m_LocalRotation'][n] for n in 'xyzw') != q or x['m_Children'] or (v(x, 'm_AnchorMin'), v(x, 'm_AnchorMax'), v(x, 'm_Pivot')) != ((0, 0), (1, 1), (0.5, 0.5)) for x in (r, s)): raise no('place of the pictures')
        if (v(r, 'm_SizeDelta'), v(r, 'm_AnchoredPosition'), v(r, 'm_LocalScale')) != ((0, 0), (0, 0), (1, 1)) or m['m_Type'] or m['m_Sprite']['m_PathID'] or not m['m_Enabled']: raise no('picture moya')
        self.embers = Embers(res, env, ext, m, root[0], root[1], k, W, H); p = f['m_Sprite']; se = EP._load(res, EP.bundle_of(res, ext[p['m_FileID'] - 1])); so = {o.path_id: o for o in se.objects}; z = so[p['m_PathID']].read_typetree(); t = z['m_RD']['texture']; tr = z['m_RD']['textureRect']; tex = so[t['m_PathID']].read()
        im = np.array(tex.image.convert('RGBA')); c = f['m_Color']
        if f['m_Material']['m_PathID'] or f['m_Type'] != 1 or not f['m_FillCenter'] or not f['m_Enabled'] or t['m_FileID'] or (tr['x'], tr['y'], tr['width'], tr['height']) != (0.0, 0.0, float(tex.m_Width), float(tex.m_Height)) or z['m_Border']['y'] or z['m_Border']['w'] or tex.m_MipCount != 1 or tex.m_TextureSettings.m_WrapV != 1: raise no('picture Flash')
        if (im[..., :3] != 255).any() or z['m_PixelsToUnits'] != 100.0 or f['m_PixelsPerUnitMultiplier'] != 1.0 or any(c[n] for n in 'rgb') or v(s, 'm_SizeDelta')[0] or v(s, 'm_AnchoredPosition')[0] or v(s, 'm_LocalScale')[0] != 1: raise no('gradient of Flash')
        h = (root[1] + s['m_SizeDelta']['y']) * s['m_LocalScale']['y']; w = root[0]; y = (H / 2.0 - (np.arange(H) + 0.5)) / k - s['m_AnchoredPosition']['y'] + h / 2.0; x = (np.arange(W) + 0.5 - W / 2.0) / k + w / 2.0; n, m = im.shape[:2]; bl, br = z['m_Border']['x'], z['m_Border']['z']
        mx, my = np.meshgrid((np.interp(x, [0.0, bl, w - br, w], [0.0, bl, m - br, m]) - 0.5).astype(np.float32), ((1.0 - y / h) * n - 0.5).astype(np.float32))      # sliced: the borders left and right keep their width
        a = cv2.remap(im[..., 3].astype(np.float32) / np.float32(255.0), mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) * np.float32(c['a']); a[(y < 0) | (y > h)] = 0.0; self.dark = a[..., None]; self.over = np.ascontiguousarray(np.dstack([np.zeros((H, W, 3), np.float32), a]))

    def frame(self, fr, t): return np.minimum(fr + self.embers.light(t), 1.0) * (1.0 - self.dark)

    def draw(self, comp, t):
        if not getattr(comp, 'soft', False): self.embers.draw(comp, t)
        else: comp.patch(self.embers.light(t, True), 0, 0); comp.clamp01()      # opacity 0: only adds light
        comp.overlay_pm(self.over, key='volcano gradient')
