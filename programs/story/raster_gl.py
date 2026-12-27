"""GPU-Variante von raster.draw (OpenGL via moderngl). Gleiche Schnittstelle: draw(data, tex, H, W, scale, ox, oy, ss=2) -> premultiplied RGBA float32 (H,W,4)."""
import numpy as np, cv2, moderngl
_ctx = None; _prog = None; _tex = {}
context_source = None      # function returning a moderngl context that is current in this thread, or None = own context without a window
import os as _os
VS = """#version 330
in vec2 p; in vec2 uv; uniform vec2 sz; uniform vec2 tsz; uniform vec3 tr; out vec2 t;      // tr: scale and offset of the skeleton coordinates
void main(){ vec2 q = p*tr.x + tr.yz; gl_Position = vec4(q.x/sz.x*2.0-1.0, 1.0-q.y/sz.y*2.0, 0.0, 1.0); t = uv/tsz; }"""
FS = """#version 330
in vec2 t; uniform sampler2D tx; uniform vec4 col; out vec4 o;
uniform float hon; uniform vec3 hr0; uniform vec3 hr1; uniform vec3 hr2; uniform float ha; uniform float hb; uniform float hs;
void main(){ vec4 c = texture(tx, t); vec3 r = c.rgb*col.rgb*col.a;
  if (hon > 0.5) {      // Zauber-Effekte: Techcross/Effect/ColorConvert (HSV), s. magic_colour.py
    vec3 h = vec3(dot(hr0, r), dot(hr1, r), dot(hr2, r)); vec3 x = ha*h + vec3(hb); float L = dot(x, vec3(0.39, 0.59, 0.11));
    r = clamp(vec3(L) + hs*(x - vec3(L)), 0.0, 1.0); }
  o = vec4(r, c.a*col.a); }"""
soft = None      # raster_soft when the processor draws alone (no usable graphics card, see use_processor)
def use_processor():
    """From now on the processor draws everything (raster_soft). False = its library is not usable here."""
    global soft
    import raster_soft
    if raster_soft.lib() is None: return False
    soft = raster_soft
    return True
def software():
    """Is this OpenGL only imitated by the processor? (slower than raster_soft)"""
    return _ctx is not None and any(k in str(_ctx.info.get('GL_RENDERER', '')).lower() for k in ('llvmpipe', 'softpipe', 'gdi generic', 'swiftshader', 'basic render', 'software'))
def _init():
    global _ctx, _prog
    if soft is not None: return
    if _ctx is None:
        if context_source is not None: _ctx = context_source()      # Watch: context of the window, so that finished pictures need not be copied (window_gl.py)
        if _ctx is None:
            try: _ctx = moderngl.create_standalone_context()
            except Exception: _ctx = moderngl.create_standalone_context(backend='egl')
        _prog = _ctx.program(vertex_shader=VS, fragment_shader=FS)
def _texture(tex):
    if soft is not None: return soft._texture(tex)
    k = id(tex)
    if k not in _tex:
        h, w = tex.shape[:2]
        t = _ctx.texture((w, h), 4, np.ascontiguousarray(tex).tobytes()); t.filter = (moderngl.LINEAR, moderngl.LINEAR)
        t.repeat_x = t.repeat_y = False
        _tex[k] = (t, (w, h), tex)     # tex halten, damit id stabil bleibt
    return _tex[k]
def release_textures():
    """Free all cached figure textures and full-size pictures (call in the OpenGL thread when a scene or a preview figure is finished)."""
    if soft is not None: soft.release()
    for t, _, _ in _tex.values(): t.release()
    _tex.clear()
    for comp in _COMP.values():
        for t in comp.bgt.values(): t.release()
        comp.bgt.clear(); comp._dyn_is = None
        for n in ('_qt', '_mkt'):
            d = comp.__dict__.pop(n, None) or {}
            for v_ in d.values(): v_[1].release()      # mip levels share a texture: a second release does nothing
def pack(data):
    """One pose ready for the graphics card: corner points + texture positions and triangles of all parts as bytes, neighbouring parts with the same blending
    and colour joined (same triangles in the same order -> same picture), and the outer limits. Depends only on the pose, so Watch prepares it in the background."""
    d = data['draw']
    if not d: return None
    if '_v' in data: return _pack_batch(data)
    v = np.concatenate([np.asarray(e['verts'], np.float32).reshape(-1, 2) for e in d]); uvl = [np.asarray(e['uvs'], np.float32).reshape(-1, 2) for e in d]
    tl = []; runs = []; base = first = 0
    for e, u in zip(d, uvl):
        i = np.asarray(e['tris'], np.uint32); tl.append(i + np.uint32(base)); base += len(u); n = len(i)
        if n:
            key = (e['blend'] == 1, tuple(float(x) for x in e['col']))
            if runs and runs[-1][0] == key: runs[-1][2] += n
            else: runs.append([key, first, n])
        first += n
    return (np.hstack([v, np.concatenate(uvl)]).tobytes(), np.concatenate(tl).tobytes(), runs, tuple(float(x) for x in v.min(0)) + tuple(float(x) for x in v.max(0)))
def _pack_batch(data):
    """pack() for a pose of the pose server (story_render._pose_server): only the places of the corner points are new, the rest is the same for all poses with the same parts."""
    d = data['draw']; verts, same = data['_v']; v = verts.astype(np.float32).reshape(-1, 2)
    if not same:
        n = [len(e['uvs']) // 2 for e in d]; a = np.zeros((len(v), 4), np.float32); a[:, 2:] = np.concatenate([e['uvs'] for e in d]).reshape(-1, 2); base = np.cumsum([0] + n[:-1])
        same.update(v=a, i=np.concatenate([e['tris'].astype(np.uint32) + np.uint32(b) for e, b in zip(d, base)]).tobytes(), n=[len(e['tris']) for e in d])
    runs = []; first = 0
    for e, n in zip(d, same['n']):
        if n:
            key = (e['blend'] == 1, tuple(map(float, e['col'])))
            if runs and runs[-1][0] == key: runs[-1][2] += n
            else: runs.append([key, first, n])
        first += n
    a = same['v'].copy(); a[:, :2] = v; lo, hi = v.min(0), v.max(0); return a.tobytes(), same['i'], runs, (float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1]))
