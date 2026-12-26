"""Unity particle systems (Shuriken) of the game: simulation and corner points of the particles, for the event pictures (event_prefab) and the battle cards (komageki).

All values come from the prefab, material and texture files of the game. The rules come from the engine of the game (lib/arm64-v8a/libunity.so, 2022.3.62f2); addresses are places in that file.
READ:
  - Order of one step: age, removal (0xb904b0), then 0xb994b4: gravity, rotation (0xb5b478), velocity, noise (0xcedc5c), limit velocity (0xb51884), then position += (velocity + moved velocity) * dt (0xb90304).
  - Limit velocity: v = velocity + moved velocity, s = |v|; above the limit m: s += (m - s) * (1 - (1 - dampen) ^ (30 dt)); after that drag: s = max(0, s - dt * drag * area * v^2), area = pi (size / 2)^2 if
    multiplyDragByParticleSize (else 1), v^2 if multiplyDragByParticleVelocity (else 1). New velocity = direction * s - moved velocity.
  - Rotation over lifetime "between two constants": ONE random number per particle for all three axes (the salt does not depend on the axis). Start rotation: one random number per axis (0xb66774).
  - Orbital velocity 0xd437c8 (the real code was run in an emulator, deviation 5e-5): moved velocity += (Rz(orbital * dt) * position - position) / dt, counterclockwise around +z (Y in the same way around +y), before noise and limit velocity.
  - Velocity over lifetime between two constants or curves (0xd3e354, start value + 0xe0fbd834): one generator per particle gives three numbers one after the other, one for each axis (23.12.).
  - Emission: rate 0xb43aec/0xb437d0: an accumulator that starts at 0 grows by rate * dt, whole parts are emitted. Bursts 0xb439bc: inside [time before, time after), age and time of birth exact. Without loop (0xb9a948, 0xb9ac2c)
    the step in which the time reaches the duration emits nothing any more. Prewarm only when the system starts, looping, without particles (0xb8c714).
  - Shapes 0xcf894c: sphere (0xcfc0d0) radius * cbrt(1 - u + u (1 - thickness)^3), direction uniform on the sphere; box 0xcf974c; cone 0xcff1ac; circle 0xd0298c; without shape: origin, direction +z.
  - Corner points: jobs 0xda0e70 (rotation around one axis), 0xd9e3d0 (three axes), 0xd9994c/0xd8eb08 (stretched). The real code was run in an emulator with test particles and compared (deviation below 1e-4 of the size; stretched
    0.5 % of the length, the engine uses an approximate square root there). Texture: corners (left, top) (right, top) (right, bottom) (left, bottom) = (0,1) (1,1) (1,0) (0,0).
  - m_MinParticleSize/m_MaxParticleSize: share of the width of the view (0xb7f9e0); the longer side counts, both sides change by the same factor.
  - Drawing order: sorting layer, sorting order, then the depth of the centre of the bounds, far to near (see particles_shuriken).
Random numbers: autoRandomSeed = the game rolls anew each time; here a fixed start value per scene and time.
Anything that is not listed stops with NichtUmgesetzt: no clip is created."""
import math
import cv2
import numpy as np
from particles_lines import NichtUmgesetzt, _grad
from particles_shuriken import DT, GRAV, noise_velocity, _hermite, _rot_euler, _rot_quat, _unit_sphere

MODULES = {'InitialModule', 'ShapeModule', 'EmissionModule', 'ColorModule', 'VelocityModule', 'NoiseModule', 'SizeModule', 'RotationModule', 'ClampVelocityModule', 'UVModule'}


