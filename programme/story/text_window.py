"""The game's story text box (AdvUIView), drawn by the graphics card: box, name plate, text letter by letter, page arrow. Used by Watch in real time; saved videos keep
the .ass subtitles. All values from the game data (text_window/, made by text_window_extract.py), behaviour from the game code (libil2cpp of the Global version):
- Canvas 1280 x 720, scale k = min(W/1280, H/720) (AdvCanvas: Expand). Box and arrow are switched on and off without animation (AdvUIView.setWindowVisible 0x28e4740).
- MESSAGE_WINDOW_DISP_SWITCH off also clears name and text (AdvCommandExecution.setWindowVisible 0x2517470); on again, the box is empty until the next line.
- The plate is only visible with a name (AdvUIView.setNameText 0x28e49e8).
- Text: the whole line is laid out at once, letters not reached yet are transparent (AdvRubySetting.GetDisplayMessageFormat 0x2815150: <alpha=#00>), so words never jump.
  One letter every CHAR_FRAMES frames (AdvMessage.SetDisplayText 0x251b91c); the arrow appears when the line is complete (AdvMessage.DisplayMessage 0x251baf0).
- In front of each line stands a transparent "m" in the size and height of ruby text (GetMessageTextAdjustOffsetTag 0x28147a4): the first row always has room for ruby.
- Opacity: only the box picture (setting of the game's slider WindowFadeSlider, 1.0 when new).
Line layout like TextMesh Pro: word wrapping, automatic size between size_min and size_max, line height 100 %, line spacing in 1/100 em."""
__version__ = "0.1.1"
import json
import math
import re
from pathlib import Path

import cv2
import numpy as np

D = Path(__file__).resolve().parent / 'text_window'
_C = {}
_TAG = re.compile(r'<(/?)(ruby|size|color)(?:=([^>]*))?>', re.I)

_VS = """#version 330
in vec2 p; in vec2 uv; in vec4 c; uniform vec2 sh; uniform float op; out vec2 t; out vec4 vc; void main(){ gl_Position = vec4(p + sh, 0.0, 1.0); t = uv; vc = vec4(c.rgb, c.a * op); }"""
_FS_IMG = """#version 330
in vec2 t; in vec4 vc; uniform sampler2D tx; out vec4 o; void main(){ vec4 q = texture(tx, t) * vc; o = vec4(q.rgb * q.a, q.a); }"""
# TMP_SDF.shader (Distance Field, UNDERLAY_ON): the same calculation as in choice_menu_image._sdf
_FS_SDF = """#version 330
in vec2 t; in vec4 vc; uniform sampler2D tx; uniform vec4 face; uniform vec4 oc; uniform vec4 uc; uniform vec4 m0; uniform vec4 m1; uniform vec2 ts; out vec4 o;
void main(){      // m0: GradientScale*(Sharpness+1), weight, outline width*ratio, softness*ratio; m1: underlay dilate*ratio, underlay softness*ratio
  float c = texture(tx, t).r; float s = m0.x / length(vec2(dFdx(t.x), dFdy(t.x)) * ts.x); 
  float sd = ((0.5 - m0.y) + 0.5 / s - c) * s; float ol = m0.z * s; float so = m0.w * s;
  vec4 fc = face * vc; vec4 fp = vec4(fc.rgb * fc.a, fc.a); vec4 op = vec4(oc.rgb * oc.a, oc.a);
  float fa = 1.0 - clamp((sd - ol * 0.5 + so * 0.5) / (1.0 + so), 0.0, 1.0); float oa = clamp(sd + ol * 0.5, 0.0, 1.0) * sqrt(min(1.0, ol));
  vec4 r = mix(fp, op, oa) * fa;
  float bs = s / (1.0 + m1.y * s); float bb = (0.5 - m0.y) * bs - 0.5 - m1.x * 0.5 * bs;
  float ua = clamp(c * bs - bb, 0.0, 1.0); vec4 up = vec4(uc.rgb * uc.a, uc.a) * vc.a; o = r + up * ua * (1.0 - r.a); }"""