def draw(data, tex, H, W, scale, ox, oy, ss=2):
    _init()
    if soft is not None: return soft.draw(data, tex, H, W, scale, ox, oy, ss)
    if not data['draw']: return np.zeros((H, W, 4), np.float32)
    allv = np.concatenate([np.array(e['verts'], np.float32).reshape(-1, 2) for e in data['draw']])
    px = ox + allv[:, 0] * scale; py = oy + allv[:, 1] * scale
    bx0 = int(max(np.floor(px.min()) - 2, 0)); by0 = int(max(np.floor(py.min()) - 2, 0)); bx1 = int(min(np.ceil(px.max()) + 2, W)); by1 = int(min(np.ceil(py.max()) + 2, H))
    if bx1 <= bx0 or by1 <= by0: return np.zeros((H, W, 4), np.float32)
    bw, bh = bx1 - bx0, by1 - by0; fw, fh = bw * ss, bh * ss
    t, tsz, _ = _texture(tex)
    ct = _ctx.texture((fw, fh), 4, dtype='f4'); fbo = _ctx.framebuffer(ct); fbo.use(); fbo.clear(0, 0, 0, 0)
    _ctx.enable(moderngl.BLEND); t.use(0)
    fp = data.get('farbe')
    if fp:
        _prog['hon'].value = 1.0; M_ = fp['M']
        _prog['hr0'].value = tuple(float(x) for x in M_[0]); _prog['hr1'].value = tuple(float(x) for x in M_[1]); _prog['hr2'].value = tuple(float(x) for x in M_[2])
        _prog['ha'].value = float(fp['a']); _prog['hb'].value = float(fp['b']); _prog['hs'].value = float(fp['s'])
    else: _prog['hon'].value = 0.0
    _prog['sz'].value = (fw, fh); _prog['tsz'].value = tsz; _prog['tx'].value = 0; _prog['tr'].value = (1.0, 0.0, 0.0)
    for e in data['draw']:
        v = np.array(e['verts'], np.float32).reshape(-1, 2); uv = np.array(e['uvs'], np.float32).reshape(-1, 2)
        dst = np.stack([(ox - bx0 + v[:, 0] * scale) * ss, (oy - by0 + v[:, 1] * scale) * ss], 1)
        vb = _ctx.buffer(np.hstack([dst, uv]).astype(np.float32).tobytes()); ib = _ctx.buffer(np.array(e['tris'], np.uint32).tobytes())
        vao = _ctx.vertex_array(_prog, [(vb, '2f 2f', 'p', 'uv')], ib)
        if e['blend'] == 1: _ctx.blend_func = (moderngl.ONE, moderngl.ONE, moderngl.ZERO, moderngl.ONE)
        else: _ctx.blend_func = (moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA, moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA)
        _prog['col'].value = tuple(float(x) for x in e['col'])
        vao.render(); vao.release(); vb.release(); ib.release()
    raw = fbo.read(components=4, dtype='f4'); ct.release(); fbo.release()
    img = np.frombuffer(raw, np.float32).reshape(fh, fw, 4)[::-1]
    out = cv2.resize(np.ascontiguousarray(img), (bw, bh), interpolation=cv2.INTER_AREA)
    full = np.zeros((H, W, 4), np.float32); full[by0:by1, bx0:bx1] = out
    return np.clip(full, 0, 1)


# ---------------------------------------------------------------------------------------------------------------------------------------------
# GPU-Zusammensetzen (Handy-Leistungsklasse): Hintergrund, Figuren (2x Supersampling, auf der GPU heruntergerechnet), Blende und Umwandlung nach
# 8 Bit passieren komplett auf der Grafikkarte; zur CPU geht nur das fertige 8-Bit-Bild (ein Auslesen je Bild). Gleiche Formeln wie Scene.frame:
#   Hintergrund -> je Figur (nach z): fr = fr*(1 - A*a) + RGB*Ton*A*a  (A/RGB = auf 1x heruntergerechnetes, auf [0,1] begrenztes Sprite) -> Blende: fr*(1-a) + Farbe*a
# Nur der einfache Fall (kein Film/Effekt/Abdunklung/Grau/Kamera/Schuetteln ...), sonst entscheidet Scene.frame8 -> None -> CPU-Weg.
_QVS = """#version 330
in vec2 p; in vec2 uv; out vec2 t; void main(){ gl_Position = vec4(p, 0.0, 1.0); t = uv; }"""
_FS_COPY = """#version 330
in vec2 t; uniform sampler2D tx; out vec4 o; void main(){ o = vec4(texture(tx, t).rgb, 1.0); }"""
# A film picture in its own size (8 bit, B G R) enlarged to the whole picture: the same points and weights as cv2.resize with INTER_AREA (tables from _enlarge), rounded to 8 bit like there.
_FS_FILM = """#version 330
in vec2 t; uniform sampler2D tx; uniform sampler2D xs; uniform sampler2D ys; out vec4 o;
void main(){ ivec2 q = ivec2(gl_FragCoord.xy); vec2 a = texelFetch(xs, ivec2(q.x, 0), 0).rg, b = texelFetch(ys, ivec2(q.y, 0), 0).rg; ivec2 p = ivec2(int(a.x), int(b.x)); ivec2 n = min(p + 1, textureSize(tx, 0) - 1);
  vec3 u = mix(texelFetch(tx, p, 0).bgr, texelFetch(tx, ivec2(n.x, p.y), 0).bgr, a.y), v = mix(texelFetch(tx, ivec2(p.x, n.y), 0).bgr, texelFetch(tx, n, 0).bgr, a.y); o = vec4(floor(mix(u, v, b.y)*255.0 + 0.5)/255.0, 1.0); }"""
_FS_SPR = """#version 330
in vec2 t; uniform sampler2D tx; uniform float k; uniform float tone; out vec4 o;
void main(){ vec4 c = clamp(texture(tx, t), 0.0, 1.0); o = vec4(c.rgb*tone*c.a*k, c.a*k); }"""
_FS_SOLID = """#version 330
in vec2 t; uniform vec4 col; out vec4 o; void main(){ o = col; }"""
_FS_FIN = """#version 330
in vec2 t; uniform sampler2D tx; out vec4 o; void main(){ o = vec4(clamp(texture(tx, t).rgb, 0.0, 1.0), 1.0); }"""
_FS_ZOOM = """#version 330
in vec2 t; uniform sampler2D tx; uniform vec2 sz; uniform float zk; uniform vec2 c; out vec4 o;
void main(){ vec2 d = t*sz; vec2 s = (d - 0.5 - 0.5*sz)/zk + c + 0.5;      // wie cv2.warpAffine(INTER_LINEAR): Ziel-Pixel d -> Quell-Pixel (d - W/2)/zk + Mitte, Texel-Mitten bei +0,5
  o = vec4(texture(tx, vec2(s.x/sz.x, 1.0 - s.y/sz.y)).rgb, 1.0); }"""
_FS_COLS = """#version 330
in vec2 t; uniform sampler2D ax; uniform vec3 col; uniform int axis; uniform int H; out vec4 o;
void main(){ int i = (axis == 0) ? int(gl_FragCoord.x) : (H - 1 - int(gl_FragCoord.y));      // axis 0: Deckkraft je Spalte, 1: je Bildzeile (Zeile 0 = oben)
  float a = texelFetch(ax, ivec2(i, 0), 0).r; o = vec4(col * a, a); }"""
