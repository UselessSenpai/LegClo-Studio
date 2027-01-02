"""Pixel programs of the game (D3D11, decoded by ui_shader) for computers without a graphics card: raster_soft carries them out with the processor (soft.c, O_PROG).

The program is taken apart into single calculations and only the necessary ones are left: what does not depend on the point (constants, time) is calculated once per picture, what depends only on the column or the
row once per column or row, equal calculations once. The rest runs in soft.c in blocks of NB points. Reference: ui_shader.run_ps (the same program point by point with numpy)."""
import ctypes as C
import math
import numpy as np
from ui_shader import NichtUmgesetzt

import raster_soft
from shader_short import Short

LONG = False      # for the tests: every step for every point

OPS = {'add': 0, 'mul': 1, 'mad': 2, 'div': 3, 'min': 4, 'max': 5, 'frc': 6, 'sqrt': 7, 'rsq': 8, 'exp': 9, 'log': 10, 'abs': 11, 'sat': 12, 'lt': 13, 'ge': 14, 'eq': 15, 'ne': 16, 'and': 17, 'or': 18, 'movc': 19,
       'round_ni': 20, 'round_pi': 21, 'round_z': 22, 'round_ne': 23, 'sin': 24, 'cos': 25}
SAMPLE, SAMPLE_XY = 40, 41
NB = 128      # points per block in soft.c
BLEND = (0, 1, 2, 3, 4, 5, 6, 10)
_f = np.float32


def _calc(op, a):
    """One calculation with numbers or rows of numbers (constants, columns, rows)."""
    bits = lambda x: np.asarray(x, _f).view(np.uint32); yes = lambda m: np.where(m, np.uint32(0xffffffff), np.uint32(0)).astype(np.uint32).view(_f)
    with np.errstate(all='ignore'):
        if op == 'add': r = a[0] + a[1]
        elif op == 'mul': r = a[0] * a[1]
        elif op == 'mad': r = a[0] * a[1] + a[2]
        elif op == 'div': r = a[0] / a[1]
        elif op == 'min': r = np.minimum(a[0], a[1])
        elif op == 'max': r = np.maximum(a[0], a[1])
        elif op == 'frc': r = a[0] - np.floor(a[0])
        elif op == 'sqrt': r = np.sqrt(a[0])
        elif op == 'rsq': r = 1.0 / np.sqrt(a[0])
        elif op == 'exp': r = np.exp2(a[0])
        elif op == 'log': r = np.log2(a[0])
        elif op == 'abs': r = np.abs(a[0])
        elif op == 'sat': r = np.clip(a[0], 0.0, 1.0)
        elif op == 'lt': r = yes(a[0] < a[1])
        elif op == 'ge': r = yes(a[0] >= a[1])
        elif op == 'eq': r = yes(a[0] == a[1])
        elif op == 'ne': r = yes(a[0] != a[1])
        elif op == 'and': r = (bits(a[0]) & bits(a[1])).view(_f)
        elif op == 'or': r = (bits(a[0]) | bits(a[1])).view(_f)
        elif op == 'movc': r = np.where(bits(a[0]) != 0, a[1], a[2])
        elif op == 'round_ni': r = np.floor(a[0])
        elif op == 'round_pi': r = np.ceil(a[0])
        elif op == 'round_z': r = np.trunc(a[0])
        elif op == 'round_ne': r = np.rint(a[0])
        elif op == 'sin': r = np.sin(a[0])
        elif op == 'cos': r = np.cos(a[0])
        else: raise NichtUmgesetzt('calculation %s' % op)
    return np.asarray(r, _f)


