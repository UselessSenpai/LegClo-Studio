"""Prefab-Effekte (AdvEffectType.Kind 2: battle/map/effect/<name>/<name>.prefab) aus den Spieldaten rendern.

Alles kommt aus dem Prefab-Buendel des Spiels:
  * Hierarchie (Transform/RectTransform: Anker, Pivot, sizeDelta, Position, Skalierung), Image-Komponenten (Farbe, Material, Sprite),
  * Material (Shader-Name, Schluesselwoerter, Float-/Farb-/Textur-Eigenschaften, Kachelung/Versatz),
  * Texturen (Texture2D, Wrap-/Filtermodus),
  * Shader: das D3D11-Programm (DXBC SM4/5) der passenden Variante (Schluesselwort-Menge des Materials) sowie die Parametertabelle des Shaders
    (Name -> Offset im Constant Buffer, Textur -> Register). Das Programm wird Pixel fuer Pixel mit numpy ausgefuehrt (kein nachgebauter Look).
  * Blend-Zustand: Src/Dst aus den Material-Floats, die der Shader-Pass benennt (Blend [_BlendSrc] [_BlendDst]).
Was die Daten nicht eindeutig belegen, loest NichtUmgesetzt aus (der Aufrufer macht daraus LayoutNichtBelegt: kein Clip, keine Schaetzung).

Einzige Laufzeit-Annahme: _Time (Unity: globale Spielzeit) beginnt mit dem Effekt (t = 0 beim Start des Effekts); die absolute Spielzeit zum Start steht in keiner Datei.
"""
import struct, re, math
import numpy as np


class NichtUmgesetzt(RuntimeError):
    pass


# ----------------------------------------------------------------------------------------------------------------- DXBC
_OP = {0: 'add', 1: 'and', 14: 'div', 15: 'dp2', 16: 'dp3', 17: 'dp4', 24: 'eq', 25: 'exp', 26: 'frc', 29: 'ge', 31: 'if', 18: 'else', 21: 'endif',
       43: 'itof', 47: 'log', 49: 'lt', 50: 'mad', 51: 'min', 52: 'max', 53: 'customdata', 54: 'mov', 55: 'movc', 56: 'mul', 57: 'ne', 60: 'or',
       62: 'ret', 64: 'round_ne', 65: 'round_ni', 66: 'round_pi', 67: 'round_z', 68: 'rsq', 69: 'sample', 72: 'sample_l', 74: 'sample_b', 75: 'sqrt',
       77: 'sincos', 86: 'utof', 27: 'ftoi', 28: 'ftou', 13: 'discard', 88: 'dcl_resource', 89: 'dcl_constant_buffer', 90: 'dcl_sampler', 95: 'dcl_input',
       98: 'dcl_input_ps', 99: 'dcl_input_ps_sgv', 100: 'dcl_input_ps_siv', 101: 'dcl_output', 104: 'dcl_temps', 106: 'dcl_global_flags',
       96: 'dcl_input_sgv', 97: 'dcl_input_siv', 102: 'dcl_output_sgv', 103: 'dcl_output_siv', 58: 'nop', 8: 'continuec', 48: 'loop', 22: 'endloop',
       2: 'break', 3: 'breakc', 76: 'switch', 23: 'endswitch', 6: 'case', 10: 'default', 105: 'dcl_indexable_temp', 35: 'imad', 30: 'iadd', 38: 'imul'}
_DCL_SKIP = ('dcl_global_flags',)
_TY = {0: 'r', 1: 'v', 2: 'o', 3: 'x', 4: 'imm', 6: 's', 7: 't', 8: 'cb', 13: 'null'}


def _operand(w, i):
    t = w[i]; i += 1
    ncomp = t & 3; sel = (t >> 2) & 3; cm = (t >> 4) & 0xff; ty = (t >> 12) & 0xff; dim = (t >> 20) & 3
    reps = [(t >> 22) & 7, (t >> 25) & 7, (t >> 28) & 7]
    ext = t >> 31; neg = False; ab = False
    while ext:
        e = w[i]; i += 1; ext = e >> 31
        if (e & 0x3f) == 1:
            m = (e >> 6) & 0xff; neg = m in (1, 3); ab = m in (2, 3)
    o = dict(ty=_TY.get(ty, 'type%d' % ty), neg=neg, abs=ab, ncomp=ncomp)
    if ty == 4:
        if ncomp == 1: o['imm'] = [w[i]] * 4; i += 1
        else: o['imm'] = [w[i + k] for k in range(4)]; i += 4
        return o, i
    idx = []
    for d in range(dim):
        if reps[d] != 0: raise NichtUmgesetzt('DXBC: relatively addressed operand not implemented')
        idx.append(w[i]); i += 1
    o['idx'] = idx
    c = 'xyzw'
    if sel == 0: o['mask'] = [k for k in range(4) if cm >> k & 1]; o['swz'] = o['mask']
    elif sel == 1: o['swz'] = [(cm >> (2 * k)) & 3 for k in range(4)]
    else: o['swz'] = [cm & 3] * 4
    if ncomp == 0: o['swz'] = [0, 0, 0, 0]
    return o, i


