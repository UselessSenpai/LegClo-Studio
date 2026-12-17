"""Self-test of the Watch window on this PC (the real window, real game data): every page as a picture, standing model, one voice,
and one real-time playback each from Char Story, Story Theater and Reprint Events (window grabbed after 12 s, then closed).
Usage: python watch_ui_test.py      Report: Berichte/Watch_UI_Test.txt + Berichte/Watch_UI_*.png"""
import os
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP)); sys.path.insert(0, str(APP / "story"))
OUT = APP.parent / "Berichte"


def main():
    import watch_qt as w
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    rep = open(OUT / "Watch_UI_Test.txt", "w", encoding="utf-8", buffering=1); t0 = time.time()
    log = lambda s: rep.write("%7.1f  %s\n" % (time.time() - t0, s))
    q = QSettings("LegeClo", "WatchRender"); keep = q.value("autoplay", "false"); keep_s = q.value("speichern", "false")
    q.setValue("autoplay", "false"); q.setValue("speichern", "false")      # test: watch only, one scene each
    images, data = w._prepare_data(log); log("prepared: %d characters, theater %s, reprint years %s" % (len(data[0]), {k: len(v) for k, v in data[1].items()}, list(data[2].keys())))
    win = w.WatchWindow(images, data); win.resize(1600, 900); win.show()

    def pump(s):
        e = time.time() + s
        while time.time() < e:
            app.processEvents(); time.sleep(0.02)

    def shot(n):
        win.grab().save(str(OUT / ("Watch_UI_%s.png" % n))); log("picture Watch_UI_%s.png" % n)

    def dialog():
        from echtzeit_player import EchtzeitDialog
        return next((c for c in win.findChildren(EchtzeitDialog) if c.isVisible()), None)

    def play(label, fn):
        log("== play %s" % label); fn()
        e = time.time() + 240
        while time.time() < e and dialog() is None and (win._preparing or win._waiting or win._ready):
            app.processEvents(); time.sleep(0.05)
        d = dialog()
        if d is None:
            log("NO player window (status: %s)" % win.page().status.text()); return
        log("player window open after preparation"); pump(12)
        d.grab().save(str(OUT / ("Watch_UI_play_%s.png" % label))); log("picture Watch_UI_play_%s.png" % label)
        d.close(); pump(2)
        win._waiting = []      # test: only the first scene of each entry
        e = time.time() + 240
        while time.time() < e and win._preparing:
            app.processEvents(); time.sleep(0.05)
        pump(1)
        for d2 in [x for x in win.findChildren(type(d)) if x.isVisible()]:
            d2.close()
        for _n, r in win._ready:
            win._remove(r.get("arbeit"))
        win._ready = []; pump(1)

    try:
        for k in ("title", "char", "theater", "reprint"):
            win.show_page(k); pump(2); shot(k)
        cp = win.pages["char"]; win.show_page("char")
        i = next(i for i, c in enumerate(data[0]) if c["stand"] == "Std000200102")
        cp.names.setCurrentRow(i); pump(15); shot("char_jeanne")
        cp.set_tab("voice"); pump(1); win.play_voice(data[0][i]["voices"][0], cp.figure); pump(1.5); shot("char_voice"); log("voice status: '%s'" % cp.status.text()); pump(6)
        cp.set_tab("episode"); pump(1)
        play("character", lambda: win.play_character(i, 0))
        win.show_page("theater"); pump(1)
        play("theater", lambda: win.play_theater("main1", 0))
        win.show_page("reprint"); pump(6); shot("reprint_figure")
        y = list(data[2].keys())[0]
        play("reprint", lambda: win.play_reprint(y, 0))
    except Exception as ex:      # noqa: BLE001
        import traceback
        log("ERROR " + traceback.format_exc())
    q.setValue("autoplay", keep); q.setValue("speichern", keep_s)
    log("log of the window:\n" + (open(win._log_file, encoding="utf-8").read() if win._log_file else ""))
    log("done"); rep.close(); os._exit(0)


if __name__ == "__main__":
    main()
