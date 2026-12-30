"""LegeClo Translate: a finished scene of another translator (import) counts as finished and shows its text. Invented texts in a script of Data/Phone_Text."""
import shutil
import struct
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


def test_only_looking_changes_nothing():
    """Official English lines with a space at the end: paging through a finished scene took them for changes, opened the scene again and removed it from the output folder. What is really typed counts, as one change."""
    from PySide6.QtCore import QObject, QSettings, Signal
    from PySide6.QtWidgets import QApplication, QWidget
    app = QApplication.instance() or QApplication([]); import translate_pictures, translate_qt as tq      # noqa: E401
    class Pics(translate_pictures.Pictures):
        def __init__(self, *a): super(keep[0], self).__init__()
        def open(self, *a): pass
        def want(self, *a, **k): return 0
        def close(self, *a): pass
    class Voice(QObject):
        failed = Signal(str); note = Signal(str)
        def __init__(self, resource, parent=None): super().__init__(parent)
        def toggle(self): pass
        def play(self): pass
        def close(self): pass
        def set_parts(self, p): pass
    class Bar(QWidget):
        def __init__(self, voice, cfg): super().__init__()
        def has_voice(self, x): pass
    keep = translate_pictures.Pictures, tq.script, tq.Voice, tq.VoiceBar; tq.Voice = Voice; tq.VoiceBar = Bar; translate_pictures.Pictures = Pics
    jp, lines = scene(); en = ts.with_texts(jp, {(l["rec"], l["arg"]): t for l, t in zip(lines, ["First", "Space at the end ", "Row one $nrow two", "Hard\u00a0space", " In front"] + ["Text %d" % i for i in range(len(lines))])}); lines = ts.lines_of(en); d, a, _ = stores(); name = "sc_test_7"; tq.script = lambda r, n: en
    try:
        a.set_line(name, lines[0], "Better", True); assert a.finish(name, en, lines)[0]; was = a.target(name).read_bytes(); log = len(a.d["log"]); cfg = QSettings(str(d / "cfg.ini"), QSettings.IniFormat); cfg.setValue("auto_voice", "false"); w = tq.SceneWindow([name], 0, a, cfg, d, d, "Player", print)
        for _ in lines: w.move_line(1)
        assert a.target(name).read_bytes() == was and len(a.d["scenes"][name]) == 1 and len(a.d["log"]) == log
        w.show_line(1)
        for t in ("Now", "Now something", "Now something else"): w.edit.setPlainText(t); w.keep()
        assert a.line(name, lines[1])[:2] == ("Now something else", False) and len(a.d["log"]) == log + 1 and a.d["log"][-1][2:4] == ["Space at the end ", "Now something else"] and not a.target(name).is_file()      # a real change opens the scene again
        w.save_line(); assert a.target(name).is_file(); w.move_line(1); assert (a.output / "Changelog.txt").read_text(encoding="utf-8").count("Now something else") == 1
        a.save = lambda: (_ for _ in ()).throw(OSError("disk full")); again = []; w.changed.connect(lambda: again.append(1)); w.close(); app.processEvents(); assert again and not w.isVisible()      # the window closes although the save file cannot be written
    finally: translate_pictures.Pictures, tq.script, tq.Voice, tq.VoiceBar = keep


def test_own_scenes_stay_own():
    """After Save as, and with a save file of an older LegeClo without a number, the own finished scenes were shown as imported ones. One change = one entry of the list of changes."""
    import json
    jp, lines = scene(); d, a, b = stores(); name = "sc_test_8"
    for i, l in enumerate(lines): a.set_line(name, l, "Text %d" % i, True)
    assert a.finish(name, jp, lines)[0]; a.save(); old = a.d["id"]; a.fork(d / "other.json"); a.save(); assert a.d["id"] != old and a.imported(name) is None and a.foreign(name, lines) is None and (d / "A" / "save.json").is_file()
    d, a, b = stores()
    for i, l in enumerate(lines): a.set_line(name, l, "Text %d" % i, True)
    a.save(); o = json.loads(a.path.read_text(encoding="utf-8")); del o["id"]; a.path.write_text(json.dumps(o), encoding="utf-8"); c = ts.Store(a.path, a.output, d / "none", print, "A"); assert c.finish(name, jp, lines)[0] and c.changed; c.save()
    assert ts.Store(a.path, a.output, d / "none", print, "A").imported(name) is None
    v = a.versions(); v[name]["id"] = "lost"; ts.write(a.output / ts.VERSIONS, json.dumps(v)); assert ts.Store(a.path, a.output, d / "none", print, "A").imported(name) is None and b.imported(name) is None      # the number was lost by an older version: every line is the own one
    ts.write(b.target(name), a.target(name).read_bytes()); b._version(name, b.target(name).read_bytes(), "A", ts.stamp(), own=False); b.set_line(name, lines[0], "Text 0", True); assert b.finished_elsewhere(name, lines)["by"] == "A"      # one ticked line does not make it the own one
    for t in ("T", "This is", "This is it"): b.set_line(name, lines[1], t, False)
    assert len([x for x in b.d["log"] if x[1].endswith(lines[1]["key"])]) == 1; b.set_line(name, lines[1], "Text 1", False); assert not [x for x in b.d["log"] if x[1].endswith(lines[1]["key"])]      # as it was: no change


