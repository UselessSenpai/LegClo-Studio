"""Particle effects of the stage (AdvEffectType kind 1: snow, blizzard, sandstorm, speed lines): particleeffect/prefabs/adv/<name>.prefab.

Simulation and corner points: particles_unity.py, the same for the battle cards and the event pictures. Evidence for this way of showing them (libil2cpp, prefabs, shaders; details in particles_lines.py and particles_shuriken.py):
- The effect is drawn into a render texture of 1920 x 1080 points (camera orthographic, size 5, 15 units in front, far 1000; 108 points per unit, background (0, 0, 0, 1)); a RawImage shows it, one point of the texture = one unit of the canvas.
- PlayShurikenEffect 0x2BBFC2C: EffectController.Play(name, isLoop = true): every system repeats until EFFECT_ANIMATION_STOP, whatever the prefab says.
- Material of the RawImage: ui = true (AdvEffectType._isUseUiDefaultMaterial): One / One, picture = below + RGB; ui = false: One / SrcAlpha, picture = below * alpha + RGB. In the render texture colour and alpha are blended alike.
Random numbers: a fixed start value per scene and time, as everywhere."""
import copy
import cv2
import numpy as np
import event_particles as EVP
import event_prefab as EP
import particles_shuriken as PSH
from particles_lines import NichtUmgesetzt, seed_fuer

HALF_W, HALF_H, UNIT = 960.0 / 108.0, 5.0, 108.0; CAM = np.array([0.0, 0.0, -15.0]); FAR = 1000.0


def _material(res, env, ext, ptr, what):
    """As event_particles.material, also for Particles/Standard Unlit and Techcross/Default (texture x colour of the particle x _Color)."""
    objs = {o.path_id: o for o in env.objects}; e2 = ext
    if ptr['m_FileID']:
        me = EP._load(res, EP.bundle_of(res, ext[ptr['m_FileID'] - 1])); objs = {o.path_id: o for o in me.objects}; e2 = [x.path for x in next(iter(me.assets)).externals]
    if ptr['m_PathID'] not in objs: raise NichtUmgesetzt('%s: material not found' % what)
    m = objs[ptr['m_PathID']].read_typetree(); s = m['m_Shader']; name = objs[s['m_PathID']].read_typetree()['m_ParsedForm']['m_Name'] if s['m_FileID'] == 0 and s['m_PathID'] in objs else ''
    if name not in ('Particles/Standard Unlit', 'Techcross/Default'): return EVP.material(res, env, ext, ptr, what)
    sp = m['m_SavedProperties']; fl = dict(sp['m_Floats']); te = dict(sp['m_TexEnvs'])['_MainTex']; tp = te['m_Texture']; c = dict(sp['m_Colors']).get('_Color', dict(r=1.0, g=1.0, b=1.0, a=1.0)); colour = [float(c[k]) for k in 'rgba']
    if (te['m_Scale']['x'], te['m_Scale']['y'], te['m_Offset']['x'], te['m_Offset']['y']) != (1.0, 1.0, 0.0, 0.0) or tp['m_FileID'] or tp['m_PathID'] not in objs: raise NichtUmgesetzt('%s: texture of the material' % what)
    tex = EVP.mips(objs[tp['m_PathID']].read(), what); light = name == 'Techcross/Default' and (int(fl.get('_BlendSrc', 0)), int(fl.get('_BlendDst', 0))) == (1, 1)
    if light:      # One / One: the opacity of texture and particle does not count
        tex = [np.dstack([t[..., :3], np.full(t.shape[:2], 255, np.uint8)]) for t in tex]
        return dict(tex=[np.ascontiguousarray(t) for t in tex], add=True, cull=0, white=False, colour=colour, light=True)
    q = PSH._material(env, objs, [], dict(m_FileID=0, m_PathID=ptr['m_PathID']), res, None, what, e2)      # all checks of the drawing state
    return dict(tex=tex, add=False, cull=q['cull'], white=False, colour=colour, light=False)


def _again(y):
    """Copy of a prepared system: the prepared state itself stays (sample pictures before the start and jumps back use it too)."""
    z = copy.copy(y); z.a = {k: v.copy() for k, v in y.a.items()}; z.scr = copy.copy(y.scr); return z


