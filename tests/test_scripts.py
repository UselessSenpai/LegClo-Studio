"""The drawing code with the scripts of all scenes (Data/Phone_Text) and placeholder graphics, at every moment something changes: no picture may stop with an error.
Call: python test_scripts.py [every n-th script, default 1] [pictures per second] [text for the invented lengths of the voices]"""
import collections
import os
import sys
import traceback
from concurrent.futures import ProcessPoolExecutor

import common
import placeholders as P

s = P.s
KNOWN = ()      # texts of deliberate stops that are known and wanted


def check(name, fps):
    bad = {}; n = 0
    try: sc, _ = P.scene(name)
    except Exception as ex: return name, 0, {"scene cannot be built: %s: %s" % (type(ex).__name__, ex): 0.0}
    at = set()
    for e in sc.ev:
        d = e.get("dur"); ends = [e["t"], e["t"] + len(e.get("track") or ()) / 60.] + ([e["t"] + float(d)] if isinstance(d, (int, float)) else [])
        for t in ends: at |= {int(t * fps) + j for j in (-1, 0, 1, 2)}
        if e["k"] in ("shake", "czoom", "cmove", "cjump"): at |= {int(e["t"] * fps) + j for j in range(3, 30, 9)}
    for f in sorted(at):
        t = f / fps
        if not 0 <= t < sc.total: continue
        n += 1
        try:
            if s.Scene.frame8(sc, t) is None: s.Scene.frame(sc, t)      # the slow way has to manage it then, or name the evidence that is missing
        except Exception as ex:
            q = traceback.extract_tb(ex.__traceback__)[-1]; m = "%s: %s (%s:%d)" % (type(ex).__name__, str(ex)[:150], os.path.basename(q.filename), q.lineno)
            if not any(k in m for k in KNOWN): bad.setdefault(m, t)
    return name, n, bad


def main(step=1, fps=60, voices="a"):
    names = common.names()[::step]; bad = collections.OrderedDict(); pictures = 0
    with ProcessPoolExecutor(os.cpu_count() or 1, initializer=P.install, initargs=(True, voices)) as x:
        for name, n, b in x.map(check, names, [fps] * len(names), chunksize=8): pictures += n; bad.update({name: b} if b else {})
    print("  %d scripts, %d pictures" % (len(names), pictures)); [print("  %s: %s" % (n, b)) for n, b in list(bad.items())[:20]]; assert not bad, "%d scenes stop" % len(bad); assert pictures > 100 * len(names)


if __name__ == "__main__": main(*(f(a) for f, a in zip((int, int, str), sys.argv[1:])))
