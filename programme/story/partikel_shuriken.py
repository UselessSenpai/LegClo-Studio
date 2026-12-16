"""Shuriken-Hintergrundeffekte (AdvEffectType.Kind 1): ae_sunaarashi_all (砂嵐), ae_yuki_all (雪), ae_fubuki_all (吹雪) - Unity-Partikelsysteme aus dem Prefab, selbst simuliert.

STATUS (14.12.): NAEHERUNG (Beleg PARTIKEL_SHURIKEN steht auf OFFEN, Gruende unten) - Szenen brechen ab, solange das so ist.
Alle Werte kommen aus Prefab/Material/Shader/Textur des Spiels (Dateien), die Rechenregeln aus der Unity-Laufzeit des Spiels (lib/arm64-v8a/libunity.so, 2022.3.62f2) oder - wo dort nicht gelesen - aus der Unity-Dokumentation/-Quelle.

BELEGT (libunity.so, mit Emulation des echten Codes gegengeprueft wo angegeben):
  - Rausch-Modul (Noise): Curl dreier verbesserter Perlin-Felder, Oktaven, Daempfung, Scroll, Staerke/Positionsanteil (Job 0xcf5ba8, Kern 0xcecf5c; Abweichung Modell/Emulation <= 2e-4), siehe noise_mod.py;
    Ergebnis ist eine Geschwindigkeit (Einheiten/s): Integration in Funktion 0xb90304: Position += (Geschwindigkeit + animierte Geschwindigkeit) * dt (Rauschen und Geschwindigkeits-Modul liegen in der animierten).
  - Form-Nachbearbeitung (0xd04a70): Richtung normalisieren; Richtung += (Zufallsrichtung - Richtung) * randomDirectionAmount; Richtung += (normalisiert(Position) - Richtung) * sphericalDirectionAmount;
    Position += Zufallseinheitsvektor * randomPositionAmount (Einheiten VOR der Formmatrix); danach Richtung = M*Richtung, Position = M*Position + m_Position mit M = R(m_Rotation) * S(m_Scale); Richtung normalisiert.
  - Vorlauf (Prewarm, Funktion 0xb93a78 beim Abspielen, 0xb8c88c): simuliert bei Schleife + Prewarm vor dem ersten Bild die GROESSTE Startlebensdauer des Systems (geteilt durch simulationSpeed).
  - Schwerkraft (PhysicsManager m_Gravity = (0,-9,81,0) in globalgamemanagers), Particle-Zeitschritt (TimeManager 0.03 max; hier fest 1/60 = Spielbildrate).
  - Effekt-Kameras (data.unity3d, RenderCamera0-7): ortho. Groesse 5, near 0, far 1000, Loeschen schwarz (Alpha 1), Lage (10000,0,-15) unter RenderTextureNode (0,0,85) -> sichtbar ist Effekt-z >= -15 (relativ zum Knoten) bis 985.
  - Mischung in der Render-Textur: Shader-Zustand aus dem Spiel (rtBlend0 der Shader 'Particles/Standard Unlit' / 'Techcross/Default'): Farbe mit SrcAlpha/OneMinusSrcAlpha, Kamera-Hintergrund (0,0,0,1).
  - Auf das Bild: AdvBehaviourEffectAnimationManager.SetEffectAnimationView (libil2cpp 0x2bbf864): Effekte mit AdvEffectType._isUseUiDefaultMaterial (Offset 0x31; hier ui = true: Schnee, Blizzard, Sandsturm, weisse Linien) bekommen als RawImage-Material
    TechcrossUIDefaultMaterialAdd (ui/common/material/techcrossuidefaultmaterialadd.mat, Shader Techcross/Default, _BlendSrc/_BlendDst 1/1 = ADDITIV, Alpha spielt keine Rolle); alle anderen (alle Spine-Effekte, schwarze Linien) behalten forRenderTexture/RawImage/Default
    (Blend One/SrcAlpha: Bild = Hintergrund * Alpha_RT + RGB_RT, Alpha = Durchlaessigkeit). Hier also: Bild = Hintergrund + RGB_RT.
  - Prefab-Daten: Hierarchie/Transform, Module, Kurven, Farbverlauf, Material, Textur (UnityPy).
AUS DER UNITY-DOKUMENTATION (nicht in libunity gefunden): Kegel (Emit from Base: Scheibe, Richtung ~ Winkel * r/R), Quader (Volumen, Richtung +z), Billboard-Groessenbegrenzung m_MaxParticleSize
  ('1 = ganzer Viewport', UnityCsReference RendererModuleUI.cs; nur im Billboard-Modus).
OFFEN (Abbruch bis belegt): (1) bezieht sich m_MaxParticleSize auf die Viewport-HOEHE (angenommen: 0,5 * 10 Einheiten = 5 Einheiten)? Verbraucher in libunity nicht gefunden;
  (2) Zeichenreihenfolge zwischen den Systemen (angenommen: weit hinten zuerst, nach z der Transform) und innerhalb (Feldreihenfolge, Entfernen durch Tausch mit dem letzten);
  (3) Lage der Effekt-Wurzel (Prefab-Wurzel am Knoten-Ursprung, wie bei den Konzentrationslinien); (4) Kegel/Quader nur Handbuch-Ebene.
Zufall: autoRandomSeed = true -> das Spiel wuerfelt bei jedem Abspielen neu; hier fester Startwert je Szene/Zeitpunkt.
Fehlt/weicht etwas ab (Modul, Modus, Skalierung, Blend), bricht Shuriken mit NichtUmgesetzt ab (kein Clip)."""
import numpy as np
import cv2
from partikel_linien import NichtUmgesetzt, _grad, _range, _const, seed_fuer   # noqa: F401

