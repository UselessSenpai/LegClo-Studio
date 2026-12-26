"""GPU-Weg fuer UI-Prefab-Effekte (ui_shader.PrefabEffekt): dasselbe D3D11-Pixelprogramm (DXBC) des Spiels, das ui_shader.run_ps mit numpy Pixel fuer Pixel rechnet, wird hier
Anweisung fuer Anweisung nach GLSL uebersetzt und auf der Grafikkarte ausgefuehrt. Nichts wird nachgebaut: gleiche Anweisungen, gleiche Parameter, gleiche Texturen.
Die Texturabtastung ahmt cv2.remap (CPU-Weg) nach: Koordinaten werden wie dort auf 1/32 Texel gerundet (INTER_TAB_SIZE), Wrap/Clamp und Nearest/Linear gleich.
Was die CPU-Version mit NichtUmgesetzt ablehnt, lehnt auch diese ab (gleiche Pruefungen vor dem Uebersetzen)."""
import math
import numpy as np
import moderngl
from ui_shader import NichtUmgesetzt, decode_dxbc, _SUPPORTED, _blend  # noqa: F401

_VS = """#version 330
in vec2 p; void main(){ gl_Position = vec4(p, 0.0, 1.0); }"""

_HELP = """
// Bilinear reading with 1/32 steps like the processor's way (cv2.remap), the same numbers. No whole-number divisions or bit operations: older and built-in graphics chips are very slow in them.
// After the first mod() the place lies between -0.5 and the size - 0.5, so a neighbour is at most one texel outside: one comparison is enough.
vec4 smp(sampler2D t, ivec2 sz, ivec2 mode, vec2 uv){
  vec2 s = vec2(sz); vec2 m = vec2(uv.x, 1.0 - uv.y) * s - 0.5;
  if (mode.x == 0) m = mod(m + 0.5, s) - 0.5;
  if (mode.y == 0) { vec2 q = roundEven(m); q = mode.x == 0 ? q + s * (vec2(lessThan(q, vec2(0.0))) - vec2(greaterThanEqual(q, s))) : clamp(q, vec2(0.0), s - 1.0); return texelFetch(t, ivec2(q), 0); }
  vec2 k = roundEven(m * 32.0) * 0.03125; vec2 p = floor(k); vec2 f = k - p; vec2 n = p + 1.0;
  if (mode.x == 0) { p += s * (vec2(lessThan(p, vec2(0.0))) - vec2(greaterThanEqual(p, s))); n -= s * vec2(greaterThanEqual(n, s)); } else { p = clamp(p, vec2(0.0), s - 1.0); n = clamp(n, vec2(0.0), s - 1.0); }
  ivec2 i = ivec2(p), j = ivec2(n);
  vec4 a = texelFetch(t, i, 0), b = texelFetch(t, ivec2(j.x, i.y), 0), c = texelFetch(t, ivec2(i.x, j.y), 0), d = texelFetch(t, j, 0);
  return a * ((1.0 - f.y) * (1.0 - f.x)) + b * ((1.0 - f.y) * f.x) + c * (f.y * (1.0 - f.x)) + d * (f.y * f.x);
}
vec4 movc4(vec4 c, vec4 a, vec4 b){ uvec4 m = floatBitsToUint(c); return vec4(m.x != 0u ? a.x : b.x, m.y != 0u ? a.y : b.y, m.z != 0u ? a.z : b.z, m.w != 0u ? a.w : b.w); }
vec4 mask4(bvec4 b){ return uintBitsToFloat(uvec4(b) * 0xffffffffu); }
"""

_SW = 'xyzw'
_GLF = {0: moderngl.ZERO, 1: moderngl.ONE, 2: moderngl.DST_COLOR, 3: moderngl.SRC_COLOR, 4: moderngl.ONE_MINUS_DST_COLOR, 5: moderngl.SRC_ALPHA, 6: moderngl.ONE_MINUS_SRC_COLOR, 10: moderngl.ONE_MINUS_SRC_ALPHA}


