"""Map of a battle card scene: which map, which weather, and its picture as the game draws it.

Evidence (libil2cpp, master tables, bundles):
- Script -> battle: SimulationEvent.csv, entries with ContentType 1 (ADV); battle -> MapID and WeatherID: Battle_*.csv; WeatherID -> weather number: Weather.csv; number -> effect and ending of the material: WeatherEffect.csv.
  battle_maps.json holds only the result (made by extract() below); a script that is not in it has no evidence -> no picture.
- Material: BattleController.SetupComponentFromAlbum 0x24d491c (story theater) loads battle/simulationmap/<map>/<map><ending>.mat (PathUtility.GetSimulationMapMaterialPath 0x2459cac) onto SimulationMapQuad.
- Size of a map: rows x columns of SimulationMap/<map>.csv (GetSimulationMapLeftTopRightDown); position of cells and limits of the camera: komageki.py.
- Picture: the pixel program of the material (Techcross/Effect/UVEffect or UVEffectColorConvert, D3D11, in the bundle) with its own values. Vertex program: uv * _MainTex_ST; colour = white (mesh Quad without colours),
  UVEffectColorConvert: colour = white * _Color and a further output (_Hue, _Saturation, _Brightness, _Contrast) * (1, 0.01, 0.01, 0.01). It is compared instruction by instruction.
- Under the map lies the background colour of the camera (SimulationMapCamera, the same in all battle scenes and the story theater); visible with the night materials (blend One / OneMinusSrcColor).
- _Time starts with the card (in the game: time since the start of the game), as for the other effects.
Three ways with the same result: graphics card (ui_shader_gl), processor (shader_soft), reference point by point (ui_shader.run_ps)."""
import json
import os
from pathlib import Path
import numpy as np
import ui_shader as U
from ui_shader import NichtUmgesetzt

CAMERA = (0.1921568661928177, 0.3019607961177826, 0.4745098054409027)      # m_BackGroundColor of SimulationMapCamera
TABLE = Path(__file__).with_name('battle_maps.json')
_VS = ['mul r0.xyzw v0.yyyy cb1,1.xyzw', 'mad r0.xyzw cb1,0.xyzw v0.xxxx r0.xyzw', 'mad r0.xyzw cb1,2.xyzw v0.zzzz r0.xyzw', 'add r0.xyzw r0.xyzw cb1,3.xyzw', 'mul r1.xyzw r0.yyyy cb2,18.xyzw',
       'mad r1.xyzw cb2,17.xyzw r0.xxxx r1.xyzw', 'mad r1.xyzw cb2,19.xyzw r0.zzzz r1.xyzw', 'mad o0.xyzw cb2,20.xyzw r0.wwww r1.xyzw']
_VS_END = {'Techcross/Effect/UVEffect': (['mov o1.xyzw v1.xyzw', 'mad o2.xy v2.xyxx cb0,2.xyxx cb0,2.zwzz', 'ret '], {'_MainTex_ST': 32}),
           'Techcross/Effect/UVEffectColorConvert': (['mul o1.xyzw v1.xyzw cb0,2.xyzw', 'mad o2.xy v2.xyxx cb0,3.xyxx cb0,3.zwzz', 'mul o3.xyzw cb0,23.xyzw (1,0.01,0.01,0.01)', 'ret '],
                                                     {'_Color': 32, '_MainTex_ST': 48, '_Hue': 368, '_Saturation': 372, '_Brightness': 376, '_Contrast': 380})}
_T = {}


def table():
    if not _T: _T.update(json.loads(TABLE.read_text(encoding='utf-8')))
    return _T


def of_script(stem):
    """dict(map = folder of the map, size = (columns, rows), weather = number, effect = prefab or '', ending) or None."""
    t = table(); r = t['scripts'].get(stem)
    if r is None: return None
    m, w = r; c = t['weather'][str(w)]
    return dict(map=m, size=tuple(t['maps'][m]), weather=w, effect=c[0], ending=c[1])


FIELD = 64


def material_path(m): return 'battle/simulationmap/%s/%s%s.mat' % (m['map'], m['map'], m['ending'])


def _bundles(res, rel):
    import event_prefab as EP
    env = EP._load(res, rel); return env, {o.path_id: o for o in env.objects}, [x.path for x in next(iter(env.assets)).externals]


def files(res, m):
    """All files the picture of the map needs (relative to resource/)."""
    import event_prefab as EP
    rel = material_path(m); _env, _o, ext = _bundles(res, rel); return [rel] + [EP.bundle_of(res, e) for e in ext]


