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
- Image with the material shader Techcross/Effect/UVEffect (mo_event07_01/02): event_flow.py.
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
SG_FIXED = {'initialSkinName': 'default', 'startingLoop': 1, 'timeScale': 1.0, 'freeze': 0, 'unscaledTime': 0, 'initialFlipX': 0, 'initialFlipY': 0, 'allowMultipleCanvasRenderers': 0,
            'enableSeparatorSlots': 0}
SETTINGS_FIXED = {'zSpacing': 0.0, 'tintBlack': 0, 'canvasGroupTintBlack': 0}


class NichtUmgesetzt(RuntimeError):
    pass


_CAB = {}
def bundle_of(res, external):
    """Relative path of the bundle a reference points to, from the file list of the game (resource/fileInfo)."""
    res = Path(res); key = str(res)
    if key not in _CAB:
        f = res / 'fileInfo'
        if not f.is_file(): raise NichtUmgesetzt('file list of the game (resource/fileInfo) not found')
        names = [x['Name'] for x in json.loads(f.read_text(encoding='utf-8'))['List']]
        _CAB[key] = {'cab-' + md4(n.lower().encode()): n for n in names if n.startswith(('background/', 'ui/common/effect/', 'adv/back/', 'adv/still/', 'particleeffect/', 'battle/simulationmap/', 'battle/map/effect/', 'battle/materials/', 'ui/quest/sp/'))}
    n = _CAB[key].get(external.replace('\\', '/').rsplit('/', 1)[-1].lower())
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


