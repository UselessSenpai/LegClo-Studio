"""PREFAB_PLAY: animated event illustrations (background/prefabs/<name>.prefab), drawn from the game files.

Evidence (libil2cpp of the game, prefabs in resources.assets / the resource folder):
- PREFAB_PLAY (0x238ff24) -> AdvBehaviourPrefabDelegate.PlayPrefab (0x2bc3248): loads PathUtility.GetBackGroundPrefabPath(name) into PrefabViewRoot; a new prefab replaces the old one.
  Loaded (0x2bc3400): BackgroundBehaviour.Open(duration 0, animation null, no blur) (0x2866088): alpha 0 -> 1 within 0 s, no animation played by name; then SetActive(true).
  The loading time of the device is 0 in the video, as everywhere (LADEZEIT). PREFAB_STOP (0x2390038) -> StopPrefab: gone at once.
- Layer: AdventureMainView > ButtonZoomContent > PrefabViewRoot (1500 x 845 units, centre of the picture), the sibling after MaskViewRoot, AnimationEffectNode and MoviePlayNode: above stage, effects and
  movie, below black frame, fades and text box. Not among the zoomed layers (AdvZoomControl) and not the target of SHAKE (MaskViewRoot).
- SkeletonGraphic (UpdateMeshSingleCanvasRenderer 0x45a4774): vertices x canvas.referencePixelsPerUnit (100), one material for all slots (shader Spine/SkeletonGraphic: One/OneMinusSrcAlpha, premultiplied
  texture). pmaVertexColors + additive slot -> alpha 0; without pmaVertexColors additive slots are blended normally and the material (_CANVAS_GROUP_COMPATIBLE) multiplies the colour by alpha.
- Animator: one state with one looping clip. A curve reaches its object by the CRC32 of the object's path; in 29 of the 36 prefabs with an active Animator the clip (copied from event_story014_02)
  names an object that the prefab does not have, so it changes nothing. Implemented for objects that exist: colour of an Image (mo_event11_01/02: object 'light').
- ParticleViewBehaviour + RawImage: event_particles.py.
- Image with the material shader Techcross/Effect/UVEffect (mo_event07_01/02): event_flow.py. Images with any other material of the game are drawn by the material's own program (ui_shader; layer 'shader').
- AlterSimpleAnimation (0x2ab526c, CreateTween 0x2ab558c), only the fading of an Image (type 4): the alpha is set to 0, then DOFade(alpha, duration) with SetEase, SetLoops(-1, loopType) and SetRelative,
  started in Awake: 0 -> alpha -> 0 ...
- The same prefabs on the page Reprint Events (watch_event.py) have the page as parent (root 1280 x 720). There an Animator below the root occurs too (bg_event009: the anchors of the floating stones move).
Everything that is not listed here (other materials, clipping, several atlas pages, ...) stops with NichtUmgesetzt: no clip is created."""
import json, math, struct, sys, zlib
from pathlib import Path
import cv2
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from unity_names import md4

REF_PPU = 100.0                       # canvas.referencePixelsPerUnit (CanvasScaler of AdvCanvas)
ROOT_RECT = (1500.0, 845.0)           # PrefabViewRoot
ACTIVE = zlib.crc32(b'm_IsActive')
COLOUR = {zlib.crc32(('m_Color.' + c).encode()): i for i, c in enumerate('rgba')}      # attributes of an Image a clip may move
SG_FIXED = {'initialSkinName': 'default', 'startingLoop': 1, 'timeScale': 1.0, 'freeze': 0, 'unscaledTime': 0, 'allowMultipleCanvasRenderers': 0,
            'enableSeparatorSlots': 0}
SETTINGS_FIXED = {'zSpacing': 0.0, 'tintBlack': 0, 'canvasGroupTintBlack': 0}


class NichtUmgesetzt(RuntimeError):
    pass


_CAB = {}
TWINS = {7002091385388672905: 'background/prefabs/eventdata/chara_event010/png/stone_light.mat'}      # Techcross/Effect/UVEffectSimple: some bundles hold only its program for phones; the same shader (same id, same steps) for Windows lies here
COMMON = ('background/', 'ui/common/effect/', 'adv/back/', 'adv/still/', 'particleeffect/', 'battle/simulationmap/', 'battle/map/effect/', 'battle/materials/', 'ui/quest/sp/', 'ui/event/slot/', 'ui/gacha/production/gachatoppageproduction/material/', 'ui/components/pages/characterlist/materials/')      # where most references point to; the rest of the list is only read when it is needed
def bundle_of(res, external):
    """Relative path of the bundle a reference points to, from the file list of the game (resource/fileInfo)."""
    res = Path(res); key = str(res)
    if key not in _CAB:
        f = res / 'fileInfo'
        if not f.is_file(): raise NichtUmgesetzt('file list of the game (resource/fileInfo) not found')
        names = [x['Name'] for x in json.loads(f.read_text(encoding='utf-8'))['List']]
        _CAB[key] = ({'cab-' + md4(n.lower().encode()): n for n in names if n.startswith(COMMON)}, names)
    known, names = _CAB[key]; cab = external.replace('\\', '/').rsplit('/', 1)[-1].lower()
    if cab not in known and names: known.update({'cab-' + md4(n.lower().encode()): n for n in names if not n.startswith(COMMON)}); _CAB[key] = (known, None)
    n = known.get(cab)
    if n is None: raise NichtUmgesetzt('reference %s is not in the file list of the game' % external)
    return n


def _load(res, rel):
    import UnityPy
    p = Path(res) / rel
    if not p.is_file(): p = Path(res) / rel.lower()
    if not p.is_file(): raise NichtUmgesetzt('file missing: %s' % rel)
    return UnityPy.load(str(p))