def _src(o, cbidx):
    ty = o['ty']
    if ty == 'imm':
        w = o['imm']; e = 'uintBitsToFloat(uvec4(%du, %du, %du, %du))' % tuple(int(x) for x in w)
        sw = None
    elif ty == 'r': e = 'r%d' % o['idx'][0]; sw = o.get('swz', [0, 1, 2, 3])
    elif ty == 'v':
        if o['idx'][0] not in (1, 2, 3): raise NichtUmgesetzt('DXBC: input v%d not set' % o['idx'][0])
        e = 'v%d' % o['idx'][0]; sw = o.get('swz', [0, 1, 2, 3])
    elif ty == 'cb':
        k = (o['idx'][0], o['idx'][1]); e = 'C[%d]' % cbidx[k]; sw = o.get('swz', [0, 1, 2, 3])
    else: raise NichtUmgesetzt('DXBC: operand %s not implemented' % ty)
    if sw is not None: e = '%s.%s' % (e, ''.join(_SW[k] for k in sw))
    if o['abs']: e = 'abs(%s)' % e
    if o['neg']: e = '(-%s)' % e
    return e


def translate(prog, params, v3=False):
    """prog = decode_dxbc(...); params = {(cb, vektor): vec4} -> (GLSL-Fragmentquelle, cb-Schluessel in Uniform-Reihenfolge, Texturregister)"""
    for (n, sat, ops) in prog['ins']:
        if n not in _SUPPORTED: raise NichtUmgesetzt('DXBC: instruction %s not implemented' % n)
    cbkeys = []
    for (n, sat, ops) in prog['ins']:
        for o in ops:
            if o['ty'] == 'cb':
                k = (o['idx'][0], o['idx'][1])
                if k not in params: raise NichtUmgesetzt('DXBC: constant cb%d[%d] not set' % k)
                if k not in cbkeys: cbkeys.append(k)
    cbidx = {k: i for i, k in enumerate(cbkeys)}
    texres = []
    L = []
    for (n, sat, ops) in prog['ins']:
        if n == 'ret': break
        if n == 'nop': continue
        if n in ('sample', 'sample_l', 'sample_b'):
            dst, crd, rsrc = ops[0], ops[1], ops[2]
            r = rsrc['idx'][0]
            if r not in texres: texres.append(r)
            ex = 'smp(T%d, TS%d, TM%d, %s.xy).%s' % (r, r, r, '(%s)' % _src(crd, cbidx), ''.join(_SW[k] for k in rsrc['swz']))
            L.append(_store(dst, ex, sat)); continue
        if n == 'sincos':
            a = _src(ops[2], cbidx)
            if ops[0]['ty'] != 'null': L.append(_store(ops[0], 'sin(%s)' % a, sat))
            if ops[1]['ty'] != 'null': L.append(_store(ops[1], 'cos(%s)' % a, sat))
            continue
        a = [_src(o, cbidx) for o in ops[1:]]
        if n == 'mov': e = a[0]
        elif n == 'add': e = '(%s + %s)' % (a[0], a[1])
        elif n == 'mul': e = '(%s * %s)' % (a[0], a[1])
        elif n == 'mad': e = '(%s * %s + %s)' % (a[0], a[1], a[2])
        elif n == 'div': e = '(%s / %s)' % (a[0], a[1])
        elif n == 'min': e = 'min(%s, %s)' % (a[0], a[1])
        elif n == 'max': e = 'max(%s, %s)' % (a[0], a[1])
        elif n == 'frc': e = '(%s - floor(%s))' % (a[0], a[0])
        elif n == 'sqrt': e = 'sqrt(%s)' % a[0]
        elif n == 'rsq': e = '(1.0 / sqrt(%s))' % a[0]
        elif n == 'exp': e = 'exp2(%s)' % a[0]
        elif n == 'log': e = 'log2(%s)' % a[0]
        elif n == 'round_ne': e = 'roundEven(%s)' % a[0]
        elif n == 'round_ni': e = 'floor(%s)' % a[0]
        elif n == 'round_pi': e = 'ceil(%s)' % a[0]
        elif n == 'round_z': e = 'trunc(%s)' % a[0]
        elif n in ('dp2', 'dp3', 'dp4'):
            k = int(n[2]); sw = 'xyzw'[:k]; e = 'vec4(dot((%s).%s, (%s).%s))' % (a[0], sw, a[1], sw)
        elif n in ('lt', 'ge', 'eq', 'ne'):
            f = dict(lt='lessThan', ge='greaterThanEqual', eq='equal', ne='notEqual')[n]; e = 'mask4(%s(%s, %s))' % (f, a[0], a[1])
        elif n == 'and': e = 'uintBitsToFloat(floatBitsToUint(%s) & floatBitsToUint(%s))' % (a[0], a[1])
        elif n == 'or': e = 'uintBitsToFloat(floatBitsToUint(%s) | floatBitsToUint(%s))' % (a[0], a[1])
        elif n == 'movc': e = 'movc4(%s, %s, %s)' % (a[0], a[1], a[2])
        elif n == 'itof': e = 'vec4(floatBitsToInt(%s))' % a[0]
        elif n == 'utof': e = 'vec4(floatBitsToUint(%s))' % a[0]
        elif n == 'ftoi': e = 'intBitsToFloat(ivec4(trunc(%s)))' % a[0]
        elif n == 'ftou': e = 'uintBitsToFloat(uvec4(max(trunc(%s), 0.0)))' % a[0]
        else: raise NichtUmgesetzt('DXBC: %s not implemented' % n)
        L.append(_store(ops[0], e, sat))
    head = ['#version 330', 'uniform vec4 C[%d];' % max(1, len(cbkeys)), 'uniform vec4 uCol; uniform vec4 uST; uniform vec4 uRect; uniform vec2 uWH; uniform vec2 uRot; uniform int uH;']
    for r in texres: head.append('uniform sampler2D T%d; uniform ivec2 TS%d; uniform ivec2 TM%d;' % (r, r, r))
    head.append('out vec4 fo;')
    head.append(_HELP)
    if v3: head.append('uniform vec4 v3;')      # further output of the vertex program (battle_map.py)
    elif any(o['ty'] == 'v' and o['idx'][0] == 3 for _n, _s, ops in prog['ins'] for o in ops): raise NichtUmgesetzt('DXBC: input v3 not set')
    body = ['void main(){',
            '  float px = floor(gl_FragCoord.x); float py = float(uH - 1) - floor(gl_FragCoord.y);',
            '  vec2 uv0 = vec2((px + 0.5 - uRect.x) / uWH.x, 1.0 - (py + 0.5 - uRect.y) / uWH.y);',
            '  if (uRot.y != 0.0) { vec2 g = vec2(px, py) + 0.5 - uRect.xy - 0.5 * uWH; uv0 = vec2(g.x * uRot.x - g.y * uRot.y, -(g.x * uRot.y + g.y * uRot.x)) / uWH + 0.5; }',      # picture turned by the angle with this cosine and sine
            '  if (uv0.x < 0.0 || uv0.x > 1.0 || uv0.y < 0.0 || uv0.y > 1.0) discard;',
            '  vec2 uv = uv0 * uST.xy + uST.zw;',
            '  vec4 v1 = uCol; vec4 v2 = vec4(uv, 0.0, 0.0); vec4 o0 = vec4(0.0);']
    for i in range(prog['temps']): body.append('  vec4 r%d = vec4(0.0);' % i)
    body += ['  ' + l for l in L]
    body += ['  fo = o0; }']
    return '\n'.join(head + body), cbkeys, texres


