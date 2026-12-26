"""Weather over a battle card (rain, mist, snow, sandstorm ...): battle/map/effect/<name>/<name>.prefab, chosen by the weather of the battle (battle_map.of_script).

Evidence (libil2cpp, data.unity3d, prefabs):
- UiRoot.SetMapEffect 0x24f7b1c loads the prefab under BattleScene/MapEffect; when it is loaded (0x24f8400): SetActive(true), the child 'RainMask' is switched off, an outermost RectTransform gets sizeDelta = size of the screen in points.
- BattleScene.unity: canvas '2d/Canvas' (CanvasScaler 1280 x 720, Expand), drawn by UICamera (orthographic, size 440, depth 0, clears only the depth) over SimulationMapCamera (depth -1): above map, characters and battle effects;
  AdvCanvas (figures, text box) lies above it. MapEffect: whole canvas + 400 units each way. Distance camera - canvas 100, near 0.3, far 2100.
- Particle systems (scaling mode Local): only the scale of their own object counts for sizes and paths, the place of the object is scaled with the canvas (880 / height of the canvas units per canvas unit). Rules: particles_unity.py;
  gravity without scale (matrix 0xb8d1c0, use 0xb67720). They are prewarmed, so the weather is already there when the card begins.
- Animator of the sandstorm and the thunderstorm: the clip only moves the colour of the Image 'Flash' (switched off in the sandstorm).
A prefab with anything else is refused: no clip is created."""
import zlib
from pathlib import Path
import cv2
import numpy as np
import event_particles as EVP
import event_prefab as EP
from ui_shader import NichtUmgesetzt, PrefabEffekt

CAM_H = 880.0; CAM = np.array([0.0, 0.0, -100.0]); FAR = 2100.0


def _errors():
    import particles_lines, ui_shader
    return (NichtUmgesetzt, EP.NichtUmgesetzt, particles_lines.NichtUmgesetzt, ui_shader.NichtUmgesetzt)


def _material(res, env, ext, ptr, what):
    """As event_particles.material, also for the standard particle shader (Particles/Standard Unlit, alpha blending: texture x colour)."""
    objs = {o.path_id: o for o in env.objects}
    if ptr['m_FileID'] == 0 and ptr['m_PathID'] in objs:
        m = objs[ptr['m_PathID']].read_typetree(); s = m['m_Shader']
        if s['m_FileID'] == 0 and s['m_PathID'] in objs and objs[s['m_PathID']].read_typetree()['m_ParsedForm']['m_Name'] == 'Particles/Standard Unlit':
            import particles_shuriken as PSH
            q = PSH._material(env, objs, [], ptr, res, None, what, ext)
            if tuple(q['color']) != (1.0, 1.0, 1.0) or q['alpha'] != 1.0: raise NichtUmgesetzt('%s: colour of the material' % what)
            t = dict(m['m_SavedProperties']['m_TexEnvs'])['_MainTex']['m_Texture']; return dict(tex=EVP.mips(objs[t['m_PathID']].read(), what), add=False, cull=0, white=False)      # billboards face the camera: culling removes nothing
    return EVP.material(res, env, ext, ptr, what)


