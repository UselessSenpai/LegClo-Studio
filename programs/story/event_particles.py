"""Particles of an event picture (Alter.UI.ParticleViewBehaviour): a particle prefab drawn into a render texture that a RawImage shows inside the picture.

Evidence (libil2cpp of the game):
- ParticleViewBehaviour.Start (0x28692f0): DynamicRenderTextureFactory.Create(renderTextureSize 1920 x 1080), camera background = renderTextureClearColor; prefab background/prefabs/eventdata/<particlePath> (PathUtility.GetEventAvatarPath);
  SetRenderImage (0x2868e68): prefab under StartPoint, place particlePos, scale (particleScale, 1), RawImage 'dispImage' switched on and showing the render texture.
- Camera: prefab ui/rendertexture/dynamicrendertexturecamera (resources.assets): orthographic, near 0.01, far 500; SetRenderTextureSize (0x2ab21c8): size = height / 720 * 5 = 7.5; StartPoint 15 units in front of the camera
  (ChangeStartPoint(0, false) 0x2ab3c98: 0/0 = centre). So the picture is 26.67 x 15 units, 72 points of the render texture per unit.
- Blending into the render texture: state of the material's shader (colour and alpha alike), start = clear colour (1, 1, 1, alpha 0). The RawImage has no material: UI/Default, SrcAlpha/OneMinusSrcAlpha: picture = below * (1 - A) + RGB * A.
Particles: particles_unity.py. The start time is the start of the picture (loading time 0, as everywhere)."""
import ctypes
import os
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np
from pathlib import Path
from particles_lines import NichtUmgesetzt
from particles_shuriken import _rot_quat
import particles_unity as PU

VIEW_H = 15.0; VIEW_W = VIEW_H * 1920.0 / 1080.0; CAM = np.array([0.0, 0.0, -15.0])


def material(res, env, ext, ptr, what):
    """dict(tex = RGBA 8 bit, add = additive) of a particle material; only shaders whose result is texture x vertex colour."""
    import event_prefab as EP
    objs = {o.path_id: o for o in env.objects}; e2 = ext
    if ptr['m_FileID']:
        me = EP._load(res, EP.bundle_of(res, ext[ptr['m_FileID'] - 1])); objs = {o.path_id: o for o in me.objects}; e2 = [x.path for x in next(iter(me.assets)).externals]
    if ptr['m_PathID'] not in objs: raise NichtUmgesetzt('%s: material not found' % what)
    m = objs[ptr['m_PathID']].read_typetree(); sp = m['m_SavedProperties']; fl = dict(sp['m_Floats'])
    if m['m_Shader']['m_FileID'] or m['m_Shader']['m_PathID'] not in objs: raise NichtUmgesetzt('%s: shader in another bundle' % what)
    so = objs[m['m_Shader']['m_PathID']]; white = False; nm = so.read_typetree()['m_ParsedForm']['m_Name']; cull = 0
    if nm == 'Mobile/Particles/Additive': add = True
    elif nm == 'Mobile/Particles/Alpha Blended': add = False
    elif nm == 'Techcross/Standard':
        if [int(fl.get(k, -1)) for k in ('_BlendSrc', '_BlendDst', '_ColorMask', '_Cull')] != [5, 10, 15, 2]: raise NichtUmgesetzt('%s: blending of the material' % what)
        add = False; cull = 2; _plain(so, m, what); white = True
    else: raise NichtUmgesetzt('%s: shader %s' % (what, nm))
    if m['m_CustomRenderQueue'] not in (-1, 3000): raise NichtUmgesetzt('%s: render queue' % what)
    te = dict(sp['m_TexEnvs'])['_MainTex']
    if (te['m_Scale']['x'], te['m_Scale']['y'], te['m_Offset']['x'], te['m_Offset']['y']) != (1.0, 1.0, 0.0, 0.0): raise NichtUmgesetzt('%s: texture scale' % what)
    tp = te['m_Texture']
    if tp['m_PathID'] == 0: return dict(tex=[np.full((4, 4, 4), 255, np.uint8)], add=add, cull=cull, white=white)      # no texture: white
    if tp['m_FileID']: objs = {o.path_id: o for o in EP._load(res, EP.bundle_of(res, e2[tp['m_FileID'] - 1])).objects}
    if tp['m_PathID'] not in objs: raise NichtUmgesetzt('%s: texture not found' % what)
    return dict(tex=mips(objs[tp['m_PathID']].read(), what), add=add, cull=cull, white=white)


