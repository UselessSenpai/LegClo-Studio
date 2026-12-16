"""Kapitelkarte ("Ch. 1 / Legend") aus den Spieldateien: Prefab UIQuestIntroTitleCall + Animator-Clip + Sprites (APK data.unity3d) und
TextMeshPro-Schrift FOT-HummingStd-B (resource/font/textmeshpro/fontasset/fot-hummingstd-b).

  extract(apk_data, font_asset, out_dir)   einmalig: liest Prefab, Animation, Sprites, Schrift und schreibt sie nach out_dir
  Card(out_dir, W, H).frame(t, chapter, title) -> BGR uint8   Bild der Karte zum Zeitpunkt t (0..6 s)
  render(out_mp4, out_dir, chapter, title, W, H, fps)            komplette Karte als Video (ohne Ton)
Texte (chapter/title) stehen nicht in den Dateien (Server-Daten): "Ch. N" kommt aus dem Spielcode, der Titel aus der eingebauten Tabelle CHAPTER_TITLES (Webquelle), keine Datei noetig.
  frame_pm(t, chapter, title)  -> vormultipliziertes RGBA (float) zum Ueberblenden im Story-Renderer"""
import json, math, os, struct, subprocess, sys, zlib
from pathlib import Path

import numpy as np


def _uni(rng, d):
    lo, hi = sorted((d['a'], d['b']))
    return rng.uniform(lo, hi)


def _imread(path, flags=1):
    """cv2.imread, aber auch mit Pfaden, die die Windows-ANSI-Codepage nicht kennt (z. B. Vollbreite-Zeichen wie '＆' in sd_andromeda＆cassiopeia.png): Bytes lesen und dekodieren."""
    import cv2
    try:
        return cv2.imdecode(np.fromfile(str(path), np.uint8), flags)
    except Exception:
        return None

def cv2_imread_rgba(path):
    import cv2
    im = _imread(str(path), cv2.IMREAD_UNCHANGED)
    im = cv2.cvtColor(im, cv2.COLOR_BGRA2RGBA).astype(np.float32) / 255.0
    return im

CANVAS_H = 720.0                 # Referenzhoehe der Spiel-UI (Skalierung 1080/720 = 1,5)
PROP_NAMES = ['m_AnchoredPosition', 'm_SizeDelta', 'm_LocalScale', 'm_LocalPosition', 'm_AnchorMin', 'm_AnchorMax']
CLIP_NAME_ID = 2947              # resources.assets: AnimationClip "QuestIntroTitleCall" (Standardkarte)