def _one_clip(env):
    """AnimationClip of an AnimatorController that consists of one looping state; anything else is refused."""
    obj = {o.path_id: o for o in env.objects}; ac = next(o for o in env.objects if o.type.name == 'AnimatorController').read_typetree(); c = ac['m_Controller']
    if len(c['m_LayerArray']) != 1 or len(c['m_StateMachineArray']) != 1: raise NichtUmgesetzt('Animator with several layers')
    sm = c['m_StateMachineArray'][0]['data']; st = [x['data'] for x in sm['m_StateConstantArray']]
    way = [x['data'] for x in list(st[0]['m_TransitionConstantArray']) + list(sm['m_AnyStateTransitionConstantArray'])]
    if len(st) != 1 or any(x['m_ConditionConstantArray'] or x['m_HasExitTime'] for x in way): raise NichtUmgesetzt('Animator with several states')      # a transition without condition and exit time is ignored by Unity
    nodes = [n['data'] for bt in st[0]['m_BlendTreeConstantArray'] for n in bt['data']['m_NodeArray']]
    if len(nodes) != 1 or st[0]['m_Speed'] != 1.0 or st[0]['m_CycleOffset'] or nodes[0]['m_CycleOffset'] or nodes[0]['m_Mirror']: raise NichtUmgesetzt('Animator state')
    q = ac['m_AnimationClips'][nodes[0]['m_ClipID']]
    if q['m_FileID'] or q['m_PathID'] not in obj: raise NichtUmgesetzt('Animator clip in another bundle')
    m = obj[q['m_PathID']].read_typetree(); mc = m['m_MuscleClip']
    if not mc['m_LoopTime'] or mc['m_StartTime'] or mc['m_CycleOffset']: raise NichtUmgesetzt('Animator clip without loop')
    return m


class Colour:
    """Colour curves of a looping clip for one object: at(t) -> [r, g, b, a] (None = not moved)."""

    def __init__(self, m, path):
        import chapter_card
        cl = m['m_MuscleClip']['m_Clip']['data']; self.ids = [None] * 4; ci = 0; act = None
        if cl['m_DenseClip']['m_CurveCount']: raise NichtUmgesetzt('Animator clip with sampled curves')
        for b in m['m_ClipBindingConstant']['genericBindings']:
            n = (4 if b['attribute'] == 2 else 3 if b['attribute'] in (1, 3, 4) else 1) if b['typeID'] == 4 else 1
            if b['path'] == path and b['typeID'] == 1 and b['attribute'] == ACTIVE: act = ci
            elif b['path'] == path:
                if b['typeID'] != 114 or b['attribute'] not in COLOUR: raise NichtUmgesetzt('Animator moves something else than the colour of an Image')
                self.ids[COLOUR[b['attribute']]] = ci
            ci += n
        raw = struct.pack('<%dI' % len(cl['m_StreamedClip']['data']), *cl['m_StreamedClip']['data']); o = 0; frames = []
        while o < len(raw):
            tm, nk = struct.unpack_from('<fI', raw, o); o += 8; keys = []
            for _ in range(nk): keys.append([struct.unpack_from('<I', raw, o)[0], list(struct.unpack_from('<4f', raw, o + 4))]); o += 20
            frames.append([tm, keys])
        ns = cl['m_StreamedClip']['curveCount']      # switching the object on and off: only 'always on' is implemented
        if act is not None and ([k[1] for _, ks in frames for k in ks if k[0] == act] != [[0.0, 0.0, 0.0, 1.0]] * sum(1 for _, ks in frames for k in ks if k[0] == act) if act < ns else cl['m_ConstantClip']['data'][act - ns] != 1.0): raise NichtUmgesetzt('Animator switches an object on and off')
        self.stop = float(m['m_MuscleClip']['m_StopTime'])
        self.clip = chapter_card.Clip(dict(rows=[], frames=frames, const=list(cl['m_ConstantClip']['data']), ncurves=cl['m_StreamedClip']['curveCount'], stop=self.stop))

    def at(self, t):
        t = t % self.stop if self.stop > 0 else 0.0
        return [None if i is None else float(self.clip.curve(i, t)) for i in self.ids]


class Anchors:
    """Anchor curves of an Animator for one RectTransform (both anchors move together): at(t) -> movement in parts of the parent's size (x, y)."""
    IDS = {zlib.crc32(('m_Anchor%s.%s' % (a, c)).encode()): (a, j) for a in ('Min', 'Max') for j, c in enumerate('xy')}

    def __init__(self, m, path, start):
        import chapter_card
        cl = m['m_MuscleClip']['m_Clip']['data']; ids = {}; ci = 0
        if cl['m_DenseClip']['m_CurveCount']: raise NichtUmgesetzt('Animator clip with sampled curves')
        for b in m['m_ClipBindingConstant']['genericBindings']:
            if b['typeID'] != 224 or b['attribute'] not in self.IDS: raise NichtUmgesetzt('Animator moves something else than anchors')
            if b['path'] == path: ids[self.IDS[b['attribute']]] = ci
            ci += 1
        raw = struct.pack('<%dI' % len(cl['m_StreamedClip']['data']), *cl['m_StreamedClip']['data']); o = 0; frames = []
        while o < len(raw):
            tm, nk = struct.unpack_from('<fI', raw, o); o += 8; keys = []
            for _ in range(nk): keys.append([struct.unpack_from('<I', raw, o)[0], list(struct.unpack_from('<4f', raw, o + 4))]); o += 20
            frames.append([tm, keys])
        self.stop = float(m['m_MuscleClip']['m_StopTime']); self.start = start
        self.clip = chapter_card.Clip(dict(rows=[], frames=frames, const=list(cl['m_ConstantClip']['data']), ncurves=cl['m_StreamedClip']['curveCount'], stop=self.stop)); self.ids = ids
        for k in range(17):
            t = self.stop * k / 16.0; a = [self.clip.curve(ids[('Min', j)], t) - self.clip.curve(ids[('Max', j)], t) for j in (0, 1)]
            if max(map(abs, a)) > 1e-5: raise NichtUmgesetzt('Animator changes the size of an object')

    def at(self, t):
        t = t % self.stop; return [float(self.clip.curve(self.ids[('Min', j)], t)) - self.start[j] for j in (0, 1)]


def _fade(q):
    """Tween of AlterSimpleAnimation as a function of the time (CreateTween 0x2ab558c): type 4 = alpha (DOFade, starts at 0), type 2 = angle around z that is added to the start (DOLocalRotate, FastBeyond360, relative)."""
    if q['animationType'] not in (2, 4) or q['delay'] < 0 or q['animationType'] == 2 and (not q['isRelative'] or q['rotation']['x'] or q['rotation']['y']) or not q['isLoop'] or q['loopType'] != 1 or q['easing'] not in (1, 3, 4) or q['duration'] <= 0: raise NichtUmgesetzt('AlterSimpleAnimation setting')
    ease = {1: lambda u: u, 3: lambda u: math.sin(u * math.pi / 2), 4: lambda u: -0.5 * (math.cos(math.pi * u) - 1.0)}[q['easing']]; a, d = float(q['alpha'] if q['animationType'] == 4 else q['rotation']['z']), float(q['duration']); wait = float(q['delay'])
    def at(t):
        u = max(0.0, t - wait) / d; n = int(u); u -= n; return a * ease(1.0 - u if n & 1 else u)
    return at


