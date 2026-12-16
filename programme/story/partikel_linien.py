"""Konzentrationslinien (ae_shuutyuusen_white_all / ae_shuutyuusen_black_all): Unity-Partikelsystem aus dem Prefab (AdvEffectType.Kind 1 = Shuriken).

STATUS (14.12.): BELEGT. Datenquellen:
  - Prefab/Material/Shader/Textur des Spiels (Werte, Blend, Farbrechnung);
  - Unity-Laufzeit des Spiels (lib/arm64-v8a/libunity.so, 2022.3.62f2): Shape-Modul baut die Matrix R*S (Rotation, dann Skalierung m_Scale, Offset 0xb8) und wendet DIESELBE
    lineare Matrix auf Position und Flugrichtung an (Funktion 0xcf894c, Nachbearbeitung 0xd04a70, Richtung danach normalisiert) -> Richtung = normalisiert(S*Radialvektor), Linien laufen exakt radial;
  - gestrecktes Billboard (Unity-Staff-Beitrag mit Engine-Code, Unity-Forum 6.2.2025): Kopf = Position + v*pivot.y*Groesse, Schwanz = Kopf - v*(lengthScale*Groesse + velocityScale*|v|), Breite = Groesse;
    m_MaxParticleSize begrenzt nur die halbe Breite (hsize), nie die Laenge (hier ohnehin wirkungslos, Abbruch-Pruefung in draw);
  - Textur-Ausrichtung (Herleitung aus Unity-Staff-Engine-Code + Unity-Entwickler-Beispiel): Der Engine-Code setzt die 4 Eckpunkte in der Reihenfolge Kopf+n0, Schwanz+n0, Schwanz-n0, Kopf-n0;
    n0 = normalisiert(deltaVS) mit deltaVS = (p.z*e.y - p.y*e.z, p.x*e.z - p.z*e.x) im Unity-Sichtraum (Kamera blickt nach -z) = RECHTS der Flugrichtung (Rechenprobe: Flug nach +x, p=(0,0,-10), e=(-L,0,-10) -> n0 = (0,-1));
    die Reihenfolge Kopf rechts -> Schwanz rechts -> Schwanz links -> Kopf links ist im Uhrzeigersinn = Vorderseite in Unity. Unity-Entwickler Richard Kettlewell (Unity Discussions, 4.3.2025): beim gestreckten Billboard muss die
    Pfeil-Textur nach LINKS zeigen (Kopf = u 0), beim Billboard mit Ausrichtung 'Velocity' nach oben -> Streckung laeuft entlang Textur-u, Kopf bei u = 0, Schwanz bei u = 1. Mit der im Uhrzeigersinn
    gefuehrten Eckenfolge und derselben UV-Folge wie beim normalen Billboard (Textur dort nie gespiegelt) liegt Textur-OBEN rechts der Flugrichtung: reine Drehung, keine Spiegelung (so umgesetzt). Wirkt nur auf das Wolkenmuster
    innerhalb der Linie (weiss; schwarz ist nahezu symmetrisch). Die UV-Tabelle selbst wurde in libunity.so nicht gefunden (kein Tabellenzugriff, Werte werden im Code erzeugt) - dieses eine Glied ist hergeleitet, nicht gelesen;
  - Mischung (14.12. nachgeprueft): weisse Linien (ui = true, AdvEffectType._isUseUiDefaultMaterial): RawImage-Material TechcrossUIDefaultMaterialAdd (One/One, SetEffectAnimationView 0x2bbf864) -> Bild = Hintergrund + RGB der Render-Textur (RT R8G8B8A8_UNorm, auf 1 begrenzt);
    schwarze Linien (ui = false): RT-Shader forRenderTexture/RawImage/Default (One/SrcAlpha): Bild = Hintergrund * Alpha_RT + RGB_RT; in der RT mischt Mobile/Particles/Alpha Blended Farbe UND Alpha mit SrcAlpha/OneMinusSrcAlpha (rtBlend0), Hintergrund (0,0,0,1):
    Alpha' = a*a + Alpha*(1-a), RGB' = c*a + RGB*(1-a), teilchenweise (vorher: Produkt der (1-a), das stimmte mit dem Shader-Zustand nicht ueberein).
  - Zufall: autoRandomSeed = true -> das Spiel wuerfelt bei jedem Abspielen neu; hier fester Startwert je Szene/Zeitpunkt (jede Folge ist gleich gueltig).
Fehlt/weicht etwas ab (Modul, Modus, Groesse), bricht Linien/draw mit NichtUmgesetzt ab (kein Clip)."""
import zlib
import numpy as np