class EventPrefab:
    """Layers of one prefab from back to front: dict(kind='image', ...) or dict(kind='spine', ...). Positions in canvas units (centre of the picture, y up)."""

    def __init__(self, res, name, cache):
        self.res = Path(res); self.name = name; self.cache = Path(cache); self.layers = []; self._img = {}; self._clip = None; self._views = {}
        rel = 'background/prefabs/%s.prefab' % name
        env = _load(res, rel); af = next(iter(env.assets)); self.ext = [x.path for x in af.externals]
        self.O = {o.path_id: o for o in env.objects}; self.T = {}
        self.cls = {p: self.tree(p)['m_ClassName'] for p, o in self.O.items() if o.type.name == 'MonoScript'}
        if any(o.type.name in ('ParticleSystem', 'Mask', 'RectMask2D', 'SpriteRenderer', 'MeshRenderer') for o in self.O.values()): raise NichtUmgesetzt('component not implemented')
        rects = {p for p, o in self.O.items() if o.type.name in ('RectTransform', 'Transform')}
        roots = [p for p in rects if self.tree(p)['m_Father']['m_PathID'] == 0]
        if len(roots) != 1: raise NichtUmgesetzt('not exactly one root')
        self._visit(roots[0], (ROOT_RECT[0], ROOT_RECT[1], 0.5, 0.5, 1.0, 1.0, 0.0, 0.0, 0.0), None)
        if self._clip is not None and self._moved: raise NichtUmgesetzt('Animator moves an object without Image')
        self.O = self.T = None
        first = next((i for i in reversed(range(len(self.layers))) if self._covers(self.layers[i])), None)
        if first is None: raise NichtUmgesetzt('no picture layer covers the whole screen (what lies below would be visible)')
        self.layers = self.layers[first:]      # nothing below an opaque full-screen picture is visible

    # ---- reading ----
    def tree(self, p):
        if p not in self.T: self.T[p] = self.O[p].read_typetree()
        return self.T[p]

    def _visit(self, p, par, path):
        t = self.tree(p); go = self.tree(t['m_GameObject']['m_PathID'])
        if not go['m_IsActive']: return
        if 'm_AnchorMin' not in t: raise NichtUmgesetzt('object without RectTransform')
        q = t['m_LocalRotation']
        if abs(q['x']) > 1e-6 or abs(q['y']) > 1e-6: raise NichtUmgesetzt('rotation around the x/y axis')
        pw, ph, ppx, ppy, sx, sy, x0, y0, th0 = par; sc = t['m_LocalScale']; sd = t['m_SizeDelta']; pv = t['m_Pivot']; ap = t['m_AnchoredPosition']; amn = t['m_AnchorMin']; amx = t['m_AnchorMax']
        if sc['x'] <= 0 or sc['y'] <= 0: raise NichtUmgesetzt('mirrored or empty scale')
        th = th0 + 2.0 * math.atan2(q['z'], q['w']); th = math.atan2(math.sin(th), math.cos(th))
        if abs(th) > 1e-9 and abs(sx - sy) > 1e-6: raise NichtUmgesetzt('rotation under an unevenly scaled parent')
        ax0 = (amn['x'] - ppx) * pw; ax1 = (amx['x'] - ppx) * pw; ay0 = (amn['y'] - ppy) * ph; ay1 = (amx['y'] - ppy) * ph
        w = sd['x'] + ax1 - ax0; h = sd['y'] + ay1 - ay0; lx = sx * (ax0 + (ax1 - ax0) * pv['x'] + ap['x']); ly = sy * (ay0 + (ay1 - ay0) * pv['y'] + ap['y']); c, s = math.cos(th0), math.sin(th0)
        me = (w, h, pv['x'], pv['y'], sx * sc['x'], sy * sc['y'], x0 + c * lx - s * ly, y0 + s * lx + c * ly, th)
        for k in go['m_Component']:
            i = (k['component'] if 'component' in k else k[1])['m_PathID']; o = self.O.get(i)
            if o is None: raise NichtUmgesetzt('component in another bundle')
            n = o.type.name
            if n in ('RectTransform', 'CanvasRenderer'): continue
            m = self.tree(i)
            if n == 'CanvasGroup':
                if m['m_Alpha'] != 1.0: raise NichtUmgesetzt('CanvasGroup with alpha %s' % m['m_Alpha'])      # the root's own alpha is animated to 1 by Open
            elif n == 'Animator': self._animator(m, path)
            elif n == 'MonoBehaviour': self._behaviour(m, self.cls.get(m['m_Script']['m_PathID'], '?'), me, path, i)
            else: raise NichtUmgesetzt('component %s' % n)
        for ch in t['m_Children']:
            n = self.tree(self.tree(ch['m_PathID'])['m_GameObject']['m_PathID'])['m_Name']; sub = path + '/' + n if path else n; self._visit(ch['m_PathID'], me, sub)

    def _external(self, ptr):
        """(bundle path, path id) of a reference into another bundle."""
        if not 0 < ptr['m_FileID'] <= len(self.ext): raise NichtUmgesetzt('reference inside the prefab where another file is expected')
        return bundle_of(self.res, self.ext[ptr['m_FileID'] - 1]), ptr['m_PathID']

    def _animator(self, m, path):
        if not m['m_Enabled'] or m['m_Controller']['m_PathID'] == 0: return
        if path is not None: raise NichtUmgesetzt('Animator below the root')
        self._clip = _one_clip(_load(self.res, self._external(m['m_Controller'])[0])); known = set()
        def paths(p, pre):
            for ch in self.tree(p)['m_Children']:
                q = pre + self.tree(self.tree(ch['m_PathID'])['m_GameObject']['m_PathID'])['m_Name']; known.add(zlib.crc32(q.encode())); paths(ch['m_PathID'], q + '/')
        paths(next(p for p, o in self.O.items() if o.type.name in ('RectTransform', 'Transform') and self.tree(p)['m_Father']['m_PathID'] == 0), '')
        self._moved = {b['path'] for b in self._clip['m_ClipBindingConstant']['genericBindings']} & (known | {0})      # everything else has no object here

    def _behaviour(self, m, cls, me, path, own):
        if not m['m_Enabled'] and cls != 'RawImage' or cls in ('BackgroundBehaviour', 'AdjustScale'): return      # AdjustScale: factor 1 at 16:9
        if cls == 'Image': self._image(m, me, self._colour(path))
        elif cls == 'SkeletonGraphic': self._spine(m, me)
        elif cls == 'ParticleViewBehaviour': self._views[m['dispImage']['m_PathID']] = m
        elif cls == 'RawImage':      # shows the render texture of a ParticleViewBehaviour (switched on by it); a switched-off one without it stays invisible
            v = self._views.get(own)
            if v is None:
                if m['m_Enabled']: raise NichtUmgesetzt('RawImage')
                return
            c = m['m_Color']; u = m['m_UVRect']; w, h, px, py, sx, sy, x, y, th = me
            if m['m_Material']['m_PathID'] or any(c[k] != 1.0 for k in 'rgba') or (u['x'], u['y'], u['width'], u['height']) != (0.0, 0.0, 1.0, 1.0) or th: raise NichtUmgesetzt('RawImage setting')
            import event_particles, particles_lines
            try: pv = event_particles.ParticleView(self.res, v, (x + (0.5 - px) * w * sx, y + (0.5 - py) * h * sy, w * sx, h * sy), self.name)
            except particles_lines.NichtUmgesetzt as ex: raise NichtUmgesetzt(str(ex))
            self.layers.append(dict(kind='particles', view=pv))
        else: raise NichtUmgesetzt('component %s' % cls)

    def _colour(self, path):
        h = zlib.crc32(path.encode()) if path else 0
        if self._clip is None or h not in self._moved: return None
        self._moved.discard(h); return Colour(self._clip, h)

    def _image(self, m, me, moved=None):
        if m['m_Type'] != 0 or m['m_PreserveAspect'] or m['m_UseSpriteMesh']: raise NichtUmgesetzt('image type')
        c = m['m_Color']; col = (c['r'], c['g'], c['b'], c['a']); add = False; flow = None
        if m['m_Material']['m_PathID']:
            rel, pid = self._external(m['m_Material']); env = _load(self.res, rel); obj = {o.path_id: o for o in env.objects}; mt = obj[pid].read_typetree()
            sh = obj.get(mt['m_Shader']['m_PathID']) if mt['m_Shader']['m_FileID'] == 0 else None
            nm = sh.read_typetree()['m_ParsedForm']['m_Name'] if sh is not None else '?'
            if nm == 'Techcross/Effect/UVEffect': flow = (env, pid)
            elif nm != 'Mobile/Particles/Additive': raise NichtUmgesetzt('image material %s (%s)' % (rel.rsplit('/', 1)[-1], nm))      # Blend SrcAlpha One, texture (= sprite of the Image) x vertex colour
            st = {k: v for k, v in mt['m_SavedProperties']['m_TexEnvs']}['_MainTex']
            if (st['m_Scale']['x'], st['m_Scale']['y'], st['m_Offset']['x'], st['m_Offset']['y']) != (1.0, 1.0, 0.0, 0.0): raise NichtUmgesetzt('image material with texture offset')
            add = flow is None
        if m['m_Sprite']['m_PathID'] == 0: im = np.full((2, 2, 4), 255, np.uint8)
        else: im = self._sprite(*self._external(m['m_Sprite']))
        w, h, px, py, sx, sy, x, y, th = me; ox = (0.5 - px) * w * sx; oy = (0.5 - py) * h * sy; c, s = math.cos(th), math.sin(th)
        if flow:      # moving picture (event_flow): must cover the screen
            import event_flow, ui_shader
            if moved or th or col != (1.0, 1.0, 1.0, 1.0): raise NichtUmgesetzt('moving picture with colour or rotation')
            try: flow = event_flow.Flow(flow[0], flow[1], im, (x + ox, y + oy, w * sx, h * sy))
            except ui_shader.NichtUmgesetzt as ex: raise NichtUmgesetzt(str(ex))
        self.layers.append(dict(kind='image', flow=flow, im=im, cx=x + c * ox - s * oy, cy=y + s * ox + c * oy, w=w * sx, h=h * sy, rot=th, col=col, add=add, moved=moved))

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
        if abs(me[4] - me[5]) > 1e-6: raise NichtUmgesetzt('SkeletonGraphic with uneven scale')
        mp = m['m_Material']
        if mp['m_FileID'] or mp['m_PathID'] not in self.O: raise NichtUmgesetzt('SkeletonGraphic material in another bundle')
        mt = self.tree(mp['m_PathID']); sh = self.O.get(mt['m_Shader']['m_PathID'])
        if sh is None or self.tree(mt['m_Shader']['m_PathID'])['m_ParsedForm']['m_Name'] != 'Spine/SkeletonGraphic': raise NichtUmgesetzt('SkeletonGraphic shader')
        kw = set(mt.get('m_ValidKeywords') or []) | set((mt.get('m_ShaderKeywords') or '').split()); mc = dict(mt['m_SavedProperties']['m_Colors']).get('_Color', dict(r=1, g=1, b=1, a=1))
        if kw - {'_CANVAS_GROUP_COMPATIBLE'} or any(mc[k] != 1.0 for k in 'rgba'): raise NichtUmgesetzt('SkeletonGraphic material %s' % sorted(kw))
        pma = bool(g['pmaVertexColors']); n = int(pma) + int(bool(kw))      # how often the slot colour is multiplied by its alpha (vertex colour, shader)
        if n == 0: raise NichtUmgesetzt('SkeletonGraphic without premultiplied colour')
        d, stem, scale, tex = self._skeleton(self._external(m['skeletonDataAsset'])[0])
        self.layers.append(dict(kind='spine', dir=d, stem=stem, anim=m['startingAnimation'], tex=tex, scale=scale * REF_PPU * me[4], x=me[6], y=me[7], rot=me[8], pma=pma, again=n == 2))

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
            if l['rot']:      # rotation of the object around its pivot (counter-clockwise; the points of the pose have y downwards)
                v = np.asarray(e['verts'], np.float64).reshape(-1, 2); co, si = math.cos(l['rot']), math.sin(l['rot']); e['verts'] = np.stack([co * v[:, 0] + si * v[:, 1], co * v[:, 1] - si * v[:, 0]], 1).reshape(-1).tolist()
            out.append(e)
        return {**d, 'draw': out}