class Program:
    """prog = decode_dxbc(...); const = {(buffer, vector): 4 numbers} without the time; time = (buffer, vector) of _Time or None; tex = {register: ui_shader._Tex}; v1 = vertex colour, v3 = further output of the vertex program; turned = the texture position depends on column and row together."""

    def __init__(self, prog, const, time, tex, v1, v3=None, turned=False):
        self.tex = tex; self.nodes = []; self.key = {}; self.kind = []; self.val = []      # kind: 0 constant, 1 depends on the time, 2 column, 3 row, 4 point
        N = self.node; R = [[N('c', (0.0,))] * 4 for _ in range(prog['temps'])]; O = [N('c', (0.0,))] * 4
        V = {1: [N('c', (float(x),)) for x in v1], 2: [N('x', (0,)), N('y', (1,)), N('c', (0.0,)), N('c', (0.0,))]}
        if turned: V[2][:2] = [N('add', (N('x', (0,)), N('y', (0,)))), N('add', (N('x', (1,)), N('y', (1,))))]
        if v3 is not None: V[3] = [N('c', (float(x),)) for x in v3]
        def get(o, c):
            c = o.get('swz', [0, 1, 2, 3])[c]; ty = o['ty']
            if ty == 'imm': r = N('c', (float(np.uint32(o['imm'][c]).view(_f)),)) if np.uint32(o['imm'][c]).view(_f) == np.uint32(o['imm'][c]).view(_f) else N('b', (int(o['imm'][c]),))
            elif ty == 'r': r = R[o['idx'][0]][c]
            elif ty == 'v':
                if o['idx'][0] not in V: raise NichtUmgesetzt('DXBC: input v%d not set' % o['idx'][0])
                r = V[o['idx'][0]][c]
            elif ty == 'cb':
                k = (o['idx'][0], o['idx'][1])
                if k == time: r = N('t', (c,))
                elif k in const: r = N('c', (float(const[k][c]),))
                else: raise NichtUmgesetzt('DXBC: constant cb%d[%d] not set' % k)
            else: raise NichtUmgesetzt('DXBC: operand %s not implemented' % ty)
            if o['abs']: r = N('abs', (r,))
            return N('mul', (r, N('c', (-1.0,)))) if o['neg'] else r
        def put(o, vals, sat):
            if o['ty'] == 'null': return
            if o['ty'] not in 'ro' or o['ty'] == 'o' and o['idx'][0] != 0: raise NichtUmgesetzt('DXBC: target %s not implemented' % o['ty'])
            t = R[o['idx'][0]] if o['ty'] == 'r' else O; vals = {c: vals(c) for c in o['mask']}
            for c, v in vals.items(): t[c] = N('sat', (v,)) if sat else v
        for n, sat, ops in prog['ins']:
            if n == 'ret': break
            if n == 'nop': continue
            if n.startswith('sample'):
                u, v = get(ops[1], 0), get(ops[1], 1); r = ops[2]['idx'][0]
                if r not in tex: raise NichtUmgesetzt('DXBC: texture t%d not set' % r)
                put(ops[0], lambda c: self.sample(r, u, v, ops[2]['swz'][c]), sat)
            elif n == 'sincos':
                a = [get(ops[2], c) for c in range(4)]; s, k = (lambda c: N('sin', (a[c],))), (lambda c: N('cos', (a[c],)))
                put(ops[0], s, sat); put(ops[1], k, sat)
            elif n in ('dp2', 'dp3', 'dp4'):
                r = N('mul', (get(ops[1], 0), get(ops[2], 0)))
                for c in range(1, int(n[2])): r = N('mad', (get(ops[1], c), get(ops[2], c), r))
                put(ops[0], lambda c: r, sat)
            elif n == 'mov': put(ops[0], lambda c: get(ops[1], c), sat)
            elif n in OPS: put(ops[0], lambda c: N(n, tuple(get(o, c) for o in ops[1:])), sat)
            else: raise NichtUmgesetzt('DXBC: instruction %s not implemented' % n)
        self.out = list(O); self.kept = {}; self.moving = self.last = None; self._plan()

    def node(self, op, a):
        """Number of a calculation; the same one is only made once, simple ones are left out."""
        if op in OPS:
            z = [self.nodes[i][1][0] if self.nodes[i][0] == 'c' else None for i in a]
            if op == 'mad':
                if z[0] is not None and abs(z[0]) < 1e-6 or z[1] is not None and abs(z[1]) < 1e-6: return a[2]      # sine and cosine of full turns are not exactly 0 and 1
                if z[2] == 0: return self.node('mul', a[:2])
                for i in (0, 1):
                    if z[i] is not None and abs(z[i] - 1) < 1e-6: return self.node('add', (a[1 - i], a[2]))
            elif op == 'mul':
                if z[0] is not None and abs(z[0]) < 1e-6 or z[1] is not None and abs(z[1]) < 1e-6: return self.node('c', (0.0,))
                for i in (0, 1):
                    if z[i] is not None and abs(z[i] - 1) < 1e-6: return a[1 - i]
                    q = self.nodes[a[1 - i]]
                    if z[i] is not None and q[0] == 'mul':      # factors together
                        for j in (0, 1):
                            if self.nodes[q[1][j]][0] == 'c': return self.node('mul', (q[1][1 - j], self.node('c', (float(_f(z[i] * self.nodes[q[1][j]][1][0])),))))
            elif op == 'add':
                for i in (0, 1):
                    if z[i] is not None and abs(z[i]) < 1e-6: return a[1 - i]
            elif op == 'div' and z[1] is not None and z[1]: return self.node('mul', (a[0], self.node('c', (float(_f(1.0) / _f(z[1])),))))
            if all(x is not None for x in z): return self.node('c', (float(_calc(op, [_f(x) for x in z])),))
            if op in ('add', 'mul', 'min', 'max'): a = tuple(sorted(a))
        k = (op, a)
        if k not in self.key:
            self.key[k] = len(self.nodes); self.nodes.append(k)
            if op in ('c', 'b'): self.kind.append(0)
            elif op == 't': self.kind.append(1)
            elif op == 'x': self.kind.append(2)
            elif op == 'y': self.kind.append(3)
            elif op == 's': self.kind.append(4)
            else:
                q = {self.kind[i] for i in a}; self.kind.append(4 if 4 in q or {2, 3} <= q else max(q))
        return self.key[k]

    def sample(self, r, u, v, c):
        t = self.tex[r]
        if t.wrapu != t.wrapv or t.wrapu not in (0, 1): raise NichtUmgesetzt('Texture with this wrap mode not implemented')
        if t.filt != 1: raise NichtUmgesetzt('Texture filter %d not implemented' % t.filt)
        if not hasattr(t, 'same'):
            t.u8 = np.ascontiguousarray(np.rint(t.a * 255.0).astype(np.uint8))
            t.same = [next(j for j in range(k + 1) if np.array_equal(t.u8[..., k], t.u8[..., j])) for k in range(4)]; t.fix = [float(t.a[0, 0, k]) if (t.u8[..., k] == t.u8[0, 0, k]).all() else None for k in range(4)]
        if t.fix[c] is not None: return self.node('c', (t.fix[c],))      # e.g. opacity 1 everywhere
        return self.node('s', (r, u, v, t.same[c]))

    def _plan(self):
        need = set(); todo = list(self.out)
        while todo:
            i = todo.pop()
            if i in need: continue
            need.add(i); op, a = self.nodes[i]
            if op == 's': todo += a[1:3]
            elif op in OPS: todo += a
        self.need = sorted(need); K = self.kind; self.code = []; self.regs = 0; reg = {}; self.free = []
        pts = [i for i in self.need if K[i] == 4]; last = {}; groups = {}
        for i in pts:
            op, a = self.nodes[i]
            if op == 's': groups.setdefault(a[:3], []).append(i)
        order = []; seen = set()
        for i in pts:
            op, a = self.nodes[i]
            if op == 's':
                if a[:3] not in seen: seen.add(a[:3]); order.append(('s', a[:3], groups[a[:3]]))
            else: order.append((op, a, [i]))
        for n, (op, a, res) in enumerate(order):
            for q in (a[1:3] if op == 's' else a): last[q] = n
        for i in self.out: last[i] = len(order)
        self.uni = [i for i in self.need if K[i] < 2]; self.col = [i for i in self.need if K[i] == 2]; self.row = [i for i in self.need if K[i] == 3]; self.seps = []
        shared = {}
        for g, lst in ((0, self.uni), (1, self.col), (2, self.row)):
            for j, i in enumerate(lst): shared[i] = -1 - (g * 1024 + j)      # inputs that are not registers
        free = []
        def new():
            if free: return free.pop()
            self.regs += 1; return self.regs - 1
        at = lambda i: reg[i] if K[i] == 4 else shared[i]
        for n, (op, a, res) in enumerate(order):
            if op == 's':
                sep = K[a[1]] <= 2 and K[a[2]] in (0, 1, 3); dst = [-1] * 4
                src = [at(a[1]), at(a[2])] if not sep else [len(self.seps), 0]
                if sep: self.seps.append(a)
                for i in res: reg[i] = new(); dst[self.nodes[i][1][3]] = reg[i]
                line = [SAMPLE_XY if sep else SAMPLE, a[0], *src, 0, *dst]
            else:
                line = [OPS[op], 0, *([at(q) for q in a] + [0, 0, 0])[:3]]; reg[res[0]] = new(); line += [reg[res[0]], 0, 0, 0]
            self.code.append(line)
            for q in set(a[1:3] if op == 's' else a):
                if K[q] == 4 and last[q] == n: free.append(reg[q])
        self.oat = [at(i) for i in self.out]; self.code = np.array(self.code, np.int32).reshape(-1, 9); self.texs = sorted({int(q[1]) for q in self.code if q[0] in (SAMPLE, SAMPLE_XY)})
        for q in self.code:
            if q[0] in (SAMPLE, SAMPLE_XY): q[1] = self.texs.index(q[1])
        if self.regs > 60 or len(self.uni) > 100 or len(self.row) > 60: raise NichtUmgesetzt('pixel program too long')

    def order(self, tt, u, v, key=None):
        """Everything soft.c needs for the time tt: u = share of the texture position of every column (across, upwards), v = of every row. key: name of these positions; what does not depend on the time is kept for it."""
        T = [_f(tt / 20.0), _f(tt), _f(tt * 2.0), _f(tt * 3.0)]; kept = self.kept.get(key) if key is not None else None
        if self.moving is None:
            self.moving = set()
            for i in self.need:
                op, a = self.nodes[i]
                if op == 't' or op in OPS and any(q in self.moving for q in a): self.moving.add(i)
        if kept is None:
            u = [np.ascontiguousarray(q, _f) for q in u]; v = [np.ascontiguousarray(q, _f) for q in v]; nu, nv = len(u[0]), len(v[1]); val = {}; first = True
        else: val, nu, nv, still, col, row = kept; val = dict(val); first = False
        for i in self.need:
            if self.kind[i] == 4 or i in val: continue
            op, a = self.nodes[i]
            if op == 'c': val[i] = _f(a[0])
            elif op == 'b': val[i] = np.uint32(a[0]).view(_f)
            elif op == 't': val[i] = T[a[0]]
            elif op == 'x': val[i] = u[a[0]]
            elif op == 'y': val[i] = v[a[0]]
            else: val[i] = _calc(op, [val[q] for q in a])
        full = lambda lst, n: np.ascontiguousarray(np.stack([np.broadcast_to(val[i], (n,)) for i in lst]) if lst else np.zeros((1, n), _f), _f)
        const = np.array([float(val[i]) if self.nodes[i][0] != 'b' else 0.0 for i in self.uni] or [0.0], _f)
        for j, i in enumerate(self.uni):
            if self.nodes[i][0] == 'b': const.view(np.uint32)[j] = self.nodes[i][1][0]
        def line(q, n, size, wrap, flip):
            p = np.broadcast_to(np.asarray(1.0 - val[q].astype(np.float64) if flip else val[q], np.float64) * size - 0.5, (n,)); p = np.where(np.isfinite(p), p, 0.0)      # eight battle maps divide the position by a setting that is 0: a graphics card reads some point of the texture then, here it is the first one (not a number made the ground black)
            i = np.floor(p); f = (p - i).astype(_f); i = i.astype(np.int64)
            a, b = (i % size, (i + 1) % size) if wrap == 0 else (np.clip(i, 0, size - 1), np.clip(i + 1, 0, size - 1))
            return a.astype(np.int32), b.astype(np.int32), f
        if first: still = {}
        sep = []
        for r, uu, vv in self.seps:
            t = self.tex[r]; h, w = t.u8.shape[:2]; one = ()
            for q, n, size, wrap, flip in ((uu, nu, w, t.wrapu, False), (vv, nv, h, t.wrapv, True)):
                z = still.get((q, size, wrap, flip))
                if z is None:
                    z = line(q, n, size, wrap, flip)
                    if q not in self.moving: still[q, size, wrap, flip] = z
                one += z
            sep.append(one)
        if first or any(i in self.moving for i in self.col): col = full(self.col, nu)
        if first or any(i in self.moving for i in self.row): row = full(self.row, nv)
        if first and key is not None:
            if len(self.kept) >= 4: self.kept.pop(next(iter(self.kept)))
            self.kept[key] = ({i: x for i, x in val.items() if i not in self.moving}, nu, nv, still, col, row)
        return const, col, row, sep


