"""Shorter ways through the pixel programs of shader_soft, with the same picture.

1. Noise (rain, storm): its random numbers depend only on a rounded number, the number of the cell. A picture has millions of points, but only some hundred cells: what hangs on that number alone is calculated once
   per cell by the same loops of soft.c (soft_values) and read from a list for every point (step 42).
2. Masks: most battle maps have a texture that says where something glows, and it is black nearly everywhere. Blocks of points where it is black take a second list of steps, in which everything multiplied by it is left out.
3. Rain: a drop can only be where the noise of its cell is large enough. The other parts of a row are not calculated at all."""
import ctypes as C
import math

import numpy as np

LISTS = 8
ROUND = (20, 21, 22, 23)
_f = np.float32
# A step is [operation, (texture, place of its rows), inputs, colours it gives]. An input is a number below 0 (constant, column or row as in the code) or (step, colour).


def _reads(op): return 2 if op in (0, 1, 3, 4, 5, 13, 14, 15, 16, 17, 18, 40) else 3 if op in (2, 19) else 0 if op == 41 else 1
def _price(op): return {24: 8, 25: 8, 9: 5, 10: 5, 3: 2, 7: 2, 8: 2, 40: 70, 41: 15}.get(op, 1)


def _steps(code, out):
    """Registers to steps."""
    at = {}; l = []; get = lambda x: x if x < 0 else at[x]
    for n, c in enumerate(np.asarray(code).tolist()):
        tex = c[0] >= 40; a = [get(x) for x in c[2:2 + _reads(c[0])]]; d = [c[5 + k] >= 0 if tex else k == 0 for k in range(4)]
        for k in range(4):
            if d[k]: at[c[5 + k]] = (n, k)
        l.append([c[0], (c[1], c[2]), a, d])
    return l, [get(int(x)) for x in out]


def _write(l, out):
    """Steps to registers again; what nobody reads is left out. Returns code, number of registers, places of the results."""
    last = [-1] * len(l)
    for q in out:
        if isinstance(q, tuple): last[q[0]] = len(l)
    for n in range(len(l) - 1, -1, -1):
        if last[n] >= 0:
            for q in l[n][2]:
                if isinstance(q, tuple): last[q[0]] = max(last[q[0]], n)
    reg = [None] * len(l); free = []; regs = 0; code = []; place = lambda q: reg[q[0]][q[1]] if isinstance(q, tuple) else q
    for n, (op, q, a, d) in enumerate(l):
        if last[n] < 0: continue
        v = [place(x) for x in a]; done = [r for i in sorted({x[0] for x in a if isinstance(x, tuple)}) if last[i] == n for r in reg[i] if r >= 0]; to = [-1] * 4
        if op < 40: free += done      # a simple step may write where it reads
        for k in range(4):
            if d[k]:
                if free: to[k] = free.pop()
                else: to[k] = regs; regs += 1
        if op >= 40: free += done
        reg[n] = to; v += [0, 0, 0]; code.append([op, q[0], q[1] if op == 41 else v[0], v[1], v[2]] + (to if op in (40, 41) else [to[0], 0, 0, 0]))
    return np.array(code, np.int32).reshape(-1, 9), max(1, regs), [int(place(x)) for x in out]


def _gate(l, out):
    """Noise as a switch: nothing is added to the picture where the noise of the cell does not reach a number, and the cell is (column + row) * number, rounded down. None: not such a program."""
    number = lambda q: isinstance(q, int) and q > -1025; step = lambda q: isinstance(q, tuple)
    if any(s[0] >= 40 for s in l): return None
    for g, (op, _, a, _) in enumerate(l):
        if op not in (13, 14) or not step(a[0]) or not number(a[1]): continue
        v = a[0][0]; none = [False] * len(l); none[g] = True
        for i in range(g + 1, len(l)):
            z = [step(q) and none[q[0]] for q in l[i][2]]; none[i] = l[i][0] in (1, 17) and (z[0] or z[1]) or l[i][0] == 2 and (z[0] or z[1]) and z[2]
        if not all(step(q) and none[q[0]] for q in out[:3]): continue
        for r in range(v):
            if l[r][0] != 20 or not step(l[r][2][0]): continue
            m = l[l[r][2][0][0]]
            if m[0] != 1 or not step(m[2][0]) or not number(m[2][1]): continue
            s = l[m[2][0][0]]
            if s[0] != 0 or any(step(q) for q in s[2]): continue
            col, row = max(s[2]), min(s[2])
            if not -2048 <= col <= -1025 or row > -2049: continue
            need = {v}; alone = True
            for i in range(v, r, -1):
                if i in need:
                    for q in l[i][2]:
                        if step(q): need.add(q[0])
                        else: alone &= q > -1025
            if not alone or min(need) != r: continue
            code, regs, o = _write(_cell(l, r, range(len(l))), [(v, 0)])
            return dict(code=code, regs=regs, out=o, less=op == 13, than=a[1], by=m[2][1], col=-1025 - col, row=-2049 - row, known=None)
    return None