def _data():
    if not _C:
        lay = json.loads((D / 'layout.json').read_text(encoding='utf-8')); _C['lay'] = lay
        for k in ('name', 'text'): _C[k] = json.loads((D / ('font_%s.json' % k)).read_text(encoding='utf-8'))
        lb = lay['line_break']; _C['leading'] = set(lb['leading']) - {'\ufeff'}; _C['following'] = set(lb['following']) - {'\ufeff'}; _C['missing'] = set()
    return _C


def _rect(r, parent):
    """RectTransform -> (left, bottom, width, height) in canvas units; parent = the same of the parent."""
    px, py, pw, ph = parent; a0, a1, p, s, pv = r['anchor_min'], r['anchor_max'], r['pos'], r['size'], r['pivot']
    w = pw * (a1[0] - a0[0]) + s[0]; h = ph * (a1[1] - a0[1]) + s[1]
    x = px + pw * (a0[0] + (a1[0] - a0[0]) * pv[0]) + p[0] - w * pv[0]; y = py + ph * (a0[1] + (a1[1] - a0[1]) * pv[1]) + p[1] - h * pv[1]
    return x, y, w, h


def plain(text):
    """Script text without control characters ($n = new row, $ = mark, see AdvMessage.changeCharacterCodeInLineFeedCode / deleteScriptCharacterCodeMark)."""
    return text.replace('$n', '\n').replace('$', '')


def _letters(text, ruby_scale):
    """-> list of (character, factor of the size or fixed size, ruby base index or None, ruby text) for the visible letters."""
    out = []; size = None; ruby = None; start = 0; pos = 0; rubies = []; s = plain(text)
    for m in _TAG.finditer(s):
        out += [(c, size) for c in s[pos:m.start()]]; pos = m.end(); end, tag, val = m.group(1), m.group(2).lower(), m.group(3)
        if tag == 'size':
            try: size = None if end else float(val)
            except (TypeError, ValueError): size = None
        elif tag == 'ruby':
            if end:
                if ruby is not None: rubies.append((start, len(out), ruby))
                ruby = None
            else: ruby = val or ''; start = len(out)
    out += [(c, size) for c in s[pos:]]
    return out, rubies


def _cjk(c):
    o = ord(c)
    return 0x1100 <= o <= 0x11FF or 0x2E80 <= o <= 0xD7FF or 0xF900 <= o <= 0xFAFF or 0xFF00 <= o <= 0xFFEF or 0x3000 <= o <= 0x30FF


class _Font:
    def __init__(self, f):
        self.f = f; self.pt = float(f['point_size']); self.asc = f['ascent']; self.desc = f['descent']; self.lh = f['line_height']; self.pad = float(f['padding']); self.ch = f['chars']

    def adv(self, c):
        g = self.ch.get(str(ord(c)))
        if g is None:
            if ord(c) >= 32: _C['missing'].add(c)
            return 0.0
        return g[0]


def _rows(font, let, size, width, first_x):
    """Break into rows like TextMesh Pro: -> list of (start, end) letter indices; first_x = extra start offset of the first row."""
    rows = []; i0 = 0; x = first_x; brk = None; i = 0; n = len(let)
    while i < n:
        c, sz = let[i]
        if c == '\n': rows.append((i0, i)); i0 = i + 1; x = 0.0; brk = None; i += 1; continue
        a = font.adv(c) * (sz or size) / font.pt
        if c not in ' \u3000\u200b' and x + a > width + 1e-4 and i > i0:
            j = brk if brk is not None and brk > i0 else i
            rows.append((i0, j)); i0 = j; x = 0.0; brk = None; i = j; continue
        x += a; i += 1
        nx = let[i][0] if i < n else ''
        if c in ' \u200b-' or (nx and (_cjk(c) or _cjk(nx)) and c not in _C['leading'] and nx not in _C['following'] and nx != ' '): brk = i
    rows.append((i0, n))
    return rows