class _Order(C.Structure):
    _fields_ = [('code', C.c_void_p), ('n', C.c_int32), ('regs', C.c_int32), ('nconst', C.c_int32), ('ncol', C.c_int32), ('nrow', C.c_int32), ('nsep', C.c_int32), ('x0', C.c_int32), ('x1', C.c_int32), ('y0', C.c_int32), ('y1', C.c_int32),
                ('sf', C.c_int32), ('df', C.c_int32), ('based', C.c_int32), ('out', C.c_int32 * 4), ('base', C.c_float * 3), ('consts', C.c_void_p), ('col', C.c_void_p), ('row', C.c_void_p), ('tex', C.c_void_p * 8),
                ('tw', C.c_int32 * 8), ('th', C.c_int32 * 8), ('wrap', C.c_int32 * 8), ('sep', (C.c_void_p * 6) * 16),
                ('list', C.c_void_p * 8), ('first_of', C.c_int32 * 8), ('len', C.c_int32 * 8), ('less', C.c_void_p), ('nless', C.c_int32), ('row0', C.c_int32), ('colours', C.c_int32), ('outless', C.c_int32 * 4),
                ('parts', C.c_void_p), ('nparts', C.c_int32), ('first', C.c_float), ('each', C.c_float), ('rowp', C.c_void_p)]      # the last two lines: shorter ways, shader_short.py, unused = 0, but nparts -1 and each 1


