"""The window of LegeClo Watch without game pictures: the name of the viewer, full screen by keys, options that do not lie over each other, scrolling by pixels, the balloon of a voice line."""
import json
import os
import sys

from common import PROGRAMS, REPO, WORK
os.environ["XDG_CONFIG_HOME"] = str(WORK / "config")
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QListWidget, QWidget

QSettings.setDefaultFormat(QSettings.IniFormat); QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(WORK / "config")); app = QApplication([]); app.setOrganizationName("LegeCloTest")
import ui_lang
import watch_images
import watch_pages
import watch_qt
_settings = watch_qt.QSettings; watch_qt.QSettings = lambda *a: _settings(str(WORK / "watch_test.ini"), _settings.IniFormat); (WORK / "watch_test.ini").unlink(missing_ok=True)      # never the settings of the user
import video_encoder; video_encoder.start_detection = lambda log: None
watch_qt.WatchWindow.show_figure = lambda *a, **k: None

main = json.loads((REPO / "Data" / "Watch_Texts" / "watch_main.json").read_text(encoding="utf-8"))
theater, reprint = (json.loads((REPO / "Data" / "Watch_Texts" / ("watch_%s.json" % n)).read_text(encoding="utf-8")) for n in ("theater", "reprint"))
w = watch_qt.WatchWindow(watch_images.Images(REPO, None), (main, theater, reprint)); w.show(); app.processEvents()

# name
assert w.settings()["player"] == "the captain"
w.opt_set("name", "  <b>Eri{c}\\ "); assert w.settings()["player"] == "bEric", w.settings()["player"]
w.opt_set("name", "   "); assert w.settings()["player"] == "the captain"
page = w.pages["char"]; box = page.findChild(watch_pages.OptionsWindow); box.name_edit.setText("  Rin   Aoi "); box.name_edit.editingFinished.emit(); assert w.settings()["player"] == "Rin Aoi" and box.name_edit.text() == "Rin Aoi"
others = [q.findChild(watch_pages.OptionsWindow) for k, q in w.pages.items()]; assert all(o.name_edit.text() == "Rin Aoi" for o in others if o)

# full screen
for key, mod in ((Qt.Key_F11, Qt.NoModifier), (Qt.Key_Return, Qt.AltModifier)):
    for want in (True, False): QTest.keyClick(w, key, mod); app.processEvents(); assert w.isFullScreen() == want, (key, want)

# options: on every sheet nothing overlaps, everything lies in the window, and every row has its place; in both languages every text is there
from PySide6.QtCore import QRect
for i in range(3):
    box.open_sheet(i); c = [q for q in box.findChildren(QWidget, options=Qt.FindDirectChildrenOnly) if not q.isHidden()]; assert len(c) >= 9, (i, len(c))
    for k, a in enumerate(c):
        assert box.box.toRect().contains(a.geometry()), a.geometry()
        for b in c[k + 1:]: assert not a.geometry().intersects(b.geometry()), (i, a.geometry(), b.geometry())
        for y, *_ in box.rows[i]: assert not a.geometry().intersects(QRect(330, y + 25, 262, 38)), (i, y, a.geometry())
    for y, *t in box.rows[i]: assert y + 63 < 640
QTest.mouseClick(box.saving["only"], Qt.LeftButton); assert w.save_mode() == "only"; QTest.mouseClick(box.live["900"], Qt.LeftButton); assert w.opt_value("live_rows", "auto") == "900"; QTest.mouseClick(box.quality["small"], Qt.LeftButton); assert w.settings()["quality"] == "small"
assert page.names.verticalScrollMode() == QListWidget.ScrollPerPixel and page.names.verticalScrollBar().singleStep() < 20

# balloon: the text begins well inside of its left edge, and it ends where it always did
said = {}; page.figure.voice_text = "text"; nine, plain = watch_pages.nine_slice, watch_pages.plain_text
def n(p, name, r, *a, **k): said[name] = r; return nine(p, name, r, *a, **k)
def t(p, r, s, *a, **k): said[s] = r; return plain(p, r, s, *a, **k)
watch_pages.nine_slice, watch_pages.plain_text = n, t; w.show_page("char"); page.grab(); b, q = said["reprint_event_baloon"], said["text"]
assert b.right() == 850 and q.left() == 394 and q.left() - b.left() >= 60 and b.left() > 318, (b, q)
ui_lang.set_lang("de"); again = watch_pages.OptionsWindow(page); assert all(ui_lang.T(x) != x for x in ("General", "Your name", "your game data; it is only read", "Export folder", "saved videos go there")) and again.rows[0][2][1] == "Dein Name"
print("  name, full screen, options, scrolling and balloon right"); sys.stdout.flush(); os._exit(0)