class NichtUmgesetzt(RuntimeError):
    pass


def _grad(g):
    """Farbverlauf (Unity Gradient, Mode Blend): Farbschluessel key_i.rgb bei ctime_i, Alphaschluessel key_i.a bei atime_i (Zeiten 0..65535)."""
    nc, na = int(g['m_NumColorKeys']), int(g['m_NumAlphaKeys'])
    ct = np.array([g['ctime%d' % i] / 65535.0 for i in range(nc)]); cv = np.array([[g['key%d' % i][c] for c in 'rgb'] for i in range(nc)])
    at = np.array([g['atime%d' % i] / 65535.0 for i in range(na)]); av = np.array([g['key%d' % i]['a'] for i in range(na)])
    def f(x):
        rgb = np.stack([np.interp(x, ct, cv[:, k]) for k in range(3)], -1); a = np.interp(x, at, av)
        return rgb, a
    return f


def _const(c, what):
    if c['minMaxState'] != 0: raise NichtUmgesetzt('%s: kein konstanter Wert (Modus %s)' % (what, c['minMaxState']))
    return float(c['scalar'])


def _range(c, what):
    """MinMaxCurve Modus 0 = konstant, 3 = Zufall zwischen zwei Konstanten (minScalar..scalar)."""
    if c['minMaxState'] == 0: return float(c['scalar']), float(c['scalar'])
    if c['minMaxState'] == 3: return float(c['minScalar']), float(c['scalar'])
    raise NichtUmgesetzt('%s: Kurvenmodus %s nicht umgesetzt' % (what, c['minMaxState']))