def _cell(l, r, which):
    """The steps with the result of step r as column 0."""
    which = set(which); return [[s[0], s[1], [-1025 if n in which and q == (r, 0) else q for q in s[2]], s[3]] for n, s in enumerate(l)]


def _mask(p, l, out):
    """The texture in rows that saves most where it is 0, and the steps that are left then: (place of its rows, colours as bits, steps, results) or None."""
    def number(q):
        if isinstance(q, tuple) or q <= -1025 or -1 - q >= len(p.uni): return None
        n = p.nodes[p.uni[-1 - q]]; return n[1][0] if n[0] == 'c' else float(np.uint32(n[1][0]).view(_f)) if n[0] == 'b' else None
    cost = lambda l, out: sum(_price(int(c[0])) for c in _write(l, out)[0]); whole = cost(l, out); best = None
    for m in range(len(l)):
        if l[m][0] != 41: continue
        to = {}; n = []; see = lambda q: to.get(q[0], q) if isinstance(q, tuple) else q; zero = lambda q: isinstance(q, tuple) and q[0] == m or number(q) == 0; one = lambda q: number(q) == 1
        for i, (op, q, a, d) in enumerate(l):
            a = [see(x) for x in a]
            if op == 0:
                if zero(a[0]): to[i] = a[1]
                elif zero(a[1]): to[i] = a[0]
            elif op == 1:
                if zero(a[0]) or one(a[1]): to[i] = a[0]
                elif zero(a[1]) or one(a[0]): to[i] = a[1]
            elif op == 2:
                if zero(a[0]) or zero(a[1]): to[i] = a[2]
                elif zero(a[2]): op = 1; a = a[:2]
                elif one(a[0]): op = 0; a = [a[1], a[2]]
                elif one(a[1]): op = 0; a = [a[0], a[2]]
            elif op in (6, 11, 12) + ROUND and zero(a[0]): to[i] = a[0]
            n.append([op, q, a, d])
        o = [see(q) for q in out]; c = cost(n, o)
        if c * 10 <= whole * 7 and (best is None or c < best[0]): best = (c, l[m][1][1], sum(1 << k for k in range(4) if l[m][3][k]), n, o)
    return best and best[1:]