class Lights:
    """Additive Images (Mobile/Particles/Additive: texture x colour, source alpha, one) that turn around their pivot or are sliced; neighbouring ones share one layer. Drawn like particles."""

    def __init__(self): self.items = []; self.last = None

    def add(self, im, border, me, col, fade, spin):
        """me = as in EventPrefab._visit; border = (left, bottom, right, top) in texels = canvas units."""
        w, h, px, py, sx, sy, x, y, th = me; th_, tw = im.shape[:2]; l, b, r, t = border; parts = []
        if l + r > w or b + t > h: raise NichtUmgesetzt('sliced image smaller than its border')
        for x0, x1, u0, u1 in ((0, l, 0, l), (l, w - r, l, tw - r), (w - r, w, tw - r, tw)):
            for y0, y1, v0, v1 in ((0, b, 0, b), (b, h - t, b, th_ - t), (h - t, h, th_ - t, th_)):
                if x1 > x0 and y1 > y0: parts.append(((x0 - px * w) * sx, (x1 - px * w) * sx, (y0 - py * h) * sy, (y1 - py * h) * sy, u0, u1, v0, v1))
        self.items.append((np.ascontiguousarray(im), parts, (x, y, th), col, fade, spin))

    def picture(self, t, W, H, seed=0):
        import event_particles as EVP
        if self.last and self.last[0] == (t, W, H): return self.last[1]
        k = min(W / 1280.0, H / 720.0); todo = []; out = np.zeros((H, W, 4), np.float32)
        for im, parts, (x, y, th), col, fade, spin in self.items:
            a = min(1.0, max(0.0, fade(t))) if fade else col[3]; g = th + (math.radians(spin(t)) if spin else 0.0); c, s = math.cos(g), math.sin(g)
            if a <= 0: continue
            for x0, x1, y0, y1, u0, u1, v0, v1 in parts:
                P = np.array([[W / 2 + (x + c * p - s * q) * k, H / 2 - (y + s * p + c * q) * k] for p, q in ((x0, y1), (x1, y1), (x1, y0), (x0, y0))]); lo = np.floor(P.min(0)).astype(int); hi = np.ceil(P.max(0)).astype(int) + 1
                if hi[0] <= 0 or hi[1] <= 0 or lo[0] >= W or lo[1] >= H: continue
                B = np.linalg.inv(np.stack([P[1] - P[0], P[3] - P[0]], 1)); uv = np.concatenate([B, (B @ (0.5 - P[0]))[:, None]], 1); M = np.diag([u1 - u0, v1 - v0]).astype(float) @ uv; M[:, 2] += [u0 - 0.5, im.shape[0] - v1 - 0.5]
                todo.append((max(lo[1], 0), min(hi[1], H), max(lo[0], 0), min(hi[0], W), im, M, uv, np.array(col[:3]) / 255.0, a / 255.0, True))
        if todo and not EVP.blend(out, todo, 1):
            for q in todo: p, a = EVP.sample(q, q[0], q[1]); R = out[q[0]:q[1], q[2]:q[3], :3]; R += p * a[..., None]; np.minimum(R, 1.0, out=R)
        out[..., 3] = 0.0; self.last = ((t, W, H), out); return out      # opacity 0: only adds light


