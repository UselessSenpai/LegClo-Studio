#!/usr/bin/env python3
"""Watch: size in which the pictures of the real-time playback are calculated. Weak computers get a smaller picture, scaled up in the window, instead of a stuttering one. Saved videos always have their full size.
Steps: the size of the settings (1920x1080), then the same shape with 900 and 720 rows. Nothing below 1280x720: the layout of the game (background, story_render.set_size) starts there.
Before a smaller picture comes a simpler one (class Detail): the figures are drawn with 1 instead of 4 samples per picture point, everything else stays as it is. That takes about half the time, can hardly be seen,
and changes from one picture to the next in the middle of a scene.
Automatic: the first step comes from the drawing check (drawing_check.json), after that every scene played counts, and the next scene uses the result:
  - more than 10 % of the pictures did not fit into the time of one picture -> one step smaller
  - 90 % of the pictures would fit into 70 % of the time in the next larger step too, in 2 scenes in a row (6, if that step was too slow before) -> one step larger
Only the work that depends on the size counts: on the graphics card the card's own time, otherwise the processor's (never the waiting for the screen)."""
__version__ = "0.2.0"
import json

ROWS = (1440, 1080, 900, 720)
MODES = ("auto", "1080", "900", "720")
TOO_SLOW = 0.10; ROOM = 0.70; ENOUGH = 300      # ENOUGH: pictures of a scene that make a result
SIMPLE = 0.5      # time with simple figures compared with full ones (measured 0.44 to 0.51)
BASE = 0.25      # share of the time that does not depend on the size (measured with the drawing core: 1080 rows 29 ms, 720 rows 16 ms)
CHECK_LIMIT = 11.0      # ms: the drawing check runs on a computer that has nothing else to do; poses and sound come on top


def sizes(size):
    """[(W, H)] of all steps, the size of the settings first."""
    W, H = (int(x) for x in str(size).lower().split("x")); out = [(W, H)]
    for h in ROWS:
        w = int(round(W * h / H / 2.0)) * 2
        if h < H and w >= 1280: out.append((w, h))
    return out


def factor(a, b):
    """Time in size b compared with the time in size a."""
    return (BASE + (1 - BASE) * b[0] * b[1] / (1920 * 1080)) / (BASE + (1 - BASE) * a[0] * a[1] / (1920 * 1080))


def first(size, ms):
    """Step for a computer that needs ms for the test picture in 1920x1080 (None = not known: full size)."""
    l = sizes(size)
    if not ms: return 0
    return next((i for i, s in enumerate(l) if ms * SIMPLE * factor((1920, 1080), s) <= CHECK_LIMIT), len(l) - 1)


def result(rows, way, fps, size, simple=0.0):
    """What a scene has shown: dict(size, n, slow = share of the pictures that took too long, p90 in ms), or None. rows = perf_log.Stats.rows (time, processor ms, graphics card ms); simple = share of the pictures with simple figures."""
    rows = list(rows); t = sorted(r[2] for r in rows if r[2] > 0) if way == "direct" else sorted(r[1] for r in rows)
    if len(t) < ENOUGH: return None
    return dict(size=list(size), n=len(t), slow=sum(1 for x in t if x > 1000.0 / fps) / len(t), p90=t[int(len(t) * 0.9)], ms=1000.0 / fps, simple=simple)


class Detail:
    """Samples of the figures while a scene is playing. full -> simple as soon as 2 of the last 8 pictures took longer than LATE of the time there is; back when the pictures have been fast enough for full figures for a while
    (3 s, twice as long after every attempt that failed, at most 48 s)."""
    LATE = 0.90; BACK = 0.62; WAIT = 3.0; START = 15
    def __init__(self, fps, forced=None):
        self.ms = 1000.0 / fps; self.fps = fps; self.forced = forced; self.samples = forced or 2; self.last = []; self.good = 0; self.wait = self.WAIT; self.n = [0, 0]; self.since = 0; self.new = self.START

    def jumped(self):
        """The scene goes on at another place: the first pictures there load and calculate more than usual and say nothing."""
        self.new = self.START

    def add(self, ms):
        """Time of the picture just drawn. Returns the number of samples for the next one."""
        self.n[self.samples - 1] += 1; self.since += 1
        if self.new: self.new -= 1; return self.samples
        if self.forced: return self.samples
        if self.samples == 2:
            self.last = (self.last + [ms > self.LATE * self.ms])[-8:]
            if sum(self.last) >= 2:
                self.wait = min(48.0, self.wait * 2) if self.since < self.fps * 5 else self.WAIT      # it had just come back: that was too early
                self.samples = 1; self.last = []; self.good = 0; self.since = 0
        else:
            self.good = self.good + 1 if ms / SIMPLE <= self.BACK * self.ms else max(0, self.good - 5)      # a single slow picture (a jump, another program) does not start the count anew
            if self.good >= self.wait * self.fps: self.samples = 2; self.good = 0; self.since = 0
        return self.samples

    def share(self):
        """Share of the pictures with simple figures."""
        return self.n[0] / max(1, sum(self.n))


class LiveSize:
    """The step in use. The state is a text (JSON) that the caller keeps; another computer or another way of drawing starts anew."""
    def __init__(self, text=""):
        try: d = json.loads(text or "{}")
        except ValueError: d = {}
        self.d = d if isinstance(d, dict) else {}

    def text(self): return json.dumps(self.d)

    def check(self, computer, ms):
        """At the start: computer = text that names card, driver, processor and way; ms = its time for the test picture."""
        if self.d.get("computer") != computer: self.d = dict(computer=computer, ms=ms)

    def _state(self, size):
        s = self.d.get("size:" + size)
        if not isinstance(s, dict) or not 0 <= int(s.get("step", -1)) < len(sizes(size)): s = self.d["size:" + size] = dict(step=first(size, self.d.get("ms")), good=0, bad=[])
        return s

    def size(self, size, mode="auto"):
        """(W, H) for the next scene; mode = auto or a number of rows (never more than the settings say)."""
        l = sizes(size)
        if mode in MODES[1:]: return next((s for s in l if s[1] <= int(mode)), l[-1])
        return l[self._state(size)["step"]]

    def learn(self, size, r):
        """A scene is over (r = result()). Returns a line for the log if the step changes, otherwise None."""
        if not r: return None
        l = sizes(size); s = self._state(size); i = s["step"]
        if tuple(r["size"]) != l[i]: return None      # played in another size (chosen by hand, or prepared before the last change)
        if r["slow"] > TOO_SLOW:
            s["good"] = 0
            if i + 1 >= len(l): return None
            s["bad"] = sorted(set(s["bad"]) | {i}); s["step"] = i + 1; why = "%.0f %% of the pictures took longer than %.1f ms" % (100 * r["slow"], r["ms"])
        else:
            if i == 0 or r["p90"] * (1.0 if r.get("simple", 0.0) > 0.5 else SIMPLE) * factor(l[i], l[i - 1]) > ROOM * r["ms"]: s["good"] = 0; return None
            s["good"] += 1
            if s["good"] < (6 if i - 1 in s["bad"] else 2): return None
            s["good"] = 0; s["step"] = i - 1; why = "there is room for more (90 %% of the pictures below %.1f ms)" % r["p90"]
        return "Size of the pictures while watching: %dx%d instead of %dx%d from the next scene on: %s" % (*l[s["step"]], *l[i], why)