# Particles (event_particles.visible): tc = texture point in texels, uv = place in the picture of the particle (nothing outside 0 .. 1); bilinear as in soft.c (soft_quads)
_VS_QUADS = """#version 330
in vec2 p; in vec2 tc; in vec2 uv; in vec4 col; in vec4 box; noperspective out vec2 vt; noperspective out vec2 vu; flat out vec4 vc; flat out ivec4 vb; void main(){ gl_Position = vec4(p, 0.0, 1.0); vt = tc; vu = uv; vc = col; vb = ivec4(box); }"""
_FS_QUADS = """#version 330
noperspective in vec2 vt; noperspective in vec2 vu; flat in vec4 vc; flat in ivec4 vb; uniform sampler2D tx; uniform float add; out vec4 o;      // vb: place and size of the mip level in the texture
vec4 px(ivec2 i){ return texelFetch(tx, clamp(i, ivec2(0), vb.zw - 1) + vb.xy, 0); }
void main(){ if (vu.x < 0.0 || vu.x >= 1.0 || vu.y < 0.0 || vu.y >= 1.0) discard;
  ivec2 i = ivec2(floor(vt)); vec2 f = vt - vec2(i); vec4 c = mix(mix(px(i), px(i + ivec2(1, 0)), f.x), mix(px(i + ivec2(0, 1)), px(i + ivec2(1, 1)), f.x), f.y) * vc;
  o = vec4(c.rgb * c.a, add > 0.5 ? 0.0 : c.a); }"""
_FS_OVL = """#version 330
in vec2 t; uniform sampler2D tx; out vec4 o; void main(){ o = texture(tx, t); }"""
# Figur mit Sonderbehandlung: mode 1 = Maske (AdvUIImageAlphaMask: k_ je Bildpunkt aus mk), mode 2 = Graustufe/Sepia auf der Figur (AdvCharacterView, gray_premult)
_FS_SPRX = """#version 330
in vec2 t; uniform sampler2D tx; uniform sampler2D mk; uniform float k; uniform float tone; uniform int mode; uniform int H; uniform float S; uniform float fill; uniform ivec2 mz; uniform vec2 mo; uniform vec2 ms; uniform float rate; out vec4 o;
float mx(ivec2 i){ return texelFetch(mk, clamp(i, ivec2(0), mz - 1), 0).r; }
float edge(){ vec2 q = (vec2(gl_FragCoord.x, float(H) - gl_FragCoord.y) - mo) * ms; if (q.x < 0.0 || q.y < 0.0 || q.x > float(mz.x) || q.y > float(mz.y)) return 0.0;      // outside the picture of the character: no effect
  q -= 0.5; ivec2 i = ivec2(floor(q)); vec2 f = q - vec2(i); return (1.0 - mix(mix(mx(i), mx(i + ivec2(1, 0)), f.x), mix(mx(i + ivec2(0, 1)), mx(i + ivec2(1, 1)), f.x), f.y)) * rate; }
void main(){ vec4 c = clamp(texture(tx, t), 0.0, 1.0);
  if (mode == 1) { float kk = edge();
    o = vec4(c.rgb*tone*c.a*max(0.0, k - kk), max(0.0, c.a*k - kk)); }
  else { float cv = c.a*k; vec3 p = c.rgb*tone*cv;
    if (mode == 3) { float kk = edge(); p = c.rgb*tone*c.a*max(0.0, k - kk); cv = max(0.0, cv - kk); }
    float L = max(dot(p, vec3(0.3, 0.6, 0.1)) - 0.04, 0.0);
    vec3 G = vec3(min(L + S*cv, 1.0), L, max(L - S*cv, 0.0)); o = vec4(G*fill + p*(1.0 - fill), cv); } }"""
# Verschiebung (SHAKE): warpAffine(Translation, bilinear, Rand schwarz)
_FS_SHIFT = """#version 330
in vec2 t; uniform sampler2D tx; uniform vec2 sh; uniform int W; uniform int H; out vec4 o;
vec3 px(int x, int y){ if (x < 0 || y < 0 || x >= W || y >= H) return vec3(0.0); return texelFetch(tx, ivec2(x, H - 1 - y), 0).rgb; }
void main(){ vec2 s = vec2(floor(gl_FragCoord.x), float(H - 1 - int(gl_FragCoord.y))) - sh;      // Quellpunkt in Bildkoordinaten (Zeile 0 oben)
  ivec2 i0 = ivec2(floor(s)); vec2 f = s - vec2(i0);
  vec3 a = px(i0.x, i0.y)*(1.0-f.x) + px(i0.x+1, i0.y)*f.x; vec3 b = px(i0.x, i0.y+1)*(1.0-f.x) + px(i0.x+1, i0.y+1)*f.x;
  o = vec4(a*(1.0-f.y) + b*f.y, 1.0); }"""
# Graustufe/Sepia auf dem undurchsichtigen Bild (AdvBGView/AdvStillView, gray_regular)
_FS_GRAY = """#version 330
in vec2 t; uniform sampler2D tx; uniform float S; uniform float fill; out vec4 o;
void main(){ vec3 im = texture(tx, vec2(t.x, 1.0 - t.y)).rgb; float L = max(dot(im, vec3(0.3, 0.6, 0.1)) - 0.04, 0.0);
  vec3 G = vec3(min(L + S, 1.0), L, max(L - S, 0.0)); o = vec4(G*fill + im*(1.0 - fill), 1.0); }"""
# Spine-Effekt (Scene._effekte): das heruntergerechnete Sprite wird so wie es ist ueber das Bild gelegt: fr*(1-A) + RGB (RGB nicht noch einmal mit A multipliziert, anders als bei Figuren)
_FS_SPRE = """#version 330
in vec2 t; uniform sampler2D tx; out vec4 o;
void main(){ vec4 c = clamp(texture(tx, t), 0.0, 1.0); o = vec4(c.rgb, c.a); }"""
_FS_CLAMP = """#version 330
in vec2 t; uniform sampler2D tx; out vec4 o;
void main(){ o = vec4(clamp(texture(tx, vec2(t.x, 1.0 - t.y)).rgb, 0.0, 1.0), 1.0); }"""
_COMP = {}