class Line:
    """Finished layout of one text (canvas units, y up): quads of all letters in order; count = number of letters for the typing."""
    def __init__(self, key, text, rect):
        C = _data(); L = C['lay'][key]; f = _Font(C[key]); let, rubies = _letters(text, L['ruby']['size'] / 100.0); mg = L['margin']; x0, y0, w, h = rect
        x0 += mg[0]; w -= mg[0] + mg[2]; h -= mg[1] + mg[3]; y0 += mg[3]; rs = L['ruby']['size'] / 100.0; rv = L['ruby']['voffset'] / 100.0; body = key == 'text'
        head = (f.adv('m') / f.pt - 1.0) * rs if body else 0.0      # transparent "m" in ruby size, then back by the ruby size (em)
        def height(size, rows):
            up = max(f.asc / f.pt, (f.asc / f.pt * rs + rv) if body else 0.0)
            return (up + (len(rows) - 1) * (f.lh / f.pt + L['line_spacing'] / 100.0) - f.desc / f.pt) * size
        def fits(size):
            rows = _rows(f, let, size, w, head * size)
            ok = height(size, rows) <= h + 1e-3 and (body or len(rows) == 1)
            return ok, rows
        size = L['size_max']; ok, rows = fits(size)
        if not ok:      # automatic size: the largest one that fits (TextMesh Pro searches in steps of 1/20)
            lo, hi = L['size_min'], size
            while hi - lo > 0.05:
                m = (lo + hi) / 2.0
                if fits(m)[0]: lo = m
                else: hi = m
            size = math.floor(lo * 20 + 1e-6) / 20.0; ok, rows = fits(size)
        em = size; up = max(f.asc / f.pt, (f.asc / f.pt * rs + rv) if body else 0.0) * em
        if body: base = y0 + h - up      # top
        else: base = y0 + h / 2.0 - (f.asc + f.desc) / 2.0 / f.pt * em      # middle
        step = (f.lh / f.pt + L['line_spacing'] / 100.0) * em; quads = []; pos = {}
        def glyph(c, x, y, s, order):
            g = f.ch.get(str(ord(c)))
            if g is None: return 0.0
            if len(g) > 5:
                k = s / f.pt; quads.append((order, x + (g[1] - f.pad) * k, y + (g[2] + f.pad) * k, (g[3] + 2 * f.pad) * k, (g[4] + 2 * f.pad) * k, g[5], g[6], g[3] + 2 * f.pad, g[4] + 2 * f.pad))
            return g[0] * s / f.pt
        for r, (a, b) in enumerate(rows):
            x = x0 + (head * em if r == 0 else 0.0); y = base - r * step
            for i in range(a, b):
                c, sz = let[i]; pos[i] = (x, y); x += glyph(c, x, y, sz or em, i)
            pos[b] = (x, y) if b not in pos else pos[b]
        for a, b, rt in rubies:      # AdvRubySetting.MakeRubyText 0x2814930: back by half the base (1 em per letter) and half the ruby text, drawn above
            if b <= a or b - 1 not in pos: continue
            c, sz = let[b - 1]; xe = pos[b - 1][0] + f.adv(c) * (sz or em) / f.pt; y = pos[b - 1][1] + rv * em
            x = xe - 0.5 * (b - a) * em - 0.5 * (len(rt) - 2.0 / 3.0 * rt.count(' ')) * rs * em
            for q in rt: x += glyph(q, x, y, rs * em, b - 1)
        self.count = len(let); self.size = size; self.rows = len(rows); quads.sort(key=lambda q: q[0]); self.order = np.array([q[0] for q in quads], np.int64); self.q = np.array([q[1:] for q in quads], np.float32).reshape(-1, 8)

    def visible(self, n):
        return int(np.searchsorted(self.order, n, 'left'))


