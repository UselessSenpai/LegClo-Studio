"""The engine with placeholder graphics: the real drawing code runs, but every file of the game is replaced by an empty picture or an empty pose."""
import zlib

import common
import numpy as np

s = common.engine()
import komageki as K      # noqa: E402

W, H = 1280, 720


class Canvas:
    """Takes every drawing order and draws nothing."""
    soft = False; W, H = W, H
    def __getattr__(self, n): return lambda *a, **k: None
    def read_f(self): return np.zeros((H, W, 3), np.float32)
    def finish(self, *a, **k): return bytes(W * H * 3)


class Nothing:
    def __init__(self, *a): pass
    def draw(self, *a): pass
    def todo(self, *a): return []
    def on_float(self, picture, todo): return picture


def install(canvas=True, voices=""):
    """voices: any text -> every voice line gets an invented length (0.4 to 9.4 s) that depends on it; empty = lengths from the text only."""
    s.set_size(W, H); s.P["SPR_FPS"] = 60; s._res = lambda: common.SCRIPTS.parent; zero = np.zeros((H, W, 3), np.float32); byte = np.zeros((H, W, 3), np.uint8); tex = np.zeros((1, 1, 4), np.uint8); names = ["a%d" % i for i in range(60)]
    pose = dict(draw=[], bones=dict(center_adv=[0., 0.], root=[0., 0.], center=[0., 0.], center_face=[0., 0.]), pw=1, ph=1); s._gl_ok[0] = True
    if voices: s._NoLen.get = lambda self, v, default=None: .4 + zlib.crc32((voices + str(v)).encode()) % 90001 / 10000.
    if canvas: c = Canvas(); s.raster_gl.get_comp = lambda *a: c
    S = s.Scene; new = dict(char=lambda o, i: dict(dir="", stem="x", names=names, pat=[], tex_img=tex, tex=""), anim_name=lambda *a: "a", hidden_slots=lambda *a: [], shown_attachments=lambda *a: [], _pose_at=lambda *a: pose, _umlauf=lambda *a: 0, bg=lambda o, n: zero, bg_full=lambda o, n: zero,
        still8=lambda o, n: byte, still=lambda o, n: zero, movie_frame=lambda *a, **k: byte if k.get("u8") else zero, _film_da=lambda *a: True, _bg_off8=lambda *a: byte, _bg_off=lambda *a: zero, _wide_bg=lambda *a: zero, _wide_ok=lambda *a: True, effect=lambda *a: (dict(tex=tex), pose), bg_trans=lambda *a: zero,
        _prefab_layers=lambda *a, **k: iter([("base", byte, "x")]), card_frame=lambda *a: np.zeros((H, W, 4), np.float32), menue_bild=lambda *a: np.zeros((H, W, 4), np.float32))
    for k, f in new.items(): setattr(S, k, f)
    dots = S._stage_dots; s.stage_particles = Nothing; s.anim_dauern = lambda *a: {"a": 2.0}; s.eff_dur = lambda n: 1.0; s.effekt_pruefen = lambda *a: None; s.event_prefab = lambda n: type("P", (), dict(layers=[]))(); s.movie_timing = lambda n: (30., 100); s.prefab_effekt = Nothing; s.anim_names = lambda *a: names; s._UI_GL[0] = False; S._stage_dots = dots
    k = K.Komageki; k.vorpruefung = lambda o: None; k._ppu = lambda o, h: h / 10.; k._map_draw = lambda o: Nothing(); k._weather = lambda *a: None; k._sd = lambda *a: dict(names=names, stem="x", mix=.2, scale=.01, tex=tex, dir=""); k._fxr = lambda *a: dict(scale=.01, tex=tex, stem="f"); k._fxan = lambda *a: ("a", 1.0); k._draw_particles = lambda *a: None; k._anim_len = lambda *a: 1.0; k._pose = lambda *a: pose; k._flip = lambda o, d: d


def scene(name):
    p = common.script(name); sc = s.Scene.__new__(s.Scene); sc.name = name; sc.bg0 = "ab_997_black"; sc.wahl = None; sc.ev, sc.total = s.compile_script(p, lengths=False); sc.chars = {}; sc.cache = {}; sc.bgc = {}; sc._voraus = {}; sc._stapel_ab = {}; sc.battle = False; sc._kam_ok = True; sc._kam_probe = [1.] * 4
    kg = [e for e in sc.ev if e["k"] == "kg"]; sc.kg = K.Komageki(s, name, kg) if kg else None; return sc, p