_FS_SPLIT = """#version 330
in vec2 t; uniform sampler2D tx; layout(location = 0) out vec4 base; layout(location = 1) out vec4 glow;
void main(){ vec4 c = clamp(texture(tx, t), 0.0, 1.0); base = vec4(min(c.bgr, vec3(c.a)), c.a); glow = vec4(max(c.bgr - vec3(c.a), vec3(0.0)), 0.0); }      // blue first: Qt's own picture format, needs no conversion"""
class Preview:
    """One figure on a transparent ground as 8 bit pictures for Qt (character page of Watch): the graphics card does the 2x supersampling, the shrinking and the split into
    base (valid premultiplied RGBA) and glow (light of additive effects above alpha); only the small finished pictures are read. Same drawing as Compositor.sprite."""
    def __init__(self, W, H, ss=2):
        _init(); c = _ctx; self.W, self.H, self.ss = W, H, ss
        self.st = c.texture((W * ss, H * ss), 4, dtype='f2'); self.st.filter = (moderngl.LINEAR, moderngl.LINEAR); self.st.repeat_x = self.st.repeat_y = False; self.sf = c.framebuffer(self.st)
        self.ot = [c.texture((W, H), 4) for _ in range(2)]; self.of = c.framebuffer(self.ot); self.pr = c.program(vertex_shader=_QVS, fragment_shader=_FS_SPLIT)
        self.qb = c.buffer(np.array([-1, -1, 0, 1, 1, -1, 1, 1, -1, 1, 0, 0, 1, 1, 1, 0], np.float32).tobytes()); self.qv = c.vertex_array(self.pr, [(self.qb, '2f 2f', 'p', 'uv')])      # upside down: reading starts at the lowest row
    def draw(self, data, tex, scale, ox, oy):
        """-> (base, glow or None) as bytes, top row first, order B G R A"""
        g = data.get('_g')
        if g is None: g = data['_g'] = pack(data)
        ss = self.ss; self.sf.use(); self.sf.viewport = (0, 0, self.W * ss, self.H * ss); self.sf.clear(0, 0, 0, 0)
        if g is not None:
            t, tsz, _ = _texture(tex)
            if data.get('pw') and data.get('ph'): tsz = (data['pw'], data['ph'])
            _ctx.enable(moderngl.BLEND); t.use(0); _prog['hon'].value = 0.0; _prog['sz'].value = (self.W * ss, self.H * ss); _prog['tsz'].value = tsz; _prog['tx'].value = 0
            vao = Compositor._sprite_buffers(self, g[0], g[1]); _prog['tr'].value = (scale * ss, ox * ss, oy * ss)
            for (add, col), f_, n_ in g[2]:
                _ctx.blend_func = (moderngl.ONE, moderngl.ONE, moderngl.ZERO, moderngl.ONE) if add else (moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA, moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA)
                _prog['col'].value = col; vao.render(moderngl.TRIANGLES, vertices=n_, first=f_)
        _ctx.disable(moderngl.BLEND); self.of.use(); self.of.viewport = (0, 0, self.W, self.H); self.st.use(0); self.pr['tx'].value = 0; self.qv.render(moderngl.TRIANGLE_STRIP)
        base = self.of.read(components=4, attachment=0); glow = self.of.read(components=4, attachment=1)
        return base, (glow if np.frombuffer(glow, np.uint32).any() else None)
    def release(self):
        for q in [self.sf, self.of, self.st, self.qv, self.qb, self.pr] + self.ot + list(getattr(self, '_sb', None) or ())[::-1]: q.release()


def _enlarge(n, m):
    """How cv2.resize (INTER_AREA) makes m points out of n < m: for each new point the number of the first old one and the share of the next one."""
    i = np.arange(m, dtype=np.float64); inv = m / n; p = np.floor(i * (1.0 / inv)); f = ((i + 1) - (p + 1) * inv).astype(np.float32); f = np.where(f <= 0, 0, f - np.floor(f)); e = p >= n - 1; p[e] = n - 1; f[e] = 0
    return np.stack([p, np.rint(f * 2048) / 2048], 1).astype(np.float32)