# ----------------------------------------------------------------------------------------------- Auslesen
def extract(apk_data, font_asset, out_dir):
    import UnityPy
    from PIL import Image
    out = Path(out_dir); (out / "sprites").mkdir(parents=True, exist_ok=True)
    env = UnityPy.load(str(apk_data))
    byid = {(o.assets_file.name, o.path_id): o for o in env.objects}
    files = {o.assets_file.name: o.assets_file for o in env.objects}

    def ext(fn, fid):
        if fid == 0:
            return fn
        base = os.path.basename(files[fn].externals[fid - 1].path)
        return next((k for k in files if os.path.basename(k) == base or k.endswith(base)), None)
    root = next(o for o in env.objects if o.type.name == "GameObject" and o.read().m_Name == "UIQuestIntroTitleCall")
    fn = root.assets_file.name

    def tt(o):
        try:
            return o.read_typetree()
        except Exception:
            return None

    def script_name(raw):
        f = ext(fn, struct.unpack_from("<i", raw, 16)[0])
        o = byid.get((f, struct.unpack_from("<q", raw, 20)[0])) if f else None
        return o.read().m_ClassName if o else "?"
    sprites = {}

    def sprite_of(fid, pid):
        f = ext(fn, fid)
        o = byid.get((f, pid)) if f else None
        if o is None:
            return None
        r = o.read()
        if r.m_Name not in sprites:
            rd = r.m_RD; off = rd.textureRectOffset
            im = r.image
            W, H = int(r.m_Rect.width), int(r.m_Rect.height)
            full = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            full.paste(im, (int(round(off.x)), H - int(round(off.y)) - im.size[1]))
            full.save(out / "sprites" / f"{r.m_Name}.png")
            sprites[r.m_Name] = dict(w=W, h=H, border=[r.m_Border.x, r.m_Border.y, r.m_Border.z, r.m_Border.w])
        return r.m_Name

    def node(go, path=""):
        g = go.read()
        p = (path + "/" + g.m_Name) if path else g.m_Name
        n = dict(name=g.m_Name, path=p, active=bool(g.m_IsActive), kids=[], comps=[])
        for c in g.m_Component:
            ob = byid[(fn, c.component.path_id)]
            t = ob.type.name
            d = tt(ob) if t in ("RectTransform", "Transform", "CanvasGroup") else None
            if t in ("RectTransform", "Transform"):
                n["rt"] = {k: d.get(k) for k in ("m_LocalRotation", "m_LocalPosition", "m_LocalScale", "m_AnchorMin", "m_AnchorMax", "m_AnchoredPosition", "m_SizeDelta", "m_Pivot")}
                for ch in d["m_Children"]:
                    cgo = byid[(fn, tt(byid[(fn, ch["m_PathID"])])["m_GameObject"]["m_PathID"])]
                    n["kids"].append(node(cgo, p))
            elif t == "MonoBehaviour":
                raw = ob.get_raw_data(); s = script_name(raw)
                e = dict(cls=s)
                if len(raw) == 136:        # UI.Image
                    mf, mp = struct.unpack_from("<iq", raw, 32)
                    e.update(cls="Image", color=list(struct.unpack_from("<4f", raw, 44)),
                             sprite=sprite_of(*struct.unpack_from("<iq", raw, 88)), type=struct.unpack_from("<i", raw, 100)[0],
                             ppu=struct.unpack_from("<f", raw, 132)[0])
                    if mp:                                   # eigenes Material (Techcross/Standard): Textur-Kachelung/Spiegelung (_MainTex Scale/Offset, Wrap = Mirror)
                        mo = byid.get((ext(fn, mf), mp))
                        if mo is not None:
                            mt = mo.read(); tex = dict(mt.m_SavedProperties.m_TexEnvs).get("_MainTex")
                            wrap = 0
                            if tex is not None and tex.m_Texture.m_PathID:
                                tob = byid.get((ext(fn, tex.m_Texture.m_FileID), tex.m_Texture.m_PathID))
                                if tob is not None:
                                    wrap = tob.read_typetree()["m_TextureSettings"]["m_WrapU"]
                            if tex is not None:
                                e.update(tex_scale=[tex.m_Scale.x, tex.m_Scale.y], tex_offset=[tex.m_Offset.x, tex.m_Offset.y], wrap=wrap)
                elif s == "AlterSimpleAnimation":
                    v = lambda o_: struct.unpack_from("<f", raw, o_)[0]
                    e.update(anim_type=struct.unpack_from("<i", raw, 40)[0], rot_z=v(88), duration=v(128), delay=v(132), loop=struct.unpack_from("<i", raw, 140)[0])
                elif s == "HorizontalLayoutGroup":
                    e.update(pad_l=struct.unpack_from("<i", raw, 32)[0], pad_r=struct.unpack_from("<i", raw, 36)[0])
                elif s == "LayoutElement":
                    e.update(pref_w=struct.unpack_from("<f", raw, 36)[0])
                elif s == "TextMeshProUGUI":
                    sh = 24 if len(raw) == 524 else 0          # das Kapitelfeld hat 24 Byte mehr (Layout verschoben)
                    e.update(font_size=struct.unpack_from("<f", raw, 284 + sh)[0], color=list(raw[140 + sh:144 + sh]))
                n["comps"].append(e)
            elif t == "CanvasGroup":
                n["comps"].append(dict(cls="CanvasGroup", alpha=d["m_Alpha"]))
            else:
                n["comps"].append(dict(cls=t))
        return n
    tree = node(root)
    # Animation
    clipo = byid[("resources.assets", CLIP_NAME_ID)]
    ct = clipo.read_typetree()
    crc = {}

    def reg(n, rel=""):
        for k in n["kids"]:
            pp = (rel + "/" + k["name"]) if rel else k["name"]
            crc[zlib.crc32(pp.encode())] = pp
            reg(k, pp)
    reg(tree)
    attrs = {zlib.crc32(f"{pre}.{ax}".encode()): f"{pre}.{ax}" for pre in PROP_NAMES for ax in "xyzw"}
    attrs.update({zlib.crc32(c.encode()): c for c in ("m_Alpha", "m_Color.a", "m_Color.r", "m_Color.g", "m_Color.b", "m_IsActive", "m_fontColor.a", "m_fontColor.r", "m_fontColor.g", "m_fontColor.b")})
    rows, ci = [], 0
    for x in ct["m_ClipBindingConstant"]["genericBindings"]:
        if x["typeID"] == 4:
            n_ = 3 if x["attribute"] in (1, 3, 4) else 4 if x["attribute"] == 2 else 1
            name = {1: "position", 3: "scale", 4: "euler", 2: "rotation"}.get(x["attribute"], "?")
        else:
            n_ = 1; name = attrs.get(x["attribute"], "?%d" % x["attribute"])
        rows.append(dict(path=crc.get(x["path"], "") if x["path"] else "", type=x["typeID"], prop=name, cur=ci, n=n_))
        ci += n_
    cl = ct["m_MuscleClip"]["m_Clip"]["data"]
    data = cl["m_StreamedClip"]["data"]
    raw = struct.pack("<%dI" % len(data), *data)
    frames, o = [], 0
    while o < len(raw):
        tm, nk = struct.unpack_from("<fI", raw, o); o += 8
        keys = []
        for _ in range(nk):
            idx = struct.unpack_from("<I", raw, o)[0]; co = struct.unpack_from("<4f", raw, o + 4); o += 20
            keys.append([idx, [float(v) for v in co]])
        frames.append([tm, keys])
    clip = dict(rows=rows, frames=frames, const=list(cl["m_ConstantClip"]["data"]), ncurves=cl["m_StreamedClip"]["curveCount"], stop=ct["m_MuscleClip"]["m_StopTime"])
    # Schrift: Atlas (Alpha8-SDF) + Glyphen
    fenv = UnityPy.load(str(font_asset))
    for ob in fenv.objects:
        if ob.type.name == "Texture2D":
            r = ob.read(); a = np.array(r.image)[..., 3]
            Image.fromarray(a).save(out / "font_atlas.png")
        elif ob.type.name == "MonoBehaviour":
            t = ob.read_typetree()
            if "m_GlyphTable" not in t:
                continue
            gl = {g["m_Index"]: g for g in t["m_GlyphTable"]}
            chars = {}
            for c in t["m_CharacterTable"]:
                g = gl.get(c["m_GlyphIndex"])
                if g:
                    chars[str(c["m_Unicode"])] = dict(m=g["m_Metrics"], r=g["m_GlyphRect"])
            font = dict(face=t["m_FaceInfo"], pad=t["m_AtlasPadding"], w=t["m_AtlasWidth"], h=t["m_AtlasHeight"], chars=chars)
            json.dump(font, open(out / "font.json", "w"))
    _extract_particles(env, byid, root, out)
    json.dump(tree, open(out / "tree.json", "w"))
    json.dump(clip, open(out / "clip.json", "w"))
    json.dump(sprites, open(out / "sprites.json", "w"))
    return out