def draw(comp, prog, tt, rect, blend, base=None, angle=0.0, st=(1.0, 1.0, 0.0, 0.0), clip=None):
    """Put the program into the picture of raster_soft.SoftCompositor. rect = (x0, y0, width, height) of the picture on the screen (points, not rounded); blend = (source, destination) of the shader pass;
    base = colour that lies under it (otherwise what has been drawn so far); angle = rotation around the centre (counterclockwise, as in Unity; only if the picture then still covers the screen);
    st = _MainTex_ST (size and offset of the texture)."""
    W, H = comp.W, comp.H; x0, y0, w, h = rect
    if angle:
        c, s = math.cos(angle), math.sin(angle); mx, my = x0 + w / 2.0, y0 + h / 2.0
        if any(abs(dx * c - dy * s) > w / 2.0 or abs(dx * s + dy * c) > h / 2.0 for dx in (-mx, W - mx) for dy in (-my, H - my)): raise NichtUmgesetzt('turned picture that does not cover the screen')
        xa, xb, ya, yb = 0, W, 0, H; fx = fy = 0; gx = np.arange(max(W, NB)) + 0.5 - mx; gy = np.arange(H) + 0.5 - my; u = [gx * c / w + 0.5, -gx * s / h + 0.5]; v = [-gy * s / w, -gy * c / h]
    else:
        xa, xb = max(0, int(math.ceil(x0 - 0.5))), min(W, int(math.floor(x0 + w - 0.5)) + 1); ya, yb = max(0, int(math.ceil(y0 - 0.5))), min(H, int(math.floor(y0 + h - 0.5)) + 1)
        fx, fy = xa, ya; u = [(np.arange(xa, max(xb, xa) + NB) + 0.5 - x0) / w] * 2; v = [1.0 - (np.arange(ya, max(yb, ya + 1)) + 0.5 - y0) / h] * 2      # NB more: soft.c always takes whole blocks
        if clip: xa, xb, ya, yb = max(xa, clip[0]), min(xb, clip[1]), max(ya, clip[2]), min(yb, clip[3])      # only this part of the screen
        if xb <= xa or yb <= ya: return
    if blend[0] not in BLEND or blend[1] not in BLEND: raise NichtUmgesetzt('Blend factor %d/%d not implemented' % tuple(blend))
    if len(prog.seps) > 16 or len(prog.texs) > 8: raise NichtUmgesetzt('pixel program with too many textures')
    if tuple(st) != (1.0, 1.0, 0.0, 0.0): u = [u[0] * st[0] + st[2], u[1] * st[1] + (st[3] if angle else 0.0)]; v = [v[0] * st[0], v[1] * st[1] + (0.0 if angle else st[3])]
    key = (W, H, tuple(rect), angle, tuple(st)); last = prog.last      # several parts of the same picture: calculated once, every part takes its columns and rows
    if last is None or last[0] != (key, tt): last = prog.last = ((key, tt), prog.order(tt, u, v, key))
    const, col, row, sep = last[1]; p = lambda a: a.ctypes.data; dx, dy = xa - fx, ya - fy; n = max(xb - xa, NB); col = np.ascontiguousarray(col[:, dx:dx + n]); row = np.ascontiguousarray(row[:, dy:dy + yb - ya]); sep = [tuple(q[dx:] for q in z[:3]) + tuple(q[dy:] for q in z[3:]) for z in sep]
    o = _Order(code=p(prog.code), n=len(prog.code), regs=prog.regs, nconst=len(prog.uni), ncol=len(prog.col), nrow=len(prog.row), nsep=len(sep), x0=xa, x1=xb, y0=ya, y1=yb, sf=blend[0], df=blend[1], based=int(base is not None), consts=p(const), col=p(col), row=p(row), nparts=-1, each=1.0)
    o.out[:] = prog.oat; o.base[:] = base or (0.0, 0.0, 0.0)
    for i, r in enumerate(prog.texs): t = prog.tex[r].u8; o.tex[i] = p(t); o.tw[i] = t.shape[1]; o.th[i] = t.shape[0]; o.wrap[i] = prog.tex[r].wrapu
    for i, s in enumerate(sep):
        for k in range(6): o.sep[i][k] = p(s[k])
    comp.program(o, (const, col, row, sep, prog, _shorter(o, prog, const, col, row, blend)))