def _store(o, e, sat):
    ty = o['ty']
    if ty == 'null': return ''
    if sat: e = 'clamp(%s, 0.0, 1.0)' % e
    if ty == 'r': tgt = 'r%d' % o['idx'][0]
    elif ty == 'o':
        if o['idx'][0] != 0: raise NichtUmgesetzt('DXBC: output o%d not implemented' % o['idx'][0])
        tgt = 'o0'
    else: raise NichtUmgesetzt('DXBC: target %s not implemented' % ty)
    m = ''.join(_SW[c] for c in o['mask'])
    return '%s.%s = (%s).%s;' % (tgt, m, e, m)


_QB = {}


def _gl_tex(tx, ctx):
    """_Tex -> GL-Textur (RGBA8, Zeile 0 = oben, Werte exakt u8)"""
    if getattr(tx, '_gl', None) is None or tx._gl[2] is not ctx:
        u8 = np.clip(np.rint(tx.a * 255.0), 0, 255).astype(np.uint8)
        if not np.array_equal(u8.astype(np.float32) / 255.0, tx.a): raise NichtUmgesetzt('Texture not made of 8-bit values')
        h, w = u8.shape[:2]
        t = ctx.texture((w, h), 4, np.ascontiguousarray(u8).tobytes()); t.filter = (moderngl.NEAREST, moderngl.NEAREST); t.repeat_x = t.repeat_y = False
        tx._gl = (t, (w, h), ctx)
    return tx._gl[:2]


