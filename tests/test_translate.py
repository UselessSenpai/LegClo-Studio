"""LegeClo Translate: a finished scene of another translator (import) counts as finished and shows its text. Invented texts in a script of Data/Phone_Text."""
import shutil
import time

import common
import translate_store as ts


def scene():
    """(bytes of a script with invented Japanese texts, its lines)"""
    from adv_text_english import text_von_buendel
    for p in sorted(common.SCRIPTS.glob("*.evsc.bytes")):
        b = text_von_buendel(p)[3]; l = ts.lines_of(b)
        if len(l) >= 6: b = ts.with_texts(b, {(x["rec"], x["arg"]): "テスト%d" % i for i, x in enumerate(l)}); return b, ts.lines_of(b)
    raise AssertionError("no script to test with")


def stores():
    d = common.WORK / "translate"; shutil.rmtree(d, ignore_errors=True); r = []
    for u in "AB": r.append(ts.Store(d / u / "save.json", d / u / "Output", d / "none", print, u))
    return d, r[0], r[1]


def test_import_counts_as_finished():
    jp, lines = scene(); d, a, b = stores(); name = "sc_test_1"; take = lambda f, ask: a.import_scenes(*ts.Store.read_export([f])[:2], lambda n: jp, lambda n: name, ask)
    assert a.finished_elsewhere(name, lines) is None and a.line(name, lines[0])[2] == ""
    for i, l in enumerate(lines): b.set_line(name, l, "Text %d" % i, True)
    assert b.finish(name, jp, lines)[0] and b.imported(name) is None and b.finished_elsewhere(name, lines) is None      # the own scene is not "imported"
    b.save(); b.export(d / "b.zip"); assert take(d / "b.zip", None)["new"] == 1
    x = a.finished_elsewhere(name, lines); assert x and x["by"] == "B"
    assert a.line(name, lines[2]) == ("Text 2", False, "imported") and a.progress(name, lines) == (0, len(lines)) and not a.d["scenes"]
    # a changed version of B replaces it
    b.set_line(name, lines[2], "Better 2", True); b.finish(name, jp, lines); b.export(d / "b2.zip"); assert take(d / "b2.zip", lambda *_: True)["replaced"] == 1 and a.line(name, lines[2])[0] == "Better 2"
    # A ticks an unchanged line: the text stays B's, checked by A; a changed one becomes A's
    a.set_line(name, lines[0], "Text 0", True); a.set_line(name, lines[1], "Mine", True); e = a.d["scenes"][name]
    assert (e[lines[0]["key"]]["by"], e[lines[0]["key"]]["checked"], e[lines[1]["key"]]["by"]) == ("B", "A", "A")
    assert a.finish(name, jp, lines)[0] is None and a.target(name).is_file() and a.finished_elsewhere(name, lines)      # begun, but the imported scene is still there
    # all lines are A's own save now and A replaces the file: an own scene
    for l in lines[2:]: a.set_line(name, l, a.line(name, l)[0], True)
    a.ask = lambda *_: True; assert a.finish(name, jp, lines)[0] and a.finished_elsewhere(name, lines) is None and a.progress(name, lines)[0] == len(lines)


def test_files_that_do_not_belong():
    jp, lines = scene(); d, a, _ = stores(); en = ts.with_texts(jp, {(l["rec"], l["arg"]): "x %s" % l["key"] for l in lines}); ts.write(a.target("sc_test_2"), en)
    assert a.finished_elsewhere("sc_test_2", lines)["by"] == ""      # copied by hand
    assert a.finished_elsewhere("sc_test_2", lines[:-1]) is None      # another script
    a.target("sc_test_2").unlink(); time.sleep(0.6); assert a.finished_elsewhere("sc_test_2", lines) is None
    ts.write(a.target("sc_test_2"), b"broken"); time.sleep(0.6); assert a.imported("sc_test_2") is None


def test_what_is_japanese():
    for t in ("Hm～", "“Really？”", "Go！ ♪☆", "Tilde ～ and 「brackets」", ""): assert not ts.japanese(t), t
    for t in ("テスト", "OKです", "！？", "……。", "A君", "々"): assert ts.japanese(t), t


