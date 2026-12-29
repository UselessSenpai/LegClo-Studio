"""Playback without a window: advance calculation of poses and effects, memory limit, helper threads, picture size and detail of the figures, log of the hangs."""
import gc
import random
import threading
import time
import weakref

import common
import numpy as np

s = common.engine()


def scene(events=(), cycle=0):
    sc = s.Scene.__new__(s.Scene); sc.ev = list(events); sc.total = 60; sc.bg0 = "ab_997_black"; sc.kg = None; sc.name = "x"; sc.chars = {}; sc.cache = {}; sc.bgc = {}; sc._voraus = {}; sc._stapel_ab = {}; sc._vorausladen = True; sc._umlauf = lambda c, a: cycle; sc._versatz = lambda *a: dict(om=False); return sc


class Poses:
    """Stands for the pose program: counts the requests and which thread they come from."""
    def __enter__(self):
        self.old = s.pose_daten, s.P["SPR_FPS"]; self.calls = []; s.P["SPR_FPS"] = 60
        def ask(a, env=None): t = [float(x) for x in a[3].split(",")]; self.calls.append(threading.current_thread() is threading.main_thread()); time.sleep(.001); return [dict(draw=[], t=x) for x in t]
        s.pose_daten = ask; return self
    def __exit__(self, *a): s.pose_daten, s.P["SPR_FPS"] = self.old


def done(sc): [v.join() for v in list(sc._voraus.values())]


def test_effect_ahead():
    """An effect of 0.5 s needs 3 batches, whether it repeats or not; the drawing never calculates itself."""
    keep = s.effekt_skelett, s.eff_dur, s.effekt_typ; s.effekt_skelett = lambda n: n; s.eff_dur = lambda n: .5; s.effekt_typ = lambda n: dict(kind=0, back=0, mahou=False)
    try:
        for loop in (0, 1):
            with Poses() as p:
                sc = scene([dict(k="effect", t=0.0, args=[0, "eff", "x", 3], loop=loop)]); sc.chars[("eff", "eff")] = dict(dir="d", stem="s", an="a"); [sc.vorausschauen(k * .1) for k in range(6)]; done(sc)
                for i in range(600):
                    t = i / 60; sc.vorausschauen(t + .5); tt = t % .5 if loop else t
                    if tt < .5: assert abs(sc.effect("eff", tt)[1]["t"] - int(tt * 60 + 1e-6) / 60) < 1e-4
                done(sc); assert len(p.calls) <= 4 and not any(p.calls) and not sc._voraus, p.calls
    finally: s.effekt_skelett, s.eff_dur, s.effekt_typ = keep


def test_long_movements():
    """8, 12 and 20 s long movements of 3 figures for 90 s: only the first batches are calculated while drawing."""
    now = [0.0]; clock, start = s.time.perf_counter, s._Voraus.start
    def at_once(v): t = threading.Thread(target=v.job); t.start(); t.join(); v.fertig.set()
    s.time.perf_counter = lambda: now[0]; s._Voraus.start = at_once
    try:
        for sec in (8, 12, 20):
            with Poses() as p:
                p_ = s.pose_daten; s.pose_daten = lambda a, env=None: p.calls.append(threading.current_thread() is threading.main_thread()) or [dict(draw=[]) for _ in a[3].split(",")]; sc = scene(cycle=sec * 60); now[0] = 0.0
                for f in range(90 * 60):
                    now[0] = f / 60
                    for i in range(3): sc._pose_at(dict(dir="d", stem="s"), i, "an", 0, f / 60 + 1e-5, [], [])
                    if f % 120 == 119: sc.trim_poses()
                s.pose_daten = p_; assert sum(p.calls) == 3, (sec, sum(p.calls), len(p.calls))
    finally: s.time.perf_counter = clock; s._Voraus.start = start


def test_waiting_threads_sleep():
    """Python for Windows cuts the switch interval to whole milliseconds: below 1 ms every waiting thread keeps the processor busy, and on one core the picture stood still for seconds."""
    import os, sys
    old = sys.getswitchinterval()
    try: s.switch_after(.0005); assert sys.getswitchinterval() >= (.00099 if os.name == "nt" else .0004)
    finally: sys.setswitchinterval(old)