DT = 1.0 / 60.0
CAM_Z = -15.0; NEAR = 0.0; FAR = 1000.0                 # Kamera relativ zum Effektknoten
HALF_W = 960.0 / 108.0; HALF_H = 5.0                    # Sichtfeld der Render-Textur 1920x1080 in Welt-Einheiten
GRAV = -9.81
MAXFRAC_BASIS = 10.0                                    # Viewport-Hoehe in Welt-Einheiten (2 * ortho. Groesse 5) - Annahme (OFFEN 1)
MODULE_OK = {'InitialModule', 'ShapeModule', 'EmissionModule', 'ColorModule', 'VelocityModule', 'NoiseModule', 'SizeModule'}


# ---------------------------------------------------------------- Rauschen (libunity, siehe noise_mod.py), fuer viele Teilchen auf einmal
_PERM = np.array([151, 160, 137, 91, 90, 15, 131, 13, 201, 95, 96, 53, 194, 233, 7, 225, 140, 36, 103, 30, 69, 142, 8, 99, 37, 240, 21, 10, 23, 190, 6, 148, 247, 120, 234, 75, 0, 26, 197, 62, 94, 252, 219, 203, 117, 35, 11, 32, 57, 177, 33, 88, 237, 149, 56, 87, 174, 20, 125, 136, 171, 168, 68, 175, 74, 165, 71, 134, 139, 48, 27, 166, 77, 146, 158, 231, 83, 111, 229, 122, 60, 211, 133, 230, 220, 105, 92, 41, 55, 46, 245, 40, 244, 102, 143, 54, 65, 25, 63, 161, 1, 216, 80, 73, 209, 76, 132, 187, 208, 89, 18, 169, 200, 196, 135, 130, 116, 188, 159, 86, 164, 100, 109, 198, 173, 186, 3, 64, 52, 217, 226, 250, 124, 123, 5, 202, 38, 147, 118, 126, 255, 82, 85, 212, 207, 206, 59, 227, 47, 16, 58, 17, 182, 189, 28, 42, 223, 183, 170, 213, 119, 248, 152, 2, 44, 154, 163, 70, 221, 153, 101, 155, 167, 43, 172, 9, 129, 22, 39, 253, 19, 98, 108, 110, 79, 113, 224, 232, 178, 185, 112, 104, 218, 246, 97, 228, 251, 34, 242, 193, 238, 210, 144, 12, 191, 179, 162, 241, 81, 51, 145, 235, 249, 14, 239, 107, 49, 192, 214, 31, 181, 199, 106, 157, 184, 84, 204, 176, 115, 121, 50, 45, 127, 4, 150, 254, 138, 236, 205, 93, 222, 114, 67, 29, 24, 72, 243, 141, 128, 195, 78, 66, 215, 61, 156, 180] * 2, dtype=np.int64)
_G = np.array([(1, 1, 0), (-1, 1, 0), (1, -1, 0), (-1, -1, 0), (1, 0, 1), (-1, 0, 1), (1, 0, -1), (-1, 0, -1), (0, 1, 1), (0, -1, 1), (0, 1, -1), (0, -1, -1), (1, 1, 0), (-1, 1, 0), (0, -1, 1), (0, -1, -1)], float)


def _dnoise(P):
    """Ableitungen (dx,dy,dz) des verbesserten Perlin-Rauschens an P (N,3); wie noise_mod.dnoise, vektorisiert."""
    f = np.floor(P); I = f.astype(np.int64) & 255; fr = P - f
    u = fr * fr * fr * (fr * (fr * 6 - 15) + 10); du = 30 * fr * fr * (fr - 1) ** 2
    d = np.zeros_like(P)
    for cx in (0, 1):
        for cy in (0, 1):
            for cz in (0, 1):
                g = _G[_PERM[_PERM[_PERM[I[:, 0] + cx] + I[:, 1] + cy] + I[:, 2] + cz] & 15]
                val = g[:, 0] * (fr[:, 0] - cx) + g[:, 1] * (fr[:, 1] - cy) + g[:, 2] * (fr[:, 2] - cz)
                ax, dax = (u[:, 0], du[:, 0]) if cx else (1 - u[:, 0], -du[:, 0])
                ay, day = (u[:, 1], du[:, 1]) if cy else (1 - u[:, 1], -du[:, 1])
                az, daz = (u[:, 2], du[:, 2]) if cz else (1 - u[:, 2], -du[:, 2])
                d[:, 0] += dax * ay * az * val + ax * ay * az * g[:, 0]
                d[:, 1] += ax * day * az * val + ax * ay * az * g[:, 1]
                d[:, 2] += ax * ay * daz * val + ax * ay * az * g[:, 2]
    return d


def _kern(P, f):
    d = _dnoise(P * f); return f * d[:, 0], f * d[:, 1]