def _setu(pr, name, val):
    if name in pr: pr[name].value = val


def draw(pf, tt, comp, scale, off=(0.0, 0.0)):
    """Wie PrefabEffekt.draw, aber auf der GPU (comp = raster_gl.Compositor; Arbeitsbild comp.out). Gleiche Rechteck-/UV-Rechnung wie dort (off = pixel offset of the effect layer, as there).
    Erst werden alle Images vorbereitet (Pruefungen, Uebersetzung, Texturen), erst dann gezeichnet: wirft die Vorbereitung NichtUmgesetzt, bleibt das Bild unveraendert."""
    ctx = comp.ctx      # the preview of Watch has its own copy of raster_gl with its own context
    H, W = comp.H, comp.W
    jobs = []
    for im in pf.imgs:
        w = im['w'] * scale; h = im['h'] * scale
        x0 = W / 2.0 + im['cx'] * scale - w / 2.0; y0 = H / 2.0 - im['cy'] * scale - h / 2.0
        if off[0] or off[1]: x0 += off[0]; y0 += off[1]
        rot = im.get('rot', 0.0); rot = rot if abs(rot) > 1e-9 else 0.0; cr, sr = math.cos(rot), math.sin(rot); bw, bh = (w * abs(cr) + h * abs(sr), w * abs(sr) + h * abs(cr)) if rot else (w, h); mx, my = x0 + w / 2.0, y0 + h / 2.0      # limits of the turned picture
        xa = max(0, int(np.floor(mx - bw / 2.0))); xb = min(W, int(np.ceil(mx + bw / 2.0))); ya = max(0, int(np.floor(my - bh / 2.0))); yb = min(H, int(np.ceil(my + bh / 2.0)))
        if xb <= xa or yb <= ya: continue
        c = im['color']; col = (float(c['r']), float(c['g']), float(c['b']), float(c['a'])); mat = im['mat']
        uni = dict(uCol=col, uRect=(float(x0), float(y0), 0.0, 0.0), uWH=(float(w), float(h)), uH=H, uRot=(cr, sr)); binds = []; cbytes = None
        if mat is None:
            if rot: raise NichtUmgesetzt('Turned picture without a material not implemented')
            ent = _QB.get(('plain', id(ctx)))
            if ent is None:
                src = """#version 330
uniform vec4 uCol; uniform vec4 uRect; uniform vec2 uWH; uniform int uH; out vec4 fo;
void main(){ float px = floor(gl_FragCoord.x); float py = float(uH - 1) - floor(gl_FragCoord.y);
  vec2 uv0 = vec2((px + 0.5 - uRect.x) / uWH.x, 1.0 - (py + 0.5 - uRect.y) / uWH.y);
  if (uv0.x < 0.0 || uv0.x > 1.0 || uv0.y < 0.0 || uv0.y > 1.0) discard; fo = uCol; }"""
                ent = _QB[('plain', id(ctx))] = (ctx.program(vertex_shader=_VS, fragment_shader=src), None, None)
            pr = ent[0]; sf, df = 5, 10
        else:
            sh = mat['shader']; kw = frozenset(k for k in mat['kw'] if k in sh['keywords'])
            prog = None
            for f in sh['frag']:
                if f['keywords'] == kw: prog = f; break
            if prog is None: raise NichtUmgesetzt('Shader %s: no variant for the keywords %s' % (sh['name'], sorted(kw)))
            d = mat['cache'].get(kw)
            if d is None:
                d = decode_dxbc(prog['dxbc'])
                if d['ptype'] != 0: raise NichtUmgesetzt('Shader: no pixel program')
                mat['cache'][kw] = d
            ptab = prog['params']
            mt = mat['tex'].get('_MainTex'); st = (1.0, 1.0, 0.0, 0.0)
            if mt is not None and tuple(mt[1]) != (1.0, 1.0, 0.0, 0.0):
                pf._check_vs(sh, kw); st = tuple(float(v) for v in mt[1])
            P = pf._params(mat, d, ptab, tt)
            key = (id(mat), kw, id(ctx)); ent = _QB.get(key)
            if ent is None:
                srcf, cbkeys, texres = translate(d, P)
                ent = _QB[key] = (ctx.program(vertex_shader=_VS, fragment_shader=srcf), cbkeys, texres, mat)
            pr, cbkeys, texres = ent[0], ent[1], ent[2]
            texs = {}
            for nm, (reg, smp) in ptab['texs'].items():
                if reg not in d['tex']: continue
                e_ = mat['tex'].get(nm)
                if e_ is not None: texs[reg] = pf._texture(e_[0])
                else:
                    pi = sh['props'].get(nm)
                    if pi is None: raise NichtUmgesetzt('Texture %s: no shader default' % nm)
                    texs[reg] = pf._default_tex(pi['m_DefTexture']['m_DefaultName'])
            cbytes = np.array([P[k] for k in cbkeys] or [np.zeros(4, np.float32)], np.float32).reshape(-1, 4).tobytes()
            uni['uST'] = st
            for i, r in enumerate(texres):
                tx = texs.get(r)
                if tx is None: raise NichtUmgesetzt('DXBC: texture t%d not set' % r)
                if tx.wrapu != tx.wrapv: raise NichtUmgesetzt('Texture with different wrap in u and v not implemented')
                if tx.filt not in (0, 1): raise NichtUmgesetzt('Texture filter %d (mipmaps) not implemented' % tx.filt)
                g, sz = _gl_tex(tx, ctx); binds.append((i + 1, g)); uni['T%d' % r] = i + 1; uni['TS%d' % r] = sz; uni['TM%d' % r] = (int(tx.wrapu), int(tx.filt))
            sname, sval, dname, dval, oname, oval = sh['blend']
            sf = int(mat['floats'][sname]) if sname != '<noninit>' else int(sval)
            df = int(mat['floats'][dname]) if dname != '<noninit>' else int(dval)
            if oname != '<noninit>' or oval != 0: raise NichtUmgesetzt('Blend operation not Add')
        if sf not in _GLF or df not in _GLF: raise NichtUmgesetzt('Blend factor %d/%d not implemented' % (sf, df))
        jobs.append((pr, uni, cbytes, binds, (sf, df), (xa, xb, ya, yb)))
    for pr, uni, cbytes, binds, (sf, df), (xa, xb, ya, yb) in jobs:
        comp.out.use(); comp.out.viewport = (0, 0, W, H); ctx.enable(moderngl.BLEND)
        ctx.blend_func = (_GLF[sf], _GLF[df], moderngl.ZERO, moderngl.ONE)
        for u, g in binds: g.use(u)
        for k, v in uni.items(): _setu(pr, k, v)
        if cbytes is not None and 'C' in pr: pr['C'].write(cbytes)
        qb = ctx.buffer(np.array([xa / W * 2 - 1, 1 - ya / H * 2, xb / W * 2 - 1, 1 - ya / H * 2, xa / W * 2 - 1, 1 - yb / H * 2, xb / W * 2 - 1, 1 - yb / H * 2], np.float32).tobytes())
        vao = ctx.vertex_array(pr, [(qb, '2f', 'p')]); vao.render(moderngl.TRIANGLE_STRIP); vao.release(); qb.release()
        comp.clamp01()