class EventPrefab:
    """Layers of one prefab from back to front: dict(kind='image', ...) or dict(kind='spine', ...). Positions in canvas units (centre of the picture, y up)."""

    def __init__(self, res, name, cache, root=ROOT_RECT):
        self.res = Path(res); self.name = name; self.cache = Path(cache); self.layers = []; self._img = {}; self._clip = None; self._views = {}; self._fades = {}; self._spins = {}; self.page = root != ROOT_RECT; self.left_out = []; self._sub = []
        rel = 'background/prefabs/%s.prefab' % name
        env = _load(res, rel); af = next(iter(env.assets)); self.ext = [x.path for x in af.externals]
        self.O = {o.path_id: o for o in env.objects}; self.T = {}
        self.cls = {p: self.tree(p)['m_ClassName'] for p, o in self.O.items() if o.type.name == 'MonoScript'}
        if any(o.type.name in ('ParticleSystem', 'Mask', 'RectMask2D', 'SpriteRenderer', 'MeshRenderer') for o in self.O.values()): raise NichtUmgesetzt('component not implemented')
        rects = {p for p, o in self.O.items() if o.type.name in ('RectTransform', 'Transform')}
        roots = [p for p in rects if self.tree(p)['m_Father']['m_PathID'] == 0]
        if len(roots) != 1: raise NichtUmgesetzt('not exactly one root')
        for p, o in self.O.items():
            if o.type.name == 'MonoBehaviour' and self.cls.get(self.tree(p)['m_Script']['m_PathID']) == 'AlterSimpleAnimation' and self.tree(p)['m_Enabled'] and self.tree(p)['playOnEnable'] and self._active(p):
                for q in self.tree(p)['animationProperty']:
                    if q['animationType'] == 2:
                        r = q['rectTransform']['m_PathID']
                        if r in self._spins or not r or self.tree(r)['m_Children']: raise NichtUmgesetzt('AlterSimpleAnimation: turning object')
                        self._spins[r] = _fade(q); continue
                    if q['image']['m_PathID'] in self._fades: raise NichtUmgesetzt('AlterSimpleAnimation: two fades of one Image')
                    self._fades[q['image']['m_PathID']] = _fade(q)
        self._visit(roots[0], (root[0], root[1], 0.5, 0.5, 1.0, 1.0, 0.0, 0.0, 0.0), None)
        if self._clip is not None and self._moved: raise NichtUmgesetzt('Animator moves an object without Image')
        self.O = self.T = None
        first = next((i for i in reversed(range(len(self.layers))) if self._covers(self.layers[i])), None)
        if first is None and root != ROOT_RECT: first = 0      # page of Watch: nothing lies below, the edges of some pictures are a little transparent (black ground)
        if first is None: raise NichtUmgesetzt('no picture layer covers the whole screen (what lies below would be visible)')
        self.layers = self.layers[first:]      # nothing below an opaque full-screen picture is visible

    # ---- reading ----
    def tree(self, p):
        if p not in self.T: self.T[p] = self.O[p].read_typetree()
        return self.T[p]

    def _active(self, p):
        """Is the object of a component switched on, together with everything above it?"""
        g = self.tree(p)['m_GameObject']['m_PathID']
        while True:
            go = self.tree(g)
            if not go['m_IsActive']: return False
            t = next(i for i in ((k['component'] if 'component' in k else k[1])['m_PathID'] for k in go['m_Component']) if self.O[i].type.name in ('RectTransform', 'Transform')); f = self.tree(t)['m_Father']['m_PathID']
            if not f: return True
            g = self.tree(f)['m_GameObject']['m_PathID']

    def _visit(self, p, par, path, moves=()):
        t = self.tree(p); go = self.tree(t['m_GameObject']['m_PathID'])
        if not go['m_IsActive']: return
        if 'm_AnchorMin' not in t and len(go['m_Component']) == 1 and not t['m_Children']: return      # empty object
        if 'm_AnchorMin' not in t: raise NichtUmgesetzt('object without RectTransform')
        q = t['m_LocalRotation']
        if 2.0 * (q['x'] ** 2 + q['y'] ** 2) > 2e-4 or (abs(q['x']) > 1e-6 or abs(q['y']) > 1e-6) and t['m_Children']: raise NichtUmgesetzt('rotation around the x/y axis')      # tilted by at most 1.1 degrees: the camera looks straight on (orthographic), sizes change by less than 0.02 percent
        pw, ph, ppx, ppy, sx, sy, x0, y0, th0 = par; sc = t['m_LocalScale']; sd = t['m_SizeDelta']; pv = t['m_Pivot']; ap = t['m_AnchoredPosition']; amn = t['m_AnchorMin']; amx = t['m_AnchorMax']
        if not sc['x'] or not sc['y'] or (sc['x'] < 0 or sc['y'] < 0) and t['m_Children']: raise NichtUmgesetzt('mirrored or empty scale')      # mirrored: only a figure (see _spine)
        th = th0 + 2.0 * math.atan2(q['z'], q['w']); th = math.atan2(math.sin(th), math.cos(th))
        if abs(th) > 1e-9 and abs(sx - sy) > 1e-6: raise NichtUmgesetzt('rotation under an unevenly scaled parent')
        ax0 = (amn['x'] - ppx) * pw; ax1 = (amx['x'] - ppx) * pw; ay0 = (amn['y'] - ppy) * ph; ay1 = (amx['y'] - ppy) * ph
        w = sd['x'] + ax1 - ax0; h = sd['y'] + ay1 - ay0; lx = sx * (ax0 + (ax1 - ax0) * pv['x'] + ap['x']); ly = sy * (ay0 + (ay1 - ay0) * pv['y'] + ap['y']); c, s = math.cos(th0), math.sin(th0)
        me = (w, h, pv['x'], pv['y'], sx * sc['x'], sy * sc['y'], x0 + c * lx - s * ly, y0 + s * lx + c * ly, th)
        for clip, pre in self._sub:      # Animator of an object above
            h = zlib.crc32(path[len(pre):].encode()) if path and path.startswith(pre) else None
            if h is not None and any(b['path'] == h for b in clip['m_ClipBindingConstant']['genericBindings']): moves = moves + ((Anchors(clip, h, (amn['x'], amn['y'])), pw * sx, ph * sy),)
        if moves and abs(th0) > 1e-9: raise NichtUmgesetzt('Animator below a rotated object')
        for k in go['m_Component']:
            i = (k['component'] if 'component' in k else k[1])['m_PathID']; o = self.O.get(i)
            if o is None: raise NichtUmgesetzt('component in another bundle')
            n = o.type.name
            if n in ('RectTransform', 'CanvasRenderer'): continue
            m = self.tree(i)
            if n == 'CanvasGroup':
                if m['m_Alpha'] != 1.0: raise NichtUmgesetzt('CanvasGroup with alpha %s' % m['m_Alpha'])      # the root's own alpha is animated to 1 by Open
            elif n == 'Animator': self._animator(m, path)
            elif n == 'Canvas':
                if m['m_SortingOrder']: raise NichtUmgesetzt('Canvas with its own order')      # overrideSorting with order 0 and nothing of the prefab behind it: stays the uppermost layer
            elif n == 'MonoBehaviour': self._behaviour(m, self.cls.get(m['m_Script']['m_PathID'], '?'), me, path, i, moves, self._spins.get(p))
            else: raise NichtUmgesetzt('component %s' % n)
        for ch in t['m_Children']:
            n = self.tree(self.tree(ch['m_PathID'])['m_GameObject']['m_PathID'])['m_Name']; sub = path + '/' + n if path else n; self._visit(ch['m_PathID'], me, sub, moves)

    def _external(self, ptr):
        """(bundle path, path id) of a reference into another bundle."""
        if not 0 < ptr['m_FileID'] <= len(self.ext): raise NichtUmgesetzt('reference inside the prefab where another file is expected')
        return bundle_of(self.res, self.ext[ptr['m_FileID'] - 1]), ptr['m_PathID']

    def _animator(self, m, path):
        if not m['m_Enabled'] or m['m_Controller']['m_PathID'] == 0: return
        if path is not None:
            if not self.page: raise NichtUmgesetzt('Animator below the root')
            self._sub.append((_one_clip(_load(self.res, self._external(m['m_Controller'])[0])), path + '/')); return
        self._clip = _one_clip(_load(self.res, self._external(m['m_Controller'])[0])); known = set()
        def paths(p, pre):
            for ch in self.tree(p)['m_Children']:
                q = pre + self.tree(self.tree(ch['m_PathID'])['m_GameObject']['m_PathID'])['m_Name']; known.add(zlib.crc32(q.encode())); paths(ch['m_PathID'], q + '/')
        paths(next(p for p, o in self.O.items() if o.type.name in ('RectTransform', 'Transform') and self.tree(p)['m_Father']['m_PathID'] == 0), '')
        self._moved = {b['path'] for b in self._clip['m_ClipBindingConstant']['genericBindings']} & (known | {0})      # everything else has no object here

    def _behaviour(self, m, cls, me, path, own, moves=(), spin=None):
        if not m['m_Enabled'] and cls != 'RawImage' or cls in ('BackgroundBehaviour', 'AdjustScale', 'AlterSimpleAnimation'): return      # AdjustScale: factor 1 at 16:9
        if cls == 'Image':
            try: self._image(m, me, self._colour(path), self._fades.get(own), moves, spin)
            except NichtUmgesetzt as ex:
                if not self.page or not self.layers: raise
                self.left_out.append(str(ex))      # preview: without this one picture, reported by the caller
        elif moves: raise NichtUmgesetzt('Animator moves something else than an Image')
        elif cls == 'SkeletonGraphic': self._spine(m, me)
        elif cls == 'ParticleViewBehaviour': self._views[m['dispImage']['m_PathID']] = m
        elif cls == 'RawImage':      # shows the render texture of a ParticleViewBehaviour (switched on by it); a switched-off one without it stays invisible
            v = self._views.get(own)
            if v is None:
                if m['m_Enabled'] and m['m_Texture']['m_PathID']: raise NichtUmgesetzt('RawImage')
                if m['m_Enabled'] and not self.page: raise NichtUmgesetzt('RawImage')
                return
            if v['particleScale']['x'] == 0.0 == v['particleScale']['y']: return      # effect with size 0: nothing is visible
            c = m['m_Color']; u = m['m_UVRect']; w, h, px, py, sx, sy, x, y, th = me
            if m['m_Material']['m_PathID'] or any(c[k] != 1.0 for k in 'rgba') or (u['x'], u['y'], u['width'], u['height']) != (0.0, 0.0, 1.0, 1.0) or th: raise NichtUmgesetzt('RawImage setting')
            import event_particles, particles_lines
            try: pv = event_particles.ParticleView(self.res, v, (x + (0.5 - px) * w * sx, y + (0.5 - py) * h * sy, w * sx, h * sy), self.name)
            except particles_lines.NichtUmgesetzt as ex:
                if not self.page: raise NichtUmgesetzt(str(ex))
                self.left_out.append(str(ex)); return      # preview: the picture without this effect, reported by the caller
            self.layers.append(dict(kind='particles', view=pv))
        else: raise NichtUmgesetzt('component %s' % cls)

    def _colour(self, path):
        h = zlib.crc32(path.encode()) if path else 0
        if self._clip is None or h not in self._moved: return None
        self._moved.discard(h); return Colour(self._clip, h)

    def _image(self, m, me, moved=None, fade=None, moves=(), spin=None):
        if spin or m['m_Type'] == 1: self._light(m, me, moved, fade, moves, spin); return
        if m['m_Type'] not in (0, 2) or m['m_PreserveAspect'] or m['m_UseSpriteMesh'] or m['m_Type'] == 2 and (moved or not m['m_Material']['m_PathID'] or not m['m_Sprite']['m_PathID'] or m['m_PixelsPerUnitMultiplier'] != 1.0): raise NichtUmgesetzt('image type')
        c = m['m_Color']; col = (c['r'], c['g'], c['b'], c['a']); add = False; flow = None; shader = None; glow = None
        if m['m_Material']['m_PathID']:
            rel, pid = self._external(m['m_Material']); env = _load(self.res, rel); obj = {o.path_id: o for o in env.objects}; mt = obj[pid].read_typetree()
            sh = obj.get(mt['m_Shader']['m_PathID']) if mt['m_Shader']['m_FileID'] == 0 else None
            nm = sh.read_typetree()['m_ParsedForm']['m_Name'] if sh is not None else '?'
            if nm == 'Techcross/Effect/UVEffect': flow = (env, pid)
            if nm != 'Mobile/Particles/Additive' or fade or moves: shader = (env, pid, rel)      # Blend SrcAlpha One, texture (= sprite of the Image) x vertex colour
            st = {k: v for k, v in mt['m_SavedProperties']['m_TexEnvs']}['_MainTex']
            if (st['m_Scale']['x'], st['m_Scale']['y'], st['m_Offset']['x'], st['m_Offset']['y']) != (1.0, 1.0, 0.0, 0.0): raise NichtUmgesetzt('image material with texture offset')
            add = shader is None; tp = st['m_Texture']
            if not m['m_Sprite']['m_PathID'] and tp['m_PathID']: glow = self._bundle_texture(env, rel, tp)      # UnityEngine.UI.Image.mainTexture: without a sprite the texture of the material
        if m['m_Sprite']['m_PathID'] == 0: im = np.full((2, 2, 4), 255, np.uint8) if glow is None else glow
        else: im = self._sprite(*self._external(m['m_Sprite']))
        w, h, px, py, sx, sy, x, y, th = me
        if w * sx < 0 or h * sy < 0: raise NichtUmgesetzt('mirrored image')
        if (fade or moves) and not shader: raise NichtUmgesetzt('fading or moving Image without material')
        tile = self._tiles(*self._external(m['m_Sprite']), w, h) if m['m_Type'] == 2 else None
        ox = (0.5 - px) * w * sx; oy = (0.5 - py) * h * sy; c, s = math.cos(th), math.sin(th)
        own = bool(m['m_Sprite']['m_PathID']) or not shader
        if tile and not shader: raise NichtUmgesetzt('image type')
        if flow and own and not (tile or moved or th or col != (1.0, 1.0, 1.0, 1.0) or fade or moves):      # moving picture (event_flow): must cover the screen
            import event_flow, ui_shader
            try: flow = event_flow.Flow(flow[0], flow[1], im, (x + ox, y + oy, w * sx, h * sy)); shader = None
            except ui_shader.NichtUmgesetzt: flow = None      # other settings of this shader: its own program
        else: flow = None
        if shader:
            if moved: raise NichtUmgesetzt('Animator colours an Image with a material')
            pf = self._program(*shader, im if own else None, dict(cx=x + c * ox - s * oy, cy=y + s * ox + c * oy, w=w * sx, h=h * sy, rot=th, color=dict(zip('rgba', col)), order=0), tile)
            self.layers.append(dict(kind='shader', flow=None, moved=None, pf=pf, fade=fade, moves=moves)); return
        self.layers.append(dict(kind='image', flow=flow, im=im, cx=x + c * ox - s * oy, cy=y + s * ox + c * oy, w=w * sx, h=h * sy, rot=th, col=col, add=add, moved=moved))

    def _bundle_texture(self, env, rel, ptr):
        """Texture a material refers to, as RGBA 8 bit."""
        if ptr['m_FileID']: rel = bundle_of(self.res, [x.path for x in next(iter(env.assets)).externals][ptr['m_FileID'] - 1]); env = _load(self.res, rel)
        o = next((o for o in env.objects if o.path_id == ptr['m_PathID']), None)
        if o is None: raise NichtUmgesetzt('texture not found in %s' % rel)
        return np.array(o.read().image.convert('RGBA'))

    def _light(self, m, me, moved, fade, moves, spin):
        """Image that turns or is sliced: only with the additive particle material."""
        if m['m_Type'] not in (0, 1) or m['m_PreserveAspect'] or m['m_UseSpriteMesh'] or m['m_Type'] == 1 and (not m['m_FillCenter'] or m['m_PixelsPerUnitMultiplier'] != 1.0) or moved or moves or not m['m_Material']['m_PathID'] or not m['m_Sprite']['m_PathID']: raise NichtUmgesetzt('image type')
        rel, pid = self._external(m['m_Material']); obj = {o.path_id: o for o in _load(self.res, rel).objects}; mt = obj[pid].read_typetree(); sh = obj.get(mt['m_Shader']['m_PathID']) if not mt['m_Shader']['m_FileID'] else None; st = dict(mt['m_SavedProperties']['m_TexEnvs'])['_MainTex']
        if sh is None or sh.read_typetree()['m_ParsedForm']['m_Name'] != 'Mobile/Particles/Additive' or (st['m_Scale']['x'], st['m_Scale']['y'], st['m_Offset']['x'], st['m_Offset']['y']) != (1.0, 1.0, 0.0, 0.0): raise NichtUmgesetzt('turning or sliced image with another material')
        rel, pid = self._external(m['m_Sprite']); im = self._sprite(rel, pid); s = next(o for o in _load(self.res, rel).objects if o.path_id == pid).read_typetree(); b = s['m_Border']; c = m['m_Color']
        if m['m_Type'] == 1 and s['m_PixelsToUnits'] != 100.0 or me[4] <= 0 or me[5] <= 0: raise NichtUmgesetzt('sliced image')
        if not (self.layers and self.layers[-1].get('lights')): v = Lights(); self.layers.append(dict(kind='particles', view=v, lights=True, flow=None, moved=None))
        self.layers[-1]['view'].add(im, [b[k] for k in 'xyzw'] if m['m_Type'] == 1 else (0, 0, 0, 0), me, [c[k] for k in 'rgba'], fade, spin)

    def _tiles(self, rel, pid, w, h):
        """How often a tiled Image repeats its sprite. UnityEngine.UI.Image.GenerateTiledSprite: without border and with a repeating texture it is one rectangle whose uv goes from 0 to size / size of the sprite (100 points per unit in the canvas)."""
        objs = {o.path_id: o for o in _load(self.res, rel).objects}; t = objs[pid].read_typetree(); b = t['m_Border']; p = t['m_RD']['texture']; r = t['m_Rect']; q = t['m_RD']['textureRect']
        if any(b[k] for k in 'xyzw') or t['m_PixelsToUnits'] != 100.0 or p['m_FileID'] or t['m_RD'].get('settingsRaw', 0) & 1: raise NichtUmgesetzt('tiled image')
        x = objs[p['m_PathID']].read_typetree(); s = x['m_TextureSettings']
        if (s['m_WrapU'], s['m_WrapV']) != (0, 0) or (r['x'], r['y'], r['width'], r['height']) != (0.0, 0.0, float(x['m_Width']), float(x['m_Height'])) or (q['width'], q['height']) != (r['width'], r['height']): raise NichtUmgesetzt('tiled image')
        return w / r['width'], h / r['height']

    def _program(self, env, pid, rel, im, img, tile=None):
        """An Image drawn by the program of its material (ui_shader.PrefabEffekt with this one picture; the texture of the sprite is _MainTex)."""
        import ui_shader as U
        obj = {o.path_id: o for o in env.objects}; T = {}; ext = [x.path for x in next(iter(env.assets)).externals]
        def tree(p):
            if p not in T: T[p] = obj[p].read_typetree()
            return T[p]
        try:
            m = tree(pid); sp = m['m_SavedProperties']; pf = U.PrefabEffekt.__new__(U.PrefabEffekt); pf.name = rel; pf._objs = dict(obj); pf._T = tree; pf._tcache = {} if im is None else {'sprite': U._Tex(im, 1, 1, 1)}; tex = {}
            for k, v in U._pairs(sp['m_TexEnvs']).items():
                tp = v['m_Texture']; st = (v['m_Scale']['x'], v['m_Scale']['y'], v['m_Offset']['x'], v['m_Offset']['y'])
                if k == '_MainTex' and im is not None: tex[k] = ('sprite', st)
                elif tp['m_PathID'] == 0: tex[k] = None
                else:
                    key = (tp['m_FileID'], tp['m_PathID'])
                    if tp['m_FileID']: pf._objs[key] = next(o for o in _load(self.res, bundle_of(self.res, ext[tp['m_FileID'] - 1])).objects if o.path_id == tp['m_PathID'])
                    else: pf._objs[key] = obj[tp['m_PathID']]
                    tex[k] = (key, st)
            if im is not None: tex.setdefault('_MainTex', ('sprite', (1.0, 1.0, 0.0, 0.0)))
            elif tex.get('_MainTex') is None: tex['_MainTex'] = ('sprite', (1.0, 1.0, 0.0, 0.0)); pf._tcache['sprite'] = U._Tex(np.full((4, 4, 4), 255, np.uint8), 1, 1, 1)
            kw = set(m.get('m_ValidKeywords') or []) | set((m.get('m_ShaderKeywords') or '').split())
            so = obj[m['m_Shader']['m_PathID']]; twin = TWINS.get(so.path_id)
            if twin and 4 not in so.read_typetree()['platforms']: so = next(o for o in _load(self.res, twin).objects if o.path_id == so.path_id)
            sh = U.shader_programs(so)
            if tile:
                if tex['_MainTex'][1] != (1.0, 1.0, 0.0, 0.0): raise NichtUmgesetzt('tiled image')
                tex['_MainTex'] = ('sprite', (tile[0], tile[1], 0.0, 0.0)); pf._tcache['sprite'] = U._Tex(im, 0, 0, 1)
            if sh['name'].startswith('Mobile/Particles/'): sh = U.particle_program(sh)
            mat = dict(shader=sh, kw=kw, floats=U._pairs(sp['m_Floats']), colors=U._pairs(sp['m_Colors']), tex=tex, cache={}); tint = U.vertex_tint(mat)
            if tint and tint != (1.0, 1.0, 1.0, 1.0): img = dict(img, color={k: img['color'][k] * c for k, c in zip('rgba', tint)}, tint=tint)
            pf.imgs = [dict(img, mat=mat)]
            pf._shade(mat, np.full((1, 1, 2), 0.5, np.float32), np.ones(4, np.float32), 0.0)      # refuses now, not while playing
            return pf
        except U.NichtUmgesetzt as ex: raise NichtUmgesetzt('image material %s: %s' % (rel.rsplit('/', 1)[-1], ex))

    def _sprite(self, rel, pid):
        o = next((o for o in _load(self.res, rel).objects if o.path_id == pid), None)
        if o is None or o.type.name != 'Sprite': raise NichtUmgesetzt('sprite not found in %s' % rel)
        t = o.read_typetree(); r = t['m_Rect']; tr = t['m_RD']['textureRect']
        raw = t['m_RD'].get('settingsRaw', 0)
        if not raw & 0x3D and (abs(r['width'] - tr['width']) > 0.01 or abs(r['height'] - tr['height']) > 0.01):      # own texture, only the visible part has a mesh: the whole texture lies in the same place, if there is nothing outside (at most 1/255, not drawn)
            tx = o.read().m_RD.texture.read(); im = np.array(tx.image.convert('RGBA')); h, w = im.shape[:2]; x0, y0 = int(tr['x']), int(h - tr['y'] - tr['height']); x1, y1 = int(math.ceil(tr['x'] + tr['width'])), int(math.ceil(h - tr['y'])); rest = im[..., 3].copy(); rest[max(y0, 0):y1, x0:x1] = 0
            if (r['x'], r['y'], r['width'], r['height']) == (0.0, 0.0, float(w), float(h)) and rest.max() <= 1: im[rest > 0] = 0; return im
        if abs(r['width'] - tr['width']) > 0.01 or abs(r['height'] - tr['height']) > 0.01 or t['m_RD'].get('settingsRaw', 0) & 0x3C: raise NichtUmgesetzt('trimmed or rotated sprite (%s)' % rel)
        return np.array(o.read().image.convert('RGBA'))

    def _spine(self, m, me):
        for k, v in SG_FIXED.items():
            if m[k] != v: raise NichtUmgesetzt('SkeletonGraphic %s = %s' % (k, m[k]))
        g = m['meshGenerator']['settings']
        for k, v in SETTINGS_FIXED.items():
            if g[k] != v: raise NichtUmgesetzt('SkeletonGraphic setting %s = %s' % (k, g[k]))
        c = m['m_Color']
        if any(c[k] != 1.0 for k in 'rgba') : raise NichtUmgesetzt('SkeletonGraphic with colour')
        if abs(abs(me[4]) - abs(me[5])) > 1e-6: raise NichtUmgesetzt('SkeletonGraphic with uneven scale')
        mp = m['m_Material']
        if mp['m_FileID'] or mp['m_PathID'] not in self.O: raise NichtUmgesetzt('SkeletonGraphic material in another bundle')
        mt = self.tree(mp['m_PathID']); sh = self.O.get(mt['m_Shader']['m_PathID'])
        if sh is None or self.tree(mt['m_Shader']['m_PathID'])['m_ParsedForm']['m_Name'] != 'Spine/SkeletonGraphic': raise NichtUmgesetzt('SkeletonGraphic shader')
        kw = set(mt.get('m_ValidKeywords') or []) | set((mt.get('m_ShaderKeywords') or '').split()); mc = dict(mt['m_SavedProperties']['m_Colors']).get('_Color', dict(r=1, g=1, b=1, a=1))
        if kw - {'_CANVAS_GROUP_COMPATIBLE'} or any(mc[k] != 1.0 for k in 'rgba'): raise NichtUmgesetzt('SkeletonGraphic material %s' % sorted(kw))
        pma = bool(g['pmaVertexColors']); n = int(pma) + int(bool(kw))      # how often the slot colour is multiplied by its alpha (vertex colour, shader)
        if n == 0: raise NichtUmgesetzt('SkeletonGraphic without premultiplied colour')
        d, stem, scale, tex = self._skeleton(self._external(m['skeletonDataAsset'])[0])
        self.layers.append(dict(kind='spine', dir=d, stem=stem, anim=m['startingAnimation'], tex=tex, scale=scale * REF_PPU * abs(me[4]), flip=((me[4] < 0) != bool(m['initialFlipX']), (me[5] < 0) != bool(m['initialFlipY'])), x=me[6], y=me[7], rot=me[8], pma=pma, again=n == 2))

    def _skeleton(self, rel):
        """Files of a SkeletonDataAsset (skeleton, atlas, texture next to it) -> folder for the Spine poses, base name, scale, texture (premultiplied RGBA)."""
        tail = '_skeletondata.asset'
        if not rel.lower().endswith(tail): raise NichtUmgesetzt('skeleton asset %s' % rel)
        base = rel[:-len(tail)]; stem = base.rsplit('/', 1)[-1]; scale = None
        for o in _load(self.res, rel).objects:
            if o.type.name == 'MonoBehaviour':
                t = o.read_typetree()
                if 'skeletonJSON' in t: scale = float(t['scale'])
        if scale is None: raise NichtUmgesetzt('SkeletonDataAsset without scale: %s' % rel)
        d = self.cache / base; skel = d / (stem + '.skel'); atl = d / (stem + '.atlas'); png = d / (stem + '.png')
        def text(suffix):
            for o in _load(self.res, base + suffix).objects:
                if o.type.name == 'TextAsset':
                    r = o.get_raw_data(); n = struct.unpack_from('<i', r, 0)[0]; p = 4 + (n + 3 & ~3); k = struct.unpack_from('<i', r, p)[0]; return r[p + 4:p + 4 + k]
            raise NichtUmgesetzt('no text in %s' % (base + suffix))
        if not (skel.is_file() and atl.is_file() and png.is_file()):
            d.mkdir(parents=True, exist_ok=True); skel.write_bytes(text('.skel.bytes')); atl.write_bytes(text('.atlas.txt'))
            im = next((o.read().image for o in _load(self.res, base + '.png').objects if o.type.name == 'Texture2D'), None)
            if im is None: raise NichtUmgesetzt('no texture in %s.png' % base)
            tmp = d / (stem + '.tmp.png'); im.convert('RGBA').save(tmp); tmp.replace(png)
        lines = atl.read_text(encoding='utf-8', errors='replace').splitlines()
        if sum(1 for x in lines if x.strip().startswith('size:') and not x.startswith(' ')) != 1: raise NichtUmgesetzt('atlas with several pages (%s)' % stem)
        im = cv2.imdecode(np.fromfile(str(png), np.uint8), cv2.IMREAD_UNCHANGED)
        return str(d), stem, scale, cv2.cvtColor(im, cv2.COLOR_BGRA2RGBA)

    # ---- drawing ----
    @staticmethod
    def _covers(l):
        return bool(l.get('flow')) or (l['kind'] == 'image' and not l['add'] and not l['moved'] and not l['rot'] and l['col'][3] >= 1.0
                and l['cx'] - l['w'] / 2 <= -639.99 and l['cx'] + l['w'] / 2 >= 639.99 and l['cy'] - l['h'] / 2 <= -359.99 and l['cy'] + l['h'] / 2 >= 359.99
                and EventPrefab._opaque(l))

    @staticmethod
    def _opaque(l):
        """The part of the picture that is on the screen (1280 x 720 units) has no transparent pixel (the outermost rows outside of it do in some files)."""
        h, w = l['im'].shape[:2]; x0 = (l['w'] / 2 - 640 - l['cx']) / l['w'] * w; y0 = (l['h'] / 2 - 360 + l['cy']) / l['h'] * h; x1 = x0 + 1280 / l['w'] * w; y1 = y0 + 720 / l['h'] * h
        return int(l['im'][max(0, int(y0) - 1):int(math.ceil(y1)) + 1, max(0, int(x0) - 1):int(math.ceil(x1)) + 1, 3].min()) == 255

    def picture(self, i, W, H):
        """Image layer i in output size: premultiplied RGBA float32 (additive layers have alpha 0)."""
        key = (i, W, H)
        if key not in self._img:
            l = self.layers[i]; k = min(W / 1280.0, H / 720.0); ih, iw = l['im'].shape[:2]; c = np.array(l['col'] if l['moved'] is None else (1, 1, 1, 1), np.float32)
            a = l['im'].astype(np.float32) / 255.0 * c; pm = a.copy(); pm[..., :3] *= a[..., 3:4]
            if l['add']: pm[..., 3] = 0.0
            fx, fy = l['w'] * k / iw, l['h'] * k / ih; co, si = math.cos(l['rot']), math.sin(l['rot']); cx = W / 2 + l['cx'] * k; cy = H / 2 - l['cy'] * k      # picture y points down: rotation the other way round
            M = np.array([[co * fx, si * fy, 0.0], [-si * fx, co * fy, 0.0]], np.float64); M[:, 2] = [cx - M[0, 0] * iw / 2 - M[0, 1] * ih / 2 - 0.5 + (M[0, 0] + M[0, 1]) / 2, cy - M[1, 0] * iw / 2 - M[1, 1] * ih / 2 - 0.5 + (M[1, 0] + M[1, 1]) / 2]
            out = cv2.warpAffine(pm, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            cov = cv2.warpAffine(np.ones((ih * 4, iw * 4), np.float32) if min(ih, iw) < 8 else np.ones((ih, iw), np.float32), M if min(ih, iw) >= 8 else np.array([[M[0, 0] / 4, M[0, 1] / 4, M[0, 2] - 0.375 * (M[0, 0] + M[0, 1])], [M[1, 0] / 4, M[1, 1] / 4, M[1, 2] - 0.375 * (M[1, 0] + M[1, 1])]]), (W, H), flags=cv2.INTER_NEAREST)
            self._img[key] = np.ascontiguousarray(out * cov[..., None], np.float32)
        return self._img[key]

    def picture_at(self, i, t, W, H):
        """Image layer i at time t (colour moved by the Animator)."""
        p = self.picture(i, W, H); l = self.layers[i]
        if l['moved'] is None: return p
        c = [l['col'][j] if v is None else v for j, v in enumerate(l['moved'].at(t))]; return p * np.array([c[0] * c[3], c[1] * c[3], c[2] * c[3], c[3]], np.float32)

    def shader_at(self, i, t):
        """Shader layer i at time t: ui_shader.PrefabEffekt with the colour and place of this moment."""
        l = self.layers[i]; pf = l['pf']; im = pf.imgs[0]
        if 'home' not in l: l['home'] = im['cx'], im['cy']
        if l['fade']: im['color'] = dict(im['color'], a=min(1.0, max(0.0, l['fade'](t))) * im.get('tint', (1.0,) * 4)[3])
        if l['moves']:
            d = [(a.at(t), fx, fy) for a, fx, fy in l['moves']]; im['cx'] = l['home'][0] + sum(q[0] * fx for q, fx, _ in d); im['cy'] = l['home'][1] + sum(q[1] * fy for q, _, fy in d)
        return pf

    def shader_draw(self, i, t, comp):
        """Draw shader layer i with the graphics card or the processor (comp = Compositor or SoftCompositor)."""
        l = self.layers[i]; pf = self.shader_at(i, t); k = min(comp.W / 1280.0, comp.H / 720.0)
        if abs(pf.imgs[0]['rot']) > 1e-9 and not getattr(comp, 'soft', False): raise NichtUmgesetzt('rotated image with material on the graphics card')
        if not getattr(comp, 'soft', False): import ui_shader_gl; ui_shader_gl.draw(pf, t, comp, k); return
        import shader_soft
        if l['fade']: pf.__dict__.pop('_softs', None)      # the colour is part of the prepared program
        shader_soft.draw_prefab(pf, t, comp, k)

    def base8(self, W, H):
        """The pictures at the bottom (up to the first figure), finished as 8-bit RGB; returns (picture, index of the next layer)."""
        key = ('base', W, H)
        if key not in self._img:
            fr = np.zeros((H, W, 3), np.float32); n = 0
            while n < len(self.layers) and self.layers[n]['kind'] == 'image' and self.layers[n]['moved'] is None and not self.layers[n]['flow']:
                p = self.picture(n, W, H); fr = np.minimum(fr * (1.0 - p[..., 3:4]) + p[..., :3], 1.0); self._img.pop((n, W, H)); n += 1
            self._img[key] = (np.ascontiguousarray((fr * 255.0 + 0.5).astype(np.uint8)), n)
        return self._img[key]

    @staticmethod
    def slots(l, d):
        """Pose data with the colours as SkeletonGraphic draws them (one material for all slots)."""
        out = []
        for e in d['draw']:
            c = e['col']; add = e['blend'] == 1 and l['pma']
            if l['again']: c = [c[0] * c[3], c[1] * c[3], c[2] * c[3], c[3]]
            e = {**e, 'col': c, 'blend': 1 if add else 0}
            if any(l['flip']):
                v = np.asarray(e['verts'], np.float64).reshape(-1, 2) * [-1.0 if q else 1.0 for q in l['flip']]; e['verts'] = v.reshape(-1).tolist()
            if l['rot']:      # rotation of the object around its pivot (counter-clockwise; the points of the pose have y downwards)
                v = np.asarray(e['verts'], np.float64).reshape(-1, 2); co, si = math.cos(l['rot']), math.sin(l['rot']); e['verts'] = np.stack([co * v[:, 0] + si * v[:, 1], co * v[:, 1] - si * v[:, 0]], 1).reshape(-1).tolist()
            out.append(e)
        return {**{k: v for k, v in d.items() if k != '_v' or not (any(l['flip']) or l['rot'])}, 'draw': out}      # _v: corner points as the pose server sent them