def noise_velocity(pos, rvec, S, freq, strength, damping, pos_amount, octaves, oct_mult, oct_scale):
    """Animierte Geschwindigkeit (N,3) aus dem Rausch-Modul (noise_mod.position_delta, vektorisiert)."""
    X = pos[:, 0] + 100 * rvec[0]; Y = pos[:, 1] + 100 * rvec[1]; Z = pos[:, 2] + 100 * rvec[2]
    f = max(freq, 1e-6); a = [0.0] * 6; wsum = 0.0
    for k in range(max(octaves, 1)):
        fk = f * oct_scale ** k; wk = oct_mult ** k; wsum += wk
        r = [_kern(np.stack([Z, Y, X + S], 1), fk), _kern(np.stack([X + 100, Z, Y + S], 1), fk), _kern(np.stack([Y, X + 100, Z + S], 1), fk)]
        for i, (p, q) in enumerate(r): a[2 * i] = a[2 * i] + wk * p; a[2 * i + 1] = a[2 * i + 1] + wk * q
    a = [v / wsum for v in a]
    c = np.stack([a[4] - a[3], a[0] - a[5], a[2] - a[1]], 1)
    dmp = (1.0 / f) if damping else 1.0
    return pos_amount * dmp * strength * c


# ---------------------------------------------------------------- Kurven / Matrizen
def _hermite(keys):
    ks = sorted(keys, key=lambda k: k['time'])
    for k in ks:
        if not (np.isfinite(k['inSlope']) and np.isfinite(k['outSlope'])) or k.get('weightedMode', 0) != 0: raise NichtUmgesetzt('Kurve mit unendlicher/gewichteter Steigung nicht umgesetzt')
    T = np.array([k['time'] for k in ks]); V = np.array([k['value'] for k in ks]); mi = np.array([k['inSlope'] for k in ks]); mo = np.array([k['outSlope'] for k in ks])
    def f(x):
        x = np.clip(x, T[0], T[-1]); i = np.clip(np.searchsorted(T, x, side='right') - 1, 0, len(T) - 2)
        h = T[i + 1] - T[i]; s = (x - T[i]) / h; s2 = s * s; s3 = s2 * s
        return (2 * s3 - 3 * s2 + 1) * V[i] + (s3 - 2 * s2 + s) * h * mo[i] + (-2 * s3 + 3 * s2) * V[i + 1] + (s3 - s2) * h * mi[i + 1]
    return f


def _mmc(c, what):
    """MinMaxCurve als Funktion des Lebensanteils: Modus 0 konstant, Modus 1 Kurve * scalar."""
    if c['minMaxState'] == 0:
        v = float(c['scalar']); return lambda x: np.full_like(np.asarray(x, float), v)
    if c['minMaxState'] == 1:
        ks = c['maxCurve']['m_Curve']
        if len(ks) < 2: raise NichtUmgesetzt('%s: Kurve ohne Schluessel' % what)
        h = _hermite(ks); sc = float(c['scalar']); return lambda x: h(x) * sc
    raise NichtUmgesetzt('%s: Kurvenmodus %s nicht umgesetzt' % (what, c['minMaxState']))


def _is_const(c, v):
    return c['minMaxState'] == 0 and float(c['scalar']) == v


def _rot_euler(ex, ey, ez):
    """Unity Quaternion.Euler: erst z, dann x, dann y (Grad)."""
    a, b, c = np.radians([ex, ey, ez])
    Rx = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]]); Ry = np.array([[np.cos(b), 0, np.sin(b)], [0, 1, 0], [-np.sin(b), 0, np.cos(b)]]); Rz = np.array([[np.cos(c), -np.sin(c), 0], [np.sin(c), np.cos(c), 0], [0, 0, 1]])
    return Ry @ Rx @ Rz


def _rot_quat(x, y, z, w):
    n = np.sqrt(x * x + y * y + z * z + w * w); x, y, z, w = x / n, y / n, z / n, w / n
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def _unit_sphere(rs, n):
    z = 2 * rs.random_sample(n) - 1; ph = 2 * np.pi * rs.random_sample(n); r = np.sqrt(np.maximum(0.0, 1 - z * z)); return np.stack([r * np.cos(ph), r * np.sin(ph), z], 1)