class TextWindow:
    """One per scene. at(ev, t) -> state; draw(comp, state) draws it on the working picture of raster_gl.Compositor."""
    def __init__(self, ev, char_frames, fps, player='the captain'):
        C = _data(); L = C['lay']; self.opacity = float(L['opacity']['default']); self.cf = char_frames; self.fps = float(fps); self.player = player; self.lines = {}
        cw, ch = L['canvas']; self.box = _rect(L['window'], (-cw / 2.0, -ch / 2.0, cw, ch)); self.plate = _rect(L['plate'], self.box); self.page = _rect(L['page'], self.box)
        self.r_name = _rect(L['name'], self.plate); self.r_text = _rect(L['text'], self.box)
        self.tl = []      # (time, visible, text event or None, arrow of the line before)
        vis = False; cur = None
        for e in ev:
            if e['k'] == 'win':
                if e['on'] != vis or not e['on']:
                    vis = bool(e['on'])
                    if not vis: cur = None
                    self.tl.append((e['t'], vis, cur))
            elif e['k'] == 'text': cur = e; self.tl.append((e['t'], vis, cur))
        self.times = [x[0] for x in self.tl]; self.shake = [e for e in ev if e['k'] == 'shake' and e.get('place') == 1]

    def _line(self, key, text):
        k = (key, text)
        if k not in self.lines: self.lines[k] = Line(key, text.replace('the captain', self.player), self.r_name if key == 'name' else self.r_text)
        return self.lines[k]

    def prepare(self):
        for _, _, e in self.tl:
            if e is not None: self._line('text', e['text']); self._line('name', e['spk'])
        return sorted(_C['missing'])

    def at(self, t):
        """-> None (no box) or (name, text, number of letters, arrow, shift x, shift y)."""
        import bisect
        i = bisect.bisect_right(self.times, t + 1e-9) - 1
        if i < 0 or not self.tl[i][1]: return None
        e = self.tl[i][2]; dx = dy = 0.0
        for s in self.shake:
            j = int((t - s['t']) * self.fps + 1e-6)
            if 0 <= j < len(s['offs']):
                if s['dir'] == 0: dy = float(s['offs'][j])
                else: dx = float(s['offs'][j])
        if e is None: return ('', '', 0, False, dx, dy)
        n = self._line('text', e['text']).count; k = min(n, int(int((t - e['t']) * self.fps + 1e-6) // self.cf))
        return (e['spk'], e['text'], k, k >= n, dx, dy)

    def warm(self, comp):
        """Load box pictures, fonts and drawing programs into the graphics card before the scene starts (otherwise a hang at the first line)."""
        e = next((x[2] for x in self.tl if x[2] is not None), None)
        self.draw(comp, (e['spk'] or 'x', e['text'], 10 ** 6, True, 0.0, 0.0) if e is not None else ('x', 'x', 10 ** 6, True, 0.0, 0.0))

    # ---- graphics card ----
    def _gl(self, RG):
        g = _C.get('gl')
        if g is not None and g['ctx'] is RG._ctx: return g
        c = RG._ctx; g = dict(ctx=c, img=c.program(vertex_shader=_VS, fragment_shader=_FS_IMG), sdf=c.program(vertex_shader=_VS, fragment_shader=_FS_SDF), tx={}, geo={})
        for k in ('window', 'plate', 'page'):
            n = _data()['lay'][k]['sprite']; im = cv2.cvtColor(cv2.imread(str(D / (n + '.png')), cv2.IMREAD_UNCHANGED), cv2.COLOR_BGRA2RGBA); t = c.texture((im.shape[1], im.shape[0]), 4, im.tobytes()); t.repeat_x = t.repeat_y = False; g['tx'][k] = t
        for k in ('name', 'text'):
            im = cv2.imread(str(D / ('font_%s.png' % k)), cv2.IMREAD_UNCHANGED); t = c.texture((im.shape[1], im.shape[0]), 1, np.ascontiguousarray(im).tobytes(), alignment=1); t.repeat_x = t.repeat_y = False; g['tx'][k] = t
        _C['gl'] = g
        return g

    @staticmethod
    def _tris(q):
        """rectangles (x0, y0, x1, y1, u0, v0, u1, v1, r, g, b, a) -> two triangles each"""
        q = np.asarray(q, np.float32).reshape(-1, 12); a = np.empty((len(q), 6, 8), np.float32)
        for i, (x, y) in enumerate(((0, 1), (2, 1), (0, 3), (2, 1), (2, 3), (0, 3))): a[:, i, 0] = q[:, x]; a[:, i, 1] = q[:, y]; a[:, i, 2] = q[:, 4 + x]; a[:, i, 3] = q[:, 4 + y]
        a[:, :, 4:] = q[:, None, 8:]
        return a

    def _geo(self, g, key, kind, make):
        """Rectangles that stay the same for many pictures (box, plate, laid out line): sent to the graphics card once, the last 24 are kept."""
        e = g['geo'].pop(key, None)
        if e is None:
            a = self._tris(make()); vb = g['ctx'].buffer(a.tobytes()) if len(a) else None
            e = (vb, g['ctx'].vertex_array(g[kind], [(vb, '2f 2f 4f', 'p', 'uv', 'c')]) if vb is not None else None, len(a) * 6)
            while len(g['geo']) >= 24:
                o = g['geo'].pop(next(iter(g['geo'])))
                if o[0] is not None: o[1].release(); o[0].release()
        g['geo'][key] = e
        return e

    def draw(self, comp, st):
        import moderngl
        import raster_gl as RG
        name, text, n, arrow, dx, dy = st; L = _data()['lay']; g = self._gl(RG); c = g['ctx']; W, H = comp.W, comp.H; k = min(W / float(L['canvas'][0]), H / float(L['canvas'][1])); ax, ay = 2.0 * k / W, 2.0 * k / H
        comp.out.use(); comp.out.viewport = (0, 0, W, H); c.enable(moderngl.BLEND); c.blend_func = (moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA, moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA)
        for p in ('img', 'sdf'): g[p]['sh'].value = (dx * ax, dy * ay); g[p]['op'].value = 1.0; g[p]['tx'].value = 0
        def picture(key, r, op=1.0):
            def make():
                s = L[key]; tw, th = g['tx'][key].size; x, y, w, h = r; bl, bb, br, bt = s['border'] if s['sliced'] else (0, 0, 0, 0); col = s['colour']
                xs = [x, x + bl, x + w - br, x + w]; ys = [y + h, y + h - bt, y + bb, y]; us = [0, bl / tw, 1 - br / tw, 1]; vs = [0, bt / th, 1 - bb / th, 1]
                return [(xs[i] * ax, ys[j] * ay, xs[i + 1] * ax, ys[j + 1] * ay, us[i], vs[j], us[i + 1], vs[j + 1], *col) for j in range(3) for i in range(3) if xs[i + 1] > xs[i] and ys[j] > ys[j + 1]]
            e = self._geo(g, (key, W, H), 'img', make); g['tx'][key].use(0); g['img']['op'].value = float(op); e[1].render(moderngl.TRIANGLES, vertices=e[2])
        def words(key, tx, m):
            ln = self._line(key, tx); s = L[key]; M = s['material']; pr = g['sdf']; v = ln.visible(m)
            if not v: return
            def make():
                q = ln.q; tw, th = g['tx'][key].size; a = np.empty((len(q), 12), np.float32); a[:, 0] = q[:, 0] * ax; a[:, 1] = q[:, 1] * ay; a[:, 2] = (q[:, 0] + q[:, 2]) * ax; a[:, 3] = (q[:, 1] - q[:, 3]) * ay
                a[:, 4] = q[:, 4] / tw; a[:, 5] = q[:, 5] / th; a[:, 6] = (q[:, 4] + q[:, 6]) / tw; a[:, 7] = (q[:, 5] + q[:, 7]) / th; a[:, 8:] = s['colour']
                return a
            e = self._geo(g, (key, tx, self.player, W, H), 'sdf', make)
            if g.get('mat') != key:
                g['mat'] = key; pr['face'].value = tuple(M['_FaceColor']); pr['oc'].value = tuple(M['_OutlineColor']); pr['uc'].value = tuple(M['_UnderlayColor']); pr['ts'].value = g['tx'][key].size
                pr['m0'].value = (M['_GradientScale'] * (M['_Sharpness'] + 1), M['_WeightNormal'] / 4.0 + M['_FaceDilate'] * M['_ScaleRatioA'] * 0.5, M['_OutlineWidth'] * M['_ScaleRatioA'], M['_OutlineSoftness'] * M['_ScaleRatioA'])
                pr['m1'].value = (M['_UnderlayDilate'] * M['_ScaleRatioC'], M['_UnderlaySoftness'] * M['_ScaleRatioC'], 0.0, 0.0)
            g['tx'][key].use(0); e[1].render(moderngl.TRIANGLES, vertices=v * 6)
        if self.opacity > 0: picture('window', self.box, self.opacity)
        if arrow: picture('page', self.page)
        if name: picture('plate', self.plate); words('name', name, 10 ** 6)
        if text: words('text', text, n)