def _curve(c, what):
    """MinMaxCurve -> f(x, r): x = share of the lifetime, r = random number of the particle."""
    s = c['minMaxState']; k = float(c['scalar'])
    if s == 0: return lambda x, r: np.full(np.shape(x), k)
    if s == 3: lo = float(c['minScalar']); return lambda x, r: lo + (k - lo) * r
    def one(cv):
        ks = cv['m_Curve']
        if len(ks) < 2: raise NichtUmgesetzt('%s: curve without keys' % what)
        return _hermite(ks)
    if s == 1: h = one(c['maxCurve']); return lambda x, r: h(x) * k
    if s == 2: h, g = one(c['maxCurve']), one(c['minCurve']); return lambda x, r: (g(x) + (h(x) - g(x)) * r) * k
    raise NichtUmgesetzt('%s: curve mode %s' % (what, s))


def _zero(c): return c['minMaxState'] == 0 and float(c['scalar']) == 0.0 or c['minMaxState'] == 3 and float(c['scalar']) == 0.0 == float(c['minScalar'])


def _colour(g, what):
    """MinMaxGradient -> f(x, r) -> rgba (n, 4)."""
    s = g['minMaxState']; rgba = lambda c: np.array([c[k] for k in 'rgba'], float)
    if s == 0: a = rgba(g['maxColor']); return lambda x, r: np.tile(a, (len(x), 1))
    if s == 2: a, b = rgba(g['minColor']), rgba(g['maxColor']); return lambda x, r: a + (b - a) * r[:, None]
    def one(q):
        if q['m_Mode'] != 0: raise NichtUmgesetzt('%s: gradient mode' % what)
        f = _grad(q); return lambda x: (lambda c, a: np.concatenate([np.reshape(c, (-1, 3)), np.reshape(a, (-1, 1))], 1))(*f(x))
    if s == 1: f = one(g['maxGradient']); return lambda x, r: f(x)
    if s == 3: f, h = one(g['maxGradient']), one(g['minGradient']); return lambda x, r: h(x) + (f(x) - h(x)) * r[:, None]
    raise NichtUmgesetzt('%s: gradient mode %s' % (what, s))


def corners(size, rot, three):
    """Corner points of a billboard around its centre in the axes of its alignment (x right, y up): (n, 4, 3); size (n, 2), rot (n, 3) in radians, positive z = clockwise."""
    n = len(size); b = np.zeros((n, 4, 3)); w, h = size[:, 0] / 2, size[:, 1] / 2
    b[:, :, 0] = np.stack([-w, w, w, -w], 1); b[:, :, 1] = np.stack([h, h, -h, -h], 1)
    c, s = np.cos(rot[:, 2])[:, None], np.sin(rot[:, 2])[:, None]; x, y = b[:, :, 0] * c + b[:, :, 1] * s, -b[:, :, 0] * s + b[:, :, 1] * c; z = np.zeros_like(x)
    if three:
        c, s = np.cos(rot[:, 0])[:, None], np.sin(rot[:, 0])[:, None]; y, z = y * c - z * s, y * s + z * c
        c, s = np.cos(rot[:, 1])[:, None], np.sin(rot[:, 1])[:, None]; x, z = x * c + z * s, -x * s + z * c
    return np.stack([x, y, z], 2)


def stretched(p, v, size, width, len_scale, vel_scale, pivot_y=0.0):
    """Corner points of stretched particles in camera space (the view goes along -z): (n, 4, 3)."""
    sp = np.linalg.norm(v, axis=1); e = v / np.maximum(sp, 1e-12)[:, None]; h = p + e * (2.0 * pivot_y * size)[:, None]; t = h - e * (len_scale * size + sp * vel_scale)[:, None]
    nx = h[:, 2] * t[:, 1] - h[:, 1] * t[:, 2]; ny = h[:, 0] * t[:, 2] - h[:, 2] * t[:, 0]; ln = np.hypot(nx, ny); k = np.where(ln > 1e-9, width / 2 / np.maximum(ln, 1e-12), 0.0)
    s = np.stack([nx * k, ny * k, np.zeros(len(k))], 1); return np.stack([h + s, t + s, t - s, h - s], 1)