def _extract_particles(env, byid, root, out):
    """Partikelsysteme (Funkeln, Kreise) der Karte: Parameter + Texturen (CommonStarAdd02/03, CommonCircle512)."""
    from PIL import Image
    fn = root.assets_file.name
    (out / "particles").mkdir(exist_ok=True)

    def mm(v):                       # MinMaxCurve -> (min, max) fuer Konstante/zwei Konstanten, sonst Kurve
        st = v["minMaxState"]
        if st == 0:
            return dict(a=v["scalar"], b=v["scalar"])
        if st == 3:
            return dict(a=v["minScalar"], b=v["scalar"])
        return dict(a=v["scalar"], b=v["scalar"], curve=[(k["time"], k["value"]) for k in v["maxCurve"]["m_Curve"]])
    res = {}

    def walk(go, path=""):
        g = go.read(); p = (path + "/" + g.m_Name) if path else g.m_Name
        ps = rend = None
        for c in g.m_Component:
            ob = byid[(fn, c.component.path_id)]
            if ob.type.name == "ParticleSystem":
                ps = ob.read_typetree()
            elif ob.type.name == "ParticleSystemRenderer":
                rend = ob.read_typetree()
        if ps:
            I, Sh, E, C = ps["InitialModule"], ps["ShapeModule"], ps["EmissionModule"], ps["ColorModule"]
            mat = byid[(fn, rend["m_Materials"][0]["m_PathID"])].read()
            tex = dict(mat.m_SavedProperties.m_TexEnvs)["_MainTex"].m_Texture.read()
            tex.image.save(out / "particles" / f"{tex.m_Name}.png")
            gr = C["gradient"]["maxGradient"] if C.get("enabled") else None
            d = dict(path=p, duration=ps["lengthInSec"], looping=bool(ps["looping"]), prewarm=bool(ps["prewarm"]), local=ps["moveWithTransform"] == 0,
                     life=mm(I["startLifetime"]), speed=mm(I["startSpeed"]), size=mm(I["startSize"]), gravity=mm(I["gravityModifier"])["a"],
                     start_color=[I["startColor"]["minColor"], I["startColor"]["maxColor"]],
                     rate=E["rateOverTime"]["scalar"], bursts=[dict(time=b["time"], count=b["countCurve"]["scalar"]) for b in E["m_Bursts"]],
                     shape=dict(type=Sh["type"], angle=Sh["angle"], radius=Sh["radius"]["value"], scale=Sh["m_Scale"], rot=Sh["m_Rotation"]),
                     size_curve=(mm(ps["SizeModule"]["curve"]).get("curve") if ps["SizeModule"].get("enabled") else None),
                     noise=(ps["NoiseModule"]["strength"]["scalar"] if ps["NoiseModule"].get("enabled") else 0.0),
                     sub=[s_["emitter"]["m_PathID"] for s_ in ps["SubModule"]["subEmitters"]] if ps["SubModule"].get("enabled") else [],
                     texture=tex.m_Name, additive="Additive" in mat.m_Shader.read().m_ParsedForm.m_Name, pid=go.path_id,
                     rot_q=byid[(fn, [c.component.path_id for c in g.m_Component if byid[(fn, c.component.path_id)].type.name in ("Transform", "RectTransform")][0])].read_typetree()["m_LocalRotation"],
                     pos=byid[(fn, [c.component.path_id for c in g.m_Component if byid[(fn, c.component.path_id)].type.name in ("Transform", "RectTransform")][0])].read_typetree()["m_LocalPosition"])
            if gr:
                d["grad"] = dict(colors=[(gr["ctime%d" % i] / 65535.0, gr["key%d" % i]["r"], gr["key%d" % i]["g"], gr["key%d" % i]["b"]) for i in range(gr.get("m_NumColorKeys", 2))],
                                 alphas=[(gr["atime%d" % i] / 65535.0, gr["key%d" % i]["a"]) for i in range(gr.get("m_NumAlphaKeys", 2))])
            res[p] = d
        for c in g.m_Component:
            ob = byid[(fn, c.component.path_id)]
            if ob.type.name in ("RectTransform", "Transform"):
                for ch in ob.read_typetree()["m_Children"]:
                    walk(byid[(fn, byid[(fn, ch["m_PathID"])].read_typetree()["m_GameObject"]["m_PathID"])], p)
    walk(root)
    json.dump(res, open(out / "particles.json", "w"), default=str)


# ----------------------------------------------------------------------------------------------- Animation
class Clip:
    def __init__(self, d):
        self.rows = d["rows"]; self.nc = d["ncurves"]; self.const = d["const"]; self.stop = d["stop"]
        self.keys = {}
        for tm, ks in d["frames"]:
            for idx, co in ks:
                self.keys.setdefault(idx, []).append((tm, co))
        self.vals = {}                                   # (pfad, eigenschaft) -> [kurvenindex, ...]
        for r in self.rows:
            self.vals[(r["path"], r["prop"])] = list(range(r["cur"], r["cur"] + r["n"]))

    def curve(self, idx, t):
        ks = self.keys.get(idx)
        if not ks:
            return self.const[idx - self.nc] if idx >= self.nc and idx - self.nc < len(self.const) else 0.0
        k = ks[0]
        for e in ks:
            if e[0] <= t:
                k = e
            else:
                break
        tm, co = k
        if tm < -1e30:
            tm = 0.0
        dt = max(t - tm, 0.0)
        if not all(math.isfinite(c) for c in co):
            return co[3]
        return ((co[0] * dt + co[1]) * dt + co[2]) * dt + co[3]

    def get(self, path, prop, t):
        ids = self.vals.get((path, prop))
        return None if ids is None else [self.curve(i, t) for i in ids]


# ----------------------------------------------------------------------------------------------- Zeichnen
def _mat(tx=0.0, ty=0.0, sx=1.0, sy=1.0, rot=0.0):
    c, s = math.cos(rot), math.sin(rot)
    return np.array([[c * sx, -s * sy, tx], [s * sx, c * sy, ty], [0, 0, 1.0]])