def test_clock_and_sound():
    """The clock starts only when the sound has been opened, makes up small differences without a jump and never runs backwards; large ones it jumps."""
    from types import SimpleNamespace as N
    import realtime_player as RP
    c = RP.Clock(); order = []; o = N(seek=N(setRange=lambda *a: 0), t_all=N(setText=lambda *a: 0), clock=c, player=N(play=lambda: (time.sleep(.08), order.append(c.p0)))); RP.RealtimeDialog._ready(o, 10.); assert order == [None] and c.now() < .02
    for off in (-.1, .1):
        c.set(1., True); a = time.perf_counter(); last = c.now(); most = 0; end = a + 1.4; n = 0
        while time.perf_counter() < end:
            t = time.perf_counter() - a; n += 1
            if n % 20 == 0: c.follow(1. + t + off)
            x = c.now(); assert x >= last - 1e-6; most = max(most, x - last - .004); last = x; time.sleep(.002)
        assert abs(c.now() - (1. + time.perf_counter() - a + off)) < .02, (off, c.now()); assert most < .05
    c.set(1., True); c.follow(3.); assert abs(c.now() - 3.) < .01; c.set(2., False); c.follow(5.); assert c.now() == 2.


def test_many_jobs_at_once():
    with Poses():
        for n in range(200):
            sc = scene(); b = threading.Thread(target=lambda: sc._im_voraus((1, "an", 0, 0), sc._pose_stapel, dict(dir="d", stem="s"), 1, "an", 0, 0, [], [])); b.start(); time.sleep(random.random() * .001)
            assert sc._pose_at(dict(dir="d", stem="s"), 1, "an", 0, 0.0, [], [])["t"] == 0; b.join()


def test_scene_is_freed():
    n = threading.active_count(); r = []
    for _ in range(5): sc = scene(); sc.vorausschauen_hinten(0); r.append(weakref.ref(sc))
    del sc; time.sleep(.3); gc.collect(); time.sleep(.3); assert not any(x() for x in r) and threading.active_count() <= n + 3      # + 3: the permanent helpers


def test_camera_trials_before_the_scene():
    """The slow comparison of the zoom is never left for the playback."""
    ev = [dict(k="czoom", t=float(i * 5), track=[(0.0, 0.0, 1 + z * (j + 1) / 30) for j in range(30)]) for i, z in enumerate((.01, .02, .4, .1, .7))]; sc = scene(ev); probe = [sc.camera(t)[0] for t in sc._kam_zeiten()]
    for f in range(60 * 30):
        z = sc.camera(f / 60)[0]; assert abs(z - 1) < 1e-6 or len(probe) >= 4 or any(abs(z - q) <= .05 for q in probe), (f / 60, z, probe)


def test_detail_and_size():
    import live_size as L
    rnd = random.Random(2)
    def run(cost, sec=120):
        d = L.Detail(60); late = turns = full = 0
        for i in range(sec * 60): n = d.samples; t = cost(i / 60) * (1 if n == 2 else L.SIMPLE) * rnd.uniform(.93, 1.07); late += t > 16.7; turns += d.add(t) != n; full += n == 2
        return late, turns, full / (sec * 60)
    assert run(lambda t: 5) == (0, 0, 1.0); a = run(lambda t: 28); assert a[0] <= 25 and a[1] == 1 and a[2] < .01, a; a = run(lambda t: 9 if t % 20 < 16 else 21); assert a[0] < 40 and a[1] < 16 and a[2] > .4, a
    assert L.sizes("1920x1080") == [(1920, 1080), (1600, 900), (1280, 720)]; l = L.LiveSize("broken{"); assert l.size("1920x1080") == (1920, 1080) and l.size("1920x1080", "900") == (1600, 900); l.check("a", 80.); assert l.size("1920x1080") == (1280, 720); l.check("b", 5.); assert l.size("1920x1080") == (1920, 1080)
    slow = L.result([(0, 25., 0)] * 900, "processor", 60., (1920, 1080), 1.0); assert l.learn("1920x1080", slow) and l.size("1920x1080") == (1600, 900); assert L.result([(0, 16.6, 2.)] * 900, "direct", 60., (1920, 1080))["slow"] == 0      # waiting for the screen does not count


def test_hang_log():
    import perf_log as P
    st = P.Stats("scene", 1920, 1080, 60., {}, "copy", ""); w = st.watchdog(); w.MAX = 5
    for i, ms in enumerate((40, 45, 35, 60, 1, 50, 38, 150, 41)): w.begin(float(i)); time.sleep(ms / 1000); w.end(); time.sleep(.02)
    st.stop(); t = w.lines(); assert len(t) == 5 and any(x.startswith("7.00 s, 15") for x in t) and "shorter hangs left out" in st.text(), t


def test_character_appears_at_a_rounded_time():
    """sc_main3_3 stopped at 11.95 s: the script says 11.950000000000001."""
    import komageki as K
    k = K.Komageki.__new__(K.Komageki); u = dict(chara=1, cell=(0., 0.), t_in=11.950000000000001, dir=0, anim=[(11.950000000000001, 0, 1)], mv=[], t_out=None, team=0, n_in=1, n_out=1); k.units = {1: u}; k.fx = []; k.cam = []; k.start = 0.0; k.sr = s; k.size = (25, 25); drawn = []
    k._ppu = lambda H: 100.; k._cam_at = lambda t: (0., 0.); k._map_draw = lambda: type("M", (), dict(draw=lambda *a: None))(); k._rect = lambda *a: None; k._weather = lambda *a: None; k._sd = lambda c: dict(names=["a"], stem="x", mix=.2, scale=.01, tex=None); k._pose = lambda *a: dict(draw=[]); k._anim_len = lambda *a: 1.
    K.Komageki.draw(k, type("C", (), dict(W=1280, H=720, sprite=lambda *a: drawn.append(1)))(), 11.95); assert drawn