class System:
    """One particle system. R, T, S = rotation, place and scale of its object in the space of the effect (S = the scale that its scaling mode uses)."""

    def __init__(self, d, r, R, T, S, name, idx):
        self.name = name; self.idx = idx; no = lambda why: NichtUmgesetzt('%s: %s' % (name, why))
        bad = [k for k, v in d.items() if k.endswith('Module') and isinstance(v, dict) and v.get('enabled') and k not in MODULES]
        if bad: raise no('module %s' % bad)
        I, H, E = d['InitialModule'], d['ShapeModule'], d['EmissionModule']
        if d['moveWithTransform'] not in (0, 1) or d['simulationSpeed'] != 1.0 or d['useUnscaledTime'] or not d['autoRandomSeed'] or d['ringBufferMode'] != 0 or not d['playOnAwake']: raise no('playing mode')
        if d['startDelay']['minMaxState'] != 0 or d['startDelay']['scalar'] != 0.0: raise no('start delay')
        self.world = d['moveWithTransform'] == 1; self.R, self.T, self.S = R, T, np.asarray(S, float); self.length = float(d['lengthInSec']); self.prewarm = bool(d['prewarm']); self.loop0 = bool(d['looping']); self.culling = int(d['cullingMode']); self.maxn = int(I['maxNumParticles'])
        if any(I['customEmitterVelocity'][k] != 0.0 for k in 'xyz') or I['gravitySource'] != 0: raise no('emitter velocity/gravity source')
        cv = lambda k: _curve(I[k], k)
        self.life, self.speed, self.size3, self.rot3, self.grav = cv('startLifetime'), cv('startSpeed'), bool(I['size3D']), bool(I['rotation3D']), cv('gravityModifier'); self.maxlife = float(I['startLifetime']['scalar']) if I['startLifetime']['minMaxState'] == 0 else max(float(I['startLifetime']['scalar']), float(I['startLifetime']['minScalar']))
        if I['startLifetime']['minMaxState'] not in (0, 3): raise no('lifetime curve')
        self.sz = [cv(k) for k in (('startSize', 'startSizeY') if self.size3 else ('startSize',))]; self.ro = [cv(k) for k in (('startRotationX', 'startRotationY', 'startRotation') if self.rot3 else ('startRotation',))]
        if I['randomizeRotationDirection'] != 0.0: raise no('random direction of rotation')
        self.col0 = _colour(I['startColor'], 'startColor'); self.colm = _colour(d['ColorModule']['gradient'], 'ColorModule') if d['ColorModule']['enabled'] else None
        # emission
        if not E['enabled'] or E['rateOverDistance']['scalar'] != 0.0 or E['rateOverTime']['minMaxState'] != 0: raise no('emission')
        self.rate = float(E['rateOverTime']['scalar']); self.bursts = []
        for b in E['m_Bursts'][:int(E['m_BurstCount'])]:
            if b['cycleCount'] != 1 or b['probability'] != 1.0 or b['countCurve']['minMaxState'] != 0: raise no('burst')
            if int(b['countCurve']['scalar']): self.bursts.append((float(b['time']), int(b['countCurve']['scalar'])))
        # shape
        self.shape = None
        if H['enabled']:
            if H['type'] not in (0, 4, 5, 10, 12): raise no('shape %s' % H['type'])
            if H['alignToDirection'] or H['m_Texture']['m_PathID'] or H['placementMode'] or H['arc']['value'] != 360.0 or H['arc']['mode'] or H['radius']['mode'] or H['sphericalDirectionAmount'] or H['type'] != 4 and (H['randomDirectionAmount'] or H['randomPositionAmount']): raise no('shape setting')
            self.angle = math.radians(float(H['angle'])); self.rdir, self.rpos = float(H['randomDirectionAmount']), float(H['randomPositionAmount'])
            self.shape = H['type']; self.radius = float(H['radius']['value']); self.thick = float(H['radiusThickness']); q = lambda k: np.array([H[k][a] for a in 'xyz'], float)
            self.M1 = _rot_euler(*q('m_Rotation')) @ np.diag(q('m_Scale')); self.T1 = q('m_Position')
        # modules
        V = d['VelocityModule']; self.vel = None; self.orb = self.orby = 0.0; self.velrand = False
        if V['enabled']:
            if any(not _zero(V[k]) for k in ('orbitalX', 'orbitalOffsetX', 'orbitalOffsetY', 'radial')) or V['orbitalZ']['minMaxState'] != 0 or V['orbitalY']['minMaxState'] != 0 or V['orbitalY']['scalar'] and (self.world or V['orbitalZ']['scalar'] or not _zero(V['orbitalOffsetZ'])) or self.world and not _zero(V['orbitalZ']) or V['speedModifier']['minMaxState'] != 0 or V['speedModifier']['scalar'] != 1.0 or V['inWorldSpace'] or self.world and any(not _zero(V[k]) for k in 'xyz') and np.abs(np.asarray(S, float) - 1.0).max() > 1e-6: raise no('velocity setting')
            self.velrand = any(V[k]['minMaxState'] in (2, 3) for k in 'xyz')
            self.orb = float(V['orbitalZ']['scalar']); self.orby = float(V['orbitalY']['scalar'])
            if any(not _zero(V[k]) for k in 'xyz'): self.vel = [_curve(V[k], 'Velocity') for k in 'xyz']
        Z = d['SizeModule']; self.szm = None
        if Z['enabled']:
            if Z['separateAxes']: raise no('size per axis')
            self.szm = _curve(Z['curve'], 'Size')
        O = d['RotationModule']; self.rom = None
        if O['enabled']:
            if O['separateAxes'] and not self.rot3: raise no('rotation per axis')
            self.rom = [_curve(O[k], 'Rotation') for k in ('x', 'y', 'curve')] if O['separateAxes'] else [None, None, _curve(O['curve'], 'Rotation')]
        N = d['NoiseModule']; self.noise = None
        if N['enabled']:
            const = lambda k: float(N[k]['scalar']) if N[k]['minMaxState'] == 0 else None
            if N['separateAxes'] or N['remapEnabled'] or N['quality'] != 2 or const('rotationAmount') != 0.0 or const('sizeAmount') != 0.0 or None in (const('strength'), const('scrollSpeed')) or N['positionAmount']['minMaxState'] not in (0, 1): raise no('noise setting')
            self.noise = (float(N['frequency']), const('strength'), bool(N['damping']), const('positionAmount') if N['positionAmount']['minMaxState'] == 0 else _curve(N['positionAmount'], 'Noise'), int(N['octaves']), float(N['octaveMultiplier']), float(N['octaveScale'])); self.scroll = const('scrollSpeed')
        C = d['ClampVelocityModule']; self.clamp = None
        if C['enabled']:
            if C['separateAxis'] or C['inWorldSpace'] or C['drag']['minMaxState'] != 0 or C['magnitude']['minMaxState'] not in (0, 1): raise no('limit velocity setting')
            self.clamp = (_curve(C['magnitude'], 'Limit'), float(C['dampen']), float(C['drag']['scalar']), bool(C['multiplyDragByParticleSize']), bool(C['multiplyDragByParticleVelocity']))
        U = d['UVModule']; self.rows = 1
        if U['enabled']:      # texture sheet: one column, a random row per particle
            if U['mode'] != 0 or U['animationType'] != 1 or U['rowMode'] != 1 or U['tilesX'] != 1 or U['flipU'] or U['flipV']: raise no('texture sheet')
            self.rows = int(U['tilesY'])
        # renderer
        if r['m_RenderMode'] not in (0, 1) or r['m_SortMode'] != 0 or r['m_CameraVelocityScale'] != 0.0 or any(r['m_Flip'][k] for k in 'xyz') or any(r['m_Pivot'][k] for k in ('xyz' if r['m_RenderMode'] == 0 else 'xz')) or r['m_SortingFudge'] or r['m_SortingLayer'] or r['m_FreeformStretching'] or r['m_UseCustomVertexStreams'] or r['m_MaskInteraction']:
            raise no('renderer setting')
        self.pivot = float(r['m_Pivot']['y'])      # stretched particles, see particles_lines.stretched
        if r['m_RenderMode'] == 0 and r['m_RenderAlignment'] not in (0, 2) or r['m_RenderMode'] == 1 and (self.rot3 or self.size3): raise no('alignment')
        self.mode = r['m_RenderMode']; self.align = r['m_RenderAlignment']; self.order = int(r['m_SortingOrder']); self.lim = (float(r['m_MinParticleSize']), float(r['m_MaxParticleSize'])); self.ls = float(r['m_LengthScale']); self.vs = float(r['m_VelocityScale'])
        self.centre = None if self.world or self.noise else self._centre(d); self.unsure_order = self.centre is False

    def _centre(self, d):
        """Centre of the bounds in the space of the system if the engine takes the analytic bounds, None = from the particles, False = not known.
        0xb93540: systems in world space or with noise never have analytic bounds. Otherwise 0xb923f8: box of the shape (0xd07034), extended by (lowest and highest start speed) x longest lifetime along the box of the directions;
        the size of the particles adds the same on both sides. Only read for constant or random start values without modules that move the particles."""
        I = d['InitialModule']; H = d['ShapeModule']
        if self.vel or self.orb or self.orby or self.clamp or not _zero(I['gravityModifier']) or I['startSpeed']['minMaxState'] not in (0, 3) or d['ringBufferMode']: return False
        k = I['startSpeed']; v = [float(k['scalar'])] + ([float(k['minScalar'])] if k['minMaxState'] == 3 else []); lo, hi = (min(v + [0.0]) if len(v) == 1 else min(v)) * self.maxlife, (max(v + [0.0]) if len(v) == 1 else max(v)) * self.maxlife
        def turn(M, a, b): c, e = (a + b) / 2, (b - a) / 2; return M @ c, np.abs(M) @ e
        if self.shape is None: z = [min(lo, hi, 0.0), max(lo, hi, 0.0)]; return np.array([0.0, 0.0, sum(z) / 2])
        r = self.radius; b = {4: ([-r, -r, 0], [r, r, 0]), 5: ([-.5] * 3, [.5] * 3), 10: ([-r, -r, -.1], [r, r, .1]), 12: ([-r, -.1, -.1], [r, .1, .1])}.get(self.shape); R = _rot_euler(*[float(H['m_Rotation'][a]) for a in 'xyz'])
        a = math.sin(self.angle); g = {4: ([-a, -a, 0], [a, a, 1]), 5: ([0, 0, 0], [0, 0, 1]), 10: ([-1] * 3, [1] * 3), 12: ([-1, -1, 0], [1, 1, 0])}.get(self.shape)
        if b is None or self.shape == 4 and self.rdir or self.shape == 12 and (lo or hi): return False
        c, e = turn(self.M1, *(np.array(q, float) for q in b)); c = c + self.T1; m, x = turn(R, *(np.array(q, float) for q in g)); A, B = c - e, c + e; D0, D1 = m - x, m + x
        A, B = np.minimum(np.minimum(A, A + D0 * hi), np.minimum(D0 * lo, D1 * lo)), np.maximum(np.maximum(B, B + D1 * hi), np.maximum(D0 * lo, D1 * lo))
        return (A + B) / 2

    def is_white(self):
        x = np.linspace(0, 1, 101); return all(np.abs(f(x, np.full(101, r))[:, :3] - 1).max() < 1e-6 for f in (self.col0, self.colm) if f for r in (0.0, 1.0))

    # ---- simulation ----
    def reset(self, seed, first=0, loop=None):
        """Start at step `first` (0 = the effect begins, with its prewarm). loop: the setting at the start (None = as in the prefab)."""
        self.loop = self.loop0 if loop is None else loop; kept = self.__dict__.setdefault('_starts', {}); key = (seed, self.loop) if first == 0 and self.prewarm and self.loop else None
        if key in kept: self._state(kept[key]); return      # hundreds of steps: calculated once (in advance, or with the sample picture before the scene) and not again in the picture in which the effect begins
        self.on = None; self.acc = 0.0
        self.seed = seed; self.rvec = np.random.RandomState((seed * 7919 + self.idx * 104729 + 17) & 0x7fffffff).random_sample(3); self.n = 0; self.pre = int(round(self.maxlife / DT)) if self.prewarm and self.loop else 0; self.steps = first - (0 if first else self.pre)
        self.scr = (self.steps + self.pre) * DT * self.scroll if self.noise else 0.0; z = lambda *s: np.zeros((0,) + s); self.a = dict(p=z(3), v=z(3), anim=z(3), age=z(), life=z(), size=z(2), rot=z(3), col=z(4), g=z(), r=z(8 if self.velrand else 5), row=z())
        while self.steps < 0: self.step()
        if key is not None:
            while len(kept) >= 8: kept.pop(next(iter(kept)))
            kept[key] = self._state()

    STATE = ('loop', 'on', 'acc', 'seed', 'rvec', 'n', 'pre', 'steps', 'scr')
    def _state(self, s=None):
        """Copy of the present state, or (s = such a copy) back to it."""
        if s is None: return {k: getattr(self, k) for k in self.STATE}, {k: v.copy() for k, v in self.a.items()}
        self.__dict__.update(s[0]); self.a = {k: v.copy() for k, v in s[1].items()}

    def _emit(self, k, ages, end):
        rs = np.random.RandomState((self.seed * 7919 + self.idx * 104729 + (self.steps + self.pre) * 15485863) & 0x7fffffff); u = rs.random_sample      # own start value per step: a jump in time shows the same particles
        life = self.life(np.zeros(k), u(k)); size = np.stack([f(np.zeros(k), u(k)) for f in self.sz], 1); size = np.repeat(size, 2, 1) if size.shape[1] == 1 else size
        rot = np.stack([f(np.zeros(k), u(k)) for f in self.ro], 1); rot = np.concatenate([np.zeros((k, 2)), rot], 1) if rot.shape[1] == 1 else rot
        col = self.col0((end - ages) / self.length % 1.0, u(k)); sp = self.speed(np.zeros(k), u(k)); g = self.grav(np.zeros(k), u(k))
        pos = np.zeros((k, 3)); dr = np.tile([0.0, 0.0, 1.0], (k, 1))
        if self.shape == 0: dr = _unit_sphere(rs, k); w = u(k); pos = dr * (self.radius * np.cbrt(1 - w + w * (1 - self.thick) ** 3))[:, None]
        elif self.shape == 4:      # cone 0xcff1ac (see particles_shuriken): direction towards a second random point of the disc by randomDirectionAmount; afterwards 0xd04a70: random share of the place, before the matrix of the shape
            disc = lambda: (lambda ph, q: np.stack([q * np.cos(ph), q * np.sin(ph)], 1))(2 * np.pi * u(k), (lambda w: np.sqrt(1 - w + max(1 - self.thick, 0.001) * w))(u(k)))
            xy = disc(); to = xy + (disc() - xy) * self.rdir if self.rdir else xy; pos = np.concatenate([self.radius * xy, np.zeros((k, 1))], 1); dr = np.concatenate([math.sin(self.angle) * to, np.full((k, 1), math.cos(self.angle))], 1)
            if self.rpos: pos = pos + _unit_sphere(rs, k) * self.rpos
        elif self.shape == 5: pos = u((k, 3)) - 0.5
        elif self.shape == 12: dr = np.tile([0.0, 1.0, 0.0], (k, 1)); pos = np.zeros((k, 3)); pos[:, 0] = (2 * u(k) - 1) * self.radius      # edge 0xd03d78
        elif self.shape == 10: ph = 2 * np.pi * u(k); w = u(k); dr = np.stack([np.cos(ph), np.sin(ph), np.zeros(k)], 1); pos = dr * (self.radius * np.sqrt(1 - w + w * (1 - self.thick) ** 2))[:, None]
        if self.shape is not None:
            dr = dr @ self.M1.T; dr /= np.maximum(np.linalg.norm(dr, axis=1, keepdims=True), 1e-12); pos = pos @ self.M1.T + self.T1
        if self.world: pos = (pos * self.S) @ self.R.T + self.T; dr = (dr * self.S) @ self.R.T; dr /= np.maximum(np.linalg.norm(dr, axis=1, keepdims=True), 1e-12)
        v = dr * sp[:, None]; new = dict(p=pos + v * ages[:, None], v=v, anim=np.zeros((k, 3)), age=ages, life=life, size=size, rot=rot, col=col, g=g, r=u((k, 5)), row=np.floor(u(k) * self.rows))
        if self.velrand: new['r'] = np.concatenate([new['r'], u((k, 3))], 1)      # last, so that all other random numbers stay as they are
        for q, x in new.items(): self.a[q] = np.concatenate([self.a[q], x])
        self.n += k

    def step(self):
        a = self.a
        if self.n:
            a['age'] += DT; ok = a['age'] < a['life']
            if not ok.all():
                for q in a: a[q] = a[q][ok]
                self.n = int(ok.sum())
        if self.n:
            x = a['age'] / a['life']; r = a['r']; grav = np.array([0.0, GRAV, 0.0]); a['v'] += (grav if self.world else self.R.T @ grav)[None] * (a['g'] * DT)[:, None]; an = np.zeros((self.n, 3))
            if self.rom:
                for k in range(3):
                    if self.rom[k]: a['rot'][:, k] += self.rom[k](x, r[:, 0]) * DT
            if self.vel:
                q = np.stack([f(x, r[:, 5 + j] if self.velrand else r[:, 1]) for j, f in enumerate(self.vel)], 1); an += q @ self.R.T if self.world else q      # own axes of the object, turned into the world (0xd3f5fc)
            if self.orb: c, s = math.cos(self.orb * DT) - 1.0, math.sin(self.orb * DT); q = a['p']; an[:, 0] += (c * q[:, 0] - s * q[:, 1]) / DT; an[:, 1] += (s * q[:, 0] + c * q[:, 1]) / DT
            if self.orby: c, s = math.cos(self.orby * DT) - 1.0, math.sin(self.orby * DT); q = a['p']; an[:, 0] += (c * q[:, 0] + s * q[:, 2]) / DT; an[:, 2] += (c * q[:, 2] - s * q[:, 0]) / DT
            if self.noise: f, s, dmp, pa, oc, om, os_ = self.noise; an += noise_velocity(a['p'], self.rvec, self.scr, f, s, dmp, pa(x, None)[:, None] if callable(pa) else pa, oc, om, os_)
            if self.clamp:
                lim, dampen, drag, bysize, byvel = self.clamp; m = lim(x, None); v = a['v'] + an; s = np.linalg.norm(v, axis=1); e = v / np.maximum(s, 1e-12)[:, None]
                if dampen > 0: s = np.where(s > m, s + (m - s) * (1 - (1 - dampen) ** (30 * DT)), s)
                if drag: c = np.pi * (self.sizes().max(1) / 2) ** 2 if bysize else 1.0; s = np.maximum(0.0, s - DT * drag * c * (s * s if byvel else 1.0))
                a['v'] = e * s[:, None] - an
            a['anim'] = an; a['p'] += (a['v'] + an) * DT
        if self.noise: self.scr += DT * self.scroll
        t0 = (self.steps + self.pre - (self.on or 0)) * DT; self.steps += 1; t1 = t0 + DT; ages = []
        if not self.loop and t1 >= self.length - 1e-6: return      # the end is reached: nothing more is emitted
        n0, n1 = int(math.floor(self.acc + self.rate * t0 + 1e-6)), int(math.floor(self.acc + self.rate * t1 + 1e-6)); ages += [t1 - (k - self.acc) / self.rate for k in range(n0 + 1, n1 + 1)]
        for tb, cnt in self.bursts:
            c = math.ceil((t0 - tb) / self.length - 1e-6) if self.loop else 0; tt = max(c, 0) * self.length + tb
            if t0 - 1e-7 <= tt < t1 - 1e-7: ages += [t1 - tt] * cnt
        k = min(len(ages), self.maxn - self.n)
        if k > 0: self._emit(k, np.maximum(np.array(ages[:k], float), 0.0), t1)

    def clock(self): return (self.steps + self.pre - (self.on or 0)) * DT

    def play(self, loop):
        """The game sets the loop setting and calls Play on the running system (0xb8c714): only a system whose time is over starts anew; particles that still live stay."""
        if not self.loop and self.clock() >= self.length - 1e-6:
            if self.prewarm and loop and not self.n: self.reset(self.seed + 1, 0, True); return      # a complete new start with prewarm
            n = int(math.ceil(self.length / DT - 1e-4)) - 1; self.acc = (self.acc + self.rate * n * DT) % 1.0 if self.n else 0.0; self.on = self.steps + self.pre
        elif self.loop and not loop: self.on = (self.on or 0) + int(self.clock() / self.length + 1e-6) * int(round(self.length / DT)); self.acc = 0.0 if abs(self.rate * self.length % 1.0) < 1e-6 else self._no_acc()
        elif not self.loop and loop: raise NichtUmgesetzt('%s: loop switched on while running' % self.name)
        self.loop = loop

    def _no_acc(self): raise NichtUmgesetzt('%s: rate and duration do not match' % self.name)

    def at(self, t, seed):
        want = int(round(t / DT)) + 1; back = int(2 * self.maxlife / DT) + 2      # the first picture shows the state after the first step
        if getattr(self, 'seed', None) != seed or want < self.steps or want - self.steps > back + 60: self.reset(seed, max(0, want - back))      # long jump: older particles are gone anyway
        while self.steps < want: self.step()

    def sizes(self):
        s = self.a['size']; return s if self.szm is None else s * self.szm(self.a['age'] / self.a['life'], self.a['r'][:, 2])[:, None]

    # ---- drawing ----
    def place(self, p): return p if self.world else (p * self.S) @ self.R.T + self.T

    def depth(self):
        if self.centre is not None and self.centre is not False: return float(self.place(self.centre[None])[0, 2])
        if not self.n: return float(self.T[2])
        a = self.a; p = a['p']
        if self.mode == 1: v = a['v'] + a['anim']; ln = np.linalg.norm(v, axis=1); p = np.concatenate([p, p - v * (self.vs + np.where(ln > 1e-9, self.ls * a['size'][:, 0] / np.maximum(ln, 1e-12), 0.0))[:, None]])
        return float(self.place(((p.min(0) + p.max(0)) / 2)[None])[0, 2])

    def quads(self, view_width, cam):
        """Corners (n, 4, 3) in the space of the effect (top left, top right, bottom right, bottom left of the texture), colour (n, 4), row of the texture sheet. cam = place of the camera (it looks along +z)."""
        a = self.a; x = a['age'] / a['life']; s = self.sizes(); lo, hi = (v * view_width / max(self.S[0], 1e-5) for v in self.lim); m = np.maximum(np.maximum(s[:, 0], s[:, 1]), 1e-6); f = np.minimum(np.maximum(m, lo), hi) / m
        col = a['col'] * (self.colm(x, a['r'][:, 3]) if self.colm else 1.0); p = self.place(a['p'])
        if self.mode == 0:
            c = corners(s * f[:, None], a['rot'], self.rot3) * np.array([self.S[0], self.S[1], 1.0])
            if self.align == 2: c = c @ self.R.T
            return p[:, None] + c, col, a['row']
        v = a['v'] + a['anim']; v = v if self.world else (v * self.S) @ self.R.T; fl = np.array([1.0, 1.0, -1.0])
        return stretched((p - cam) * fl, v * fl, s[:, 0] * self.S[0], s[:, 0] * f * self.S[0], self.ls, self.vs, self.pivot) * fl + cam, col, a['row']