def mips(t, what):
    """All stored mip levels of a texture (RGBA 8 bit, upright)."""
    f = int(t.m_TextureSettings.m_FilterMode); n = int(t.m_MipCount); out = [np.ascontiguousarray(np.array(t.image.convert('RGBA')))]
    if n == 1: return out
    if f != 1 or t.m_TextureSettings.m_MipBias != 0.0: raise NichtUmgesetzt('%s: texture filter' % what)
    size = {10: lambda w, h: max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * 8, 12: lambda w, h: max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * 16, 25: lambda w, h: max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * 16, 4: lambda w, h: w * h * 4}.get(int(t.m_TextureFormat))
    if size is None: raise NichtUmgesetzt('%s: texture format %s with mip levels' % (what, t.m_TextureFormat))
    from UnityPy.export.Texture2DConverter import parse_image_data
    d = bytes(t.get_image_data()); w, h = t.m_Width, t.m_Height; at = size(w, h)
    for _ in range(n - 1):
        w, h = max(1, w // 2), max(1, h // 2); k = size(w, h)
        if at + k > len(d): raise NichtUmgesetzt('%s: mip levels incomplete' % what)
        im = parse_image_data(d[at:at + k], w, h, t.m_TextureFormat, t.object_reader.version, t.object_reader.platform, getattr(t, 'm_PlatformBlob', None), True); out.append(np.ascontiguousarray(np.array(im.convert('RGBA'))[:h, :w])); at += k
    return out


def _plain(so, m, what):
    """Shader with many options: its own pixel program (run by ui_shader) must give texture x alpha for white particles (the only ones that use it)."""
    import ui_shader as U
    sh = U.shader_programs(so); kw = frozenset(k for k in (m.get('m_ValidKeywords') or []) if k in sh['keywords']); f = next((f for f in sh['frag'] if f['keywords'] == kw), None)
    if f is None or 'dxbc' not in f: raise NichtUmgesetzt('%s: program of the shader %s' % (what, sh['name']))
    try:
        prog = U.decode_dxbc(f['dxbc']); mat = dict(shader=sh, floats=dict(m['m_SavedProperties']['m_Floats']), colors=dict(m['m_SavedProperties']['m_Colors'])); pf = U.PrefabEffekt.__new__(U.PrefabEffekt); rs = np.random.RandomState(1)
        ps = so.read_typetree()['m_ParsedForm']['m_SubShaders'][0]['m_Passes'][0]; nm = {i: n for n, i in ps['m_NameIndices']}; tx = {nm[x['m_NameIndex']]: x['m_Index'] for x in ps['progFragment']['m_CommonParameters']['m_TextureParams']}; tx.update({n: v[0] for n, v in f['params']['texs'].items()}); main = tx['_MainTex']; t = U._Tex(rs.randint(0, 256, (16, 16, 4)).astype(np.uint8), 1, 1, 1); white = U._Tex(np.full((4, 4, 4), 255, np.uint8), 1, 1, 1)
        uv = rs.random_sample((24, 24, 2)).astype(np.float32); c = (1.0, 1.0, 1.0, 0.6)
        for tt in (0.0, 3.7):
            o = U.run_ps(prog, pf._params(mat, prog, f['params'], tt), {k: t if k == main else white for k in prog['tex']}, uv, c, (24, 24))
            if np.abs(o - t.sample(uv[..., 0], uv[..., 1]) * np.array(c, np.float32)).max() > 1e-4: raise NichtUmgesetzt('%s: the shader %s does more than texture x alpha' % (what, sh['name']))
    except (U.NichtUmgesetzt, KeyError) as ex: raise NichtUmgesetzt('%s: shader %s (%s)' % (what, sh['name'], ex))


def systems(env, material_of, name, scale=(1.0, 1.0, 1.0), other=(), root=None, layer=0):
    """Active particle systems of a prefab with their materials, in the space of the prefab's parent. material_of(ptr) -> material. scale = scale of the parent (counts for systems with scaling mode 'hierarchy');
    other = further components that the caller takes care of; root = (position, scale) the game gives the outermost object when it runs; layer = sorting layer the caller takes care of."""
    O = {o.path_id: o for o in env.objects}; T = {}; out = []
    def tree(p):
        if p not in T: T[p] = O[p].read_typetree()
        return T[p]
    vec = lambda q: np.array([q['x'], q['y'], q['z']], float)
    def visit(p, R0, T0, S0):
        t = tree(p); g = tree(t['m_GameObject']['m_PathID'])
        if not g['m_IsActive']: return
        q = t['m_LocalRotation']; s = vec(t['m_LocalScale']); at = vec(t['m_LocalPosition'])
        if root is not None and t['m_Father']['m_PathID'] == 0: at, s = (np.array(v, float) for v in root)
        R = R0 @ _rot_quat(q['x'], q['y'], q['z'], q['w']); P = R0 @ (S0 * at) + T0; ps = pr = None
        for k in g['m_Component']:
            i = k['component']['m_PathID']; n = O[i].type.name
            if n == 'ParticleSystem': ps = tree(i)
            elif n == 'ParticleSystemRenderer':
                pr = tree(i)
                if layer and pr['m_SortingLayer'] == layer: pr = dict(pr, m_SortingLayer=0)
            elif n not in ('Transform', 'RectTransform') + tuple(other): raise NichtUmgesetzt('%s: component %s' % (name, n))
        if ps is not None and pr is not None and pr['m_Enabled'] and ps['InitialModule']['maxNumParticles'] > 0:
            what = '%s/%s' % (name, g['m_Name'])
            if ps['scalingMode'] not in (0, 1): raise NichtUmgesetzt('%s: scaling mode %s' % (what, ps['scalingMode']))
            if np.abs(R - np.eye(3)).max() > 1e-6 and (ps['scalingMode'] == 0 and np.ptp(S0 * s) > 1e-6 or np.ptp(S0) > 1e-6 and np.ptp(s) > 1e-6): raise NichtUmgesetzt('%s: rotation together with uneven scale' % what)
            y = PU.System(ps, pr, R, P, S0 * s if ps['scalingMode'] == 0 else s, what, len(out)); y.mat = material_of(pr['m_Materials'][0], what)
            if y.align == 2 and np.abs(R - np.eye(3)).max() > 1e-6 or y.mat['cull'] and y.rot3: raise NichtUmgesetzt('%s: alignment of the particles' % what)
            if y.mat['white'] and not y.is_white(): raise NichtUmgesetzt('%s: coloured particles with this shader' % what)
            out.append(y)
        if np.ptp(S0) > 1e-6 and np.abs(R - R0).max() > 1e-6 and t['m_Children']: raise NichtUmgesetzt('%s: rotation below an uneven scale' % name)
        for c in t['m_Children']: visit(c['m_PathID'], R, P, S0 * s)
    for p, o in O.items():
        if o.type.name in ('Transform', 'RectTransform') and tree(p)['m_Father']['m_PathID'] == 0: visit(p, np.eye(3), np.zeros(3), np.array(scale, float))
    for a in out:      # systems of the same order: the order of drawing must be known unless both only add light
        for b in out:
            if a is not b and a.order == b.order and (a.unsure_order or b.unsure_order) and not (a.mat['add'] and b.mat['add']): raise NichtUmgesetzt('%s: drawing order of %s and %s' % (name, a.name, b.name))
    return out


def ordered(sy): return sorted(sy, key=lambda s: (s.order, -s.depth()))


class Todo:
    """Particles ready for drawing, in their order. par (n, 23) = y0, y1, x0, x1, width and height of the texture, matrix point -> texture point (6), matrix point -> (u, v) (6), colour (3), alpha, additive; tex = texture of every particle; sets = {id of a texture: (all mip levels it belongs to, its level)}.
    Going through it gives (y0, y1, x0, x1, texture, matrix, matrix, colour, alpha, additive) for every particle (for sample())."""
    __slots__ = ('par', 'tex', 'sets')
    def __init__(self, par=None, tex=(), sets=None): self.par = np.empty((0, 23)) if par is None else par; self.tex = list(tex); self.sets = dict(sets or {})
    @classmethod
    def of(cls, q):
        """From a list of such tuples."""
        return q if isinstance(q, cls) else cls(np.array([[*p[:4], p[4].shape[1], p[4].shape[0], *p[5].reshape(-1), *p[6].reshape(-1), *p[7], p[8], float(p[9])] for p in q], np.float64).reshape(-1, 23), [p[4] for p in q])
    def __len__(self): return len(self.tex)
    def __iadd__(self, o): self.par = np.concatenate([self.par, o.par]) if self.tex else o.par; self.tex += o.tex; self.sets.update(o.sets); return self
    def __iter__(self):
        for p, t in zip(self.par, self.tex): yield (*(int(x) for x in p[:4]), t, p[6:12].reshape(2, 3), p[12:18].reshape(2, 3), p[18:21], p[21], bool(p[22]))
    def cut(self, y0, y1, x0, x1):
        """Only what lies inside this part of the picture."""
        p = self.par.copy(); p[:, 0] = np.maximum(p[:, 0], y0); p[:, 1] = np.minimum(p[:, 1], y1); p[:, 2] = np.maximum(p[:, 2], x0); p[:, 3] = np.minimum(p[:, 3], x1); ok = (p[:, 0] < p[:, 1]) & (p[:, 2] < p[:, 3])
        return Todo(p, self.tex, self.sets) if ok.all() else Todo(p[ok], [self.tex[i] for i in np.nonzero(ok)[0]], self.sets)


def visible(y, view_width, cam, k, cx, cy, W, H, far=None, smaller=1.0):
    """Visible particles of a system, ready for drawing (Todo), all at once: one after the other they took 35 us each. k = points per unit, (cx, cy) = point of the origin; smaller = how many of these points the game has for one of its own (chooses the mip level)."""
    if not y.n: return Todo()
    q, col, row = y.quads(view_width, cam); mip = y.mat['tex']; px = np.stack([cx + q[:, :, 0] * k, cy - q[:, :, 1] * k], 2); lo = np.floor(px.min(1)); hi = np.ceil(px.max(1)) + 1; near = q[:, :, 2] <= cam[2] + 0.01
    if far is not None: near |= (q[:, :, 2] > cam[2] + far).all(1)[:, None]
    i = np.nonzero((col[:, 3] > 1 / 1024) & (hi[:, 0] > 0) & (hi[:, 1] > 0) & (lo[:, 0] < W) & (lo[:, 1] < H) & ~near.all(1))[0]
    if near[i].any(): raise NichtUmgesetzt('%s: particle at the camera' % y.name)
    A = np.stack([px[i, 1] - px[i, 0], px[i, 3] - px[i, 0]], 2); ok = ~(np.abs(np.linalg.det(A)) < 1e-6); i = i[ok]; n = len(i)      # texture (u, v downwards) -> point
    if not n: return Todo()
    B = np.linalg.inv(A[ok]); H0, W0 = mip[0].shape[:2]; d = np.maximum(np.hypot(B[:, 0, 0] * W0, B[:, 1, 0] * H0 / y.rows), np.hypot(B[:, 0, 1] * W0, B[:, 1, 1] * H0 / y.rows))
    lv = np.clip(np.floor(np.log2(np.maximum(d * smaller, 1e-9)) + 0.5).astype(int), 0, len(mip) - 1); size = np.array([[t.shape[1], t.shape[0]] for t in mip], np.float64)[lv]      # bilinear filter: the nearest mip level
    uv = np.concatenate([B, B @ (0.5 - px[i, 0])[:, :, None]], 2); one = size / [1, y.rows]; M = uv * one[:, :, None]; M[:, 0, 2] += -0.5; M[:, 1, 2] += row[i] * one[:, 1] - 0.5
    p = np.empty((n, 23)); p[:, 0] = np.maximum(lo[i, 1], 0); p[:, 1] = np.minimum(hi[i, 1], H); p[:, 2] = np.maximum(lo[i, 0], 0); p[:, 3] = np.minimum(hi[i, 0], W); p[:, 4:6] = size
    p[:, 6:12] = M.reshape(n, 6); p[:, 12:18] = uv.reshape(n, 6); p[:, 18:22] = np.minimum(col[i], 1.0) / 255.0; p[:, 22] = float(y.mat['add']); return Todo(p, [mip[j] for j in lv.tolist()], {id(m): (mip, j) for j, m in enumerate(mip)})


def sample(q, a0, a1):
    """Rows a0 to a1 of a particle: colour (h, w, 3) and alpha (h, w)."""
    y0, y1, x0, x1, tex, M, uv, c, al, add = q; M = M.copy(); M[:, 2] += M[:, 0] * x0 + M[:, 1] * a0; w, h = int(x1 - x0), int(a1 - a0)
    im = cv2.warpAffine(tex, M, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE).astype(np.float32); a = im[..., 3] * np.float32(al)
    if uv[0, 1] == 0.0 == uv[1, 0]:      # upright: cut whole rows and columns
        u = uv[0, 0] * np.arange(x0, x1) + uv[0, 2]; v = uv[1, 1] * np.arange(a0, a1) + uv[1, 2]; a[:, (u < 0) | (u >= 1)] = 0; a[(v < 0) | (v >= 1)] = 0
    else:
        X = np.arange(x0, x1, dtype=np.float32)[None]; Y = np.arange(a0, a1, dtype=np.float32)[:, None]; u = np.float32(uv[0, 0]) * X + (np.float32(uv[0, 1]) * Y + np.float32(uv[0, 2])); v = np.float32(uv[1, 0]) * X + (np.float32(uv[1, 1]) * Y + np.float32(uv[1, 2])); a *= (u >= 0) & (u < 1) & (v >= 0) & (v < 1)
    im = im[..., :3]; im *= c.astype(np.float32); return im, a


_POOL = []
def bands(H, f, rows=68):
    """f(y0, y1) for the whole height in strips, on all processor cores."""
    if not _POOL: _POOL.append(ThreadPoolExecutor(max(1, min(8, os.cpu_count() or 1))))
    list(_POOL[0].map(lambda y: f(y, min(y + rows, H)), range(0, H, rows)))


def blend(out, todo, mode, clear=0.0):
    """Particles into the picture with the drawing library (soft/soft.c, soft_quads); False = library not usable here."""
    import raster_soft
    l = raster_soft.lib()
    if l is None: return False
    todo = Todo.of(todo); par = np.ascontiguousarray(todo.par); at = {id(t): t.ctypes.data for t in {id(t): t for t in todo.tex}.values()}; tx = (ctypes.c_void_p * len(todo))(*[at[id(t)] for t in todo.tex]); H, W = out.shape[:2]
    bands(H, lambda a, b: l.soft_quads(out.ctypes.data, W, a, b, mode, clear, len(todo), par.ctypes.data, tx), 34); return True


class ParticleView:
    def __init__(self, res, m, rect, name):
        import event_prefab as EP
        self.res = Path(res); size = m['renderTextureSize']; c = m['renderTextureClearColor']; no = lambda why: NichtUmgesetzt('particles (%s): %s' % (m['particlePath'], why)); x, y, w, h = rect
        if (size['x'], size['y']) != (1920.0, 1080.0) or m['particlePrefab']['m_PathID'] or (m['particlePos']['x'], m['particlePos']['y']) != (0.0, 0.0): raise no('setting')
        sc = m['particleScale']['x'], m['particleScale']['y'], 1.0      # SetRenderImage (0x2868e68): localPosition = particlePos, localScale = particleScale of the outermost object
        if max(abs(x), abs(y), abs(w - 1280.0), abs(h - 720.0)) > 0.01: raise no('place of the picture')
        self.clear = np.array([c[k] for k in 'rgb'], np.float32); self.name = name
        if c['a'] != 0.0 or not c['r'] == c['g'] == c['b']: raise no('background')
        env = EP._load(self.res, 'background/prefabs/eventdata/%s.prefab' % m['particlePath'].lower()); ext = [e.path for e in next(iter(env.assets)).externals]
        try: self.sys = systems(env, lambda p, what: material(self.res, env, ext, p, what), m['particlePath'], root=((0.0, 0.0, 0.0), sc)) if sc[0] and sc[1] else []      # scale 0: nothing is visible
        except NichtUmgesetzt: raise
        self.last = None

    def picture(self, t, W, H, seed):
        """Premultiplied RGBA (float32) of the RawImage at time t."""
        if self.last and self.last[0] == (t, W, H, seed): return self.last[1]
        k = H / VIEW_H; todo = Todo(); out = np.zeros((H, W, 4), np.float32); clear = float(self.clear[0])
        for y in self.sys: y.at(t, seed)
        for y in ordered(self.sys): todo += visible(y, VIEW_W, CAM, k, W / 2, H / 2, W, H)
        if not todo: self.last = ((t, W, H, seed), out); return out
        if not blend(out, todo, 0, clear):
            every = list(todo)
            def strip(b0, b1):
                mine = [q for q in every if q[0] < b1 and q[1] > b0]
                if not mine: return
                x0, x1 = min(q[2] for q in mine), max(q[3] for q in mine); S = np.zeros((b1 - b0, x1 - x0, 4), np.float32); S[..., :3] = clear; rgb, al = S[..., :3], S[..., 3]
                for q in mine:
                    a0, a1 = max(q[0], b0), min(q[1], b1); c, a = sample(q, a0, a1); sl = slice(a0 - b0, a1 - b0), slice(q[2] - x0, q[3] - x0); R, A = rgb[sl], al[sl]
                    if q[9]: c *= a[..., None]; R += c; np.minimum(R, 1.0, out=R); a *= a; A += a; np.minimum(A, 1.0, out=A)
                    else: c -= R; c *= a[..., None]; R += c; d = a - A; d *= a; A += d
                rgb *= al[..., None]; out[b0:b1, x0:x1] = S
            bands(H, strip)
        self.last = ((t, W, H, seed), out); return out


class Instance:
    """The one object of a particle effect on the battle card (komageki). plays = [(time, loop, place)], stops = [time].

    Evidence (libil2cpp): both effects are loaded once per battle (LoadResourcesAsync 0x24cf9d8, LoadResourcesAsyncFromAlbum 0x24d18d4, LoadAsset 0x30d9f94 refuses a second one), so there is exactly ONE object: a new PLAY_EFFECT moves it.
    ParticleEffect.Play (0x2abe814): SetActive(true) -> Play on Awake (libunity 0xb8e164) with the loop setting the object has at that moment (first time: that of the prefab), place, SetLoop for all systems, ParticleSystem.Play (0xb8c714:
    only systems whose time is over start anew). Stop (0x2abe91c): SetActive(false), everything is gone at once (0xb8e428)."""

    def __init__(self, sy, plays, stops):
        self.sys = sy; self.runs = []; cur = None; flag = None
        for t, what in sorted([(p[0], ('play', p)) for p in plays] + [(x, ('stop', None)) for x in stops], key=lambda x: x[0]):
            if what[0] == 'stop':
                if cur: cur['end'] = t; cur = None
                continue
            _, loop, place = what[1]
            if cur is None: cur = dict(t=t, end=None, start=flag, plays=[]); self.runs.append(cur)
            cur['plays'].append((int(round((t - cur['t']) / PU.DT)), loop, place, t)); flag = loop
        self.key = None

    def prepare(self, seed):
        """Real time: the state at the start of every run in advance (System.reset keeps it)."""
        for k, r in enumerate(self.runs):
            for y in self.sys: y.reset(seed + k, 0, r['start'])
        self.key = None

    def at(self, t, seed):
        """Moves the systems to time t; the place of the object or None (not there)."""
        run = next((r for r in self.runs if r['t'] <= t and (r['end'] is None or t < r['end'])), None)
        if run is None: return None
        k = self.runs.index(run); want = int(round((t - run['t']) / PU.DT)) + 1; pl = run['plays']
        if self.key != (k, seed) or want < self.n:
            for y in self.sys: y.reset(seed + k, 0, run['start'])
            self.key = (k, seed); self.n = 0; self.i = 0
        while self.n < want:
            while self.i < len(pl) and pl[self.i][0] <= self.n:
                for y in self.sys: y.play(pl[self.i][1])
                self.i += 1
            for y in self.sys: y.step()
            self.n += 1
        return [p[2] for p in pl if p[3] <= t + 1e-9][-1]
