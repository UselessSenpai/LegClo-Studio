"""Pictures that are not drawn again because nothing in them changes (Scene._ruhe_key): they have to look exactly like newly drawn ones, and still pictures and films must really be recognised, also after a character has left. Drawing by the processor, invented figure and film."""
import os
import threading
import time

import common
import numpy as np

W, H = 1280, 720


def main():
    RS = common.core(); s = common.engine(); import cv2; import raster_gl as G; assert G.use_processor() and RS
    s.set_size(W, H); s.P["SPR_FPS"] = 60; rnd = np.random.RandomState(0); film = common.WORK / "film_repeat.mp4"; S = s.Scene
    if not film.exists():
        w = cv2.VideoWriter(str(film), cv2.VideoWriter_fourcc(*"mp4v"), 30, (640, 360)); b = cv2.GaussianBlur(rnd.randint(0, 255, (400, 800, 3), np.uint8), (0, 0), 5); [w.write(np.ascontiguousarray(b[i // 3:i // 3 + 360, i:i + 640])) for i in range(120)]; w.release()
    tex = np.full((2048, 2048, 4), 255, np.uint8); fig = dict(dir=common.figure(40, 60, 25), stem="c", names=["idle"] * 60, pat=[], tex_img=tex, tex=""); pics = {}; pic = lambda n: pics.setdefault(n, cv2.resize(rnd.rand(20, 35, 3).astype(np.float32), (W, H)))
    S.char = lambda o, i: fig; S.anim_name = lambda *a: "idle"; S.hidden_slots = S.shown_attachments = lambda *a: []; s.anim_dauern = lambda *a: {"idle": 8.0}; S.bg = lambda o, n: pic(n); S.bg_full = lambda o, n: cv2.resize(pic(n), (int(round(1500 * s.P["BGZ"])), int(round(845 * s.P["BGZ"])))); S.still8 = lambda o, n: (pic(n) * 255).astype(np.uint8); s.movie_timing = lambda n: (30., 100); S.movie_path = lambda o, n: str(film)
    def scene(n): p = common.script(n); sc = S.__new__(S); sc.name = n; sc.bg0 = "ab_997_black"; sc.wahl = None; sc.ev, sc.total = s.compile_script(p, lengths=False); sc.chars = {}; sc.cache = {}; sc.bgc = {}; sc._voraus = {}; sc._stapel_ab = {}; sc.battle = False; sc.kg = None; sc._direct = True; return sc
    comp = G.get_comp(W, H); all_ = {}
    for name in ("cs_asaka_ushio_02", "cs_benkei_taisouhuku_02", "cs_tsukuyomi_link_02"):
        a, b = scene(name), scene(name); times = {int(e["t"] * 60) + j for e in a.ev if e["k"] in ("movie", "movie_stop", "still", "stillout", "hide", "show", "bg", "cover", "czoom", "shake") for j in range(-3, 24)}; times |= {f + j for f in range(300, int(a.total * 60), 900) for j in range(6)}; last = None; n = same = 0; before = -9
        for f in sorted(t for t in times if 0 <= t < a.total * 60 - 1):
            t = f / 60; k = a._ruhe[0] if hasattr(a, "_ruhe") else None
            if f != before + 1: a._ruhe = (None, None); k = None
            before = f; r = S.frame8(a, t); assert r is not None, (name, t, a._gl_nein); n += 1
            if k is not None and a._ruhe[0] == k:      # not drawn again: the last picture has to be the right one
                same += 1; b._ruhe = (None, None); assert S.frame8(b, t) is not None; new = comp.finish(); assert new == last, "%s %.3f s: the picture kept differs from a new one" % (name, t); continue
            last = comp.finish()
        q = [S.state(a, t)["ov"] for t in np.arange(0, a.total, .5)]; films = sum(bool(o) and o[0] != "still" for o in q) / len(q); all_[name] = (n, same, films); print("  %-26s %4d pictures, %4d kept; film %.0f %% of the scene" % (name, n, same, 100 * films))
    assert sum(v[1] for v in all_.values()) > 100, all_
    sc = scene("cs_asaka_ushio_02"); keys = []; st = lambda t: (S.frame8(sc, t), sc._ruhe[0])[1]      # a film after characters have left: every second picture is kept
    for i in range(20): keys.append(st(110 + i / 60))
    assert None not in keys and 9 <= sum(x == y for x, y in zip(keys, keys[1:])) <= 11, keys

    # a film that starts anew: the drawing thread never winds the file back, also when pictures are skipped just then, and shows the right pictures
    sc = scene("cs_asaka_ushio_02"); mv = next(e for e in sc.ev if e["k"] == "movie" and e.get("loop", 1)); ref = scene("cs_asaka_ushio_02"); right = [ref._mv_job(ref._mv_meta(mv), i).copy() for i in range(100)]; read = S._mv_lesen; back = []; me = threading.get_ident(); sc._film_thread()
    def slow(o, m, i):
        if i < m["pos"]: back.append(threading.get_ident() == me); time.sleep(.09)
        read(o, m, i)
    def play(room):
        """Little memory: only the beginning of the loop is kept, the film thread winds the file back. Enough: after the first round nothing is read any more."""
        nonlocal sc
        os.environ["LEGECLO_LOOPS_MB"] = str(room); sc = scene("cs_asaka_ushio_02"); sc._film_thread(); back.clear(); reads = []; worst = 0.; begin = time.perf_counter(); f = 0; S._mv_lesen = lambda o, m, i: (reads.append(f), slow(o, m, i))
        while f < 730:      # 60 pictures a second, more than three passes of 100 film pictures
            time.sleep(max(0, begin + f / 60 - time.perf_counter())); a = time.perf_counter(); r = sc.movie_frame(mv, mv["t"] + f / 60, u8=True); worst = max(worst, time.perf_counter() - a); assert np.array_equal(r, right[sc._film_nr(mv, mv["t"] + f / 60)]), f
            f += 6 if f in (198, 397, 599) else 1
        return worst, reads
    worst, _ = play(1); print("  film started anew %d times, longest wait %.0f ms" % (len(back), worst * 1000)); assert len(back) >= 3 and not any(back) and worst < .06, (back, worst)
    worst, reads = play(2000); late = [x for x in reads if x > 420]; print("  whole loop in the memory: started anew %d times, longest wait %.0f ms, %d pictures read after the second round" % (len(back), worst * 1000, len(late))); assert not any(back) and worst < .06 and not late, (back, worst, late)
    del os.environ["LEGECLO_LOOPS_MB"]
    # the first film and every change to another one (its file answers slowly at first): prepared by the film thread too
    def cold(o, m, i):
        if m["pos"] < 0: time.sleep(.09)
        read(o, m, i)
    S._mv_lesen = cold; sc = scene("cs_asaka_ushio_02"); sc.gpu_vorwaermen(); time.sleep(.3); films = [e for e in sc.ev if e["k"] == "movie"]; waits = []
    for e in films:
        for f in range(12): a = time.perf_counter(); r = sc.movie_frame(e, e["t"] + f / 60, u8=True); d = time.perf_counter() - a; waits += [d] if f == 0 else []; assert np.array_equal(r, right[sc._film_nr(e, e["t"] + f / 60)]); time.sleep(max(0, 1 / 60 - d))
        time.sleep(.3)
    kept = sum(len(m["head"]) for k, m in sc.bgc.items() if str(k).startswith("mv:")); print("  first picture of %d films after %s ms, %d pictures kept" % (len(films), "/".join("%.0f" % (x * 1000) for x in waits), kept)); assert len(films) >= 3 and max(waits) < .04 and kept <= 13 + s.FILM_HEAD, (waits, kept)      # the 12 pictures seen of the film that is running (its whole loop stays), and nothing of the ones before
    # jumping about while the film thread reads
    S._mv_lesen = read; rs = np.random.RandomState(3); n = 0
    for _ in range(12):
        sc = scene("cs_asaka_ushio_02"); sc.gpu_vorwaermen()
        for _ in range(25):
            e = films[rs.randint(len(films))]; f = rs.randint(0, 260)
            for k in range(rs.randint(1, 5)):
                nr = sc._film_nr(e, e["t"] + (f + k) / 60); u8 = bool(rs.randint(8)); r = sc.movie_frame(e, e["t"] + (f + k) / 60, u8=u8); n += 1
                assert np.array_equal(r, right[nr]) if u8 else abs(r[::40, ::40] * 255 - right[nr][::40, ::40, :3]).max() <= 2, (e["name"], f + k, u8)
    print("  %d pictures right while jumping" % n)

if __name__ == "__main__": main(); os._exit(0)