class _Tex8(U._Tex):
    """Texture kept in 8 bit (the maps have 4096 x 4096 points); the numbers 0..1 only exist while the reference is calculated."""
    def __init__(self, img, wrap):
        self.u8 = np.ascontiguousarray(img, np.uint8); self.wrapu = self.wrapv = wrap; self.filt = 1; k = range(4); small = self.u8.shape[0] <= 1024
        self.same = [next(j for j in range(c + 1) if j == c or small and np.array_equal(self.u8[..., c], self.u8[..., j])) for c in k]
        self.fix = [float(np.float32(self.u8[0, 0, c]) / np.float32(255.0)) if (small or c == 3) and (self.u8[..., c] == self.u8[0, 0, c]).all() else None for c in k]
    @property
    def a(self): return self.u8.astype(np.float32) / 255.0


class Map:
    def __init__(self, res, m):
        import event_prefab as EP
        self.info = m; rel = material_path(m); _env, objs, ext = _bundles(res, rel); mats = [o for o in objs.values() if o.type.name == 'Material']
        if len(mats) != 1: raise NichtUmgesetzt('%s: not exactly one material' % rel)
        t = mats[0].read_typetree(); sp = t['m_SavedProperties']; s = t['m_Shader']
        if s['m_FileID'] or s['m_PathID'] not in objs: raise NichtUmgesetzt('%s: shader is not in the bundle' % rel)
        sh = U.shader_programs(objs[s['m_PathID']]); kw = frozenset(k for k in (t.get('m_ValidKeywords') or (t.get('m_ShaderKeywords') or '').split()) if k in sh['keywords']); f = next((f for f in sh['frag'] if f['keywords'] == kw), None)
        if sh['name'] not in _VS_END or f is None or 'dxbc' not in f: raise NichtUmgesetzt('%s: shader %s' % (rel, sh['name']))
        self._vertex(objs[s['m_PathID']], sh, kw, rel); self.prog = U.decode_dxbc(f['dxbc']); ptab = f['params']; fl = U._pairs(sp['m_Floats']); co = U._pairs(sp['m_Colors']); te = U._pairs(sp['m_TexEnvs'])
        if t['m_CustomRenderQueue'] != -1 or int(fl['_ColorMask']) != 15 or sh['blend'][0] != '_BlendSrc' or sh['blend'][2] != '_BlendDst' or sh['blend'][4] != '<noninit>' or sh['blend'][5] != 0: raise NichtUmgesetzt('%s: drawing state of the material' % rel)
        self.blend = (int(fl['_BlendSrc']), int(fl['_BlendDst'])); st = te['_MainTex']
        if (st['m_Scale']['x'], st['m_Scale']['y'], st['m_Offset']['x'], st['m_Offset']['y']) != (1.0, 1.0, 0.0, 0.0): raise NichtUmgesetzt('%s: texture offset of the map' % rel)
        rgba = lambda c: tuple(float(c[k]) for k in 'rgba'); self.v1 = (1.0, 1.0, 1.0, 1.0); self.v3 = None
        if sh['name'].endswith('ColorConvert'): self.v1 = rgba(co['_Color']); self.v3 = tuple(float(np.float32(fl[k]) * np.float32(q)) for k, q in (('_Hue', 1), ('_Saturation', 0.01), ('_Brightness', 0.01), ('_Contrast', 0.01)))
        self.mat = dict(shader=sh, floats=fl, colors=co); self.ptab = ptab; self.tex = {}; cache = {}
        for n, (reg, _s) in ptab['texs'].items():
            if reg not in self.prog['tex']: continue
            p = te[n]['m_Texture']
            if p['m_PathID'] == 0: raise NichtUmgesetzt('%s: no texture for %s' % (rel, n))
            k = (p['m_FileID'], p['m_PathID'])
            if k not in cache: cache[k] = self._texture(objs if not p['m_FileID'] else _bundles(res, EP.bundle_of(res, ext[p['m_FileID'] - 1]))[1], p['m_PathID'], '%s %s' % (rel, n))
            self.tex[reg] = cache[k]
        if 'UnityPerCamera' in ptab['cbs'] and set(ptab['cbs']['UnityPerCamera'][1]) - {'_Time'}: raise NichtUmgesetzt('%s: camera values' % rel)
        tc = [(ptab['binds'][c], off // 16) for c, (_n, pr) in ptab['cbs'].items() for p, (off, _r, _c) in pr.items() if p == '_Time']; self.time = tc[0] if tc else None; self._soft = self._gl = None; self.params(0.0)

    @staticmethod
    def _vertex(shader, sh, kw, rel):
        import event_flow as EF
        v = sh['vert'].get(kw) or sh['vert'].get(frozenset()); end, at = _VS_END[sh['name']]
        if v is None or [('%s %s' % (n, ' '.join(EF._text(o) for o in ops))) for n, _s, ops in U.decode_dxbc(v)['ins']] != _VS + end: raise NichtUmgesetzt('%s: other vertex program' % rel)
        ps = shader.read_typetree()['m_ParsedForm']['m_SubShaders'][0]['m_Passes'][0]; nm = {i: n for n, i in ps['m_NameIndices']}
        got = {nm[x['m_NameIndex']]: x['m_Index'] for c in ps['progVertex']['m_CommonParameters']['m_ConstantBuffers'] if nm[c['m_NameIndex']] == '$Globals' for x in c['m_VectorParams']}
        if got != at: raise NichtUmgesetzt('%s: values of the vertex program' % rel)

    @staticmethod
    def _texture(objs, pid, what):
        if pid not in objs: raise NichtUmgesetzt('%s: texture not found' % what)
        x = objs[pid].read(); s = x.m_TextureSettings
        if s.m_WrapU not in (0, 1) or s.m_WrapU != s.m_WrapV or s.m_FilterMode != 1 or x.m_MipCount != 1: raise NichtUmgesetzt('%s: settings of the texture' % what)
        return _Tex8(np.array(x.image.convert('RGBA')), s.m_WrapU)

    def params(self, tt): return U.PrefabEffekt._params(None, self.mat, self.prog, self.ptab, tt)

    # ---- three ways to draw; rect = (x, y, width, height) of the whole map on the screen in points
    def reference(self, tt, rect, W, H):
        x, y, w, h = rect; uv = np.stack(np.meshgrid((np.arange(W, dtype=np.float64) + 0.5 - x) / w, 1.0 - (np.arange(H, dtype=np.float64) + 0.5 - y) / h), -1).astype(np.float32); base = np.broadcast_to(np.float32(CAMERA), (H, W, 3))
        inside = (uv >= 0).all(-1) & (uv <= 1).all(-1); s = np.clip(U.run_ps(self.prog, self.params(tt), self.tex, uv, self.v1, (H, W), self.v3), 0.0, 1.0); out = np.array(U._blend(s, base, *self.blend), np.float32); out[~inside] = base[~inside]
        return out

    def prepare(self):
        import shader_soft as S
        if self._soft is None: self._soft = S.Program(self.prog, {k: v for k, v in self.params(0.0).items() if k != self.time}, self.time, self.tex, self.v1, self.v3)

    def moves(self):
        """Fields (FIELD x FIELD texels of the largest picture) whose colour changes with time, or None if nothing changes. Many materials use the time, but only where a mask picture says so (water, light).
        Looked up once: the whole map, one point per texel, at five times; a field counts with its neighbours."""
        if self.time is None: return None
        if not hasattr(self, '_moves'):
            import cv2, shader_soft as S, raster_soft
            self.prepare(); N = 1024; c = raster_soft.SoftCompositor(N, N); tw = max(x.u8.shape[1] for x in self.tex.values()); th = max(x.u8.shape[0] for x in self.tex.values()); m = np.zeros((-(-th // FIELD), -(-tw // FIELD)), np.uint8)
            for y in range(0, th, N):
                for x in range(0, tw, N):
                    first = None
                    for tt in (0.0, 0.37, 3.1, 17.9, 61.3):
                        c.fill(CAMERA); S.draw(c, self._soft, tt, (float(-x), float(-y), float(tw), float(th)), self.blend, CAMERA); p = c.read_f()
                        if first is None: first = p; continue
                        d = (p != first).any(-1); d = np.add.reduceat(np.add.reduceat(d.astype(np.int32), range(0, N, FIELD), 0), range(0, N, FIELD), 1) > 0
                        q = m[y // FIELD:(y + N) // FIELD, x // FIELD:(x + N) // FIELD]; q |= d[:q.shape[0], :q.shape[1]]
            self._moves = cv2.dilate(m, np.ones((3, 3), np.uint8)) if m.any() else None
        return self._moves

    def soft(self, comp, tt, rect):
        """The camera stands still most of the time: then the map is kept as a picture and only its moving fields are calculated."""
        import shader_soft as S
        self.prepare(); k = (tuple(rect), comp.W, comp.H); x, y, w, h = rect; m = self.moves()
        if getattr(self, '_still', (None,))[0] == k:
            comp.begin_u8('battle map', self._still[1])
            for c in self._still[2]: S.draw(comp, self._soft, tt, rect, self.blend, CAMERA, clip=c)
            return
        if x > 0 or y > 0 or x + w < comp.W or y + h < comp.H: comp.fill(CAMERA)
        S.draw(comp, self._soft, tt, rect, self.blend, CAMERA)
        if getattr(self, '_last', None) == k:      # second picture with the same view: keep it
            import raster_soft
            u8 = np.ascontiguousarray((np.clip(comp.read_f(), 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)); raster_soft._BG.pop('battle map', None); self._still = (k, u8, [] if m is None else self._clips(m, rect, comp.W, comp.H))
        self._last = k

    @staticmethod
    def _clips(m, rect, W, H):
        """Moving fields as few rectangles on the screen (x0, x1, y0, y1)."""
        x, y, w, h = rect; ny, nx = m.shape; out = []; last = {}
        for r in range(ny):
            ya, yb = max(0, int(np.floor(y + h * r / ny))), min(H, int(np.floor(y + h * (r + 1) / ny))); now = {}
            if yb <= ya: continue
            e = np.flatnonzero(np.diff(np.concatenate([[0], m[r], [0]])))
            for a, b in zip(e[::2], e[1::2]):
                xa, xb = max(0, int(np.floor(x + w * a / nx))), min(W, int(np.ceil(x + w * b / nx)))
                if xb <= xa: continue
                if last.get((xa, xb)) is not None and out[last[xa, xb]][3] == ya: n = last[xa, xb]; out[n][3] = yb
                else: n = len(out); out.append([xa, xb, ya, yb])
                now[xa, xb] = n
            last = now
        return out if len(out) <= 60 else [[0, W, 0, H]]

    def draw(self, comp, tt, rect):
        """New base picture of a compositor (raster_gl or raster_soft)."""
        (self.soft if getattr(comp, 'soft', False) else self.gl)(comp, tt, rect)

    def gl(self, comp, tt, rect):
        import ui_shader_gl as G
        self._gl = G.draw_map(comp, self, tt, rect, CAMERA, self._gl)


def extract(master, out=TABLE):
    """battle_maps.json from the master tables (folder master/ of an unpacked dump, or several: the first one that knows a script counts)."""
    import csv
    scripts = {}; weather = {}; maps = {}; folders = [master] if isinstance(master, (str, os.PathLike)) else list(master)
    def rows(f): return list(csv.reader(f.read_text(encoding='utf-8-sig').splitlines()))
    for d in map(Path, folders):
        battle = {}
        for f in sorted((d / 'Battle').glob('Battle_*.csv')):
            r = rows(f); h = next((i for i, x in enumerate(r[:4]) if 'BattleID' in x), None)
            if h is None: continue
            b, m, w = (r[h].index(k) for k in ('BattleID', 'MapID', 'WeatherID'))
            for x in r[h + 1:]:
                if len(x) > w and x[b] and x[m]: battle.setdefault(x[b], set()).add((x[m], x[w]))
        num = {x[0]: int(x[2]) for x in rows(d / 'BattleCommon/Weather.csv')[2:] if len(x) > 2 and x[0]}
        for x in rows(d / 'BattleCommon/WeatherEffect.csv')[2:]:
            if x and x[0]: weather.setdefault(x[0], [x[1], x[3]])
        size = {f.stem: f for f in (d / 'SimulationMap').glob('*.csv')}; got = {}
        r = rows(d / 'SimulationEvent/SimulationEvent.csv'); h = next(i for i, x in enumerate(r[:4]) if 'ContentType' in x); b, c, v = (r[h].index(k) for k in ('BattleId' if 'BattleId' in r[h] else 'BattleID', 'ContentType', 'ContentValue'))
        for x in r[h + 1:]:
            if len(x) > v and x[c] == '1' and x[v]: got.setdefault(x[v], set()).update((m, num[w]) for m, w in battle.get(x[b], ()))
        for s, q in got.items():
            if len(q) != 1 or s in scripts: continue      # no battle, or battles with different maps: no evidence
            m, w = next(iter(q)); k = m.lower(); g = [x for x in rows(size[m]) if any(x)]; maps.setdefault(k, [len(g[0]), len(g)]); scripts[s] = [k, w]
    Path(out).write_text(json.dumps(dict(scripts=dict(sorted(scripts.items())), maps=dict(sorted(maps.items())), weather=weather), ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    return len(scripts), len(maps)


if __name__ == '__main__':
    import sys
    print('scripts %d, maps %d' % extract(sys.argv[1:]))
