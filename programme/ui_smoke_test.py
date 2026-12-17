#!/usr/bin/env python3
"""UI smoke test (offscreen): builds the Watch window in English and German and lists all visible texts; imports the real-time player.
Report: Berichte\\UI_Smoke_Test.txt"""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import utf8fix  # noqa
from pathlib import Path


def main():
    from PySide6.QtWidgets import QApplication, QLabel, QAbstractButton, QComboBox, QLineEdit
    app = QApplication(sys.argv)
    import watch_qt as W, ui_lang
    L = []
    for lg in ("en", "de"):
        ui_lang.set_lang(lg); w = W.Fenster()
        txt = sorted({x.text() for x in w.findChildren(QLabel) + w.findChildren(QAbstractButton) if x.text()} | {x.placeholderText() for x in w.findChildren(QLineEdit) if x.placeholderText()}
                     | {x.itemText(i) for x in w.findChildren(QComboBox) for i in range(x.count())})
        L.append('== %s ==' % lg); L += ['  ' + t for t in txt]
        L.append('  tabs: ' + ', '.join(w.tabs.tabText(i) for i in range(w.tabs.count()) if w.tabs.isTabVisible(i)))
        for i in range(w.tabs.count()):
            w.tabs.setCurrentIndex(i); sc_ = w.tab_scenes(); L.append('  tab %s: %d scenes, first %s ... last %s' % (w._tab_keys[i], len(sc_), sc_[:4], sc_[-2:]))
        w.close()
    try:
        import echtzeit_player  # noqa
        L.append('echtzeit_player import ok (version %s)' % echtzeit_player.__version__)
    except Exception as ex:  # noqa: BLE001
        L.append('echtzeit_player import FAILED: %s' % ex)
    p = W.APP.parent / 'Berichte' / 'UI_Smoke_Test.txt'; p.write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L))


if __name__ == '__main__':
    main()