class Effect:
    def __init__(self, res, name, ui):
        env = EP._load(res, 'particleeffect/prefabs/adv/%s.prefab' % name); ext = [x.path for x in next(iter(env.assets)).externals]; self.name = name; self.ui = ui; self.ready = {}
        self.sys = EVP.systems(env, lambda p, what: _material(res, env, ext, p, what), name)
        for y in self.sys:
            y.loop0 = True; col0 = y.col0; k = np.array(y.mat.get('colour', [1.0] * 4)); light = y.mat.get('light')
            if y.mat['add'] and not light: raise NichtUmgesetzt('%s: additive particles in the render texture' % name)
            if light != self.sys[0].mat.get('light') or light and not ui: raise NichtUmgesetzt('%s: different kinds of blending' % name)
            y.fixed_alpha = bool(light); y.tint = k; y.col0 = lambda x, r, f=col0, k=k: f(x, r) * k
            if light: y.colm = (lambda x, r, f=y.colm: f(x, r) * [1, 1, 1, 0] + [0, 0, 0, 1]) if y.colm else None; y.col0 = lambda x, r, f=y.col0: f(x, r) * [1, 1, 1, 0] + [0, 0, 0, 1]

    def prepare(self, seed):
        """Real time (Watch): the state at the start in advance. Snow and sand are already there when the effect begins, that takes hundreds of steps."""
        if seed in self.ready: return
        self.ready[seed] = {}
        for i, y in enumerate(self.sys): z = copy.copy(y); z.seed = None; z.at(0.0, seed); self.ready[seed][i] = z

    def todo(self, t, seed, ppu, cx, cy, W, H):
        """Visible particles; ppu = points per unit, (cx, cy) = middle of the effect. What lies outside the render texture is cut off."""
        for i, y in enumerate(self.sys):
            if seed in self.ready and t < 1.0 and (getattr(y, 'seed', None) != seed or y.steps > int(round(t * 60)) + 1): y = self.sys[i] = _again(self.ready[seed][i]) if i in self.ready[seed] else y
            y.at(t, seed)
        out = []; a = (max(0, int(np.ceil(cy - HALF_H * ppu - 1e-6))), min(H, int(np.floor(cy + HALF_H * ppu + 1e-6))), max(0, int(np.ceil(cx - HALF_W * ppu - 1e-6))), min(W, int(np.floor(cx + HALF_W * ppu + 1e-6))))
        for y in EVP.ordered(self.sys): out += EVP.visible(y, 2 * HALF_W, CAM, ppu, cx, cy, W, H, FAR, ppu / UNIT)
        out = [(max(q[0], a[0]), min(q[1], a[1]), max(q[2], a[2]), min(q[3], a[3])) + q[4:] for q in out]; return [q for q in out if q[0] < q[1] and q[2] < q[3]]

    def on_float(self, fr, todo):
        """Reference and processor: into a float picture (H, W, 3)."""
        if not todo: return fr
        H, W = fr.shape[:2]; rt = np.zeros((H, W, 4), np.float32); rt[..., 3] = 1.0
        if not EVP.blend(rt, todo, 1):
            for q in todo:
                p, a = EVP.sample(q, q[0], q[1]); R = rt[q[0]:q[1], q[2]:q[3]]; p = np.dstack([p, a])
                if q[9]: R += p * a[..., None]; np.minimum(R, 1.0, out=R)
                else: R += (p - R) * a[..., None]
        return np.clip(cv2.add(np.asarray(fr, np.float32), rt[..., :3]) if self.ui else fr * rt[..., 3:] + rt[..., :3], 0.0, 1.0)

    def draw(self, comp, t, seed, ppu, cx, cy):
        """On the picture of a compositor (graphics card or processor)."""
        todo = self.todo(t, seed, ppu, cx, cy, comp.W, comp.H)
        if not todo: return
        if hasattr(comp, 'quads'): comp.quads(todo, 1 if self.ui else 2)
        else: comp.begin_f(np.ascontiguousarray(self.on_float(comp.read_f(), todo), np.float32))
