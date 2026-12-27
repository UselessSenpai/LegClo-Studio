"""Pose program: the binary answer equals the JSON answer, packed poses equal the ones packed part by part, and a crashed or hanging program is replaced."""
import os
import time

import common
import numpy as np

s = common.engine()
import event_prefab as EP      # noqa: E402
import raster_gl as G      # noqa: E402


def plain(d): return {k: (v if k != "draw" else [{q: (np.asarray(w, float).tolist() if q in ("verts", "uvs", "tris") else w) for q, w in e.items()} for e in v]) for k, v in d.items() if k[0] != "_"}
def ask(i, env=None): return s.pose_daten([common.figure(40, 60, 25), "c", "idle", ",".join("%.5f" % ((i * 16 + j) / 60) for j in range(16))], env)


def test_same_as_json():
    for env in ({}, dict(STORY_HIDE="s1,s5*"), dict(STORY_SHOW="s2=m2,s3=nothing"), dict(STORY_PREV="idle|1|0.3|0.2|1")):
        a = ask(3, env); os.environ["LEGECLO_POSE_BINARY"] = "0"
        try: b = ask(3, env)
        finally: del os.environ["LEGECLO_POSE_BINARY"]
        for x, y in zip(a, b): assert plain(x) == plain(y); assert G.pack(x) == G.pack(y)


def test_changed_poses_are_packed_anew():
    for flip, rot in (((False, False), 0.), ((True, False), 0.), ((False, True), .3)):
        for x in ask(1)[:3]: d = EP.EventPrefab.slots(dict(pma=False, again=True, flip=flip, rot=rot), x); assert G.pack(d) == G.pack({k: v for k, v in d.items() if k != "_v"})


def test_names():
    import subprocess
    d = common.figure(40, 60, 25); s._anims.cache_clear(); assert s._anims(d, "c") == subprocess.run([s.NODE, s.SPINE, "anims", d, "c"], capture_output=True, text=True).stdout.split() == ["idle:8.000000"]; assert s._anims(d + "_gone", "c") == []


def test_crash_and_hang():
    good = [plain(x) for x in ask(0)]; s._PS[0].kill(); assert [plain(x) for x in ask(0)] == good
    ask(0); s._PS_SINCE[0] = time.monotonic() - s.PS_LIMIT - 1; p = s._PS[0]      # as if a request had not been answered for a long time
    for _ in range(50):
        if p.poll() is not None: break
        time.sleep(.1)
    assert p.poll() is not None, "the hanging program was not ended"; s._PS_SINCE[0] = None; assert [plain(x) for x in ask(0)] == good


def test_errors_are_named():
    for a, t in (([common.figure(40, 60, 25), "c", "gone", "0"], "no anim gone"),):
        try: s.pose_daten(a)
        except RuntimeError as ex: assert t in str(ex)
        else: raise AssertionError("no error")