class Linien:
    def __init__(self, prefab, res):
        import UnityPy
        from pathlib import Path
        prefab = Path(prefab); env = UnityPy.load(str(prefab)); objs = {o.path_id: o for o in env.objects}
        kinds = sorted({o.type.name for o in objs.values()})
        extra = set(kinds) - {'Transform', 'GameObject', 'ParticleSystem', 'ParticleSystemRenderer', 'AssetBundle', 'Material', 'Texture2D', 'Shader'}
        if extra: raise NichtUmgesetzt('Prefab %s: Komponenten %s nicht umgesetzt' % (prefab.name, sorted(extra)))
        ps = [o for o in objs.values() if o.type.name == 'ParticleSystem']; rd = [o for o in objs.values() if o.type.name == 'ParticleSystemRenderer']
        if len(ps) != 1 or len(rd) != 1: raise NichtUmgesetzt('Prefab %s: nicht genau ein Partikelsystem' % prefab.name)
        d = ps[0].read_typetree(); r = rd[0].read_typetree()
        for k, v in d.items():
            if k.endswith('Module') and isinstance(v, dict) and v.get('enabled') and k not in ('InitialModule', 'ShapeModule', 'EmissionModule', 'ColorModule', 'VelocityModule'):
                raise NichtUmgesetzt('Prefab %s: Modul %s nicht umgesetzt' % (prefab.name, k))
        V = d['VelocityModule']
        if V['enabled']:
            for k in ('x', 'y', 'z', 'orbitalX', 'orbitalY', 'orbitalZ', 'radial'):
                if _const(V[k], 'Velocity.' + k) != 0.0: raise NichtUmgesetzt('Velocity-Modul mit Werten nicht umgesetzt')
            if _const(V['speedModifier'], 'speedModifier') != 1.0: raise NichtUmgesetzt('Velocity.speedModifier != 1 nicht umgesetzt')
        if d['looping'] or d['prewarm'] or d['startDelay']['minMaxState'] != 0 or d['startDelay']['scalar'] != 0.0 or d['simulationSpeed'] != 1.0:
            raise NichtUmgesetzt('Prefab %s: Schleife/Vorlauf/Verzoegerung nicht umgesetzt' % prefab.name)
        I = d['InitialModule']; S = d['ShapeModule']; E = d['EmissionModule']
        if S['type'] != 10: raise NichtUmgesetzt('Form %s nicht umgesetzt (nur Kreis)' % S['type'])
        if S['radiusThickness'] != 0.0: raise NichtUmgesetzt('Kreis mit Dicke > 0 nicht umgesetzt')
        if S['arc']['value'] != 360.0 or S['arc']['mode'] != 0: raise NichtUmgesetzt('Kreisbogen nicht umgesetzt')
        if r['m_RenderMode'] != 1: raise NichtUmgesetzt('Render-Modus %s nicht umgesetzt (nur gestrecktes Billboard)' % r['m_RenderMode'])
        if I['gravityModifier']['scalar'] != 0.0 or I['size3D'] or I['rotation3D'] or _const(I['startRotation'], 'startRotation') != 0.0:
            raise NichtUmgesetzt('Schwerkraft/3D-Groesse/Rotation nicht umgesetzt')
        if E['rateOverDistance']['scalar'] != 0.0: raise NichtUmgesetzt('Ausstoss ueber Strecke nicht umgesetzt')
        self.life = _const(I['startLifetime'], 'startLifetime'); self.dur = float(d['lengthInSec'])
        self.speed = _range(I['startSpeed'], 'startSpeed'); self.size = _range(I['startSize'], 'startSize')
        sc = I['startColor']
        if sc['minMaxState'] != 0: raise NichtUmgesetzt('Startfarbe nicht konstant')
        c = sc['maxColor']; self.start_col = np.array([c['r'], c['g'], c['b']], np.float32); self.start_a = float(c['a'])
        self.rate = _const(E['rateOverTime'], 'rateOverTime')
        self.bursts = [(float(b['time']), _const(b['countCurve'], 'Burst')) for b in E['m_Bursts'][:int(E['m_BurstCount'])]]
        for b in E['m_Bursts'][:int(E['m_BurstCount'])]:
            if b['cycleCount'] != 1 or b['probability'] != 1.0: raise NichtUmgesetzt('Burst mit Wiederholung/Wahrscheinlichkeit nicht umgesetzt')
        self.radius = float(S['radius']['value']); self.shape_scale = (float(S['m_Scale']['x']), float(S['m_Scale']['y']))
        self.max_particles = int(I['maxNumParticles'])
        if not d['ColorModule']['enabled']: raise NichtUmgesetzt('ohne Farbverlauf nicht umgesetzt')
        g = d['ColorModule']['gradient']
        if g['minMaxState'] != 1 or g['maxGradient']['m_Mode'] != 0: raise NichtUmgesetzt('Farbverlauf-Modus nicht umgesetzt')
        self.grad = _grad(g['maxGradient'])
        self.len_scale = float(r['m_LengthScale']); self.vel_scale = float(r['m_VelocityScale']); self.pivot_y = float(r['m_Pivot']['y'])
        if r['m_Pivot']['x'] != 0.0 or r['m_Pivot']['z'] != 0.0 or r['m_Flip']['x'] != 0.0 or r['m_Flip']['y'] != 0.0: raise NichtUmgesetzt('Pivot/Flip nicht umgesetzt')
        self.cam_vel = float(r['m_CameraVelocityScale'])
        self.min_part = float(r['m_MinParticleSize']); self.max_part = float(r['m_MaxParticleSize'])
        if self.min_part != 0.0: raise NichtUmgesetzt('Renderer m_MinParticleSize != 0 nicht umgesetzt')
        if r['m_FreeformStretching']: raise NichtUmgesetzt('Freeform-Stretching nicht umgesetzt')
        if self.cam_vel != 0.0: raise NichtUmgesetzt('Kamera-Geschwindigkeits-Faktor nicht umgesetzt')
        # Material (Prefab-Buendel oder Abhaengigkeit), Shader (nur nach Namen), Textur
        ab = next(o for o in objs.values() if o.type.name == 'AssetBundle').read_typetree(); deps = list(ab.get('m_Dependencies') or [])
        mp = r['m_Materials'][0]
        menv, mobjs = (env, objs)
        if mp['m_FileID'] != 0:
            dep = res / deps[mp['m_FileID'] - 1]
            if not dep.exists(): raise NichtUmgesetzt('Material-Datei fehlt: %s' % dep)
            menv = UnityPy.load(str(dep)); mobjs = {o.path_id: o for o in menv.objects}
        if mp['m_PathID'] not in mobjs: raise NichtUmgesetzt('Material nicht gefunden')
        m = mobjs[mp['m_PathID']].read_typetree(); sp = m['m_SavedProperties']
        fl = {k: v for k, v in sp['m_Floats']}; col = {k: v for k, v in sp['m_Colors']}; tx = {k: v for k, v in sp['m_TexEnvs']}
        shp = m['m_Shader']
        if shp['m_FileID'] != 0 or shp['m_PathID'] not in mobjs: raise NichtUmgesetzt('Shader liegt nicht im Material-Buendel')
        shname = mobjs[shp['m_PathID']].read().m_ParsedForm.m_Name
        tp = tx['_MainTex']['m_Texture']
        if tp['m_FileID'] != 0 or tp['m_PathID'] not in mobjs: raise NichtUmgesetzt('Textur liegt nicht im Material-Buendel')
        im = np.array(mobjs[tp['m_PathID']].read().image.convert('RGBA'), np.float32) / 255.0
        self.tex = im; self.shader = shname
        sb, db = int(fl.get('_BlendSrc', 0)), int(fl.get('_BlendDst', 0))
        mc = col.get('_Color', dict(r=1.0, g=1.0, b=1.0, a=1.0)); self.mat_col = np.array([mc['r'], mc['g'], mc['b']], np.float32)
        if shname == 'Techcross/Default' and (sb, db) == (1, 1): self.mode = 'add'
        elif shname == 'Mobile/Particles/Alpha Blended' and (sb, db) == (5, 10): self.mode = 'alpha'; self.mat_col = np.ones(3, np.float32)
        else: raise NichtUmgesetzt('Shader %s mit Blend %s/%s nicht umgesetzt' % (shname, sb, db))
        self.name = prefab.stem; self._cache = {}

    def teilchen(self, seed):
        if seed in self._cache: return self._cache[seed]
        rs = np.random.RandomState(seed)
        n_c = int(self.rate * self.dur); births = [k / self.rate for k in range(n_c)]
        for t_, c_ in self.bursts: births += [t_] * int(c_)
        births = np.array(sorted(births), np.float64)[: self.max_particles]; n = len(births)
        th = rs.uniform(0.0, 2 * np.pi, n); cx_, cy_ = np.cos(th), np.sin(th)
        px = self.radius * self.shape_scale[0] * cx_; py = self.radius * self.shape_scale[1] * cy_      # Rand des Kreises (radiusThickness 0), Skalierung auf die Lage
        dn = np.hypot(self.shape_scale[0] * cx_, self.shape_scale[1] * cy_); dirx, diry = self.shape_scale[0] * cx_ / dn, self.shape_scale[1] * cy_ / dn      # libunity: gleiche Matrix R*S auf Richtung, danach normalisiert
        sp = rs.uniform(self.speed[0], self.speed[1], n); sz = rs.uniform(self.size[0], self.size[1], n)
        P = dict(b=births, p=np.stack([px, py], 1), d=np.stack([dirx, diry], 1), v=sp, s=sz); self._cache[seed] = P
        return P

    def ende(self):
        return self.dur + self.life

    def particles_looped(self, seed, upto):
        """Looping emission (game: AdvBehaviourEffectAnimationManager.PlayShurikenEffect 0x2BBFC2C calls EffectController.Play(name, isLoop=true)
        -> ParticleEffect.SetLoop 0x2ABE518 -> ParticleSystem.main.loop = true, for every Kind-1 effect regardless of the script's loop flag):
        the emission schedule of one cycle (rateOverTime + bursts over lengthInSec) repeats every cycle; maxNumParticles caps the particles alive at once.
        Random start values are drawn per particle in birth order from the same seed. Returns arrays for all births up to time `upto`."""
        key = ('loop', seed)
        P = self._cache.get(key)
        if P is not None and P['upto'] >= upto: return P
        n_c = int(self.rate * self.dur); one = [k / self.rate for k in range(n_c)]
        for t_, c_ in self.bursts: one += [t_] * int(c_)
        one = sorted(one); cycles = int(np.floor(upto / self.dur)) + 1 if self.dur > 0 else 1
        cand = np.array([c * self.dur + b for c in range(cycles) for b in one], np.float64)
        births = []; alive = []      # cap on simultaneously living particles (Unity: no emission while maxParticles are alive)
        import heapq
        for b in cand:
            while alive and alive[0] <= b: heapq.heappop(alive)
            if len(alive) >= self.max_particles: continue
            births.append(b); heapq.heappush(alive, b + self.life)
        births = np.array(births, np.float64); n = len(births); rs = np.random.RandomState(seed)
        th = rs.uniform(0.0, 2 * np.pi, n); cx_, cy_ = np.cos(th), np.sin(th)
        px = self.radius * self.shape_scale[0] * cx_; py = self.radius * self.shape_scale[1] * cy_
        dn = np.hypot(self.shape_scale[0] * cx_, self.shape_scale[1] * cy_); dirx, diry = self.shape_scale[0] * cx_ / dn, self.shape_scale[1] * cy_ / dn
        sp = rs.uniform(self.speed[0], self.speed[1], n); sz = rs.uniform(self.size[0], self.size[1], n)
        P = dict(b=births, p=np.stack([px, py], 1), d=np.stack([dirx, diry], 1), v=sp, s=sz, upto=cycles * self.dur); self._cache[key] = P
        return P

    def draw(self, tt, fr, px_per_unit, cx, cy, seed, ui=None, loop=False):
        """Zeichnet in fr (H,W,3 float32): tt = Zeit seit Start, px_per_unit = Pixel je Welt-Einheit (Kamera ortho. Groesse 5 -> Bildhoehe / 10), (cx, cy) = Pixel der Effekt-Mitte.
        loop=True: looping emission as the game plays it (see particles_looped); runs until the effect is stopped."""
        if tt < 0 or (not loop and tt >= self.ende()): return fr
        if ui is not None and ui != (self.mode == 'add'): raise NichtUmgesetzt('Effekt-Material (AdvEffectType._isUseUiDefaultMaterial = %s) passt nicht zum Shader-Modus %s' % (ui, self.mode))      # ui: RawImage-Material Add (One/One); sonst RT-Shader (One/SrcAlpha, Alpha = Durchlaessigkeit)
        H, W = fr.shape[:2]
        # Unity (Staff-Code): m_MaxParticleSize begrenzt NUR die halbe Breite (hsize, Anteil der Viewport-Hoehe), nie die Laenge. Unter jeder Auslegung (voll oder halb, Hoehe oder halbe Hoehe) greift es nur, wenn Groesse > Grenze/2 waere -> sonst Abbruch.
        if self.size[1] > self.max_part * (H / px_per_unit) * 0.5: raise NichtUmgesetzt('Groesse %.3f koennte durch m_MaxParticleSize %.3f begrenzt werden (Regel nicht belegt)' % (self.size[1], self.max_part))
        P = self.particles_looped(seed, tt) if loop else self.teilchen(seed); age = tt - P['b']; ok = (age >= 0) & (age < self.life)
        if not ok.any(): return fr
        idx = np.nonzero(ok)[0]; ids, ws = [], []
        for i in idx:
            a = age[i]; d = P['d'][i]; pos = P['p'][i] + d * P['v'][i] * a; sz = P['s'][i]
            L = sz * self.len_scale + P['v'][i] * self.vel_scale; Wd = sz                # Unity-Engine (Staff-Code): Laenge = lengthScale*Groesse + velocityScale*|v|, Breite = Groesse (2*hsize)
            hi = self.pivot_y * sz; lo = hi - L                                          # Kopf = Position + v*pivot.y*Groesse (vorwaerts), Schwanz = Kopf - v*Laenge
            rgb, al = self.grad(a / self.life); cc = rgb * self.start_col * self.mat_col; aa = al * self.start_a
            n_l = max(2, int(np.ceil((hi - lo) * px_per_unit))); n_w = max(1, int(np.ceil(Wd * px_per_unit)))
            u = (np.arange(n_l) + 0.5) / n_l; v = (np.arange(n_w) + 0.5) / n_w
            along = lo + (hi - lo) * u; across = (v - 0.5) * Wd
            X = pos[0] + d[0] * along[:, None] - d[1] * across[None, :]; Y = pos[1] + d[1] * along[:, None] + d[0] * across[None, :]
            sx = np.rint(cx + X * px_per_unit - 0.5).astype(np.int64); sy = np.rint(cy - Y * px_per_unit - 0.5).astype(np.int64)
            m = (sx >= 0) & (sx < W) & (sy >= 0) & (sy < H)
            if not m.any(): continue
            tu = np.clip((np.broadcast_to((1.0 - u)[:, None], X.shape) * self.tex.shape[1]).astype(np.int64), 0, self.tex.shape[1] - 1)      # Textur-Spalte laeuft entlang der Laenge (Kopf = links)
            tv = np.clip((np.broadcast_to(v[None, :], X.shape) * self.tex.shape[0]).astype(np.int64), 0, self.tex.shape[0] - 1)           # Textur-Zeile quer (links der Flugrichtung = unten)
            t = self.tex[tv[m], tu[m]]
            if self.mode == 'add':
                w = t[:, :3] * cc[None, :]; ids.append(sy[m] * W + sx[m]); ws.append(w.astype(np.float32))
            else:
                ids.append(sy[m] * W + sx[m]); ws.append(np.concatenate([(t[:, :3] * cc[None, :]), np.clip(t[:, 3:4] * aa, 0.0, 1.0)], 1).astype(np.float32))      # Farbe + Alpha je Bildpunkt
        if not ids: return fr
        if self.mode == 'add':
            ids = np.concatenate(ids); ws = np.concatenate(ws)
            acc = np.stack([np.bincount(ids, weights=ws[:, k], minlength=H * W) for k in range(3)], -1).reshape(H, W, 3).astype(np.float32)
            return np.clip(fr + np.clip(acc, 0.0, 1.0), 0.0, 1.0)      # Render-Textur (8 Bit) begrenzt auf 1, dann RawImage Add (One/One)
        # Alpha-Mischung in der Render-Textur (Shader-Zustand aus den Spieldaten, Mobile/Particles/Alpha Blended: Farbe UND Alpha mit SrcAlpha/OneMinusSrcAlpha;
        # Kamera-Hintergrund (0,0,0,1)): RGB' = c*a + RGB*(1-a), Alpha' = a*a + Alpha*(1-a), teilchenweise in Feldreihenfolge; RawImage forRenderTexture/RawImage/Default (One/SrcAlpha): Bild = Hintergrund*Alpha_RT + RGB_RT
        rgb = np.zeros((H * W, 3), np.float32); al = np.ones(H * W, np.float32)
        for ii, ww in zip(ids, ws):
            a_ = ww[:, 3]; rgb[ii] = ww[:, :3] * a_[:, None] + rgb[ii] * (1.0 - a_)[:, None]; al[ii] = a_ * a_ + al[ii] * (1.0 - a_)
        return np.clip(fr * al.reshape(H, W, 1) + rgb.reshape(H, W, 3), 0.0, 1.0)


def seed_fuer(szene, t, name):
    return zlib.crc32(('%s|%.4f|%s' % (szene, t, name)).encode('utf-8')) & 0x7fffffff