class Short:
    """The shorter steps of a shader_soft.Program."""

    def __init__(self, p):
        l, out = _steps(p.code, p.oat); self.steps = l; self.gate = _gate(l, out) if not p.texs else None; self.cells = []; lists = 0; origin = list(range(len(l))); isstep = lambda q: isinstance(q, tuple)
        while True:
            best = None
            for r in range(len(l)):
                if l[r][0] not in ROUND: continue
                d = set()
                for n in range(r + 1, len(l)):
                    if l[n][0] < 40 and all(q[0] == r or q[0] in d if isstep(q) else q > -1025 for q in l[n][2]): d.add(n)
                ends = sorted({q[0] for n, s in enumerate(l) if n not in d for q in s[2] if isstep(q) and q[0] in d} | {q[0] for q in out if isstep(q) and q[0] in d}); win = sum(_price(l[n][0]) for n in d) - 3 * len(ends)
                if win >= 8 and ends and lists + len(ends) <= LISTS and (best is None or win > best[0]): best = (win, r, d, ends)
            if best is None: break
            _, r, d, ends = best; code, regs, o = _write(_cell(l, r, d), [(i, 0) for i in ends]); self.cells.append(dict(code=code, regs=regs, out=o, round=origin[r], known=None)); new = []; frm = []; to = {}
            for n, s in enumerate(l):      # the rest: a list directly behind the rounding for every number that is needed outside
                if n in d: continue
                to[n] = len(new); new.append([s[0], s[1], [(to[q[0]], q[1]) if isstep(q) else q for q in s[2]], s[3]]); frm.append(origin[n])
                if n == r:
                    for k, e in enumerate(ends): to[e] = len(new); new.append([42, (lists + k, 0), [(to[r], 0)], [True, False, False, False]]); frm.append(-1)
            out = [(to[q[0]], q[1]) if isstep(q) else q for q in out]; l = new; origin = frm; lists += len(ends)
        mask = _mask(p, l, out); self.code, self.regs, self.out = _write(l, out); self.mask = None
        if mask: code, regs, o = _write(*mask[2:]); self.regs = max(self.regs, regs); self.mask = (code, o, mask[0], mask[1])
        self.useful = bool(self.cells or self.mask or self.gate) and self.regs <= 60

    def _values(self, order, lib, q, const, number):
        """The results of the steps q for the cells `number` (a multiple of NB)."""
        o = order(code=q['code'].ctypes.data, n=len(q['code']), regs=q['regs'], nconst=len(const), ncol=1, x1=len(number), y1=1, sf=1, consts=const.ctypes.data, col=number.ctypes.data, nparts=-1, each=1.0)
        v = np.empty((len(q['out']), len(number)), _f); w = np.array(q['out'], np.int32); lib.soft_values(C.addressof(o), len(w), w.ctypes.data, v.ctypes.data); return v

    def _span(self, n, ends):
        """Smallest and largest value of step n, from those of the inputs; None = not known."""
        v = []
        for op, _, a, _ in self.steps[:n + 1]:
            a = [v[q[0]] if isinstance(q, tuple) else ends(q) for q in a]; r = None
            mul = lambda a, b: (lambda q: (min(q), max(q)))([a[0] * b[0], a[0] * b[1], a[1] * b[0], a[1] * b[1]])
            if op >= 40 or op in (6, 12): r = (0.0, 1.0)
            elif op in (24, 25): r = (-1.0, 1.0)
            elif None in a: r = None
            elif op == 0: r = (a[0][0] + a[1][0], a[0][1] + a[1][1])
            elif op == 1: r = mul(a[0], a[1])
            elif op == 2: m = mul(a[0], a[1]); r = (m[0] + a[2][0], m[1] + a[2][1])
            elif op == 4: r = (min(a[0][0], a[1][0]), min(a[0][1], a[1][1]))
            elif op == 5: r = (max(a[0][0], a[1][0]), max(a[0][1], a[1][1]))
            elif op in ROUND: r = (math.floor(a[0][0]), math.ceil(a[0][1])) if all(map(math.isfinite, a[0])) else None
            v.append(r if r is not None and math.isfinite(r[0]) and math.isfinite(r[1]) else None)
        return v[n]

    @staticmethod
    def _key(q, const): return tuple(const.view(np.uint32)[-1 - x] for c in q['code'].tolist() for x in c[2:2 + _reads(c[0])] if -1025 < x < 0)

    def lists(self, order, lib, const, col, row, points):
        """Values and first number of every list for this picture. None: more cells than it is worth."""
        def ends(x):
            k = -1 - x; a = const[k:k + 1] if k < 1024 else col[k - 1024] if k < 2048 else row[k - 2048]; a, b = float(a.min()), float(a.max()); return (a, b) if a == a and b == b else (-math.inf, math.inf)
        o = []
        for c in self.cells:
            s = self._span(c['round'], ends)
            if s is None: return None
            pad = 2.0 + math.ceil(max(abs(s[0]), abs(s[1])) * 1e-6); a, b = s[0] - pad, s[1] + pad
            if max(abs(a), abs(b)) > 8e6 or (b - a) * 8 > points: return None
            n = (int(b - a) + 1 + 127) // 128 * 128; key = (a, n, self._key(c, const))
            if c['known'] is None or c['known'][0] != key: c['known'] = (key, self._values(order, lib, c, const, (np.arange(n) + int(a)).astype(_f)))
            o += [(v, int(a)) for v in c['known'][1]]
        return o

    def parts(self, order, lib, const, col, row, blend):
        """Rain: starts and ends of (column + row) in which a drop can be, and how the columns run. None: everywhere, or not worth it."""
        g = self.gate
        if g is None or blend[1] != 1 or blend[0] not in (1, 5): return None
        c, r = col[g['col']], row[g['row']]; each = float(_f((c[-1] - c[0]) / _f(len(c) - 1))); by = float(const[-1 - g['by']])
        if not each > 0 or not by > 0 or not np.isfinite(r).all() or not (np.abs(float(c[0]) + np.arange(len(c)) * each - c) < each * 0.5).all(): return None
        a = math.floor((float(c.min()) + float(r.min())) * by) - 2; n = math.ceil((float(c.max()) + float(r.max())) * by) + 2 - a + 1
        if n > 1 << 14 or abs(a) > 1e6 or n * 8 > len(c) * len(r): return None
        n = (n + 127) // 128 * 128; than = const[-1 - g['than']]; key = (a, n, by, float(than), self._key(g, const))
        if g['known'] is None or g['known'][0] != key:
            v = self._values(order, lib, g, const, (np.arange(n) + a).astype(_f))[0]; there = v < than if g['less'] else v >= than; e = np.flatnonzero(np.diff(np.concatenate(([0], there.astype(np.int8), [0]))))
            g['known'] = (key, None if there.sum() * 2 > n else ((e + a) / by).astype(_f))
        p = g['known'][1]; return None if p is None else (p, float(c[0]), each, r)