def _shorter(o, prog, const, col, row, blend):
    """Enter the shorter steps (shader_short) into the order, if there are any for this program and they are worth it. Returns what has to stay in the memory."""
    lib = raster_soft.lib(); s = prog.__dict__.get('_short')
    if s is None: s = prog._short = Short(prog)
    if not s.useful or LONG: return None
    lists = s.lists(_Order, lib, const, col, row, (o.x1 - o.x0) * (o.y1 - o.y0))
    if lists is None: return None
    o.code = s.code.ctypes.data; o.n = len(s.code); o.regs = s.regs; o.out[:] = s.out
    for i, (v, first) in enumerate(lists): o.list[i] = v.ctypes.data; o.first_of[i] = first; o.len[i] = len(v)
    if s.mask: o.less = s.mask[0].ctypes.data; o.nless = len(s.mask[0]); o.outless[:] = s.mask[1]; o.row0, o.colours = s.mask[2:]
    p = s.parts(_Order, lib, const, col, row, blend)
    if p is not None: o.parts = p[0].ctypes.data; o.nparts = len(p[0]) // 2; o.first, o.each = p[1:3]; o.rowp = p[3].ctypes.data
    return s, lists, p


def draw_prefab(pf, tt, comp, scale, off=(0.0, 0.0)):
    """ui_shader.PrefabEffekt.draw for raster_soft: first everything is prepared (whatever cannot be done stops before the picture changes), then drawn."""
    W, H = comp.W, comp.H; jobs = []
    for im in pf.imgs:
        w, h = im['w'] * scale, im['h'] * scale; rect = (W / 2.0 + im['cx'] * scale - w / 2.0 + off[0], H / 2.0 - im['cy'] * scale - h / 2.0 + off[1], w, h); c = im['color']; col = tuple(float(c[k]) for k in 'rgba'); mat = im['mat']; rot = im.get('rot', 0.0); rot = rot if abs(rot) > 1e-9 else 0.0
        key = (id(im), bool(rot)); store = pf.__dict__.setdefault('_softs', {}); st = (1.0, 1.0, 0.0, 0.0)
        if mat is None:
            if key not in store: store[key] = Program(dict(ins=[('mov', False, [dict(ty='o', idx=[0], mask=[0, 1, 2, 3]), dict(ty='v', idx=[1], swz=[0, 1, 2, 3], abs=False, neg=False)])], temps=0), {}, None, {}, col)
            jobs.append((store[key], rect, (5, 10), rot, st)); continue
        sh = mat['shader']; kw = frozenset(k for k in mat['kw'] if k in sh['keywords']); f = next((f for f in sh['frag'] if f['keywords'] == kw), None)
        if f is None or 'dxbc' not in f: raise NichtUmgesetzt('Shader %s: no D3D11 variant' % sh['name'])
        mt = mat['tex'].get('_MainTex')
        if mt is not None and tuple(mt[1]) != st: pf._check_vs(sh, kw); st = tuple(float(q) for q in mt[1])
        if key not in store:
            from ui_shader import decode_dxbc
            d = decode_dxbc(f['dxbc']); ptab = f['params']; time = [(ptab['binds'][c], o // 16) for c, (_n, pr) in ptab['cbs'].items() for p, (o, _r, _c) in pr.items() if p == '_Time' and c in ptab['binds']]; tex = {}
            for nm, (reg, _s) in ptab['texs'].items():
                if reg not in d['tex']: continue
                e = mat['tex'].get(nm)
                if e is not None: tex[reg] = pf._texture(e[0])
                elif nm in sh['props']: tex[reg] = pf._default_tex(sh['props'][nm]['m_DefTexture']['m_DefaultName'])
                else: raise NichtUmgesetzt('Texture %s: no shader default' % nm)
            store[key] = Program(d, {k: q for k, q in pf._params(mat, d, ptab, 0.0).items() if k not in time}, time[0] if time else None, tex, col, None, bool(rot))
        sn, sv, dn, dv, on, ov = sh['blend']
        if on != '<noninit>' or ov != 0: raise NichtUmgesetzt('Blend operation not Add')
        jobs.append((store[key], rect, (int(mat['floats'][sn]) if sn != '<noninit>' else int(sv), int(mat['floats'][dn]) if dn != '<noninit>' else int(dv)), rot, st))
    for g, rect, bl, rot, st in jobs: draw(comp, g, tt, rect, bl, None, rot, st)