class Weather:
    def __init__(self, res, name, stem, W, H):
        """W, H = size of the picture (= the screen of the game)."""
        self.name = name; self.W, self.H = W, H; self.k = k = min(W / 1280.0, H / 720.0); self.seed = zlib.crc32(('%s|%s' % (stem, name)).encode()) & 0x7fffffff; self.pf = self.flash = self.under = self._sheet = None; self.sys = []
        rel = 'battle/map/effect/%s/%s.prefab' % (name, name); env = EP._load(res, rel); kinds = {o.type.name for o in env.objects}; ext = [x.path for x in next(iter(env.assets)).externals]; self.c = CAM_H / (H / k)
        path = Path(res) / rel; root = (W / k + 400.0, H / k + 400.0)
        if 'ParticleSystem' in kinds:
            n = len(self._images(env)) if 'MonoBehaviour' in kinds else 0; what = dict(other=('CanvasRenderer', 'Animator'))
            if n:      # pictures above the particles
                import weather_volcano as V
                if name != 'ae_nxn_volcano_all': raise NichtUmgesetzt('%s: pictures together with particles' % name)
                self.under = V.Pictures(res, env, ext, root, k, W, H); what = dict(other=('CanvasRenderer', 'Animator', 'MonoBehaviour'), layer=V.LAYER)
            self.sys = EVP.systems(env, lambda p, w: _material(res, env, ext, p, w), name, (self.c,) * 3, **what)
            if 'Animator' in kinds and not n: self._clip(res, env, ext)
        elif 'Animator' in kinds: self._storm(res, env, ext, path, root, (W, H))
        else: self.pf = PrefabEffekt(path, root, (W, H), ('RainMask',))

    @staticmethod
    def _images(env):
        """Visible Images of a prefab (object switched on)."""
        O = {o.path_id: o for o in env.objects}; out = []
        for o in env.objects:
            if o.type.name == 'MonoBehaviour':
                m = o.read_typetree()
                if 'm_Sprite' in m and m['m_Enabled'] and O[m['m_GameObject']['m_PathID']].read_typetree()['m_IsActive']: out.append(m)
        return out

    def _clip(self, res, env, ext):
        """The clip of the Animators; it may only move the colour of 'Flash'."""
        clips = []
        for o in env.objects:
            if o.type.name != 'Animator': continue
            a = o.read_typetree(); p = a['m_Controller']
            if not p['m_FileID'] or a['m_ApplyRootMotion'] or a['m_CullingMode'] or a['m_UpdateMode']: raise NichtUmgesetzt('%s: setting of the Animator' % self.name)
            m = EP._one_clip(EP._load(res, EP.bundle_of(res, ext[p['m_FileID'] - 1])))
            if {b['path'] for b in m['m_ClipBindingConstant']['genericBindings']} != {zlib.crc32(b'Flash')}: raise NichtUmgesetzt('%s: the Animator moves other objects' % self.name)
            clips.append(m)
        return clips

    def _storm(self, res, env, ext, path, root, screen):
        """Picture 'Effect' (rain) and above it 'Flash': a texture stretched over everything, additive, its colour comes from the clip."""
        clips = self._clip(res, env, ext); self.pf = PrefabEffekt(path, root, screen, ('RainMask', 'Flash'), ('Animator', 'AdjustScale'))
        if abs(screen[0] * 720.0 / (screen[1] * 1280.0) - 1.0) > 0.005: raise NichtUmgesetzt('%s: screen that is not 16 : 9 (AdjustScale 0x28621f8)' % self.name)      # scale 1 at 16 : 9
        O = {o.path_id: o for o in env.objects}; f = [m for m in self._images(env) if O[m['m_GameObject']['m_PathID']].read_typetree()['m_Name'] == 'Flash']
        if len(clips) != 1 or len(f) != 1 or len(self._images(env)) != len(self.pf.imgs) + 1: raise NichtUmgesetzt('%s: structure of the prefab' % self.name)
        f = f[0]; g = O[f['m_GameObject']['m_PathID']].read_typetree(); r = next(O[c['component']['m_PathID']].read_typetree() for c in g['m_Component'] if O[c['component']['m_PathID']].type.name == 'RectTransform'); v = lambda k: (r[k]['x'], r[k]['y'])
        if (v('m_AnchorMin'), v('m_AnchorMax'), v('m_SizeDelta'), v('m_AnchoredPosition'), v('m_LocalScale')) != ((0, 0), (1, 1), (0, 0), (0, 0), (1, 1)) or f['m_Type'] != 1 or not f['m_FillCenter'] or f['m_PixelsPerUnitMultiplier'] != 1.0: raise NichtUmgesetzt('%s: place of the flash' % self.name)
        m = EVP.material(res, env, ext, f['m_Material'], self.name); p = f['m_Sprite']; se = EP._load(res, EP.bundle_of(res, ext[p['m_FileID'] - 1])); so = {o.path_id: o for o in se.objects}; q = so[p['m_PathID']].read_typetree(); t = q['m_RD']['texture']
        tex = so[t['m_PathID']].read(); tr = q['m_RD']['textureRect']
        if not m['add'] or t['m_FileID'] or (tr['x'], tr['y'], tr['width'], tr['height']) != (0.0, 0.0, float(tex.m_Width), float(tex.m_Height)) or tex.m_MipCount != 1 or q['m_PixelsToUnits'] != 100.0 or (q['m_Border']['y'], q['m_Border']['w']) != (0.0, 0.0): raise NichtUmgesetzt('%s: picture of the flash' % self.name)
        self.flash = (np.array(tex.image.convert('RGBA')).astype(np.float32) / 255.0, EP.Colour(clips[0], zlib.crc32(b'Flash')), [f['m_Color'][c] for c in 'rgba'], (root[0] + screen[0], root[1] + screen[1]), (q['m_Border']['x'], q['m_Border']['z']))

    def _flash(self, t):
        """What the flash adds to the picture (H, W, 3) or None."""
        tex, curve, base, (w, h), (bl, br) = self.flash; c = [b if a is None else a for a, b in zip(curve.at(t), base)]; c = [min(max(x, 0.0), 1.0) for x in c]
        if c[3] <= 0 or not any(c[:3]): return None
        if self._sheet is None: self._sheet = self._stretch(tex, w, h, bl, br)
        q = self._sheet; return np.minimum(q[..., :3] * np.float32(c[:3]), 1.0) * np.minimum(q[..., 3:] * np.float32(c[3]), 1.0)

    def _stretch(self, tex, w, h, bl, br):
        """The texture stretched over the screen (does not change with the time)."""
        th, tw = tex.shape[:2]; k = self.k; x = (np.arange(self.W) + 0.5 - self.W / 2.0) / k + w / 2.0; y = (np.arange(self.H) + 0.5 - self.H / 2.0) / k + h / 2.0      # sliced: the borders keep their width, the middle is stretched
        u = np.interp(x, [0.0, bl, w - br, w], [0.0, bl, tw - br, tw]) - 0.5; v = y / h * th - 0.5; mx, my = np.meshgrid(u.astype(np.float32), v.astype(np.float32))
        return cv2.remap(tex, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    def _todo(self, t):
        """Visible particles at time t."""
        for y in self.sys: y.at(t, self.seed)
        todo = EVP.Todo(); k = self.H / CAM_H
        for y in EVP.ordered(self.sys): todo += EVP.visible(y, CAM_H * self.W / self.H, CAM, k, self.W / 2.0, self.H / 2.0, self.W, self.H, FAR)
        return todo

    def particles(self, fr, t):
        """fr (H, W, 3) float RGB with the particles at time t."""
        todo = self._todo(t)
        if not todo: return fr
        out = cv2.cvtColor(fr, cv2.COLOR_RGB2RGBA)
        if not EVP.blend(out, todo, 1):
            for q in todo:
                p, a = EVP.sample(q, q[0], q[1]); R = out[q[0]:q[1], q[2]:q[3], :3]
                if q[9]: R += p * a[..., None]; np.minimum(R, 1.0, out=R)
                else: R += (p - R) * a[..., None]
        return cv2.cvtColor(out, cv2.COLOR_RGBA2RGB)

    def frame(self, fr, t):
        """Reference: on a float picture."""
        if self.pf: fr = np.array(fr, np.float32); self.pf.draw(t, fr, self.k); fr = np.clip(fr, 0.0, 1.0)
        if self.flash: q = self._flash(t); fr = fr if q is None else np.minimum(fr + q, 1.0)
        if self.sys: fr = self.particles(fr, t)
        return self.under.frame(fr, t) if self.under else fr

    def draw(self, comp, t):
        """On the picture of a compositor (graphics card or processor)."""
        if self.pf:
            if getattr(comp, 'soft', False): import shader_soft as S; S.draw_prefab(self.pf, t, comp, self.k)
            else: import ui_shader_gl as G; G.draw(self.pf, t, comp, self.k)
        q = self._flash(t) if self.flash else None
        gl = hasattr(comp, 'quads')
        if q is not None: comp.overlay_pm(cv2.cvtColor(q, cv2.COLOR_RGB2RGBA) * np.float32([1, 1, 1, 0])); comp.clamp01()      # added light: opacity 0
        if self.sys and gl: comp.quads(self._todo(t))
        elif self.sys: comp.begin_f(np.ascontiguousarray(self.particles(comp.read_f(), t), np.float32))
        if self.under: self.under.draw(comp, t)