def decode_dxbc(d):
    """-> dict(ptype, cb {slot: Vektoren}, temps, ins [(op, sat, [operand])])"""
    if isinstance(d, dict): return d      # already taken apart (particle_program)
    if d[:4] != b'DXBC': raise NichtUmgesetzt('not DXBC')
    n = struct.unpack('<I', d[28:32])[0]
    body = None
    for k in range(n):
        o = struct.unpack('<I', d[32 + 4 * k:36 + 4 * k])[0]
        if d[o:o + 4] in (b'SHDR', b'SHEX'):
            sz = struct.unpack('<I', d[o + 4:o + 8])[0]; body = d[o + 8:o + 8 + sz]
    if body is None: raise NichtUmgesetzt('DXBC without program')
    w = struct.unpack('<%dI' % (len(body) // 4), body)
    ptype = w[0] >> 16
    res = dict(ptype=ptype, cb={}, temps=0, ins=[], tex=set(), smp=set(), uses_cb=set())
    i = 2
    while i < len(w):
        t = w[i]; op = t & 0x7ff; ln = (t >> 24) & 0x7f; sat = (t >> 13) & 1
        if op == 53: i += w[i + 1]; continue
        name = _OP.get(op)
        j = i + 1; ext = t >> 31
        while ext: ext = w[j] >> 31; j += 1
        if name is None: raise NichtUmgesetzt('DXBC: opcode %d not implemented' % op)
        if name.startswith('dcl_'):
            if name == 'dcl_temps': res['temps'] = w[j]
            elif name == 'dcl_constant_buffer':
                o, _ = _operand(w, j); res['cb'][o['idx'][0]] = o['idx'][1]
            elif name == 'dcl_resource': o, _ = _operand(w, j); res['tex'].add(o['idx'][0])
            elif name == 'dcl_sampler': o, _ = _operand(w, j); res['smp'].add(o['idx'][0])
            elif name in ('dcl_indexable_temp',): raise NichtUmgesetzt('DXBC: indexable temp not implemented')
            i += ln; continue
        ops = []
        while j < i + ln:
            o, j = _operand(w, j); ops.append(o)
        for o in ops:
            if o['ty'] == 'cb': res['uses_cb'].add((o['idx'][0], o['idx'][1]))
        res['ins'].append((name, sat, ops))
        i += ln
    return res


def particle_program(sh):
    """The old particle shaders (Mobile/Particles/...) as shader of an Image: they take the colour from input 0 and the texture coordinate from input 1 instead of 1 and 2. Additive and Alpha Blended are
    texture x colour; some bundles contain them only as OpenGL text, so that this one calculation is written down here."""
    r = lambda ty, i, swz=(0, 1, 2, 3): dict(ty=ty, idx=[i], swz=list(swz), mask=[0, 1, 2, 3], abs=False, neg=False); out = []
    for f in sh['frag']:
        if sh['name'].rsplit('/', 1)[-1] in ('Additive', 'Alpha Blended'):
            d = dict(ptype=0, cb={}, temps=1, tex={0}, smp={0}, uses_cb=set(), ins=[('sample', 0, [r('r', 0), r('v', 2, (0, 1, 0, 0)), r('t', 0), r('s', 0)]), ('mul', 0, [r('o', 0), r('r', 0), r('v', 1)]), ('ret', 0, [])])
            f = dict(keywords=f['keywords'], dxbc=d, params=dict(cbs={}, binds={}, texs={'_MainTex': (0, 0)}))
        elif 'dxbc' in f:
            d = decode_dxbc(f['dxbc'])
            for _n, _s, ops in d['ins']:
                for o in ops:
                    if o['ty'] == 'v': o['idx'] = [o['idx'][0] + 1]
            f = dict(f, dxbc=d)
        out.append(f)
    return dict(sh, frag=out)


_SUPPORTED = {'add', 'mul', 'mad', 'div', 'mov', 'movc', 'dp2', 'dp3', 'dp4', 'min', 'max', 'frc', 'sqrt', 'rsq', 'exp', 'log', 'sincos', 'lt', 'ge', 'eq', 'ne',
              'and', 'or', 'sample', 'sample_l', 'sample_b', 'ret', 'round_ne', 'round_ni', 'round_pi', 'round_z', 'itof', 'utof', 'ftoi', 'ftou', 'nop'}


class _Tex:
    """Textur als float32-RGBA-Feld (Zeile 0 = oben) plus Adressierung (Texture2D.m_TextureSettings)."""
    def __init__(self, img, wrapu, wrapv, filt):
        self.a = np.ascontiguousarray(img, np.float32) / 255.0; self.wrapu = wrapu; self.wrapv = wrapv; self.filt = filt

    def sample(self, u, v):
        import cv2
        h, w = self.a.shape[:2]
        if self.wrapu != self.wrapv: raise NichtUmgesetzt('Texture with different wrap in u and v not implemented')
        if self.filt not in (0, 1): raise NichtUmgesetzt('Texture filter %d (mipmaps) not implemented' % self.filt)
        mx = (u * w - 0.5).astype(np.float32); my = ((1.0 - v) * h - 0.5).astype(np.float32)
        if self.wrapu == 0:      # Repeat
            mx = np.mod(mx + 0.5, w).astype(np.float32) - 0.5; my = np.mod(my + 0.5, h).astype(np.float32) - 0.5
            a = np.pad(self.a, ((1, 1), (1, 1), (0, 0)), mode='wrap'); mx = mx + 1; my = my + 1
            bm = cv2.BORDER_REPLICATE
        else:
            a = self.a; bm = cv2.BORDER_REPLICATE
        mode = cv2.INTER_LINEAR if self.filt == 1 else cv2.INTER_NEAREST
        out = np.empty(u.shape + (4,), np.float32)
        out[...] = cv2.remap(a, mx, my, mode, borderMode=bm)
        return out


def run_ps(prog, params, tex_by_res, uv, color, grid, v3=None):
    """Fuehrt ein Pixelprogramm aus. params: {(cb, vektor): np.array(4)}; tex_by_res: {Resource: (_Tex)}; uv (H,W,2); color (4,) Vertexfarbe -> (H,W,4)."""
    H, W = grid
    N = H * W
    for (n, sat, ops) in prog['ins']:
        if n not in _SUPPORTED: raise NichtUmgesetzt('DXBC: instruction %s not implemented' % n)
    R = [np.zeros((N, 4), np.float32) for _ in range(prog['temps'])]
    V = {1: np.broadcast_to(np.asarray(color, np.float32)[None, :], (N, 4)),
         2: np.concatenate([uv.reshape(N, 2), np.zeros((N, 2), np.float32)], axis=1).astype(np.float32)}
    if v3 is not None: V[3] = np.broadcast_to(np.asarray(v3, np.float32)[None, :], (N, 4))      # further output of the vertex program
    O = {0: np.zeros((N, 4), np.float32)}

    def fetch(o):
        ty = o['ty']
        if ty == 'imm': a = np.array([o['imm']], np.uint32).view(np.float32)
        elif ty == 'r': a = R[o['idx'][0]]
        elif ty == 'v':
            if o['idx'][0] not in V: raise NichtUmgesetzt('DXBC: input v%d not set' % o['idx'][0])
            a = V[o['idx'][0]]
        elif ty == 'cb':
            k = (o['idx'][0], o['idx'][1])
            if k not in params: raise NichtUmgesetzt('DXBC: constant cb%d[%d] not set' % k)
            a = params[k][None, :]
        else: raise NichtUmgesetzt('DXBC: operand %s not implemented' % ty)
        a = a[:, o.get('swz', [0, 1, 2, 3])]
        if o['abs']: a = np.abs(a)
        if o['neg']: a = -a
        return a

    def store(o, val, sat):
        ty = o['ty']
        if ty == 'null': return
        if sat: val = np.clip(val, 0.0, 1.0)
        if ty == 'r': tgt = R[o['idx'][0]]
        elif ty == 'o': tgt = O[o['idx'][0]]
        else: raise NichtUmgesetzt('DXBC: target %s not implemented' % ty)
        for c in o['mask']:
            tgt[:, c] = val[:, c] if val.shape[0] == N else val[0, c]

    def bits(a): return np.ascontiguousarray(a).view(np.uint32)
    with np.errstate(all='ignore'):
        for (n, sat, ops) in prog['ins']:
            if n == 'ret': break
            if n == 'nop': continue
            if n in ('sample', 'sample_l', 'sample_b'):
                dst, crd, rsrc, smp = ops[0], ops[1], ops[2], ops[3]
                tx = tex_by_res.get(rsrc['idx'][0])
                if tx is None: raise NichtUmgesetzt('DXBC: texture t%d not set' % rsrc['idx'][0])
                c = fetch(crd)
                if c.shape[0] != N: c = np.broadcast_to(c, (N, 4))
                s = tx.sample(c[:, 0].reshape(H, W), c[:, 1].reshape(H, W)).reshape(N, 4)
                store(dst, s[:, rsrc['swz']], sat); continue
            if n == 'sincos':
                a = fetch(ops[2]);
                if ops[0]['ty'] != 'null': store(ops[0], np.sin(a), sat)
                if ops[1]['ty'] != 'null': store(ops[1], np.cos(a), sat)
                continue
            a = [fetch(o) for o in ops[1:]]
            if n == 'mov': r = a[0]
            elif n == 'add': r = a[0] + a[1]
            elif n == 'mul': r = a[0] * a[1]
            elif n == 'mad': r = a[0] * a[1] + a[2]
            elif n == 'div': r = a[0] / a[1]
            elif n == 'min': r = np.minimum(a[0], a[1])
            elif n == 'max': r = np.maximum(a[0], a[1])
            elif n == 'frc': r = a[0] - np.floor(a[0])
            elif n == 'sqrt': r = np.sqrt(a[0])
            elif n == 'rsq': r = 1.0 / np.sqrt(a[0])
            elif n == 'exp': r = np.exp2(a[0])
            elif n == 'log': r = np.log2(a[0])
            elif n == 'round_ne': r = np.rint(a[0])
            elif n == 'round_ni': r = np.floor(a[0])
            elif n == 'round_pi': r = np.ceil(a[0])
            elif n == 'round_z': r = np.trunc(a[0])
            elif n in ('dp2', 'dp3', 'dp4'):
                k = int(n[2]); s_ = (a[0][:, :k] * a[1][:, :k]).sum(axis=1, keepdims=True); r = np.repeat(s_, 4, axis=1)
            elif n in ('lt', 'ge', 'eq', 'ne'):
                f = dict(lt=np.less, ge=np.greater_equal, eq=np.equal, ne=np.not_equal)[n]
                r = np.where(f(a[0], a[1]), np.uint32(0xffffffff), np.uint32(0)).astype(np.uint32).view(np.float32)
            elif n == 'and': r = (bits(a[0]) & bits(a[1])).view(np.float32)
            elif n == 'or': r = (bits(a[0]) | bits(a[1])).view(np.float32)
            elif n == 'movc': r = np.where(bits(a[0]) != 0, a[1], a[2])
            elif n == 'itof': r = bits(a[0]).view(np.int32).astype(np.float32)
            elif n == 'utof': r = bits(a[0]).astype(np.float32)
            elif n == 'ftoi': r = np.trunc(a[0]).astype(np.int32).view(np.float32)
            elif n == 'ftou': r = np.maximum(np.trunc(a[0]), 0).astype(np.uint32).view(np.float32)
            else: raise NichtUmgesetzt('DXBC: %s not implemented' % n)
            store(ops[0], r, sat)
    return O[0].reshape(H, W, 4)


# ----------------------------------------------------------------------------------------------------------------- Shader-Blob
def _lz4():
    import lz4.block
    return lz4.block


def shader_programs(shader_obj):
    """D3D11-Teil (Plattform 4) eines Unity-Shaders -> dict(name, frag=[{keywords, dxbc, params}], blend=(Src-Eigenschaft, Dst-Eigenschaft))
    Zuordnung wie im Shader-Objekt: ParsedForm.progFragment.m_PlayerSubPrograms (Blob-Index, Schluesselwort-Indizes) und m_ParameterBlobIndices (Parametertabelle je Programm)."""
    t = shader_obj.read_typetree()
    plats = list(t['platforms'])
    if 4 not in plats and 9 in plats: return _gles_programm(t, plats)
    if 4 not in plats: raise NichtUmgesetzt('Shader %s has no D3D11 program (platforms %s)' % (t['m_ParsedForm']['m_Name'], plats))
    pi = plats.index(4)
    blob = bytes(t['compressedBlob'])
    off = t['offsets'][pi][0]; cl = t['compressedLengths'][pi][0]; dl = t['decompressedLengths'][pi][0]
    d = _lz4().decompress(blob[off:off + cl], uncompressed_size=dl)
    cnt = struct.unpack('<I', d[:4])[0]
    ents = [struct.unpack('<III', d[4 + 12 * k:16 + 12 * k]) for k in range(cnt)]
    pf = t['m_ParsedForm']
    if len(pf['m_SubShaders']) != 1 or len(pf['m_SubShaders'][0]['m_Passes']) != 1: raise NichtUmgesetzt('Shader with several SubShaders/passes not implemented')
    ps = pf['m_SubShaders'][0]['m_Passes'][0]
    kwn = pf['m_KeywordNames']
    pr = ps['progFragment']
    tiers = [k for k, lst in enumerate(pr['m_PlayerSubPrograms']) if lst]
    if len(tiers) != 1: raise NichtUmgesetzt('Shader: several/no hardware tiers')
    tr = tiers[0]
    frag = []
    for sp, pbi in zip(pr['m_PlayerSubPrograms'][tr], pr['m_ParameterBlobIndices'][tr]):
        bi = sp['m_BlobIndex']
        o, ln, _z = ents[bi]; e = d[o:o + ln]
        p = e.find(b'DXBC')
        if p < 0: raise NichtUmgesetzt('Shader blob: program without DXBC')
        sz = struct.unpack('<I', e[p + 24:p + 28])[0]
        o2, ln2, _z2 = ents[pbi]
        frag.append(dict(keywords=frozenset(kwn[i] for i in sp['m_KeywordIndices']), dxbc=bytes(e[p:p + sz]), params=_parse_params(d[o2:o2 + ln2])))
    nidx = {i: n for n, i in (a if isinstance(a, (list, tuple)) else (a['first'], a['second']) for a in ps['m_NameIndices'])}
    def common(pr_):
        cp = pr_['m_CommonParameters']; out = {}; binds = {}
        for cb in cp['m_ConstantBuffers']:
            if cb['m_MatrixParams'] or cb['m_StructParams']: continue
            nm = nidx[cb['m_NameIndex']]
            out[nm] = (cb['m_Size'], {nidx[v['m_NameIndex']]: (v['m_Index'], 1, v['m_Dim']) for v in cb['m_VectorParams'] if not v['m_ArraySize']})
        for b in cp['m_ConstantBufferBindings']: binds[nidx[b['m_NameIndex']]] = b['m_Index']
        return out, binds
    cc, cbind = common(pr)
    for f in frag:
        for nm, (size, pars) in cc.items():
            if nm in f['params']['cbs']: f['params']['cbs'][nm][1].update(pars)
            else: f['params']['cbs'][nm] = (size, dict(pars))
        for nm, b in cbind.items(): f['params']['binds'].setdefault(nm, b)
        for q in pr['m_CommonParameters']['m_TextureParams']: f['params']['texs'].setdefault(nidx[q['m_NameIndex']], (q['m_Index'], q['m_SamplerIndex']))      # textures that all variants share
    vr = ps['progVertex']; vc, _vb = common(vr)
    vt = [k for k, lst in enumerate(vr['m_PlayerSubPrograms']) if lst]
    vert = {}
    if len(vt) == 1:
        for sp in vr['m_PlayerSubPrograms'][vt[0]]:
            o, ln, _z = ents[sp['m_BlobIndex']]; e = d[o:o + ln]; p = e.find(b'DXBC')
            if p >= 0: vert[frozenset(kwn[i] for i in sp['m_KeywordIndices'])] = bytes(e[p:p + struct.unpack('<I', e[p + 24:p + 28])[0]])
    vst = vc.get('$Globals', (0, {}))[1].get('_MainTex_ST'); vcol = vc.get('$Globals', (0, {}))[1].get('_Color')
    st = ps['m_State']['rtBlend0']
    bl = (st['srcBlend']['name'], st['srcBlend']['val'], st['destBlend']['name'], st['destBlend']['val'], st['blendOp']['name'], st['blendOp']['val'])
    props = {p_['m_Name']: p_ for p_ in pf['m_PropInfo']['m_Props']}
    return dict(name=pf['m_Name'], frag=frag, blend=bl, props=props, keywords=set(kwn), vert=vert, vst=vst, vcol=vcol)



def vertex_tint(mat):
    """Colour of the material the vertex program multiplies the colour of the corner points with (output o1 = input v1 x _Color), or None."""
    sh = mat['shader']; vd = sh.get('vert', {}).get(frozenset(k for k in mat['kw'] if k in sh['keywords'])); at = sh.get('vcol')
    if vd is None or at is None: return None
    w = [(n, ops) for n, _s, ops in decode_dxbc(vd)['ins'] if ops and ops[0]['ty'] == 'o' and ops[0]['idx'][0] == 1]; k = {'ty': 'cb', 'idx': [0, at[0] // 16]}
    if len(w) != 1 or w[0][0] != 'mul' or not any(q['ty'] == 'v' and q['idx'] == [1] for q in w[0][1][1:]) or not any(q['ty'] == 'cb' and q['idx'] == k['idx'] for q in w[0][1][1:]): return None
    c = mat['colors'].get('_Color'); return None if c is None else tuple(float(c[x]) for x in 'rgba')


def _gles_programm(t, plats):
    """Shader ohne D3D11-Programm: GLES3-Quelltext (Plattform 9, GLSL ES 3.0 - von Unity aus HLSL uebersetzt) lesen. Genau eine Variante ohne Schluesselwoerter, Vertex-Teil nur uv * _MainTex_ST."""
    pf = t['m_ParsedForm']; nm = pf['m_Name']
    pi = plats.index(9); blob = bytes(t['compressedBlob'])
    off = t['offsets'][pi][0]; cl = t['compressedLengths'][pi][0]; dl = t['decompressedLengths'][pi][0]
    d = _lz4().decompress(blob[off:off + cl], uncompressed_size=dl)
    cnt = struct.unpack('<I', d[:4])[0]
    txt = []
    for k in range(cnt):
        o, ln, _z = struct.unpack('<III', d[4 + 12 * k:16 + 12 * k]); e = d[o:o + ln]; p = e.find(b'#ifdef VERTEX')
        if p >= 0: txt.append(e[p:].decode('latin-1').split('\x00')[0])
    if len(txt) != 1 or '#ifdef FRAGMENT' not in txt[0]: raise NichtUmgesetzt('Shader %s: GLES program not clear (%d variants)' % (nm, len(txt)))
    vs, fs = txt[0].split('#ifdef FRAGMENT', 1)
    if 'vs_TEXCOORD0.xy = in_TEXCOORD0.xy * _MainTex_ST.xy + _MainTex_ST.zw;' not in vs or 'vs_COLOR0 = in_COLOR0;' not in vs:
        raise NichtUmgesetzt('Shader %s: GLES vertex program not only uv*ST' % nm)
    if len(pf['m_SubShaders']) != 1 or len(pf['m_SubShaders'][0]['m_Passes']) != 1: raise NichtUmgesetzt('Shader with several SubShaders/passes not implemented')
    ps = pf['m_SubShaders'][0]['m_Passes'][0]; st = ps['m_State']['rtBlend0']
    bl = (st['srcBlend']['name'], st['srcBlend']['val'], st['destBlend']['name'], st['destBlend']['val'], st['blendOp']['name'], st['blendOp']['val'])
    props = {p_['m_Name']: p_ for p_ in pf['m_PropInfo']['m_Props']}
    return dict(name=nm, frag=[dict(keywords=frozenset(), glsl=fs)], blend=bl, props=props, keywords=set(), vert={}, vst=None, gles=True)


class _V:
    """GLSL-Wert (float/vecN/bool): Feld der Form (H, W, n) bzw. (1, 1, n) fuer Konstanten."""
    def __init__(self, a): self.a = np.asarray(a); self.a = self.a if self.a.ndim == 3 else self.a.reshape((1, 1, -1))
    def _o(o): return o.a if isinstance(o, _V) else np.float32(o)
    def __add__(s, o): return _V(s.a + _V._o(o))
    def __radd__(s, o): return _V(_V._o(o) + s.a)
    def __sub__(s, o): return _V(s.a - _V._o(o))
    def __rsub__(s, o): return _V(_V._o(o) - s.a)
    def __mul__(s, o): return _V(s.a * _V._o(o))
    def __rmul__(s, o): return _V(_V._o(o) * s.a)
    def __truediv__(s, o): return _V(s.a / _V._o(o))
    def __rtruediv__(s, o): return _V(_V._o(o) / s.a)
    def __neg__(s): return _V(-s.a)
    def __ge__(s, o): return _V(s.a >= _V._o(o))
    def __gt__(s, o): return _V(s.a > _V._o(o))
    def __le__(s, o): return _V(s.a <= _V._o(o))
    def __lt__(s, o): return _V(s.a < _V._o(o))
    def __getattr__(s, n):
        if n.startswith('__') or not re.fullmatch('[xyzw]{1,4}|[rgba]{1,4}', n): raise AttributeError(n)
        ix = ['xyzw'.index(c) if c in 'xyzw' else 'rgba'.index(c) for c in n]
        return _V(s.a[..., ix])


def _split_top(s, ch):
    """Position des ersten ch auf Klammerebene 0 (sonst -1)."""
    dpt = 0
    for i, c in enumerate(s):
        if c == '(': dpt += 1
        elif c == ')': dpt -= 1
        elif c == ch and dpt == 0: return i
    return -1


def _glsl_expr(s):
    """GLSL-Ausdruck -> Python-Ausdruck (Operatoren und Swizzles laufen ueber _V); Bedingungsoperator ?: -> _sel."""
    s = s.strip()
    q = _split_top(s, '?')
    if q >= 0:
        rest = s[q + 1:]; c = _split_top(rest, ':')
        if c < 0: raise NichtUmgesetzt('GLSL: ?: without :')
        return '_sel(%s, %s, %s)' % (_glsl_expr(s[:q]), _glsl_expr(rest[:c]), _glsl_expr(rest[c + 1:]))
    if s.startswith('(') and _split_top(s[1:] + ')', ')') == len(s) - 1 and False: pass
    out = re.sub(r'\b(\d+\.\d*|\.\d+|\d+)(e[+-]?\d+)?\b', lambda m: m.group(0) if ('.' in m.group(0) or 'e' in m.group(0)) else m.group(0) + '.0', s)
    # innere ?: in Klammern
    def inner(m):
        return '(' + _glsl_expr(m.group(1)) + ')'
    while True:
        m = re.search(r'\(([^()]*\?[^()]*)\)', out)
        if not m: break
        out = out[:m.start()] + 'PLACEHOLDER%d' % len(out) + out[m.end():]
        raise NichtUmgesetzt('GLSL: nested ?: not implemented')
    return out


def _gles_lauf(fs, mat, uv, tt):
    """Fragment-Programm (GLSL ES) fuer das ganze Bild auswerten -> (H, W, 4) float32 (SV_Target0). Unterstuetzt: Zuweisungen, + - * /, Vergleiche, ?:, floor/fract/sin/abs/min/max/clamp/pow/sqrt/mix/float/vecN, Swizzles."""
    H, W = uv.shape[:2]
    body = fs.split('void main()', 1)
    if len(body) != 2: raise NichtUmgesetzt('GLSL: no main')
    decl, main = body
    for bad in ('texture(', 'texelFetch', 'for (', 'while', 'if (', 'discard', '&&', '||', 'dFdx', 'dFdy'):
        if bad in main: raise NichtUmgesetzt('GLSL: %s not implemented' % bad)
    env = {}
    ones = np.ones((H, W, 1), np.float32)
    def vec(n): return np.zeros((H, W, n), np.float32)
    ty = {'float': 1, 'vec2': 2, 'vec3': 3, 'vec4': 4, 'bool': 1}
    for m in re.finditer(r'^(uniform\s+)?(?:highp |mediump |lowp )?(float|vec2|vec3|vec4|bool)\s+(\w+);', decl, re.M):
        isu, tp, nm = m.group(1), m.group(2), m.group(3)
        if isu:
            if nm == '_Time': env[nm] = _V(np.array([tt / 20.0, tt, tt * 2.0, tt * 3.0], np.float32))
            elif nm in mat['colors']:
                c = mat['colors'][nm]; env[nm] = _V(np.array([c['r'], c['g'], c['b'], c['a']], np.float32))
            elif nm in mat['floats']: env[nm] = _V(np.array([mat['floats'][nm]], np.float32))
            else: raise NichtUmgesetzt('Parameter %s is not in the material (shader default value not implemented)' % nm)
        elif nm.startswith('u_xlat') or nm == 'SV_Target0': env[nm] = _V(vec(ty[tp]).astype(bool) if tp == 'bool' else vec(ty[tp]))
    mt = mat['tex'].get('_MainTex'); stv = (1.0, 1.0, 0.0, 0.0) if mt is None else tuple(mt[1])
    uv2 = (uv * np.array(stv[:2], np.float32) + np.array(stv[2:], np.float32)).astype(np.float32)
    env['vs_TEXCOORD0'] = _V(uv2)
    for m in re.finditer(r'^out highp vec4 SV_Target0|^layout\(location = 0\) out highp vec4 SV_Target0;', decl, re.M): pass
    env['SV_Target0'] = _V(vec(4))
    def _sel(c, a, b): return _V(np.where(c.a, _V(a).a if not isinstance(a, _V) else a.a, _V(b).a if not isinstance(b, _V) else b.a))
    def vecn(*xs):
        parts = [x.a if isinstance(x, _V) else np.full((1, 1, 1), x, np.float32) for x in xs]
        return _V(np.concatenate(np.broadcast_arrays(*[p if p.shape[-1] == p.shape[-1] else p for p in parts]) if False else parts, axis=-1)) if len(parts) > 1 else _V(parts[0])
    def v2(*xs): return vecn(*xs) if len(xs) > 1 else _V(np.repeat((xs[0].a if isinstance(xs[0], _V) else np.full((1, 1, 1), xs[0], np.float32)), 2, -1))
    def v3(*xs): return vecn(*xs) if len(xs) > 1 else _V(np.repeat((xs[0].a if isinstance(xs[0], _V) else np.full((1, 1, 1), xs[0], np.float32)), 3, -1))
    def v4(*xs): return vecn(*xs) if len(xs) > 1 else _V(np.repeat((xs[0].a if isinstance(xs[0], _V) else np.full((1, 1, 1), xs[0], np.float32)), 4, -1))
    fn = dict(floor=lambda x: _V(np.floor(x.a)), fract=lambda x: _V(x.a - np.floor(x.a)), sin=lambda x: _V(np.sin(x.a).astype(np.float32)), abs=lambda x: _V(np.abs(x.a)),
              float=lambda x: _V(np.asarray(x.a, np.float32)) if isinstance(x, _V) else _V(np.full((1, 1, 1), x, np.float32)), vec2=v2, vec3=v3, vec4=v4,
              max=lambda a, b: _V(np.maximum(_V(a).a if not isinstance(a, _V) else a.a, _V(b).a if not isinstance(b, _V) else b.a)), min=lambda a, b: _V(np.minimum(_V(a).a if not isinstance(a, _V) else a.a, _V(b).a if not isinstance(b, _V) else b.a)),
              sqrt=lambda x: _V(np.sqrt(x.a)), pow=lambda a, b: _V(np.power(a.a, _V(b).a if not isinstance(b, _V) else b.a)))
    stmts = [ln.strip() for ln in main.replace('{', '\n').replace('}', '\n').split('\n')]
    for s_ in stmts:
        if not s_ or s_ == 'return;' or not s_.endswith(';'): continue
        s_ = s_[:-1]; mm = re.fullmatch(r'(\w+)(?:\.(\w+))?\s*=\s*(.*)', s_)
        if not mm: raise NichtUmgesetzt('GLSL: statement not implemented: %s' % s_)
        lhs, swz, rhs = mm.groups()
        if lhs not in env: raise NichtUmgesetzt('GLSL: unknown variable %s' % lhs)
        val = eval(_glsl_expr(rhs), {'__builtins__': {}}, {**env, **fn, '_sel': _sel})
        v = val.a if isinstance(val, _V) else np.full((1, 1, 1), val, np.float32)
        tgt = env[lhs].a
        if swz is None:
            n = tgt.shape[-1]
            if v.shape[-1] != n: raise NichtUmgesetzt('GLSL: sizes do not match: %s' % s_)
            env[lhs] = _V(np.broadcast_to(v, tgt.shape).astype(tgt.dtype).copy())
        else:
            ix = ['xyzw'.index(c) if c in 'xyzw' else 'rgba'.index(c) for c in swz]
            t2 = tgt.copy(); t2[..., ix] = np.broadcast_to(v, t2.shape[:2] + (len(ix),)) if v.shape[-1] == len(ix) else np.broadcast_to(v[..., :1], t2.shape[:2] + (len(ix),)); env[lhs] = _V(t2)
    return np.broadcast_to(env['SV_Target0'].a, (H, W, 4)).astype(np.float32)


def _parse_params(e):
    """Parametertabelle eines Shader-Teils (aus den Dateien abgelesen): 6 Kopfzahlen, dann je Constant Buffer: Name, Groesse, Anzahl, je Parameter
    (Name, a, Zeilen, Spalten, b, Feldlaenge, Offset), 0; danach Anzahl N und N Eintraege: Textur (Name, 0, Register, Sampler, 4) oder
    Buffer-Bindung (Name, 1, Slot, 0)."""
    i = 24; n = len(e)
    def u32():
        nonlocal i
        if i + 4 > n: raise NichtUmgesetzt('Parameter table: unexpected end')
        v = struct.unpack('<I', e[i:i + 4])[0]; i += 4; return v
    def is_str():
        if i + 4 > n: return False
        k = struct.unpack('<I', e[i:i + 4])[0]
        return 0 < k < 64 and i + 4 + k <= n and all(32 <= c < 127 for c in e[i + 4:i + 4 + k])
    def name():
        nonlocal i; k = u32(); s = e[i:i + k].decode(); i += (k + 3) // 4 * 4; return s
    cbs = {}; texs = {}; binds = {}
    while is_str():
        nm = name(); size = u32(); cnt = u32(); pr = {}
        for _ in range(cnt):
            pn = name(); a, rows, cols, b, arr, off = [u32() for _ in range(6)]
            if arr: raise NichtUmgesetzt('Parameter table: array parameter %s not implemented' % pn)
            pr[pn] = (off, rows, cols)
        if u32() != 0: raise NichtUmgesetzt('Parameter table: matrix/struct parameters not implemented')
        cbs[nm] = (size, pr)
    cnt = u32()
    for _ in range(cnt):
        nm = name()
        if nm in cbs or nm in ('$Globals', 'UnityPerCamera', 'UnityPerDraw', 'UnityPerFrame'):
            if u32() != 1: raise NichtUmgesetzt('Parameter table: binding')
            binds[nm] = u32(); u32()
        else:
            if u32() != 0: raise NichtUmgesetzt('Parameter table: texture')
            reg = u32(); smp = u32()
            if u32() != 4: raise NichtUmgesetzt('Parameter table: texture dimension not 2D')
            texs[nm] = (reg, smp)
    return dict(cbs=cbs, texs=texs, binds=binds)


# ----------------------------------------------------------------------------------------------------------------- Prefab
_ERLAUBT = {'GameObject', 'RectTransform', 'Transform', 'CanvasRenderer', 'MonoBehaviour', 'Material', 'Shader', 'Texture2D', 'MonoScript', 'AssetBundle'}


def _pairs(lst):
    out = {}
    for a in lst:
        k, v = (a[0], a[1]) if isinstance(a, (list, tuple)) else (a['first'], a['second'])
        out[k] = v
    return out


class PrefabEffekt:
    """Ein UI-Prefab-Effekt (Image-Komponenten mit Materialien). draw() rechnet ihn in ein Bild (float32 RGB)."""

    def __init__(self, path, root=(1500.0, 845.0), size=None, hidden=(), other=()):
        """root = size of the parent in canvas units; size = sizeDelta the game gives the outermost RectTransform when it runs; hidden = objects the game switches off then; other = components the caller takes care of."""
        import UnityPy
        env = UnityPy.load(str(path))
        self.name = str(path)
        objs = {o.path_id: o for o in env.objects}
        bad = sorted({o.type.name for o in objs.values()} - _ERLAUBT - set(other))
        if bad: raise NichtUmgesetzt('Prefab %s: components %s not implemented (Animator/mask/...)' % (Path_name(path), bad))
        tt = {}
        def T(pid):
            if pid not in tt: tt[pid] = objs[pid].read_typetree()
            return tt[pid]
        def ptr(p):
            if p['m_FileID'] != 0 and p['m_PathID'] != 0: raise NichtUmgesetzt('Prefab %s: reference to another bundle (sprite/material) not implemented' % Path_name(path))
            return p['m_PathID']
        # Transforms
        rects = {pid: T(pid) for pid, o in objs.items() if o.type.name in ('RectTransform', 'Transform')}
        go_of = {pid: ptr(t['m_GameObject']) for pid, t in rects.items()}
        roots = [pid for pid, t in rects.items() if ptr(t['m_Father']) == 0]
        if len(roots) != 1: raise NichtUmgesetzt('Prefab %s: not exactly one root' % Path_name(path))
        self.rects = rects; self.imgs = []
        mats = {}
        def material(pid):
            if pid == 0: return None
            if pid not in mats: mats[pid] = self._material(objs, T, pid, path)
            return mats[pid]
        def visit(pid, pf, order):
            t = rects[pid]; go = T(go_of[pid])
            if not go['m_IsActive'] or go['m_Name'] in hidden: return
            q = t['m_LocalRotation']
            if abs(q['x']) > 1e-6 or abs(q['y']) > 1e-6: raise NichtUmgesetzt('Prefab %s: rotation around the x/y axis not implemented' % Path_name(path))
            th0 = pf[6]; th = th0 + 2.0 * math.atan2(q['z'], q['w'])       # Drehung um z (Unity: gegen den Uhrzeigersinn), Wurzel-Drehung + alle Elterndrehungen
            if abs(th) > 1e-9 and abs(abs(pf[4][0]) - abs(pf[4][1])) > 1e-6: raise NichtUmgesetzt('Prefab %s: rotation under an unevenly scaled parent not implemented' % Path_name(path))
            c0, s0 = math.cos(th0), math.sin(th0)
            sc = (t['m_LocalScale']['x'], t['m_LocalScale']['y'])
            if 'm_AnchorMin' in t:
                amn, amx = t['m_AnchorMin'], t['m_AnchorMax']; sd = t['m_SizeDelta'] if size is None or pid != roots[0] else dict(x=size[0], y=size[1]); pv = t['m_Pivot']; ap = t['m_AnchoredPosition']
                pw, ph, ppx, ppy, S, P, _t = pf
                # Ankerpunkte im Eltern-Rechteck (Ursprung = Eltern-Pivot)
                ax0 = -ppx * pw + amn['x'] * pw; ax1 = -ppx * pw + amx['x'] * pw
                ay0 = -ppy * ph + amn['y'] * ph; ay1 = -ppy * ph + amx['y'] * ph
                w = sd['x'] + (ax1 - ax0); h = sd['y'] + (ay1 - ay0)
                refx = ax0 + (ax1 - ax0) * pv['x']; refy = ay0 + (ay1 - ay0) * pv['y']
                pxl = refx + ap['x']; pyl = refy + ap['y']
                S2 = (S[0] * sc[0], S[1] * sc[1]); P2 = (P[0] + c0 * S[0] * pxl - s0 * S[1] * pyl, P[1] + s0 * S[0] * pxl + c0 * S[1] * pyl)      # Position im gedrehten Elternsystem
                me = (w, h, pv['x'], pv['y'], S2, P2, th)
            else:        # einfaches Transform: Position/Skalierung, Rechteck des Elternobjekts bleibt
                lp = t['m_LocalPosition']; pw, ph, ppx, ppy, S, P, _t = pf
                S2 = (S[0] * sc[0], S[1] * sc[1]); P2 = (P[0] + c0 * S[0] * lp['x'] - s0 * S[1] * lp['y'], P[1] + s0 * S[0] * lp['x'] + c0 * S[1] * lp['y'])
                me = (pw, ph, ppx, ppy, S2, P2, th)
            # Komponenten dieses Objekts
            for cp in go['m_Component']:
                comp = cp['component'] if 'component' in cp else cp[1]
                cid = comp['m_PathID']
                if cid not in objs or objs[cid].type.name != 'MonoBehaviour': continue
                mb = T(cid)
                if mb['m_Script']['m_PathID'] in objs and objs[mb['m_Script']['m_PathID']].type.name == 'MonoScript' and T(mb['m_Script']['m_PathID'])['m_ClassName'] in other: continue
                if 'm_Sprite' not in mb or 'm_Color' not in mb: raise NichtUmgesetzt('Prefab %s: unknown component (no Image)' % Path_name(path))
                if not mb['m_Enabled']: continue
                if mb['m_Type'] != 0: raise NichtUmgesetzt('Prefab %s: image type %d not implemented' % (Path_name(path), mb['m_Type']))
                if ptr(mb['m_Sprite']) != 0: raise NichtUmgesetzt('Prefab %s: Image with sprite not implemented' % Path_name(path))
                w, h, px, py, S2_, P2_, th_ = me
                ox_, oy_ = S2_[0] * (0.5 - px) * w, S2_[1] * (0.5 - py) * h; ct_, st_ = math.cos(th_), math.sin(th_)
                cx = P2_[0] + ct_ * ox_ - st_ * oy_; cy = P2_[1] + st_ * ox_ + ct_ * oy_
                self.imgs.append(dict(cx=cx, cy=cy, rot=th_, w=w * abs(S2_[0]), h=h * abs(S2_[1]), color=mb['m_Color'], mat=material(ptr(mb['m_Material'])), order=len(self.imgs)))
            for ch in t['m_Children']:
                cid = ch['m_PathID']
                if cid in rects: visit(cid, me, order)
        visit(roots[0], (float(root[0]), float(root[1]), 0.5, 0.5, (1.0, 1.0), (0.0, 0.0), 0.0), 0)
        self._objs = objs; self._T = T

    def _material(self, objs, T, pid, path):
        m = T(pid)
        sp = m['m_SavedProperties']
        kw = set(m.get('m_ValidKeywords') or []) | set((m.get('m_ShaderKeywords') or '').split())
        shp = m['m_Shader']
        if shp['m_FileID'] != 0 or shp['m_PathID'] not in objs: raise NichtUmgesetzt('Prefab %s: shader is not in the bundle' % Path_name(path))
        sh = shader_programs(objs[shp['m_PathID']])
        tex = {}
        for k, v in _pairs(sp['m_TexEnvs']).items():
            tp = v['m_Texture']
            if tp['m_PathID'] == 0: tex[k] = None
            else:
                if tp['m_FileID'] != 0 or tp['m_PathID'] not in objs: raise NichtUmgesetzt('Prefab %s: texture is not in the bundle' % Path_name(path))
                tex[k] = (tp['m_PathID'], (v['m_Scale']['x'], v['m_Scale']['y'], v['m_Offset']['x'], v['m_Offset']['y']))
        return dict(shader=sh, kw=kw, floats=_pairs(sp['m_Floats']), colors=_pairs(sp['m_Colors']), tex=tex, cache={})

    # ------------------------------------------------------------------------------------------------ Textur
    def _texture(self, pid):
        if not hasattr(self, '_tcache'): self._tcache = {}
        if pid not in self._tcache:
            x = self._objs[pid].read()
            ts = x.m_TextureSettings
            if ts.m_WrapU not in (0, 1) or ts.m_WrapV not in (0, 1): raise NichtUmgesetzt('Texture %s: wrap mode %s not implemented' % (x.m_Name, ts.m_WrapU))
            if x.m_MipCount != 1: raise NichtUmgesetzt('Texture %s has %d mip levels (implemented only without mipmaps: then level 0 always applies)' % (x.m_Name, x.m_MipCount))
            im = np.array(x.image.convert('RGBA'))
            self._tcache[pid] = _Tex(im, ts.m_WrapU, ts.m_WrapV, ts.m_FilterMode)
        return self._tcache[pid]

    @staticmethod
    def _default_tex(name):
        v = {'white': 255, 'black': 0, 'grey': 128, 'gray': 128}.get(name)
        if name == 'black': c = (0, 0, 0, 255)
        elif v is None: raise NichtUmgesetzt('Default texture %r not implemented' % name)
        else: c = (v, v, v, v) if name == 'white' else (v, v, v, 255)
        return _Tex(np.tile(np.array(c, np.uint8), (4, 4, 1)), 1, 1, 1)

    # ------------------------------------------------------------------------------------------------ Zeichnen
    def _params(self, mat, prog, ptab, tt):
        sh = mat['shader']; cbsize = prog['cb']
        P = {}
        for cbname, (size, pr) in ptab['cbs'].items():
            slot = ptab['binds'].get(cbname)
            if slot is None or slot not in cbsize: continue
            for pn, (off, rows, cols) in pr.items():
                vi, ci = off // 16, (off % 16) // 4
                if cbname == 'UnityPerCamera' and pn == '_Time':
                    val = np.array([tt / 20.0, tt, tt * 2.0, tt * 3.0], np.float32); cols = 4
                elif cbname == '$Globals':
                    if pn in mat['colors']:
                        c = mat['colors'][pn]; val = np.array([c['r'], c['g'], c['b'], c['a']], np.float32)
                    elif pn in mat['floats']: val = np.array([mat['floats'][pn]] * 4, np.float32)
                    else: raise NichtUmgesetzt('Parameter %s is not in the material (shader default value not implemented)' % pn)
                else: raise NichtUmgesetzt('Built-in parameter %s.%s not implemented' % (cbname, pn))
                key = (slot, vi); cur = P.get(key, np.zeros(4, np.float32))
                cur[ci:ci + cols] = val[:cols] if cols > 1 else val[0]; P[key] = cur
        return P

    def draw(self, tt, fr, scale, off=(0.0, 0.0)):
        """Zeichnet alle Images in fr (float32, H x W x 3, RGB 0..1). scale = Pixel je Canvas-Einheit; Bildmitte = Mitte der Effekt-Ebene (1500 x 845).
        off = (x, y) pixel offset of the whole effect layer (stage offset for shake / zoom edge, Scene._versatz); (0, 0) = unchanged."""
        H, W = fr.shape[:2]
        for im in self.imgs:
            w = im['w'] * scale; h = im['h'] * scale; rot = im.get('rot', 0.0)
            x0 = W / 2.0 + im['cx'] * scale - w / 2.0; y0 = H / 2.0 - im['cy'] * scale - h / 2.0     # obere linke Ecke in Pixeln
            if off[0] or off[1]: x0 += off[0]; y0 += off[1]
            if abs(rot) > 1e-9:      # gedrehtes Rechteck: Umfassungsrechteck, Bildpunkt -> Objektsystem (Drehung zurueck) -> uv
                c_, s_ = abs(math.cos(rot)), abs(math.sin(rot)); bw = w * c_ + h * s_; bh = w * s_ + h * c_; mx = x0 + w / 2.0; my = y0 + h / 2.0
                xa = max(0, int(np.floor(mx - bw / 2.0))); xb = min(W, int(np.ceil(mx + bw / 2.0))); ya = max(0, int(np.floor(my - bh / 2.0))); yb = min(H, int(np.ceil(my + bh / 2.0)))
                if xb <= xa or yb <= ya: continue
                gx, gy = np.meshgrid(np.arange(xa, xb, dtype=np.float32) + 0.5 - mx, np.arange(ya, yb, dtype=np.float32) + 0.5 - my)
                lx = gx * math.cos(rot) - gy * math.sin(rot); ly = -(gx * math.sin(rot) + gy * math.cos(rot))      # Bild-y zeigt nach unten, Canvas-y nach oben; Drehung gegen den Uhrzeigersinn
                uv = np.stack([lx / w + 0.5, ly / h + 0.5], axis=-1).astype(np.float32)
            else:
                xa = max(0, int(np.floor(x0))); xb = min(W, int(np.ceil(x0 + w))); ya = max(0, int(np.floor(y0))); yb = min(H, int(np.ceil(y0 + h)))
                if xb <= xa or yb <= ya: continue
                xs = (np.arange(xa, xb, dtype=np.float32) + 0.5 - x0) / w
                ys = 1.0 - (np.arange(ya, yb, dtype=np.float32) + 0.5 - y0) / h
                uv = np.stack(np.meshgrid(xs, ys), axis=-1).astype(np.float32)
            inside = (uv[..., 0] >= 0) & (uv[..., 0] <= 1) & (uv[..., 1] >= 0) & (uv[..., 1] <= 1)
            c = im['color']; col = np.array([c['r'], c['g'], c['b'], c['a']], np.float32)
            mat = im['mat']
            if mat is None:
                src = np.broadcast_to(col, uv.shape[:2] + (4,)).copy(); sf, df = 5, 10
            else:
                src, sf, df = self._shade(mat, uv, col, tt)
            reg = fr[ya:yb, xa:xb]
            out = _blend(src, reg, sf, df)
            reg[inside] = out[inside]

    @staticmethod
    def _check_vs(sh, kw):
        """Das Vertex-Programm muss die UV nur als uv * _MainTex_ST.xy + .zw ausgeben (Kachelung/Versatz der _MainTex), sonst nicht umgesetzt."""
        if sh['vst'] is None or sh['vst'][0] != 32: raise NichtUmgesetzt('Vertex shader: _MainTex_ST not at offset 32')
        vd = sh['vert'].get(kw) or sh['vert'].get(frozenset())
        if vd is None: raise NichtUmgesetzt('Vertex shader: no matching variant')
        d = decode_dxbc(vd)
        w = [(n, ops) for n, s_, ops in d['ins'] if any(o['ty'] == 'o' and o['idx'][0] == 2 for o in ops[:1])]
        if len(w) != 1 or w[0][0] != 'mad': raise NichtUmgesetzt('Vertex shader: UV output not uv*ST+ST')
        o, a, b, c = w[0][1]
        if not (a['ty'] == 'v' and a['idx'] == [2] and b['ty'] == 'cb' and b['idx'] == [0, 2] and b['swz'][:2] == [0, 1] and c['ty'] == 'cb' and c['idx'] == [0, 2] and c['swz'][:2] == [2, 3] and o['mask'] == [0, 1]):
            raise NichtUmgesetzt('Vertex shader: UV output not uv*ST+ST')

    def _shade(self, mat, uv, col, tt):
        sh = mat['shader']
        # Material-Schluesselwoerter, soweit der Shader sie kennt
        kw = frozenset(k for k in mat['kw'] if k in sh['keywords'])
        prog = None
        for f in sh['frag']:
            if f['keywords'] == kw: prog = f; break
        if prog is None: raise NichtUmgesetzt('Shader %s: no variant for the keywords %s' % (sh['name'], sorted(kw)))
        if 'glsl' in prog:
            out = np.clip(_gles_lauf(prog['glsl'], mat, uv, tt), 0.0, 1.0)  # UNORM-Ziel: Quellfarbe vor dem Mischen auf 0..1 begrenzt
            sname, sval, dname, dval, oname, oval = sh['blend']
            sf = int(mat['floats'][sname]) if sname != '<noninit>' else int(sval)
            df = int(mat['floats'][dname]) if dname != '<noninit>' else int(dval)
            if oname != '<noninit>' or oval != 0: raise NichtUmgesetzt('Blend operation not Add')
            return out, sf, df
        d = mat['cache'].get(kw)
        if d is None:
            d = decode_dxbc(prog['dxbc'])
            if d['ptype'] != 0: raise NichtUmgesetzt('Shader: no pixel program')
            mat['cache'][kw] = d
        ptab = prog['params']
        # _MainTex: Kachelung/Versatz gehen im Vertex-Programm ein; hier nur identisch erlaubt
        mt = mat['tex'].get('_MainTex')
        if mt is not None and tuple(mt[1]) != (1.0, 1.0, 0.0, 0.0):
            self._check_vs(sh, kw)
            sx, sy, ox, oy = mt[1]
            uv = (uv * np.array([sx, sy], np.float32) + np.array([ox, oy], np.float32)).astype(np.float32)
        P = self._params(mat, d, ptab, tt)
        texs = {}
        for nm, (reg, smp) in ptab['texs'].items():
            if reg not in d['tex']: continue
            ent = mat['tex'].get(nm)
            if ent is None and nm in mat['tex']: ent = None
            if ent is not None: texs[reg] = self._texture(ent[0])
            else:
                pi = sh['props'].get(nm)
                if pi is None: raise NichtUmgesetzt('Texture %s: no shader default' % nm)
                texs[reg] = self._default_tex(pi['m_DefValues'][0] if False else pi['m_DefTexture']['m_DefaultName'])
        H, W = uv.shape[:2]
        out = run_ps(d, P, texs, uv, col, (H, W))
        sname, sval, dname, dval, oname, oval = sh['blend']
        sf = int(mat['floats'][sname]) if sname != '<noninit>' else int(sval)
        df = int(mat['floats'][dname]) if dname != '<noninit>' else int(dval)
        if oname != '<noninit>' or oval != 0: raise NichtUmgesetzt('Blend operation not Add')
        return out, sf, df


def _factor(m, src, dst):
    if m == 0: return 0.0
    if m == 1: return 1.0
    if m == 2: return dst[..., :3]
    if m == 3: return src[..., :3]
    if m == 4: return 1.0 - dst[..., :3]
    if m == 5: return src[..., 3:4]
    if m == 6: return 1.0 - src[..., :3]
    if m == 10: return 1.0 - src[..., 3:4]
    raise NichtUmgesetzt('Blend factor %d not implemented' % m)


def _blend(src, dst, sf, df):
    """Unity-Blend (Op Add) auf RGB; dst (H,W,3) RGB 0..1."""
    d4 = np.concatenate([dst, np.ones(dst.shape[:2] + (1,), np.float32)], axis=-1)
    r = src[..., :3] * _factor(sf, src, d4) + dst * _factor(df, src, d4)
    return np.clip(r, 0.0, 1.0).astype(np.float32)


def Path_name(p):
    return str(p).replace('\\', '/').rsplit('/', 1)[-1]


def pruefen(path):
    """Gesamtpruefung eines Prefab-Effekts ohne Bild: laedt es und rechnet ein winziges Bild (alle Shader-Varianten, Parameter, Texturen werden benutzt)."""
    pf = PrefabEffekt(path)
    if not pf.imgs: raise NichtUmgesetzt('Prefab %s: no visible Image component' % Path_name(path))
    fr = np.zeros((18, 32, 3), np.float32)
    pf.draw(0.0, fr, 32.0 / 1500.0)
    return pf