# ---------------------------------------------------------------- ein Partikelsystem
class _System:
    def __init__(self, d, r, Rw, Tw, prefab, mat, idx):
        self.name = '%s#%d' % (prefab, idx); self.idx = idx
        bad = [k for k, v in d.items() if k.endswith('Module') and isinstance(v, dict) and v.get('enabled') and k not in MODULE_OK]
        if bad: raise NichtUmgesetzt('%s: Modul %s nicht umgesetzt' % (self.name, bad))
        I = d['InitialModule']; S = d['ShapeModule']; E = d['EmissionModule']
        if not d['looping']: raise NichtUmgesetzt('%s: ohne Schleife nicht umgesetzt' % self.name)
        if d['moveWithTransform'] != 0: raise NichtUmgesetzt('%s: Simulationsraum nicht lokal' % self.name)
        if d['startDelay']['minMaxState'] != 0 or d['startDelay']['scalar'] != 0.0 or d['simulationSpeed'] != 1.0 or d['useUnscaledTime']: raise NichtUmgesetzt('%s: Verzoegerung/Geschwindigkeit nicht umgesetzt' % self.name)
        if d['scalingMode'] != 1: raise NichtUmgesetzt('%s: scalingMode %s nicht umgesetzt' % (self.name, d['scalingMode']))
        if not d['autoRandomSeed']: raise NichtUmgesetzt('%s: fester Zufallswert nicht umgesetzt' % self.name)
        self.prewarm = bool(d['prewarm'])
        if I['size3D'] or I['rotation3D'] or not _is_const(I['startRotation'], 0.0) or I['randomizeRotationDirection'] != 0.0 or I['gravitySource'] != 0: raise NichtUmgesetzt('%s: 3D-Groesse/Rotation/Schwerkraftquelle nicht umgesetzt' % self.name)
        if any(I['customEmitterVelocity'][k] != 0.0 for k in 'xyz'): raise NichtUmgesetzt('%s: customEmitterVelocity' % self.name)
        if I['gravityModifier']['minMaxState'] != 0: raise NichtUmgesetzt('%s: Schwerkraft-Faktor nicht konstant' % self.name)
        self.gmod = float(I['gravityModifier']['scalar'])
        if E['rateOverDistance']['scalar'] != 0.0 or int(E['m_BurstCount']) != 0: raise NichtUmgesetzt('%s: Ausstoss ueber Strecke/Burst nicht umgesetzt' % self.name)
        if E['rateOverTime']['minMaxState'] != 0: raise NichtUmgesetzt('%s: Ausstossrate nicht konstant' % self.name)
        self.rate = float(E['rateOverTime']['scalar']); self.maxn = int(I['maxNumParticles'])
        self.life = _range(I['startLifetime'], 'startLifetime'); self.speed = _range(I['startSpeed'], 'startSpeed'); self.size = _range(I['startSize'], 'startSize')
        sc = I['startColor']
        if sc['minMaxState'] != 0: raise NichtUmgesetzt('%s: Startfarbe nicht konstant' % self.name)
        c = sc['maxColor']; self.start_col = np.array([c['r'], c['g'], c['b']], np.float32); self.start_a = float(c['a'])
        if not d['ColorModule']['enabled']: raise NichtUmgesetzt('%s: ohne Farbverlauf nicht umgesetzt' % self.name)
        g = d['ColorModule']['gradient']
        if g['minMaxState'] != 1 or g['maxGradient']['m_Mode'] != 0: raise NichtUmgesetzt('%s: Farbverlauf-Modus nicht umgesetzt' % self.name)
        self.grad = _grad(g['maxGradient'])
        # Form
        if not S['enabled'] or S['type'] not in (4, 5): raise NichtUmgesetzt('%s: Form %s nicht umgesetzt (nur Kegel/Quader)' % (self.name, S['type']))
        if S['type'] == 4 and (S['radiusThickness'] != 1.0 or S['arc']['value'] != 360.0 or S['arc']['mode'] != 0 or S['radius']['mode'] != 0): raise NichtUmgesetzt('%s: Kegel mit Dicke/Bogen nicht umgesetzt' % self.name)
        if S['alignToDirection'] or S['m_Texture']['m_PathID'] != 0 or S['placementMode'] != 0: raise NichtUmgesetzt('%s: Form-Textur/Ausrichtung nicht umgesetzt' % self.name)
        self.stype = S['type']; self.angle = float(S['angle']); self.radius = float(S['radius']['value'])
        self.s0 = float(S['randomDirectionAmount']); self.s1 = float(S['sphericalDirectionAmount']); self.s2 = float(S['randomPositionAmount'])
        sc_ = S['m_Scale']; self.M1 = _rot_euler(S['m_Rotation']['x'], S['m_Rotation']['y'], S['m_Rotation']['z']) @ np.diag([sc_['x'], sc_['y'], sc_['z']])
        self.T1 = np.array([S['m_Position']['x'], S['m_Position']['y'], S['m_Position']['z']])
        # Geschwindigkeits-Modul
        V = d['VelocityModule']; self.vel = None
        if V['enabled']:
            for k in ('orbitalX', 'orbitalY', 'orbitalZ', 'orbitalOffsetX', 'orbitalOffsetY', 'orbitalOffsetZ', 'radial'):
                if not _is_const(V[k], 0.0): raise NichtUmgesetzt('%s: Velocity.%s nicht umgesetzt' % (self.name, k))
            if not _is_const(V['speedModifier'], 1.0) or V['inWorldSpace']: raise NichtUmgesetzt('%s: Velocity speedModifier/Weltraum nicht umgesetzt' % self.name)
            self.vel = [_mmc(V[k], 'Velocity.' + k) for k in 'xyz']
        # Groesse ueber Lebenszeit
        Z = d['SizeModule']; self.sizecurve = None
        if Z['enabled']:
            if Z['separateAxes']: raise NichtUmgesetzt('%s: Size getrennte Achsen' % self.name)
            self.sizecurve = _mmc(Z['curve'], 'Size')
        # Rauschen
        N = d['NoiseModule']; self.noise = None
        if N['enabled']:
            if N['separateAxes'] or N['remapEnabled'] or N['quality'] != 2: raise NichtUmgesetzt('%s: Rauschen getrennte Achsen/Remap/Qualitaet %s nicht umgesetzt' % (self.name, N['quality']))
            if not (_is_const(N['rotationAmount'], 0.0) and _is_const(N['sizeAmount'], 0.0)): raise NichtUmgesetzt('%s: Rauschen Rotation/Groesse nicht umgesetzt' % self.name)
            self.noise = dict(freq=float(N['frequency']), strength=_const(N['strength'], 'noise.strength'), damping=bool(N['damping']), pos=_const(N['positionAmount'], 'noise.positionAmount'),
                              scroll=_const(N['scrollSpeed'], 'noise.scrollSpeed'), octaves=int(N['octaves']), oct_mult=float(N['octaveMultiplier']), oct_scale=float(N['octaveScale']))
        # Renderer
        if r['m_RenderMode'] not in (0, 1): raise NichtUmgesetzt('%s: Render-Modus %s nicht umgesetzt' % (self.name, r['m_RenderMode']))
        if r['m_SortMode'] != 0 or r['m_MinParticleSize'] != 0.0 or r['m_CameraVelocityScale'] != 0.0 or any(r['m_Flip'][k] != 0.0 for k in 'xyz') or r['m_Pivot']['x'] != 0.0 or r['m_Pivot']['z'] != 0.0: raise NichtUmgesetzt('%s: Renderer-Einstellung nicht umgesetzt' % self.name)
        if r['m_RenderMode'] == 0 and r['m_Pivot']['y'] != 0.0: raise NichtUmgesetzt('%s: Pivot im Billboard' % self.name)
        self.mode = r['m_RenderMode']; self.len_scale = float(r['m_LengthScale']); self.vel_scale = float(r['m_VelocityScale']); self.pivot_y = float(r['m_Pivot']['y']); self.max_part = float(r['m_MaxParticleSize'])
        self.mat = mat; self.Rw = Rw; self.Tw = Tw; self.Rinv = Rw.T
        self.zkey = float(Tw[2])

    # --- Simulation
    def reset(self, seed):
        self.rs = np.random.RandomState((seed * 7919 + self.idx * 104729) & 0x7fffffff); self.rvec = self.rs.random_sample(3)
        n = self.maxn
        self.n = 0; self.p = np.zeros((n, 3)); self.v = np.zeros((n, 3)); self.age = np.zeros(n); self.life_ = np.ones(n); self.sz = np.zeros(n); self.anim = np.zeros((n, 3))
        self.acc = 0.0; self.S = 0.0; self.time = 0.0
        if self.prewarm:      # libunity 0xb93a78: Vorlauf = groesste Startlebensdauer (simulationSpeed 1)
            for _ in range(int(round(max(self.life) / DT))): self.step()
        self.time = 0.0

    def _emit(self, k):
        rs = self.rs; n = k
        s_life = rs.uniform(self.life[0], self.life[1], n); s_speed = rs.uniform(self.speed[0], self.speed[1], n); s_size = rs.uniform(self.size[0], self.size[1], n)
        if self.stype == 4:
            ph = 2 * np.pi * rs.random_sample(n); rr = self.radius * np.sqrt(rs.random_sample(n)); a = np.radians(self.angle) * (rr / self.radius)
            pos = np.stack([rr * np.cos(ph), rr * np.sin(ph), np.zeros(n)], 1); dr = np.stack([np.sin(a) * np.cos(ph), np.sin(a) * np.sin(ph), np.cos(a)], 1)
        else:
            pos = rs.random_sample((n, 3)) - 0.5; dr = np.tile([0.0, 0.0, 1.0], (n, 1))
        ln = np.linalg.norm(dr, axis=1, keepdims=True); dr = np.where(ln > 1e-6, dr / np.maximum(ln, 1e-12), [0.0, 0.0, 1.0])
        if self.s0 > 0: dr = dr + (_unit_sphere(rs, n) - dr) * self.s0
        if self.s1 > 0:
            pn = np.linalg.norm(pos, axis=1, keepdims=True); dr = dr + (pos / np.maximum(pn, 1e-12) - dr) * self.s1
        if self.s2 > 0: pos = pos + _unit_sphere(rs, n) * self.s2
        dr = dr @ self.M1.T; pos = pos @ self.M1.T + self.T1
        ln = np.linalg.norm(dr, axis=1, keepdims=True); dr = np.where(ln > 1e-6, dr / np.maximum(ln, 1e-12), [0.0, 0.0, 1.0])
        return pos, dr * s_speed[:, None], s_life, s_size

    def _kill(self):
        i = 0
        while i < self.n:
            if self.age[i] >= self.life_[i]:
                j = self.n - 1
                if i != j: self.p[i] = self.p[j]; self.v[i] = self.v[j]; self.age[i] = self.age[j]; self.life_[i] = self.life_[j]; self.sz[i] = self.sz[j]
                self.n -= 1
            else: i += 1

    def step(self):
        n0 = self.n
        if n0: self.age[:n0] += DT; self._kill()
        n = self.n
        if n:
            self.anim[:n] = 0.0
            if self.noise:
                nz = self.noise; self.anim[:n] += noise_velocity(self.p[:n], self.rvec, self.S, nz['freq'], nz['strength'], nz['damping'], nz['pos'], nz['octaves'], nz['oct_mult'], nz['oct_scale'])
            if self.vel:
                x = self.age[:n] / self.life_[:n]; self.anim[:n] += np.stack([f(x) for f in self.vel], 1)
            self.v[:n] += (self.Rinv @ np.array([0.0, GRAV * self.gmod, 0.0])) * DT      # Schwerkraft (Welt) in den lokalen Raum
            self.p[:n] += (self.v[:n] + self.anim[:n]) * DT
        self.S += DT * (self.noise['scroll'] if self.noise else 0.0)
        self.acc += self.rate * DT; k = int(self.acc); self.acc -= k
        k = min(k, self.maxn - self.n)
        if k > 0:
            pos, vel, lf, sz = self._emit(k); off = (np.arange(k) + 0.5) / k * DT; rest = DT - off      # Teilschritt: Entstehungszeit gleichmaessig im Schritt
            a = self.n; b = a + k
            self.p[a:b] = pos + vel * rest[:, None]; self.v[a:b] = vel; self.age[a:b] = rest; self.life_[a:b] = lf; self.sz[a:b] = sz; self.n = b
        self.time += DT

    def at(self, tt, seed):
        if getattr(self, '_seed', None) != seed or tt < self.time - 1e-9 or not hasattr(self, 'rs'): self.reset(seed); self._seed = seed
        tgt = int(round(tt / DT))
        while int(round(self.time / DT)) < tgt: self.step()

    # --- Zeichnen
    def teilchen(self):
        n = self.n; x = self.age[:n] / self.life_[:n]
        P = self.p[:n] @ self.Rw.T + self.Tw      # Welt (relativ zum Effektknoten)
        V = (self.v[:n] + self.anim[:n]) @ self.Rw.T
        size = self.sz[:n] * (self.sizecurve(x) if self.sizecurve else 1.0)
        rgb, al = self.grad(x); col = rgb * self.start_col[None, :]; alp = al * self.start_a
        return P, V, size, col, alp