def forget(pf):
    """Free programs and textures of a prefab that is not shown any more (in the thread that drew it)."""
    for im in pf.imgs:
        for k in [k for k in _QB if im['mat'] is not None and k[0] == id(im['mat'])]: _QB.pop(k)[0].release()
    for t in getattr(pf, '_tcache', {}).values():
        if getattr(t, '_gl', None) is not None: t._gl[0].release(); t._gl = None


_FAST = "vec4 smp(sampler2D t, ivec2 sz, ivec2 mode, vec2 uv){ return textureLod(t, vec2(uv.x, 1.0 - uv.y), 0.0); }\n"      # the texture unit of the graphics card, as in the game


def draw_map(comp, m, tt, rect, base, st):
    """Map of a battle card (battle_map.Map) as new base picture. st = what the last call returned (programs and textures of this map), or None."""
    ctx = comp.ctx; W, H = comp.W, comp.H; P = m.params(tt)
    if st is None or st['ctx'] is not ctx:
        src, keys, texres = translate(m.prog, P, m.v3 is not None); a = src.index('vec4 smp('); b = src.index('vec4 movc4('); src = src[:a] + _FAST + src[b:].replace('fo = o0;', 'fo = clamp(o0, 0.0, 1.0);'); tex = {}
        lim = ctx.info['GL_MAX_TEXTURE_SIZE']
        for r in texres:
            t = m.tex[r]; h, w = t.u8.shape[:2]
            if max(w, h) > lim: raise NichtUmgesetzt('Texture %d x %d is too large for this graphics card' % (w, h))
            if id(t) not in tex:
                g = ctx.texture((w, h), 4, t.u8); g.filter = (moderngl.LINEAR, moderngl.LINEAR); g.repeat_x = g.repeat_y = t.wrapu == 0; tex[id(t)] = g
        st = dict(ctx=ctx, pr=ctx.program(vertex_shader=_VS, fragment_shader=src), keys=keys, tex=[(r, tex[id(m.tex[r])]) for r in texres])
        st['va'] = ctx.simple_vertex_array(st['pr'], ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], 'f4').tobytes()), 'p')
    pr = st['pr']; x, y, w, h = rect
    if m.blend[0] not in _GLF or m.blend[1] not in _GLF: raise NichtUmgesetzt('Blend factor %d/%d not implemented' % m.blend)
    for i, (r, g) in enumerate(st['tex']): g.use(i + 1); _setu(pr, 'T%d' % r, i + 1)
    for k, v in dict(uCol=m.v1, uST=(1.0, 1.0, 0.0, 0.0), uRect=(float(x), float(y), 0.0, 0.0), uWH=(float(w), float(h)), uRot=(1.0, 0.0), uH=H).items(): _setu(pr, k, v)
    if m.v3 is not None: _setu(pr, 'v3', m.v3)
    if 'C' in pr: pr['C'].write(np.array([P[k] for k in st['keys']] or [np.zeros(4, np.float32)], np.float32).reshape(-1, 4).tobytes())
    comp.out.use(); comp.out.viewport = (0, 0, W, H); comp.out.clear(*base, 1.0); ctx.enable(moderngl.BLEND); ctx.blend_func = (_GLF[m.blend[0]], _GLF[m.blend[1]], moderngl.ZERO, moderngl.ONE)
    st['va'].render(moderngl.TRIANGLE_STRIP); ctx.disable(moderngl.BLEND)
    return st