def with_choice():
    """A script with a choice and invented Japanese texts, or None."""
    from adv_text_english import text_von_buendel
    for p in sorted(common.SCRIPTS.glob("*.evsc.bytes"), reverse=True):
        b = text_von_buendel(p)[3]
        if struct.pack("<I", ts.BRANCH_DISP)[:2] not in b: continue
        l = ts.lines_of(b)
        if any(x["kind"] == "choice" for x in l): b = ts.with_texts(b, {(x["rec"], x["arg"]): "選択%d" % i for i, x in enumerate(l)}); return b, ts.lines_of(b)
    raise AssertionError("no script with a choice")


def test_signs_in_choices():
    """The font of the choices has no curly quotation marks: LegeClo writes the plain ones; the dialogue keeps them."""
    from choice_menu_image import check_text
    jp, lines = with_choice(); _, a, _ = stores(); name = "sc_test_4"; t = "I don\u2019t \u201cknow\u201d \u2013 caf\u00e9"
    for l in lines: a.set_line(name, l, t, True)
    assert a.finish(name, jp, lines)[0]; out = ts.lines_of(ts.finished_scene(name, jp, a.output, a.output / "none")); assert {x["text"] for x in out if x["kind"] == "choice"} == {'I don\'t "know" - cafe'} and {x["text"] for x in out if x["kind"] == "line"} <= {t}
    assert check_text(ts.choice_text(t)) == (True, "") and check_text("W" * 60)[0] is False and check_text("a\u2665")[1] == "\u2665"


def test_name_added_later():
    """All lines are saved, only the name of a speaker is missing: the scene is written as soon as the name is there, and again when it changes."""
    import types
    import translate_qt as tq
    jp, _ = scene(); first = next(x for x in ts.lines_of(jp) if x["kind"] == "line"); jp = ts.with_texts(jp, {(first["rec"], 0): "話者名"}); lines = ts.lines_of(jp); _, a, _ = stores(); name = "sc_test_5"
    for i, l in enumerate(lines): a.set_line(name, l, "Text %d" % i, True)
    assert "names" in a.finish(name, jp, lines)[1] and not a.target(name).is_file(); keep = tq.script; tq.script = lambda r, n: jp
    try:
        app = types.SimpleNamespace(st=a, first=False, names=set(), todo=[], w=types.SimpleNamespace(window=None, _lines={}, scene_file=lambda n: n, opt_res=lambda: "", _log=print)); done = lambda: tq.Main.names_done(app, at_once=True)
        for en in ("Speaker", "Other"): a.set_text("話者名", en, True, "Name"); done(); assert ts.lines_of(a.target(name).read_bytes())[lines.index(next(x for x in lines if x["key"] == first["key"]))]["name"] == en
        was = a.target(name).stat().st_mtime_ns; a.set_text("別の人", "Somebody", True, "Name"); done(); assert a.target(name).stat().st_mtime_ns == was      # another name: not touched
        ts.write(a.target(name), ts.with_texts(jp, {(l["rec"], l["arg"]): "B" for l in lines})); a._version(name, a.target(name).read_bytes(), "B", ts.stamp(), own=False); a.set_text("話者名", "Third", True, "Name"); done(); assert a.finished_elsewhere(name, lines)["by"] == "B"      # somebody else's scene stays
    finally: tq.script = keep


def test_newer_approved_translation():
    """An imported scene no longer hides a newer approved one; an own scene always comes first."""
    jp, lines = scene(); d, a, b = stores(); name = "sc_test_6"; ap = d / "Approved"; ap.mkdir(parents=True)
    for l in lines: b.set_line(name, l, "New", True)
    b.save(); shutil.copy(b.path, ap / "B.json"); old = ts.with_texts(jp, {(l["rec"], l["arg"]): "Old" for l in lines}); ts.write(a.target(name), old); said = []
    first = lambda: ts.lines_of(ts.finished_scene(name, jp, a.output, ap, said.append))[0]["text"]
    a._version(name, old, "B", "2026-01-01 00:00:00Z", own=False); assert first() == "New" and "newer" in said[0]
    a._version(name, old, "B", "2099-01-01 00:00:00Z", own=False); assert first() == "Old"
    a._version(name, old, "A", "2026-01-01 00:00:00Z", own=True); assert first() == "Old"


def test_one_summary_for_each_section():
    """Story Theater: chapters with the same picture belong together and have the same summary (Ch.5 to Ch.8 had the one of Ch.1 to Ch.3)."""
    import json
    d = json.loads((common.REPO / "Data/Watch_Texts/watch_theater.json").read_text(encoding="utf-8")); g = {}
    for k, l in d.items():
        for e in l: g.setdefault((k, e["screen"]), set()).add(e["summary"])
    assert len(g) > 100 and all(len(v) == 1 for v in g.values()) and len({x for v in g.values() for x in v}) == len(g)


def test_every_version_has_its_own_name():
    """Char Story: characters of the same name have different versions in brackets, otherwise nobody can tell them apart and Translate has no field for the version (Hohenheim: no version without an addition in the file name)."""
    import json
    import watch_texts
    l = json.loads((common.REPO / "Data/Watch_Texts/watch_main.json").read_text(encoding="utf-8")); n = [(c["name"], c["version"]) for c in l]; assert len(n) > 300 and len(set(n)) == len(n)
    l = [dict(base=b, name="A") for b in ("cs_a_origin", "cs_a_old")] + [dict(base=b, name="B") for b in ("cs_b", "cs_b_mizugi")] + [dict(base="cs_c_x", name="C")]; watch_texts._versions(l, l); assert [c["version"] for c in l] == ["origin", "old", "base", "mizugi", "base"]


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