def test_particles_start_at_once():
    """The start of a particle system (hundreds of steps) is calculated once and gives the same state again."""
    import particles_unity as PU
    y = PU.System.__new__(PU.System); c = lambda lo, hi: (lambda x, r: lo + (hi - lo) * r); y.__dict__.update(name="t", idx=0, world=False, R=np.eye(3), T=np.zeros(3), S=np.ones(3), length=5., prewarm=True, loop0=True, maxn=5000, life=c(4., 4.), speed=c(.5, 1.5), size3=False, rot3=False, grav=c(0., 0.), maxlife=4., sz=[c(.1, .3)], ro=[c(0., 6.)], col0=lambda x, r: np.ones((len(x), 4)), colm=None, rate=50., bursts=[], shape=5, M1=np.eye(3), T1=np.zeros(3), vel=None, velrand=False, orb=0., orby=0., szm=None, rom=None, noise=None, clamp=None, rows=1)
    y.at(1 / 60, 5); y.at(0., 5); a = {k: v.copy() for k, v in y.a.items()}; n = [0]; step = y.step; y.step = lambda: (n.__setitem__(0, n[0] + 1), step()); y.at(1., 5); y.at(0., 5); assert n[0] < 80 and all((a[k] == y.a[k]).all() for k in a)


def test_in_step_with_the_screen():
    """The clock against screens with nearly 60 Hz, 200 s each: hardly a picture twice or left out. The way before is counted too. A screen with 144 Hz and irregular pictures are left to the clock."""
    import realtime_player as RP
    rnd = random.Random(1)
    def watch(hz, led):
        c = RP.Cadence(60); t = 0.3; last = -1; twice = out = 0; far = 0.0
        while t < 200:
            fi = c.due(t + rnd.uniform(-.0008, .0008), last, 10 ** 6) if led else int((t + rnd.uniform(-.0008, .0008)) * 60 + 1e-6)
            if t > 1: twice += fi == last; out += max(0, fi - last - 1); far = max(far, abs((fi + .5) / 60 - t))
            last = fi; t += 1 / hz; c.shown(t + rnd.uniform(-.001, .001))
        return twice, out, c.led / max(1, c.all), far
    for hz in (59.94, 59.95, 60.0, 60.002, 59.997, 60.05):
        a, b = watch(hz, False), watch(hz, True); print("  %.3f Hz: before %d twice, %d left out; now %d and %d, at most %.0f ms from the clock" % (hz, a[0], a[1], b[0], b[1], b[3] * 1000)); assert b[0] + b[1] <= 200 * abs(hz - 60) + 2 and b[2] > .97 and b[3] < .045
    assert watch(144, True)[2] == 0 and watch(30, True)[2] == 0
    c = RP.Cadence(60); [c.shown(i / 60) for i in range(30)]; assert c.due(1.0, 59, 60) == 60 and c.due(1.0, 60, 60) == 60 and c.due(1.0, 61, 999) == 61 and c.due(30.0, 61, 9999) == 1800 and c.due(0.5, 61, 9999) == 30      # menu, pause, jumps


def test_whole_loop_stays():
    """How much of a looping film stays in the memory, and that nothing is left of it after the scene."""
    import os
    old = os.environ.pop("LEGECLO_LOOPS_MB", None)
    try:
        os.environ["LEGECLO_LOOPS_MB"] = "200"; assert s._film_keep(3 << 20, 60) == 60 and s._film_keep(8 << 20, 60) == s.FILM_HEAD and s._film_keep(1000, 5000) == s.FILM_HEAD
        os.environ.pop("LEGECLO_LOOPS_MB"); import hardware; assert hardware.free_mb() > 0
    finally: os.environ.pop("LEGECLO_LOOPS_MB", None); old and os.environ.update(LEGECLO_LOOPS_MB=old)
    class Cap: gone = False; release = lambda o: setattr(o, "gone", True)
    sc = scene(); sc.bgc = {}; m = dict(head={0: 1}, raw=1, last=1, last8=1, c8=(0, 1), pf=None, cap=Cap()); sc._mv_now = m; sc.bgc["mv:x"] = m; sc._film_thread(); sc.vorausschauen_ende(); assert m["cap"].gone and not m["head"] and m["raw"] is None and sc._mv_now is None and sc._mvex is None