class Compositor:
    def __init__(self, W, H, ss=2):
        _init(); c = self.ctx = _ctx; self.W, self.H, self.ss = W, H, ss; self.smp = ss; self._due = False; self._dyn_is = None
        self.out_t = c.texture((W, H), 4, dtype='f2'); self.out_t.filter = (moderngl.LINEAR, moderngl.LINEAR); self.out = c.framebuffer(self.out_t)
        self.fin_t = c.texture((W, H), 4, dtype='f1'); self.fin = c.framebuffer(self.fin_t)
        self.ss_t = c.texture((W * ss, H * ss), 4, dtype='f2'); self.ss_t.filter = (moderngl.LINEAR, moderngl.LINEAR); self.ss_t.repeat_x = self.ss_t.repeat_y = False; self.ssf = c.framebuffer(self.ss_t)
        self.p_copy = c.program(vertex_shader=_QVS, fragment_shader=_FS_COPY); self.p_spr = c.program(vertex_shader=_QVS, fragment_shader=_FS_SPR)
        self.p_sol = c.program(vertex_shader=_QVS, fragment_shader=_FS_SOLID); self.p_cols = c.program(vertex_shader=_QVS, fragment_shader=_FS_COLS); self.p_ovl = c.program(vertex_shader=_QVS, fragment_shader=_FS_OVL); self.p_sprx = c.program(vertex_shader=_QVS, fragment_shader=_FS_SPRX); self.p_shift = c.program(vertex_shader=_QVS, fragment_shader=_FS_SHIFT); self.p_gray = c.program(vertex_shader=_QVS, fragment_shader=_FS_GRAY); self.p_spre = c.program(vertex_shader=_QVS, fragment_shader=_FS_SPRE); self.p_clamp = c.program(vertex_shader=_QVS, fragment_shader=_FS_CLAMP); self.p_fin = c.program(vertex_shader=_QVS, fragment_shader=_FS_FIN)
        self.p_zoom = c.program(vertex_shader=_QVS, fragment_shader=_FS_ZOOM)
        self.zm_t = c.texture((W, H), 4, dtype='f2'); self.zm_t.filter = (moderngl.LINEAR, moderngl.LINEAR); self.zm = c.framebuffer(self.zm_t)
        self.out_t.repeat_x = self.out_t.repeat_y = False; self.zm_t.repeat_x = self.zm_t.repeat_y = False      # am Rand festhalten (wie BORDER_REPLICATE)
        self.qb = c.buffer(reserve=4 * 4 * 4)       # 4 Ecken x (x, y, u, v) x float32
        self.vao = {n: c.vertex_array(pr, [(self.qb, '2f 2f', 'p', 'uv')], skip_errors=True) for n, pr in (('copy', self.p_copy), ('spr', self.p_spr), ('sol', self.p_sol), ('cols', self.p_cols), ('ovl', self.p_ovl), ('sprx', self.p_sprx), ('shift', self.p_shift), ('gray', self.p_gray), ('spre', self.p_spre), ('clamp', self.p_clamp), ('fin', self.p_fin), ('zoom', self.p_zoom))}
        self.bgt = {}

    def present(self, fbo, x, y, w, h):
        """Draw the finished picture directly into a window surface (rectangle in window points) - no copy through the main memory."""
        if (w, h) != (self.W, self.H): self._limit()      # scaling mixes neighbouring points
        _ctx.disable(moderngl.BLEND); fbo.use(); fbo.viewport = (x, y, w, h); self._out_t.use(0); self.p_fin['tx'].value = 0
        self._quad('fin', -1, 1, 1, -1, 0, 1, 1, 0)

    def _quad(self, name, x0, y0, x1, y1, u0, v0, u1, v1):
        # Ecken in Dreiecksstreifen-Reihenfolge: links oben, rechts oben, links unten, rechts unten (Clip-Koordinaten, y oben = +1)
        self.qb.write(np.array([x0, y0, u0, v0, x1, y0, u1, v0, x0, y1, u0, v1, x1, y1, u1, v1], np.float32).tobytes())
        self.vao[name].render(moderngl.TRIANGLE_STRIP)

    def vorwaermen(self):
        """Echtzeit: jedes Zeichenprogramm einmal (mit und ohne Mischen) auf 2x2 Bildpunkte der Zoom-Hilfsflaeche zeichnen - der Grafiktreiber
        uebersetzt Programme erst beim ersten Zeichnen; danach nicht mehr mitten in der Wiedergabe. Arbeitsbild bleibt unberuehrt (zoom() ueberschreibt die Hilfsflaeche ganz)."""
        self.zm.use(); self.zm.viewport = (0, 0, 2, 2)
        for bl_ in (False, True):
            if bl_:
                _ctx.enable(moderngl.BLEND)
                for bf_ in ((moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA, moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA), (moderngl.ONE, moderngl.ONE, moderngl.ZERO, moderngl.ONE)):
                    _ctx.blend_func = bf_
                    for n_ in self.vao: self._quad(n_, -1, 1, 1, -1, 0, 0, 1, 1)
            else:
                _ctx.disable(moderngl.BLEND)
                for n_ in self.vao: self._quad(n_, -1, 1, 1, -1, 0, 0, 1, 1)
        _ctx.finish()

    def _bgtex(self, name, arr):
        if name not in self.bgt:
            u8 = np.ascontiguousarray((np.clip(arr, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8))
            t = _ctx.texture((self.W, self.H), 3, u8.tobytes()); t.filter = (moderngl.NEAREST, moderngl.NEAREST); t.repeat_x = t.repeat_y = False
            self.bgt[name] = t
        return self.bgt[name]

    def samples(self, n):
        """Samples per picture point and direction of the figures: 2, or 1 for a card that is too slow for 2 (a quarter of the points to fill and of the memory traffic, which counts most for graphics built into the processor)."""
        self.smp = 1 if n == 1 else self.ss

    # The working picture. clamp01() only notes that it is due: it is a pass over the whole picture and not needed if nothing is drawn over it any more (window and finished picture limit the numbers themselves).
    def _limit(self):
        if self._due: self._due = False; self._pass('clamp', self.p_clamp)
    @property
    def out(self): self._limit(); return self._out
    @out.setter
    def out(self, f): self._out = f
    @property
    def out_t(self): self._limit(); return self._out_t
    @out_t.setter
    def out_t(self, t): self._out_t = t

    def keep_bg(self, name, arr):
        """Real time: background (float picture) onto the graphics card before the scene begins; its first use took 20 to 50 ms in the middle of the scene."""
        self._bgtex(name, arr)

    def keep_u8(self, key, u8):
        """The same for a still (8 bit picture)."""
        if key in self.bgt: return
        tx = _ctx.texture((self.W, self.H), 3, np.ascontiguousarray(u8).tobytes()); tx.filter = (moderngl.NEAREST, moderngl.NEAREST); tx.repeat_x = tx.repeat_y = False; self.bgt[key] = tx

    def begin(self, bgname, bgarr):
        self._due = False
        _ctx.disable(moderngl.BLEND); self.out.use(); self.out.viewport = (0, 0, self.W, self.H)
        self._bgtex(bgname, bgarr).use(0); self.p_copy['tx'].value = 0
        self._quad('copy', -1, 1, 1, -1, 0, 0, 1, 1)       # Bild-Zeile 0 oben: Textur-Zeile 0 = oben

    def blend_bg(self, bgname, bgarr, p):
        """Hintergrund-Ueberblendung (Typ 1/2): auf dem Arbeitsbild (alter Hintergrund) den neuen mit Anteil p darueber: fr*(1-p) + neu*p"""
        p = float(min(1.0, max(0.0, p)))
        self.out.use(); self.out.viewport = (0, 0, self.W, self.H)
        _ctx.enable(moderngl.BLEND); _ctx.blend_func = (moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA, moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA)
        self._bgtex(bgname, bgarr).use(0); self.p_spr['tx'].value = 0; self.p_spr['k'].value = p; self.p_spr['tone'].value = 1.0
        self._quad('spr', -1, 1, 1, -1, 0, 0, 1, 1)

    def begin_u8(self, key, u8):
        """Vollbild-Grundbild (Standbild/Filmbild) als 8-Bit-RGB H x W x 3. key = Name -> Textur wird gemerkt (Standbild); key None -> eine wiederverwendete Textur, jedes Bild neu beschrieben (Film)."""
        self._due = False
        _ctx.disable(moderngl.BLEND); self.out.use(); self.out.viewport = (0, 0, self.W, self.H)
        if key is None:
            if getattr(self, '_dyn', None) is None:
                self._dyn = _ctx.texture((self.W, self.H), 3, None); self._dyn.filter = (moderngl.NEAREST, moderngl.NEAREST); self._dyn.repeat_x = self._dyn.repeat_y = False
            if self._dyn_is is not u8: self._dyn.write(memoryview(np.ascontiguousarray(u8))); self._dyn_is = u8      # a film shows each of its pictures twice: sent only once
            tx = self._dyn
        else: self.keep_u8(key, u8); tx = self.bgt[key]
        tx.use(0); self.p_copy['tx'].value = 0
        self._quad('copy', -1, 1, 1, -1, 0, 0, 1, 1)

    def begin_film(self, bgr):
        """Film picture in its own size (h x w x 3, B G R, not larger than the picture): enlarged by the graphics card like story_render.Scene._cover8. Less work for the processor and less to send."""
        h, w = bgr.shape[:2]; self._due = False
        if getattr(self, '_film', None) is None or self._film[0] != (w, h):
            if getattr(self, '_film', None) is not None: [x.release() for x in (*self._film[1], *self._film[2:])]
            k = max(self.W / w, self.H / h); sw, sh = int(round(w * k)), int(round(h * k)); l = []; tx = [_ctx.texture((w, h), 3, None, alignment=1) for _ in range(3)]      # three in turn: writing into the one the card is still reading waits for it (33 ms once on a fast card)
            for n, full, o, m in ((w, sw, (sw - self.W) // 2, self.W), (h, sh, (sh - self.H) // 2, self.H)):
                a = _enlarge(n, full)[o:o + m]
                if l: a = a[::-1]      # the first row of the picture is the top one
                l.append(_ctx.texture((m, 1), 2, np.ascontiguousarray(a).tobytes(), dtype='f4'))
            for x in tx + l: x.filter = (moderngl.NEAREST, moderngl.NEAREST); x.repeat_x = x.repeat_y = False
            self._film = ((w, h), tx, *l); self._dyn_is = None
        if getattr(self, 'p_film', None) is None:
            self.p_film = _ctx.program(vertex_shader=_QVS, fragment_shader=_FS_FILM); self.vao['film'] = _ctx.vertex_array(self.p_film, [(self.qb, '2f 2f', 'p', 'uv')], skip_errors=True)
            for i, n in enumerate(('tx', 'xs', 'ys')): self.p_film[n].value = i
        _, tx, xs, ys = self._film
        if self._dyn_is is not bgr: tx.append(tx.pop(0)); tx[-1].write(memoryview(np.ascontiguousarray(bgr)), alignment=1); self._dyn_is = bgr
        _ctx.disable(moderngl.BLEND); self.out.use(); self.out.viewport = (0, 0, self.W, self.H); tx[-1].use(0); xs.use(1); ys.use(2); self._quad('film', -1, 1, 1, -1, 0, 0, 1, 1)

    def sprite(self, data, tex, scale, ox, oy, a, tone, extra=None):
        """extra: None (normal), ('mask', story_render.MaskField) = AdvUIImageAlphaMask, ('gray', typ_staerke S, fill) = Graustufe/Sepia auf der Figur,
        ('maskgray', MaskField, S, fill) = both: first the mask, then the grey on its result (order in AdvUIImageAlphaMaskRenderTextureShader)."""
        W, H, ss = self.W, self.H, self.smp
        if not data['draw'] or a <= 0: return
        g = data.get('_g')
        if g is None: g = data['_g'] = pack(data)
        x0, y0, x1, y1 = g[3]      # limits of the pose (scale > 0)
        bx0 = int(max(np.floor(np.float32(ox + np.float32(x0) * scale)) - 2, 0)); by0 = int(max(np.floor(np.float32(oy + np.float32(y0) * scale)) - 2, 0)); bx1 = int(min(np.ceil(np.float32(ox + np.float32(x1) * scale)) + 2, W)); by1 = int(min(np.ceil(np.float32(oy + np.float32(y1) * scale)) + 2, H))
        if bx1 <= bx0 or by1 <= by0: return
        bw, bh = bx1 - bx0, by1 - by0; fw, fh = bw * ss, bh * ss
        t, tsz, _ = _texture(tex)
        if data.get('pw') and data.get('ph'): tsz = (data['pw'], data['ph'])      # texture positions refer to the atlas page, also when the texture has another size (Yato: 4047 / 4096)
        self.ssf.use(); self.ssf.viewport = (0, 0, fw, fh); self.ssf.clear(0, 0, 0, 0, viewport=(0, 0, fw, fh))
        _ctx.enable(moderngl.BLEND); t.use(0)
        fp = data.get('farbe')
        if fp:      # Zauber-Farbe (ColorConvert-HSV, gleiche Uniforms wie draw())
            _prog['hon'].value = 1.0; M_ = fp['M']
            _prog['hr0'].value = tuple(float(x) for x in M_[0]); _prog['hr1'].value = tuple(float(x) for x in M_[1]); _prog['hr2'].value = tuple(float(x) for x in M_[2])
            _prog['ha'].value = float(fp['a']); _prog['hb'].value = float(fp['b']); _prog['hs'].value = float(fp['s'])
        else: _prog['hon'].value = 0.0
        _prog['sz'].value = (fw, fh); _prog['tsz'].value = tsz; _prog['tx'].value = 0
        vao = self._sprite_buffers(g[0], g[1]); _prog['tr'].value = (scale * ss, (ox - bx0) * ss, (oy - by0) * ss)
        for (add, col), f_, n_ in g[2]:
            if add: _ctx.blend_func = (moderngl.ONE, moderngl.ONE, moderngl.ZERO, moderngl.ONE)
            else: _ctx.blend_func = (moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA, moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA)
            _prog['col'].value = col; vao.render(moderngl.TRIANGLES, vertices=n_, first=f_)
        self._sprite_mischen(a, tone, extra, bx0, by0, bx1, by1, fw, fh)

    def _sprite_buffers(self, vd, id_):
        """The figure's corner points and triangles in two buffers that are kept (only made larger when needed) instead of new ones for every figure and picture."""
        b = getattr(self, '_sb', None)
        if b is None or b[0].size < len(vd) or b[1].size < len(id_):
            if b is not None: b[2].release(); b[0].release(); b[1].release()
            vb = _ctx.buffer(reserve=max(len(vd) * 3 // 2, 65536), dynamic=True); ib = _ctx.buffer(reserve=max(len(id_) * 3 // 2, 65536), dynamic=True)
            b = self._sb = (vb, ib, _ctx.vertex_array(_prog, [(vb, '2f 2f', 'p', 'uv')], ib, index_element_size=4))
        b[0].orphan(); b[1].orphan(); b[0].write(vd); b[1].write(id_)
        return b[2]

    def _sprite_mischen(self, a, tone, extra, bx0, by0, bx1, by1, fw, fh):
        W, H, ss = self.W, self.H, self.ss      # size of the texture
        # herunterrechnen (2x2-Mittel durch lineares Abtasten genau zwischen den Texeln) und mit Deckkraft a und Helligkeit tone in das Bild mischen
        self.out.use(); self.out.viewport = (0, 0, W, H)
        _ctx.enable(moderngl.BLEND); _ctx.blend_func = (moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA, moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA)
        self.ss_t.use(0)
        if extra is None: pr_, nm_ = self.p_spr, 'spr'; pr_['tx'].value = 0; pr_['k'].value = float(a); pr_['tone'].value = float(tone)
        elif extra[0] == 'effekt': pr_, nm_ = self.p_spre, 'spre'; pr_['tx'].value = 0
        else:
            pr_, nm_ = self.p_sprx, 'sprx'; pr_['tx'].value = 0; pr_['k'].value = float(a); pr_['tone'].value = float(tone); pr_['H'].value = H
            if extra[0] == 'maskgray':
                pr_['mode'].value = 3; pr_['mk'].value = 1; pr_['S'].value = float(extra[2]); pr_['fill'].value = float(extra[3]); self._mask(pr_, extra[1])
            elif extra[0] == 'mask':
                pr_['mode'].value = 1; pr_['mk'].value = 1; pr_['S'].value = 0.0; pr_['fill'].value = 0.0; self._mask(pr_, extra[1])
            else:
                pr_['mode'].value = 2; pr_['mk'].value = 1; pr_['S'].value = float(extra[1]); pr_['fill'].value = float(extra[2]); self.ss_t.use(1)
        TW, TH = W * ss, H * ss
        self._quad(nm_, bx0 / W * 2 - 1, 1 - by0 / H * 2, bx1 / W * 2 - 1, 1 - by1 / H * 2, 0.0, fh / TH, fw / TW, 0.0)

    def zoom(self, zk, cx, cy):
        """Kamera-Zoom auf das fertige Buehnenbild (vor der Blende): Ziel-Pixel d <- Quell-Pixel (d - W/2)/zk + (cx, cy), bilineare Abtastung wie cv2.warpAffine(M = [[zk,0,W/2-zk*cx],[0,zk,H/2-zk*cy]], INTER_LINEAR)."""
        self._limit(); _ctx.disable(moderngl.BLEND); self.zm.use(); self.zm.viewport = (0, 0, self.W, self.H)      # first the pass that is due: it uses zm too
        self.out_t.use(0); self.p_zoom['tx'].value = 0; self.p_zoom['sz'].value = (float(self.W), float(self.H)); self.p_zoom['zk'].value = float(zk); self.p_zoom['c'].value = (float(cx), float(cy))
        self._quad('zoom', -1, 1, 1, -1, 0, 0, 1, 1)
        self.out, self.zm = self.zm, self.out; self.out_t, self.zm_t = self.zm_t, self.out_t      # Ergebnis wird zum Arbeitsbild

    def cover(self, col, a):
        if a <= 0: return
        self.out.use(); self.out.viewport = (0, 0, self.W, self.H)
        _ctx.enable(moderngl.BLEND); _ctx.blend_func = (moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA, moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA)
        c = np.broadcast_to(np.asarray(col, np.float32), (3,)); self.p_sol['col'].value = (float(c[0]) * a, float(c[1]) * a, float(c[2]) * a, float(a))
        self._quad('sol', -1, 1, 1, -1, 0, 0, 1, 1)

    def _mask(self, pr, m):
        """Mask picture of a character (story_render.MaskField) and its place for the program; bilinear like story_render.cmask_field."""
        T = self.__dict__.setdefault('_mkt', {})
        if m.kind not in T:
            a = m.texture(); tx = _ctx.texture((a.shape[1], a.shape[0]), 1, np.ascontiguousarray(a, np.float32).tobytes(), dtype='f4'); tx.filter = (moderngl.NEAREST, moderngl.NEAREST); T[m.kind] = (a, tx)
        a, tx = T[m.kind]; th, tw = a.shape; tx.use(1); w, h = 1920.0 * m.pxu, 1080.0 * m.pxu
        pr['mz'].value = (tw, th); pr['mo'].value = (m.ox - w / 2.0, m.oy - h / 2.0); pr['ms'].value = (tw / w, th / h); pr['rate'].value = float(m.rate)

    def read_f(self):
        """aktuelles Arbeitsbild als float32 H x W x 3 (oberste Zeile zuerst) - fuer Schritte, die nur auf der CPU laufen (Hybrid)"""
        a = np.frombuffer(self.out_t.read(), np.float16).reshape(self.H, self.W, 4)[::-1, :, :3]
        return np.ascontiguousarray(a, dtype=np.float32)

    def begin_f(self, arr):
        """Arbeitsbild aus float32 H x W x 3 (oberste Zeile zuerst) setzen (Gegenstueck zu read_f, auch fuer CPU-berechnete Grundbilder)"""
        self._due = False
        _ctx.disable(moderngl.BLEND); self.out.use(); self.out.viewport = (0, 0, self.W, self.H)
        if getattr(self, '_dynf', None) is None:
            self._dynf = _ctx.texture((self.W, self.H), 3, None, dtype='f4'); self._dynf.filter = (moderngl.NEAREST, moderngl.NEAREST); self._dynf.repeat_x = self._dynf.repeat_y = False
        self._dynf.write(np.ascontiguousarray(arr, np.float32).tobytes()); self._dynf.use(0); self.p_copy['tx'].value = 0
        self._quad('copy', -1, 1, 1, -1, 0, 0, 1, 1)

    def overlay_pm(self, arr4, key=None):
        """vormultipliziertes RGBA (H x W x 4 float32, oberste Zeile zuerst) ueber das Arbeitsbild: fr*(1-a) + rgb. key: name of a picture that never changes, its texture is kept"""
        tx = self.bgt.get(key) if key is not None else getattr(self, '_ovt', None)
        if tx is None:
            tx = _ctx.texture((self.W, self.H), 4, None, dtype='f4'); tx.filter = (moderngl.NEAREST, moderngl.NEAREST); tx.repeat_x = tx.repeat_y = False
            if key is None: self._ovt = tx
            else: self.bgt[key] = tx; tx.write(np.ascontiguousarray(arr4, np.float32).tobytes())
        if key is None: tx.write(np.ascontiguousarray(arr4, np.float32).tobytes())
        self.out.use(); self.out.viewport = (0, 0, self.W, self.H)
        _ctx.enable(moderngl.BLEND); _ctx.blend_func = (moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA, moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA)
        tx.use(0); self.p_ovl['tx'].value = 0
        self._quad('ovl', -1, 1, 1, -1, 0, 0, 1, 1)

    def _pass(self, name, prog):
        """Vollbild-Durchgang Arbeitsbild -> Arbeitsbild ueber den Zweitpuffer (wie zoom)"""
        self._limit(); _ctx.disable(moderngl.BLEND); self.zm.use(); self.zm.viewport = (0, 0, self.W, self.H)
        self.out_t.use(0); prog['tx'].value = 0
        self._quad(name, -1, 1, 1, -1, 0, 0, 1, 1)
        self.out, self.zm = self.zm, self.out; self.out_t, self.zm_t = self.zm_t, self.out_t

    def shift(self, shx, shy):
        """SHAKE: Bild um (shx, shy) Bildpunkte verschieben (cv2.warpAffine Translation, bilinear, Rand schwarz)"""
        self.p_shift['sh'].value = (float(shx), float(shy)); self.p_shift['W'].value = self.W; self.p_shift['H'].value = self.H
        self._pass('shift', self.p_shift)

    @staticmethod
    def _levels(T, t, sets):
        """Texture of a particle for the card, with all its mip levels (below each other): T[id] = (picture, texture, first row). The pictures are kept, so their ids stay unique."""
        mip = sets.get(id(t), ([t], 0))[0]
        if sum(m.shape[0] for m in mip) > int(_ctx.info.get('GL_MAX_TEXTURE_SIZE') or 0): mip = [t]
        a = np.zeros((sum(m.shape[0] for m in mip), max(m.shape[1] for m in mip), 4), np.uint8); y = 0
        tx = _ctx.texture((a.shape[1], a.shape[0]), 4, dtype='f1'); tx.filter = (moderngl.NEAREST, moderngl.NEAREST)
        for m in mip: a[y:y + m.shape[0], :m.shape[1]] = m; T[id(m)] = (m, tx, y); y += m.shape[0]
        tx.write(a.tobytes())

    def quads(self, todo, sheet=0):
        """Particles (list of event_particles.visible) in their order into the working picture; neighbours with the same texture and blending in one go. All mip levels of a texture are below each other in one
        texture of the card: neighbours of different sizes need no order of their own.
        sheet: they are put together on a picture of their own first (black, alpha 1; colour and alpha blended alike), 1 = it is added, 2 = below * alpha + sheet (stage_particles)."""
        if not todo: return
        T = self.__dict__.setdefault('_qt', {}); W, H = self.W, self.H; runs = []; v = np.empty((len(todo), 6, 14), np.float32)
        P = todo.par[:, :4]; M = todo.par[:, 6:12].reshape(-1, 2, 3); U = todo.par[:, 12:18].reshape(-1, 2, 3); C = todo.par[:, 18:22] * 255.0
        for k, (yi, xi) in enumerate(((0, 2), (0, 3), (1, 2), (1, 2), (0, 3), (1, 3))):
            x, y = P[:, xi], P[:, yi]; v[:, k, 0] = x / W * 2 - 1; v[:, k, 1] = 1 - y / H * 2; x, y = x - 0.5, y - 0.5      # the matrices count whole picture points from their middle
            for c in (0, 1): v[:, k, 2 + c] = M[:, c, 0] * x + M[:, c, 1] * y + M[:, c, 2]; v[:, k, 4 + c] = U[:, c, 0] * x + U[:, c, 1] * y + U[:, c, 2]
            v[:, k, 6:10] = C
        at = np.empty(len(todo))
        for i, (t, add) in enumerate(zip(todo.tex, (todo.par[:, 22] != 0).tolist())):
            if id(t) not in T: self._levels(T, t, todo.sets)
            _, tx, y0 = T[id(t)]; at[i] = y0; k = (tx, add)
            if runs and runs[-1][0][0] is tx and runs[-1][0][1] == add: runs[-1][2] += 1
            else: runs.append([k, i, 1])
        v[:, :, 10] = 0; v[:, :, 11] = at[:, None]; v[:, :, 12:] = todo.par[:, None, 4:6]
        if getattr(self, 'p_quads', None) is None: self.p_quads = _ctx.program(vertex_shader=_VS_QUADS, fragment_shader=_FS_QUADS); self._qb = None
        if self._qb is None or self._qb[0].size < v.nbytes:
            if self._qb is not None: self._qb[1].release(); self._qb[0].release()
            b = _ctx.buffer(reserve=max(v.nbytes * 3 // 2, 65536), dynamic=True); self._qb = (b, _ctx.vertex_array(self.p_quads, [(b, '2f 2f 2f 4f 4f', 'p', 'tc', 'uv', 'col', 'box')]))
        self._qb[0].orphan(); self._qb[0].write(v.tobytes()); last = None; o_ = moderngl.ONE; ia_ = moderngl.ONE_MINUS_SRC_ALPHA; into = self.out
        if sheet: into = self.ssf; into.use(); into.viewport = (0, 0, W, H); into.clear(0.0, 0.0, 0.0, 1.0, viewport=(0, 0, W, H))
        for (tx, add), first, n in runs:
            if last and not add and not sheet: self.clamp01()      # light that was added is cut at 1 before something lies over it
            into = into if sheet else self.out; into.use(); into.viewport = (0, 0, W, H); _ctx.enable(moderngl.BLEND); _ctx.blend_func = (o_, ia_, moderngl.SRC_ALPHA, ia_) if sheet else (o_, ia_, o_, ia_)
            tx.use(0); self.p_quads['tx'].value = 0; self.p_quads['add'].value = 1.0 if add else 0.0
            self._qb[1].render(moderngl.TRIANGLES, vertices=6 * n, first=6 * first); last = add
        if sheet:
            self.out.use(); self.out.viewport = (0, 0, W, H); _ctx.blend_func = (o_, o_ if sheet == 1 else moderngl.SRC_ALPHA, moderngl.ZERO, o_); self.ss_t.use(0); self.p_spre['tx'].value = 0; self._quad('spre', -1, 1, 1, -1, 0, 1.0 / self.ss, 1.0 / self.ss, 0)
        if last or sheet: self.clamp01()

    def clamp01(self):
        """Arbeitsbild auf [0, 1] begrenzen (die CPU-Effekte rechnen mit np.clip nach jedem Effekt)"""
        self._due = True

    def gray(self, strength, fill):
        """GRAY_SCALE auf dem undurchsichtigen Arbeitsbild (AdvBGView/AdvStillView, gray_regular)"""
        self.p_gray['S'].value = float(strength); self.p_gray['fill'].value = float(fill)
        self._pass('gray', self.p_gray)

    def cover_lines(self, col, a, axis):
        """Deckkraft je Spalte (axis 0) oder je Bildzeile (axis 1) mit Farbe col: fr*(1-a) + col*a"""
        a = np.ascontiguousarray(np.asarray(a, np.float32).reshape(-1))
        if a.shape[0] != (self.W if axis == 0 else self.H): raise ValueError('Opacity row has %d values' % a.shape[0])
        if not (a > 0).any(): return
        if getattr(self, '_axs', None) is None: self._axs = {}
        n = a.shape[0]
        if n not in self._axs:
            tx = _ctx.texture((n, 1), 1, dtype='f4'); tx.filter = (moderngl.NEAREST, moderngl.NEAREST); tx.repeat_x = tx.repeat_y = False; self._axs[n] = tx
        tx = self._axs[n]; tx.write(a.tobytes())
        self.out.use(); self.out.viewport = (0, 0, self.W, self.H)
        _ctx.enable(moderngl.BLEND); _ctx.blend_func = (moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA, moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA)
        tx.use(0); self.p_cols['ax'].value = 0; self.p_cols['axis'].value = int(axis); self.p_cols['H'].value = self.H
        c = np.broadcast_to(np.asarray(col, np.float32), (3,)); self.p_cols['col'].value = (float(c[0]), float(c[1]), float(c[2]))
        self._quad('cols', -1, 1, 1, -1, 0, 0, 1, 1)

    def cover_cols(self, col, a_row):
        """Wisch-Blende: Deckkraft je Bildspalte (a_row, W Werte float32) mit Farbe col; gleiche Formel wie cover(), nur je Spalte."""
        self.cover_lines(col, a_row, 0)

    def finish(self, asynchron=False):
        """fertiges Bild: 8 Bit RGB als bytes, erste Zeile = oberste Bildzeile (gerundet, nicht abgeschnitten).
        asynchron=True (16.12.): Auslesen in einen von zwei Pixelpuffern anstossen und ein Spaet-Objekt zurueckgeben; .holen() liefert dieselben bytes,
        sobald die GPU fertig ist - so rechnet die CPU schon am naechsten Bild, waehrend die GPU dieses fertigstellt. Gleiche Pixel, nur spaeter abgeholt."""
        _ctx.disable(moderngl.BLEND); self.fin.use(); self.fin.viewport = (0, 0, self.W, self.H)
        self._out_t.use(0); self.p_fin['tx'].value = 0
        self._quad('fin', -1, -1, 1, 1, 0, 1, 1, 0)       # y gespiegelt: Auslesen liefert die unterste Zeile zuerst -> oberste Bildzeile zuerst
        if not asynchron: return self.fin.read(components=3, dtype='f1')
        if not hasattr(self, '_pbo'): self._pbo = [_ctx.buffer(reserve=self.W * self.H * 3) for _ in range(2)]; self._pbo_offen = [None, None]; self._pbo_i = 0
        i = self._pbo_i; self._pbo_i ^= 1
        if self._pbo_offen[i] is not None: self._pbo_offen[i].holen()      # Puffer wird neu benutzt: altes Bild vorher abholen
        self.fin.read_into(self._pbo[i], components=3, dtype='f1')
        sp = Spaet(self._pbo[i]); self._pbo_offen[i] = sp
        return sp


class Spaet:
    """Ein angestossenes Auslesen (Pixelpuffer); holen() wartet auf die GPU und gibt die bytes zurueck (danach gemerkt)."""
    __slots__ = ('pbo', 'b')

    def __init__(self, pbo):
        self.pbo = pbo; self.b = None

    def holen(self):
        if self.b is None: self.b = self.pbo.read(); self.pbo = None
        return self.b


def get_comp(W, H):
    if soft is None and _ctx is None:
        try: _init()
        except Exception:      # no OpenGL on this computer
            if not use_processor(): raise
    if soft is not None: return soft.get_comp(W, H)
    k = (W, H)
    if k not in _COMP: _COMP[k] = Compositor(W, H)
    return _COMP[k]