class Card:
    def __init__(self, data_dir, W=2424, H=1080):
        import cv2
        self.cv2 = cv2
        d = Path(data_dir)
        self.tree = json.load(open(d / "tree.json"))
        self.clip = Clip(json.load(open(d / "clip.json")))
        self.sp_meta = json.load(open(d / "sprites.json"))
        self.sp = {}
        for n in self.sp_meta:
            im = _imread(str(d / "sprites" / f"{n}.png"), cv2.IMREAD_UNCHANGED)
            im = cv2.cvtColor(im, cv2.COLOR_BGRA2RGBA).astype(np.float32) / 255.0
            im[..., :3] *= im[..., 3:4]                  # vormultipliziert
            self.sp[n] = im
        self.font = json.load(open(d / "font.json"))
        self.atlas = _imread(str(d / "font_atlas.png"), cv2.IMREAD_UNCHANGED).astype(np.float32) / 255.0
        self.W, self.H = W, H
        self.S = H / CANVAS_H
        self.CW = W / self.S                              # Leinwandbreite in Einheiten
        self._load_particles(d)
        self.text_pos = {}                                # Textfeld -> (x_mitte, grundlinie) in Leinwandeinheiten
        self.anims = []
        self.loop_t0 = 15.0                                # Startversatz der Dauerdrehungen (AlterSimpleAnimation) gegenueber der Animationszeit

    # Hilfen
    def _cv(self, path, prop, t, default):
        v = self.clip.get(path, prop, t)
        return default if v is None else v

    def frame_pm(self, t, chapter="Ch. 1", title="Legend"):
        """Karte als vormultipliziertes RGBA (float, RGB-Reihenfolge): fuer Ueberblendung ueber ein darunterliegendes Bild"""
        self.canvas = np.zeros((self.H, self.W, 4), np.float32)
        self.t = t; self.texts = {"TitleCallChapterText(TMP)": chapter, "TitleCallMainText(TMP)": title}
        root = _mat(self.W / 2, self.H / 2, self.S, -self.S)
        self._node(self.tree, "", root, (self.CW, CANVAS_H), 1.0, 1.0, is_root=True)
        self._particles(t)
        return self.canvas

    def frame(self, t, chapter="Ch. 1", title="Legend"):
        self.canvas = np.zeros((self.H, self.W, 4), np.float32)
        self.t = t; self.texts = {"TitleCallChapterText(TMP)": chapter, "TitleCallMainText(TMP)": title}
        S = self.S
        root = _mat(self.W / 2, self.H / 2, S, -S)         # Leinwand (y nach oben, Ursprung Mitte) -> Bildpunkte
        self._node(self.tree, "", root, (self.CW, CANVAS_H), 1.0, 1.0, is_root=True)
        self._particles(t)
        cv = self.canvas
        rgb = cv[..., :3] + (1 - cv[..., 3:4]) * 0.0      # Karte deckt voll (Hintergrund)
        return (np.clip(rgb[..., ::-1], 0, 1) * 255 + 0.5).astype(np.uint8)


    # ----- Partikel (Funkeln der Kapitelkarte): Parameter aus den ParticleSystem-Komponenten, Zufall deterministisch je Teilchen
    k_pos = 110.0                       # Spieleinheiten -> Leinwandeinheiten (Weltmassstab der Partikel im Prefab)
    k_size = 55.0

    def _load_particles(self, d):
        self.ps = json.load(open(d / "particles.json"))
        for p in self.ps.values():
            p["path"] = p["path"].split("/", 1)[1]                        # Pfad relativ zur Wurzel (wie in der Animation)
        self.ps_tex = {}
        for p in self.ps.values():
            im = cv2_imread_rgba(d / "particles" / (p["texture"] + ".png"))
            self.ps_tex[p["texture"]] = im
        self._ps_cache = {}

    def _ps_active_from(self, path):
        for i in range(0, 700):
            v = self.clip.get(path, "m_IsActive", i * 0.01)
            if v is not None and v[0] > 0.5:
                return i * 0.01
        return None

    def _ps_emitter_pos(self, p, t):
        v = self.clip.get(p["path"], "position", t)
        base = p["pos"]
        if v and len(v) >= 2:
            return v[0], v[1]
        return base["x"], base["y"]

    def _ps_particles(self, name, t0_override=None):
        """Teilchenliste eines Systems (Geburt, Lebensdauer, Start-Offset, Richtung, Groesse) - fest, nur vom Zufallsstart abhaengig."""
        key = (name, t0_override)
        if key in self._ps_cache:
            return self._ps_cache[key]
        p = self.ps[name]; rng = np.random.default_rng(abs(hash(p["texture"])) % (2 ** 31) if False else sum(map(ord, p["texture"])))
        t_on = t0_override if t0_override is not None else self._ps_active_from(p["path"])
        if t_on is None:
            self._ps_cache[key] = []; return []
        if p["looping"] and p["prewarm"]:
            t_on = t_on - p["life"]["b"]
        births = [t_on + b["time"] for b in p["bursts"] for _ in range(int(round(b["count"])))]
        dur = p["duration"] if not p["looping"] else 9.0 + p["life"]["b"]
        if p["rate"] > 0:
            n = int(dur * p["rate"]); births += [t_on + (i + 0.5) / p["rate"] for i in range(n)]
        sh = p["shape"]; ang = math.radians(sh["rot"]["y"]); out = []
        for tb in births:
            L = _uni(rng, p["life"]); v = _uni(rng, p["speed"]) * self.k_pos
            sz = _uni(rng, p["size"]) * self.k_size
            if sh["type"] == 4:                                      # Kegel: Achse +z, um y gedreht; Streuung bis angle
                r = sh["radius"] * self.k_pos * math.sqrt(rng.uniform()); ph = rng.uniform(0, 2 * math.pi)
                off = np.array([0.0, r * math.sin(ph)]) + 0.0
                a = math.radians(sh["angle"]) * math.sqrt(rng.uniform()); ph2 = rng.uniform(0, 2 * math.pi)
                dz, dy, dx = math.cos(a), math.sin(a) * math.sin(ph2), math.sin(a) * math.cos(ph2)
                d = np.array([dz * math.sin(ang) + dx * math.cos(ang), dy])      # z -> (sin ang, ..); x -> (cos ang, ..)
            else:                                                    # Kugel
                R = sh["radius"] * sh["scale"]["x"] * self.k_pos * (1.0 if sh["scale"]["x"] > 1 else 1.0)
                u = rng.normal(size=3); u /= np.linalg.norm(u) + 1e-9; rr = R * rng.uniform() ** (1 / 3)
                off = u[:2] * rr; d = u[:2] / (np.linalg.norm(u[:2]) + 1e-9)
            out.append(dict(tb=tb, L=L, v=v, sz=sz, off=off, d=d, ph=rng.uniform(0, 6.28), cs=rng.uniform()))
        self._ps_cache[key] = out
        return out

    def _ps_draw(self, name, t, parts, origin_of=None):
        cv2 = self.cv2; p = self.ps[name]; S = self.S
        tex = self.ps_tex[p["texture"]]; add = p["additive"]; grad = p.get("grad")
        sc = p["size_curve"]
        act = self.clip.get(p["path"], "m_IsActive", t)
        if act is not None and act[0] <= 0.5:
            return                                          # GameObject deaktiviert -> Teilchen verschwinden sofort (wie in Unity)
        for q in parts:
            age = t - q["tb"]
            if age < 0 or age > q["L"]:
                continue
            u = age / q["L"]
            ex, ey = self._ps_emitter_pos(p, t) if origin_of is None else origin_of(q)
            pos = np.array([ex, ey]) + q["off"] + q["d"] * q["v"] * age
            if p["noise"]:
                pos = pos + p["noise"] * self.k_pos * 0.3 * np.array([math.sin(q["ph"] + age * 2.1), math.cos(q["ph"] * 1.3 + age * 1.7)])
            pos[1] += p["gravity"] * (-9.81) * age * age * 0.5 * self.k_pos * -1.0 if p["gravity"] else 0.0
            size = q["sz"] * (np.interp(u, [c[0] for c in sc], [c[1] for c in sc]) if sc else 1.0)
            if size * S < 0.7:
                continue
            col = np.array([1.0, 1.0, 1.0]); al = 1.0
            if grad:
                cs = grad["colors"]; col = np.array([np.interp(u, [c[0] for c in cs], [c[i + 1] for c in cs]) for i in range(3)])
                als = grad["alphas"]; al = float(np.interp(u, [a[0] for a in als], [a[1] for a in als]))
            if not add:
                c0, c1 = p["start_color"][0], p["start_color"][1]
                mix = q["cs"]; col = col * np.array([c0["r"] + (c1["r"] - c0["r"]) * mix, c0["g"] + (c1["g"] - c0["g"]) * mix, c0["b"] + (c1["b"] - c0["b"]) * mix])
            self._blit(tex, pos, size, col, al, add)

    def _blit(self, tex, pos, size, col, al, add):
        cv2 = self.cv2; S = self.S
        px = int(round(size * S)); px = max(px, 1)
        cx = self.W / 2 + pos[0] * S; cy = self.H / 2 - pos[1] * S
        x0 = int(round(cx - px / 2)); y0 = int(round(cy - px / 2))
        if x0 >= self.W or y0 >= self.H or x0 + px <= 0 or y0 + px <= 0:
            return
        key = (id(tex), px)
        sp = self._ps_cache.get(key)
        if sp is None:
            sp = cv2.resize(tex, (px, px), interpolation=cv2.INTER_AREA if px < tex.shape[1] else cv2.INTER_LINEAR); self._ps_cache[key] = sp
        xs0, ys0 = max(x0, 0), max(y0, 0); xs1, ys1 = min(x0 + px, self.W), min(y0 + px, self.H)
        sub = sp[ys0 - y0:ys1 - y0, xs0 - x0:xs1 - x0]
        cv = self.canvas[ys0:ys1, xs0:xs1]
        rgb = sub[..., :3] * col[None, None, :] * al
        if add:
            cv[..., :3] += rgb; cv[..., 3] = np.clip(cv[..., 3] + 0.0, 0, 1)
        else:
            a = sub[..., 3:4] * al
            cv[..., :3] = rgb * 1.0 * (1.0) * 0 + (sub[..., :3] * col[None, None, :]) * a + cv[..., :3] * (1 - a)
            cv[..., 3:4] = a + cv[..., 3:4] * (1 - a)

    def _particles(self, t):
        for name in self.ps:
            p = self.ps[name]
            parts = self._ps_particles(name)
            if p["sub"]:
                pass
            self._ps_draw(name, t, parts)
        # Unter-Emitter: bei Tod jedes Elternteilchens 2 Teilchen
        for name, p in self.ps.items():
            for sub in p["sub"]:
                child = next((n for n, q in self.ps.items() if q["pid"] == sub), None)
                if not child:
                    continue
                cp = self.ps[child]; rng = np.random.default_rng(7)
                for par in self._ps_particles(name):
                    td = par["tb"] + par["L"]
                    if td > t:
                        continue
                    ex, ey = self._ps_emitter_pos(p, td)
                    ppos = np.array([ex, ey]) + par["off"] + par["d"] * par["v"] * par["L"]
                    for j in range(int(round(cp["bursts"][0]["count"])) if cp["bursts"] else 1):
                        L = _uni(rng, cp["life"]); v = _uni(rng, cp["speed"]) * self.k_pos
                        u = rng.normal(size=2); u /= np.linalg.norm(u) + 1e-9
                        q = dict(tb=td, L=L, v=v, sz=_uni(rng, cp["size"]) * self.k_size, off=np.zeros(2), d=u, ph=rng.uniform(0, 6.28), cs=0.0, p0=ppos)
                        self._ps_draw_one(child, t, q)

    def _ps_draw_one(self, name, t, q):
        self._ps_draw(name, t, [q], origin_of=lambda q_: q_["p0"])

    def _blend(self, src_pm, alpha=1.0):
        self.canvas[...] = src_pm * alpha + self.canvas * (1 - src_pm[..., 3:4] * alpha)

    def _node(self, n, rel, parent_world, psize, calpha, _, is_root=False):
        t = self.t; cl = self.clip
        path = rel
        act = cl.get(path, "m_IsActive", t) if rel else None
        active = n["active"] if act is None else act[0] > 0.5
        if not active:
            return
        rt = n.get("rt")
        if rt is None or rt.get("m_AnchorMin") is None:
            return                                              # Partikel (kein RectTransform): separat
        amin = [rt["m_AnchorMin"]["x"], rt["m_AnchorMin"]["y"]]; amax = [rt["m_AnchorMax"]["x"], rt["m_AnchorMax"]["y"]]
        for i, ax in enumerate("xy"):
            v = cl.get(path, f"m_AnchorMin.{ax}", t); amin[i] = v[0] if v else amin[i]
            v = cl.get(path, f"m_AnchorMax.{ax}", t); amax[i] = v[0] if v else amax[i]
        sd = [rt["m_SizeDelta"]["x"], rt["m_SizeDelta"]["y"]]
        for i, ax in enumerate("xy"):
            v = cl.get(path, f"m_SizeDelta.{ax}", t); sd[i] = v[0] if v else sd[i]
        ap = [rt["m_AnchoredPosition"]["x"], rt["m_AnchoredPosition"]["y"]]
        pv = [rt["m_Pivot"]["x"], rt["m_Pivot"]["y"]]
        size = [(amax[0] - amin[0]) * psize[0] + sd[0], (amax[1] - amin[1]) * psize[1] + sd[1]]
        if any(c["cls"] == "Image" for c in n["comps"]) and any(c["cls"] == "ContentSizeFitter" for c in n["comps"]):
            tw = 0.0                                              # ContentSizeFitter: Breite = max(LayoutElement.preferredWidth, Text + Rand)
            for k in n["kids"]:
                for kc in k["comps"]:
                    if kc["cls"] == "TextMeshProUGUI" and self.texts.get(k["name"]):
                        ft = self.font; kk = kc["font_size"] / ft["face"]["m_PointSize"]
                        tw = sum(ft["chars"][str(ord(ch))]["m"]["m_HorizontalAdvance"] * kk for ch in self.texts[k["name"]])
                    for g in k["kids"]:
                        pass
            hl = next((c for c in n["comps"] if c["cls"] == "HorizontalLayoutGroup"), None)
            le = next((c for c in n["comps"] if c["cls"] == "LayoutElement"), None)
            if tw == 0.0:                                         # Text liegt eine Ebene tiefer (Maske)
                for k in n["kids"]:
                    for g in k["kids"]:
                        for kc in g["comps"]:
                            if kc["cls"] == "TextMeshProUGUI" and self.texts.get(g["name"]):
                                ft = self.font; kk = kc["font_size"] / ft["face"]["m_PointSize"]
                                tw = sum(ft["chars"][str(ord(ch))]["m"]["m_HorizontalAdvance"] * kk for ch in self.texts[g["name"]])
            w = tw + (hl["pad_l"] + hl["pad_r"] if hl else 0)
            if le and le.get("pref_w", -1) > 0:
                w = max(w, le["pref_w"])
            if w > 0:
                size[0] = w
        # Ankerpunkt: Mitte der Anker im Elternrechteck (Elternpivot als Ursprung; Eltern-Pivot ist in dieser UI immer 0,5)
        px = ((amin[0] + amax[0]) / 2 - 0.5) * psize[0] + ap[0]
        py = ((amin[1] + amax[1]) / 2 - 0.5) * psize[1] + ap[1]
        sc = [rt["m_LocalScale"]["x"], rt["m_LocalScale"]["y"]]
        v = cl.get(path, "scale", t) if rel else None
        if v:
            sc = [v[0], v[1]]
        q = rt.get("m_LocalRotation") or {}
        rz = 2.0 * math.atan2(q.get("z", 0.0) or 0.0, q.get("w", 1.0) or 1.0)      # Grundrotation (Quaternion, nur um z)
        v = cl.get(path, "euler", t) if rel else None
        if v:
            rz = math.radians(v[2])
        for c in n["comps"]:                                    # AlterSimpleAnimation: Dauerdrehung
            if c["cls"] == "AlterSimpleAnimation" and c.get("anim_type") == 2 and c.get("duration", 0) > 0 and c.get("rot_z"):
                rz += math.radians(c["rot_z"] * (((t + self.loop_t0) % c["duration"]) / c["duration"]))
        local = _mat(px, py, sc[0], sc[1], rz)
        world = parent_world @ local
        ca = calpha
        for c in n["comps"]:
            if c["cls"] == "CanvasGroup":
                v = cl.get(path, "m_Alpha", t)
                ca *= (v[0] if v else c["alpha"])
        # Rechteck des Knotens relativ zum Pivot
        x0, y0 = -pv[0] * size[0], -pv[1] * size[1]
        for c in n["comps"]:
            if c["cls"] == "Image":
                self._image(n, path, c, world, (x0, y0, size[0], size[1]), ca)
            elif c["cls"] == "TextMeshProUGUI":
                self._text(n, path, c, world, ca)
        for k in n["kids"]:
            kp = (rel + "/" + k["name"]) if rel else k["name"]
            self._node(k, kp, world, size, ca, 0)

    # ----- Bilder
    def _image(self, n, path, c, world, rect, ca):
        cv2 = self.cv2; t = self.t; S = self.S
        col = list(c["color"])
        for i, ax in enumerate("rgba"):
            v = self.clip.get(path, f"m_Color.{ax}", t)
            if v:
                col[i] = v[0]
        a = col[3] * ca
        if a <= 0.001 or rect[2] <= 0 or rect[3] <= 0:
            return
        x0, y0, w, h = rect
        name = c.get("sprite")
        if name is None:
            img = np.zeros((2, 2, 4), np.float32); img[...] = 1.0          # weisse Flaeche (Blitz) / Abdunkeln
            tex = img
        else:
            tex = self.sp[name]
        # lokales Bitmap in Pixeln (S Pixel je Einheit), danach per Affine auf die Leinwand
        bw, bh = max(int(math.ceil(w * S)), 1), max(int(math.ceil(h * S)), 1)
        if bw * bh > 40_000_000:
            return
        typ = c.get("type", 0)
        if name is None:
            loc = np.ones((1, 1, 4), np.float32); loc = cv2.resize(loc, (bw, bh), interpolation=cv2.INTER_NEAREST)
        elif typ == 2:
            loc = self._tiled(name, c, w, h, bw, bh)
        elif typ == 1:
            loc = self._sliced(name, w, h, bw, bh)
        elif c.get("tex_scale") and tuple(c["tex_scale"]) != (1.0, 1.0) or (c.get("tex_offset") and any(c["tex_offset"])):
            loc = self._mirror(tex, c, bw, bh)
        else:
            loc = cv2.resize(tex, (bw, bh), interpolation=cv2.INTER_AREA if bw < tex.shape[1] else cv2.INTER_LINEAR)
        tint = np.array([col[0], col[1], col[2], 1.0], np.float32)
        loc = loc * tint                                                      # vormultipliziert: rgb*tint, alpha unveraendert
        # Pixel (u,v) des Bitmaps -> Leinwandpunkt (x0+u/S, y0+h-v/S) -> Bild
        L = np.array([[1 / S, 0, x0], [0, -1 / S, y0 + h], [0, 0, 1.0]])
        M = (world @ L)[:2]
        out = cv2.warpAffine(loc, M, (self.W, self.H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
        self._blend(out, a)

    def _mirror(self, tex, c, bw, bh):
        """Material-Kachelung: u' = u*Scale + Offset, Wrap Mirror (2) oder Repeat (0) - so wird aus dem Viertel-/Halbkreis-Sprite ein ganzer Ring."""
        cv2 = self.cv2
        sx, sy = c["tex_scale"]; ox, oy = c["tex_offset"]; wrap = c.get("wrap", 0)
        th, tw = tex.shape[:2]
        u = (np.arange(bw, dtype=np.float32) + 0.5) / bw
        v = 1.0 - (np.arange(bh, dtype=np.float32) + 0.5) / bh
        uu = u * sx + ox; vv = v * sy + oy

        def fold(x):
            if wrap == 2:
                x = np.mod(x, 2.0); return np.where(x > 1.0, 2.0 - x, x)
            return np.mod(x, 1.0)
        mapx = (fold(uu) * tw - 0.5).astype(np.float32)
        mapy = ((1.0 - fold(vv)) * th - 0.5).astype(np.float32)
        mx, my = np.meshgrid(mapx, mapy)
        src = tex
        k = max(tw / max(bw / sx, 1), th / max(bh / sy, 1))
        if k > 1.5:                                                  # starkes Verkleinern: vorher glatt herunterrechnen
            src = cv2.resize(tex, (max(int(tw / k), 1), max(int(th / k), 1)), interpolation=cv2.INTER_AREA)
            mx = mx * (src.shape[1] / tw); my = my * (src.shape[0] / th)
        return cv2.remap(src, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

    def _tiled(self, name, c, w, h, bw, bh):
        cv2 = self.cv2; S = self.S
        tex = self.sp[name]; meta = self.sp_meta[name]
        mul = c.get("ppu", 1.0) or 1.0
        unit_px = S / mul                                           # eine Textur-Pixelbreite in Bildpunkten
        tw, th = max(int(round(tex.shape[1] * unit_px)), 1), max(int(round(tex.shape[0] * unit_px)), 1)
        tile = cv2.resize(tex, (tw, th), interpolation=cv2.INTER_AREA if unit_px < 1 else cv2.INTER_LINEAR)
        bl, bb, br, bt = [int(round(v * unit_px)) for v in meta["border"]]      # links, unten, rechts, oben
        out = np.zeros((bh, bw, 4), np.float32)
        if (bl or bb or br or bt) and bw > bl + br and bh > bb + bt:
            # Mitte gekachelt, Raender in Originalgroesse (9-Slice)
            cx0, cy0 = bl, bt
            cw_, ch_ = bw - bl - br, bh - bt - bb
            mid = tile[bt:th - bb, bl:tw - br]
            if mid.size:
                ry, rx = ch_ // mid.shape[0] + 2, cw_ // mid.shape[1] + 2
                big = np.tile(mid, (ry, rx, 1))[:ch_, :cw_]
                out[cy0:cy0 + ch_, cx0:cx0 + cw_] = big
            out[:bt, bl:bw - br] = np.tile(tile[:bt, bl:tw - br], (1, (bw - bl - br) // max(tw - bl - br, 1) + 2, 1))[:, :bw - bl - br]
            out[bh - bb:, bl:bw - br] = np.tile(tile[th - bb:, bl:tw - br], (1, (bw - bl - br) // max(tw - bl - br, 1) + 2, 1))[:, :bw - bl - br] if bb else out[bh - bb:, bl:bw - br]
            out[bt:bh - bb, :bl] = np.tile(tile[bt:th - bb, :bl], ((bh - bt - bb) // max(th - bt - bb, 1) + 2, 1, 1))[:bh - bt - bb] if bl else out[bt:bh - bb, :bl]
            out[bt:bh - bb, bw - br:] = np.tile(tile[bt:th - bb, tw - br:], ((bh - bt - bb) // max(th - bt - bb, 1) + 2, 1, 1))[:bh - bt - bb] if br else out[bt:bh - bb, bw - br:]
            out[:bt, :bl] = tile[:bt, :bl]; out[:bt, bw - br:] = tile[:bt, tw - br:] if br else out[:bt, bw - br:]
            if bb:
                out[bh - bb:, :bl] = tile[th - bb:, :bl]; out[bh - bb:, bw - br:] = tile[th - bb:, tw - br:]
        else:
            out = np.tile(tile, (bh // th + 2, bw // tw + 2, 1))[:bh, :bw]
        return out

    def _sliced(self, name, w, h, bw, bh):
        cv2 = self.cv2; S = self.S
        tex = self.sp[name]; meta = self.sp_meta[name]
        l, b, r, tp = meta["border"]                              # Pixel
        H_, W_ = tex.shape[:2]
        out = np.zeros((bh, bw, 4), np.float32)
        xs = [0, int(round(l * S)), max(bw - int(round(r * S)), int(round(l * S))), bw]
        ys = [0, int(round(tp * S)), max(bh - int(round(b * S)), int(round(tp * S))), bh]
        sx = [0, int(l), int(W_ - r), W_]
        sy = [0, int(tp), int(H_ - b), H_]
        for j in range(3):
            for i in range(3):
                dw, dh = xs[i + 1] - xs[i], ys[j + 1] - ys[j]
                sw, sh = sx[i + 1] - sx[i], sy[j + 1] - sy[j]
                if dw <= 0 or dh <= 0 or sw <= 0 or sh <= 0:
                    continue
                part = tex[sy[j]:sy[j + 1], sx[i]:sx[i + 1]]
                out[ys[j]:ys[j + 1], xs[i]:xs[i + 1]] = cv2.resize(part, (dw, dh), interpolation=cv2.INTER_AREA if dw < sw else cv2.INTER_LINEAR)
        return out

    # ----- Text (SDF-Schrift)
    def _text(self, n, path, c, world, ca):
        cv2 = self.cv2; t = self.t; S = self.S
        txt = self.texts.get(n["name"], "")
        pos = self.text_pos.get(n["name"])
        if not txt or pos is None:
            return
        fcol = [v / 255.0 for v in c["color"][:3]]
        for i, ax in enumerate("rgb"):
            v = self.clip.get(path, f"m_fontColor.{ax}", t)
            if v:
                fcol[i] = v[0]
        v = self.clip.get(path, "m_fontColor.a", t)
        alpha = (v[0] if v else 1.0) * ca
        if alpha <= 0.001:
            return
        ft = self.font; size = c["font_size"]; k = size / ft["face"]["m_PointSize"]          # Einheiten je Atlas-Pixel
        pad = ft["pad"]
        # Zeilenbreite
        adv = [ft["chars"][str(ord(ch))]["m"]["m_HorizontalAdvance"] * k for ch in txt]
        total = sum(adv)
        x = pos[0] - total / 2
        base_y = pos[1]
        px_per_atlas = k * S                                                       # Bildpunkte je Atlas-Pixel
        layer_face = np.zeros((self.H, self.W), np.float32); layer_out = np.zeros_like(layer_face)
        outline = self.outline_sd.get(n["name"], 0.2)
        for ch, a in zip(txt, adv):
            g = ft["chars"][str(ord(ch))]; m = g["m"]; r = g["r"]
            if r["m_Width"] > 0 and r["m_Height"] > 0:
                x0, y0, gw, gh = int(r["m_X"]) - pad, int(r["m_Y"]) - pad, int(r["m_Width"]) + 2 * pad, int(r["m_Height"]) + 2 * pad
                # Atlas ist unten-links indiziert (Unity): Zeile von oben = H-1-y
                H_ = ft["h"]
                sub = self.atlas[H_ - (y0 + gh):H_ - y0, x0:x0 + gw]
                # Position der Glyphenbox (inkl. Rand) in Leinwandeinheiten (y nach oben)
                gx = x + (m["m_HorizontalBearingX"] - pad) * k
                gy_top = base_y + (m["m_HorizontalBearingY"] + pad) * k
                Lw, Lh = gw * k, gh * k
                bw, bh = max(int(round(Lw * S)), 1), max(int(round(Lh * S)), 1)
                sdf = cv2.resize(sub, (bw, bh), interpolation=cv2.INTER_LINEAR)
                L = np.array([[1 / S, 0, gx], [0, -1 / S, gy_top], [0, 0, 1.0]])
                M = (world @ L)[:2]
                # Weichzeichnung der Kanten: Breite 1 Bildpunkt in SDF-Einheiten
                soft = 1.0 / max(px_per_atlas * 2 * (pad + 1), 1e-3) * 0.5
                f_ = np.clip((sdf - (0.5 - soft)) / (2 * soft), 0, 1)
                o_ = np.clip((sdf - (0.5 - outline - soft)) / (2 * soft), 0, 1)
                for lay, arr in ((layer_face, f_), (layer_out, o_)):
                    w_ = cv2.warpAffine(arr, M, (self.W, self.H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
                    np.maximum(lay, w_, out=lay)
            x += a
        # Rand (weiss) unter Fuellung (Farbe)
        oc = np.array(self.outline_color, np.float32)
        out_pm = np.dstack([layer_out[..., None] * oc[None, None, :], layer_out[..., None]])
        self._blend(out_pm, alpha)
        fc = np.array(fcol, np.float32)
        face_pm = np.dstack([layer_face[..., None] * fc[None, None, :], layer_face[..., None]])
        self._blend(face_pm, alpha)

    outline_sd = {}
    outline_color = (1.0, 1.0, 1.0)


def render(out_mp4, data_dir, chapter, title, W=2424, H=1080, fps=60, t0=0.0, t1=6.0, text_pos=None, ff="ffmpeg"):
    card = Card(data_dir, W, H)
    card.text_pos = text_pos or DEFAULT_TEXT_POS
    cmd = [ff, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", str(out_mp4)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = int(round((t1 - t0) * fps))
    for i in range(n):
        p.stdin.write(card.frame(t0 + i / fps, chapter, title).tobytes())
    p.stdin.close(); p.wait()


DEFAULT_TEXT_POS = {"TitleCallChapterText(TMP)": (26.7, 26.4), "TitleCallMainText(TMP)": (0.0, 80.0)}

if __name__ == "__main__":
    if sys.argv[1] == "extract":
        extract(sys.argv[2], sys.argv[3], sys.argv[4])


# Kapitelkarten-Texte: "Ch. {0}" steht im Spielcode, der Titel kommt im Spiel vom Server (nicht in den Dateien).
# Eingebaute Tabelle (kein Eintrag durch den Nutzer noetig). Quelle: Kapitel-/Folgenliste auf dmmgamelife.blog.jp
# ("第1話：レジェンド", Hauptstory Teil 1) = englische Anzeige "Legend". Weitere Kapitel werden mit gepruefter Quelle ergaenzt.
CHAPTER_TITLES = {1: "Legend"}


def chapter_texts(chapter_no):
    """-> ("Ch. 1", "Legend"); der Titel ist None, wenn er noch nicht belegt ist."""
    return f"Ch. {int(chapter_no)}", CHAPTER_TITLES.get(int(chapter_no))