def test_watch_says_why():
    jp, lines = scene(); d, a, _ = stores(); name = "sc_test_4"; ap = d / "Approved"; ap.mkdir(parents=True); log = []; get = lambda o=jp: ts.finished_scene(name, o, a.output, ap, log.append)
    assert get() is None and not log      # nobody has translated it
    for l in lines: a.set_line(name, l, "Hm～ %s" % l["key"], True)
    a.save(); shutil.copy(a.path, ap / "a.json"); assert get() and not log
    other = ts.with_texts(jp, {(lines[0]["rec"], lines[0]["arg"]): "ほか"}); assert get(other) is None and "%d of %d" % (len(lines) - 1, len(lines)) in log.pop()
    ts.write(a.target(name), b"broken"); assert get() and "not used" in log.pop() and not log      # the approved one instead


def test_window_and_mark():
    from PySide6.QtCore import QObject, QSettings, Signal
    from PySide6.QtWidgets import QApplication, QWidget
    import types
    app = QApplication.instance() or QApplication([]); import translate_pictures, translate_qt as tq      # noqa: E401
    class Pics(translate_pictures.Pictures):      # no pictures: they need the game folder
        def __init__(self, *a): super(keep[0], self).__init__()
        def open(self, *a): pass
        def want(self, *a, **k): return 0
        def close(self, *a): pass
    class Voice(QObject):      # no sound: the libraries for it are not on every computer
        failed = Signal(str); note = Signal(str)
        def __init__(self, resource, parent=None): super().__init__(parent)
        def toggle(self): pass
        def play(self): pass
        def close(self): pass
        def set_parts(self, p): pass
    class Bar(QWidget):
        def __init__(self, voice, cfg): super().__init__()
        def has_voice(self, x): pass
    keep = translate_pictures.Pictures, tq.script, tq.Voice, tq.VoiceBar; tq.Voice = Voice; tq.VoiceBar = Bar; jp, lines = scene(); d, a, b = stores(); name = "sc_test_3"; translate_pictures.Pictures = Pics; tq.script = lambda r, n: jp
    try:
        ts.write(a.target(name), ts.with_texts(jp, {(l["rec"], l["arg"]): "Done %s" % l["key"] for l in lines})); a._version(name, a.target(name).read_bytes(), "B", ts.stamp(), own=False)
        page = types.SimpleNamespace(st=a, _lines={}, scene_file=lambda n: n, opt_res=lambda: "", _log=print); mark = lambda *n: tq_mark(page, list(n)); tq_mark = next(c for c in vars(tq).values() if isinstance(c, type) and "scene_mark" in vars(c)).scene_mark
        assert mark(name) == (len(lines), len(lines), True) and mark(name, "sc_other") == (len(lines), 2 * len(lines), False) and mark("sc_other") is None
        cfg = QSettings(str(d / "cfg.ini"), QSettings.IniFormat); cfg.setValue("auto_voice", "false")
        w = tq.SceneWindow([name], 0, a, cfg, d, d, "Player", print); assert "B" in w.state.text() and w.bar.value() == w.bar.maximum() and w.edit.toPlainText() == "Done %s" % lines[0]["key"]
        for _ in lines: w.move_line(1)
        w.keep(); assert not a.d["scenes"]      # only looking changes nothing
        w.show_line(0); w.save_line(); e = a.d["scenes"][name]; assert len(e) == 1 and e[lines[0]["key"]]["by"] == "B" and mark(name)[2]
        w.close(); app.processEvents()
    finally: translate_pictures.Pictures, tq.script, tq.Voice, tq.VoiceBar = keep


def test_many_scenes_are_quick():
    jp, lines = scene(); d, a, _ = stores()
    for i in range(1500): ts.write(a.target("sc_many_%d" % i), jp)
    a.imported("sc_many_0"); t = time.perf_counter()
    for i in range(1500): a.imported("sc_many_%d" % i)
    first = time.perf_counter() - t; t = time.perf_counter()
    for i in range(1500): a.imported("sc_many_%d" % i)
    again = time.perf_counter() - t; print("1500 scenes: first %.2f s, again %.3f s" % (first, again)); assert again < 0.25
    shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"): f(); print("ok", n)