# ---------------------------------------------------------------- Material
def _mip(tex):
    L = [tex]
    while min(L[-1].shape[:2]) > 1: L.append(cv2.resize(L[-1], (max(1, L[-1].shape[1] // 2), max(1, L[-1].shape[0] // 2)), interpolation=cv2.INTER_AREA))
    return L


def _material(env, objs, deps, mp, res, UnityPy, what, ext):
    menv, mobjs = env, objs
    if mp['m_FileID'] != 0:
        e_ = ext[mp['m_FileID'] - 1]; e_ = e_.path if hasattr(e_, 'path') else str(e_)
        if not e_.startswith('archive:'): raise NichtUmgesetzt('%s: Material aus %s nicht umgesetzt' % (what, e_))
        k_ = sum(1 for x in ext[:mp['m_FileID']] if str(getattr(x, 'path', x)).startswith('archive:')) - 1      # Reihenfolge der Archiv-Abhaengigkeiten = AssetBundle.m_Dependencies
        dep = res / deps[k_]
        if not dep.exists(): raise NichtUmgesetzt('%s: Material-Datei fehlt: %s' % (what, dep))
        menv = UnityPy.load(str(dep)); mobjs = {o.path_id: o for o in menv.objects}
    if mp['m_PathID'] not in mobjs: raise NichtUmgesetzt('%s: Material nicht gefunden' % what)
    m = mobjs[mp['m_PathID']].read_typetree(); sp = m['m_SavedProperties']
    fl = {k: v for k, v in sp['m_Floats']}; col = {k: v for k, v in sp['m_Colors']}; tx = {k: v for k, v in sp['m_TexEnvs']}
    shp = m['m_Shader']
    if shp['m_FileID'] != 0 or shp['m_PathID'] not in mobjs: raise NichtUmgesetzt('%s: Shader liegt nicht im Material-Buendel' % what)
    sh = mobjs[shp['m_PathID']].read_typetree()['m_ParsedForm']; shname = sh['m_Name']
    if shname not in ('Particles/Standard Unlit', 'Techcross/Default'): raise NichtUmgesetzt('%s: Shader %s nicht umgesetzt' % (what, shname))
    for k in ('_FlipbookMode', '_DistortionEnabled', '_CameraFadingEnabled', '_SoftParticlesEnabled', '_EmissionEnabled', '_LightingEnabled'):
        if fl.get(k, 0.0) != 0.0: raise NichtUmgesetzt('%s: Material-Merkmal %s nicht umgesetzt' % (what, k))
    if shname == 'Particles/Standard Unlit' and (fl.get('_ColorMode', 0.0) != 0.0 or fl.get('_Mode', 0.0) not in (2.0,)): raise NichtUmgesetzt('%s: Standard-Unlit-Modus %s/%s nicht umgesetzt' % (what, fl.get('_Mode'), fl.get('_ColorMode')))
    # Blend-Zustand der Vorwaerts-Pass (Eigenschaften -> Werte)
    cand = []
    for sub in sh['m_SubShaders']:
        for p in sub['m_Passes']:
            rb = p['m_State']['rtBlend0']; res_ = {}
            for k, v in rb.items():
                nm = v['name']; res_[k] = fl[nm] if nm.startswith('_') and nm in fl else v['val']
            if res_['srcBlend'] == 5.0 and res_['destBlend'] == 10.0: cand.append(res_)
    if len(cand) != 1: raise NichtUmgesetzt('%s: Blend-Zustand nicht eindeutig (%d Passes mit SrcAlpha/OneMinusSrcAlpha)' % (what, len(cand)))
    b = cand[0]
    if b['srcBlendAlpha'] != 5.0 or b['destBlendAlpha'] != 10.0 or b['blendOp'] != 0.0 or b['blendOpAlpha'] != 0.0: raise NichtUmgesetzt('%s: Alpha-Mischung nicht SrcAlpha/OneMinusSrcAlpha' % what)
    mask = int(b['colMask'])
    if mask & 14 != 14: raise NichtUmgesetzt('%s: Farbkanal-Maske %d nicht umgesetzt' % (what, mask))
    te = tx['_MainTex']
    if (te['m_Scale']['x'], te['m_Scale']['y'], te['m_Offset']['x'], te['m_Offset']['y']) != (1.0, 1.0, 0.0, 0.0): raise NichtUmgesetzt('%s: Textur-Skalierung/Versatz nicht umgesetzt' % what)
    tp = te['m_Texture']
    if tp['m_FileID'] != 0 or tp['m_PathID'] not in mobjs: raise NichtUmgesetzt('%s: Textur liegt nicht im Material-Buendel' % what)
    im = np.array(mobjs[tp['m_PathID']].read().image.convert('RGBA'), np.float32) / 255.0
    mc = col.get('_Color', dict(r=1.0, g=1.0, b=1.0, a=1.0))
    return dict(mips=_mip(im), shader=shname, color=np.array([mc['r'], mc['g'], mc['b']], np.float32), alpha=float(mc['a']), write_alpha=bool(mask & 1))


# ---------------------------------------------------------------- Effekt
class Shuriken:
    def __init__(self, prefab, res):
        import UnityPy
        from pathlib import Path
        prefab = Path(prefab); env = UnityPy.load(str(prefab)); objs = {o.path_id: o for o in env.objects}
        extra = {o.type.name for o in objs.values()} - {'Transform', 'GameObject', 'ParticleSystem', 'ParticleSystemRenderer', 'AssetBundle', 'Material', 'Texture2D', 'Shader'}
        if extra: raise NichtUmgesetzt('Prefab %s: Komponenten %s nicht umgesetzt' % (prefab.name, sorted(extra)))
        tf = {}; go_tf = {}
        for o in objs.values():
            if o.type.name == 'Transform':
                t = o.read(); tf[o.path_id] = t; go_tf[t.m_GameObject.m_PathID if hasattr(t.m_GameObject, 'm_PathID') else t.m_GameObject.path_id] = o.path_id
        def world(pid):
            t = tf[pid]; q = t.m_LocalRotation; s = t.m_LocalScale
            if (s.x, s.y, s.z) != (1.0, 1.0, 1.0): raise NichtUmgesetzt('Prefab %s: Skalierung != 1 nicht umgesetzt' % prefab.name)
            R = _rot_quat(q.x, q.y, q.z, q.w); T = np.array([t.m_LocalPosition.x, t.m_LocalPosition.y, t.m_LocalPosition.z])
            if t.m_Father.path_id == 0: return R, T
            Rp, Tp = world(t.m_Father.path_id); return Rp @ R, Rp @ T + Tp
        ab = next(o for o in objs.values() if o.type.name == 'AssetBundle').read_typetree(); deps = list(ab.get('m_Dependencies') or [])
        ext = list(next(iter(objs.values())).assets_file.externals); rends = {}
        for o in objs.values():
            if o.type.name == 'ParticleSystemRenderer': r = o.read_typetree(); rends[r['m_GameObject']['m_PathID']] = r
        self.sys = []; cache = {}
        pss = sorted([o for o in objs.values() if o.type.name == 'ParticleSystem'], key=lambda o: o.path_id)
        if not pss: raise NichtUmgesetzt('Prefab %s: kein Partikelsystem' % prefab.name)
        for i, o in enumerate(pss):
            d = o.read_typetree(); gid = d['m_GameObject']['m_PathID']
            if gid not in rends or gid not in go_tf: raise NichtUmgesetzt('Prefab %s: Renderer/Transform fehlt' % prefab.name)
            r = rends[gid]; Rw, Tw = world(go_tf[gid])
            mats = [m for m in r['m_Materials'] if m['m_PathID'] != 0]
            if len(mats) < 1: raise NichtUmgesetzt('Prefab %s: kein Material' % prefab.name)
            key = (mats[0]['m_FileID'], mats[0]['m_PathID'])
            if key not in cache: cache[key] = _material(env, objs, deps, mats[0], res, UnityPy, prefab.name, ext)
            self.sys.append(_System(d, r, Rw, Tw, prefab.stem, cache[key], i))
        self.name = prefab.stem
        self.sys.sort(key=lambda s: -s.zkey)      # weit hinten zuerst (OFFEN 2)

    def draw(self, tt, fr, ppu, cx, cy, seed, ui=True):
        """Zeichnet in fr (H,W,3 float32; 0..1): tt = Zeit seit Start (>= 0), ppu = Pixel je Welt-Einheit (108 * Pixel je Canvas-Einheit), (cx, cy) = Pixel der Effekt-Mitte."""
        if tt < 0: return fr
        if not ui: raise NichtUmgesetzt('%s: Effekt ohne UI-Material (RT-Shader mit Durchlaessigkeit) nicht umgesetzt' % self.name)      # ui = AdvEffectType._isUseUiDefaultMaterial
        H, W = fr.shape[:2]
        rgb_rt = np.zeros((H, W, 3), np.float32); t_rt = np.ones((H, W), np.float32)
        x0c = int(max(0, np.ceil(cx - HALF_W * ppu - 1e-6))); x1c = int(min(W, np.floor(cx + HALF_W * ppu + 1e-6))); y0c = int(max(0, np.ceil(cy - HALF_H * ppu - 1e-6))); y1c = int(min(H, np.floor(cy + HALF_H * ppu + 1e-6)))
        if x1c <= x0c or y1c <= y0c: return fr
        for s in self.sys:
            s.at(tt, seed + 0)
            if not s.n: continue
            P, V, size, col, alp = s.teilchen(); m = s.mat
            for i in range(s.n):
                zc = P[i, 2] - CAM_Z
                if zc < NEAR or zc > FAR: continue
                sz = min(size[i], s.max_part * MAXFRAC_BASIS)      # m_MaxParticleSize (OFFEN 1): Billboard ganze Groesse; gestreckt nur die Breite
                if sz <= 0: continue
                cxp = cx + P[i, 0] * ppu; cyp = cy - P[i, 1] * ppu
                if s.mode == 0:
                    d = np.array([1.0, 0.0]); lo, hi, wd = -sz / 2, sz / 2, sz; ca = 1.0 / sz; cb = 0.5; ra = -1.0 / sz; rb = 0.5      # Textur-Spalte waechst nach rechts, Zeile nach unten (Welt y nach oben)
                else:
                    v2 = V[i, :2]; vn = np.hypot(v2[0], v2[1])
                    if vn < 1e-9: continue
                    d = v2 / vn; L = size[i] * s.len_scale + float(np.linalg.norm(V[i])) * s.vel_scale; hi = s.pivot_y * size[i]; lo = hi - L; wd = sz
                    ca = -1.0 / (hi - lo); cb = hi / (hi - lo); ra = 1.0 / wd; rb = 0.5      # Kopf = Textur-Spalte 0, Schwanz = 1; Zeile waechst nach links der Flugrichtung (wie Konzentrationslinien)
                # Umrandung (Pixel)
                cs = []
                for a_ in (lo, hi):
                    for b_ in (-wd / 2, wd / 2): cs.append((cxp + (d[0] * a_ - d[1] * b_) * ppu, cyp - (d[1] * a_ + d[0] * b_) * ppu))
                xs = [c[0] for c in cs]; ys = [c[1] for c in cs]
                bx0 = max(x0c, int(np.floor(min(xs)))); bx1 = min(x1c, int(np.ceil(max(xs)))); by0 = max(y0c, int(np.floor(min(ys)))); by1 = min(y1c, int(np.ceil(max(ys))))
                if bx1 <= bx0 or by1 <= by0: continue
                # Abbildung Zielpixel (x,y) -> Textur (Spalte, Zeile); a = d.(w), b = (-d1,d0).(w), w = Weltversatz zur Mitte
                def ab_(x, y):
                    wx = (x + 0.5 - cxp) / ppu; wy = -(y + 0.5 - cyp) / ppu; return d[0] * wx + d[1] * wy, -d[1] * wx + d[0] * wy
                a00, b00 = ab_(0, 0); a10, b10 = ab_(1, 0); a01, b01 = ab_(0, 1)
                tw = (hi - lo) if s.mode == 1 else sz; px_len = abs(tw) * ppu; px_wid = wd * ppu
                lvl = 0; mips = m['mips']; Wt0, Ht0 = mips[0].shape[1], mips[0].shape[0]
                sc = max(Wt0 / max(px_len, 1e-6), Ht0 / max(px_wid, 1e-6)); lvl = int(np.clip(np.floor(np.log2(max(sc, 1.0))), 0, len(mips) - 1)); tex = mips[lvl]; Ht, Wt = tex.shape[:2]
                def tc(a, b): return (ca * a + cb) * Wt - 0.5, (ra * b + rb) * Ht - 0.5
                u00, v00 = tc(a00, b00); u10, v10 = tc(a10, b10); u01, v01 = tc(a01, b01)
                M = np.array([[u10 - u00, u01 - u00, u00 + (u10 - u00) * (-bx0) + (u01 - u00) * (-by0)], [v10 - v00, v01 - v00, v00 + (v10 - v00) * (-bx0) + (v01 - v00) * (-by0)]], np.float64)
                # M bildet ROI-Pixel (x-bx0, y-by0) ab: u = u(bx0+X, by0+Y)
                M[0, 2] = u00 + (u10 - u00) * bx0 + (u01 - u00) * by0; M[1, 2] = v00 + (v10 - v00) * bx0 + (v01 - v00) * by0
                roi = cv2.warpAffine(tex, M, (bx1 - bx0, by1 - by0), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
                a_px = np.clip(roi[..., 3] * (alp[i] * m['alpha']), 0.0, 1.0)
                c_px = roi[..., :3] * (col[i] * m['color'])[None, None, :]
                R_ = rgb_rt[by0:by1, bx0:bx1]; T_ = t_rt[by0:by1, bx0:bx1]
                R_ *= (1.0 - a_px)[..., None]; R_ += c_px * a_px[..., None]
                if m['write_alpha']: T_ *= (1.0 - a_px); T_ += a_px * a_px
        out = fr + rgb_rt      # TechcrossUIDefaultMaterialAdd: One/One (Alpha der Render-Textur unbenutzt)
        return np.clip(out, 0.0, 1.0).astype(np.float32)
