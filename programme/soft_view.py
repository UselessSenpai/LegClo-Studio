"""Watch: picture area of the player when the processor draws everything (raster_soft). The drawing thread hands over finished pictures in exactly the size of the
window, so the window only has to copy them. Three pictures are used in turn; if the window is slower, the newest one is shown and the queue never grows."""
__version__ = "0.1.3"
import threading

import cv2
import numpy as np
from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QWidget


class SoftView(QWidget):
    fresh = Signal()

    def __init__(self, area):
        super().__init__(area); self.setAttribute(Qt.WA_OpaquePaintEvent); self.setAttribute(Qt.WA_TransparentForMouseEvents); self._area = area; area.installEventFilter(self)
        self._lock = threading.Lock(); self._free = []; self._new = None; self._now = None; self.size_px = (0, 0); self.shown = True; self.dirty = True; self._asleep = False
        self.fresh.connect(self._take, Qt.QueuedConnection); self._fit(); self.show(); self.lower()

    def _fit(self):
        r = self.devicePixelRatio(); self.setGeometry(0, 0, self._area.width(), self._area.height())
        self.size_px = (max(1, int(round(self.width() * r))), max(1, int(round(self.height() * r)))); self.dirty = True

    def eventFilter(self, o, e):
        if e.type() == QEvent.Resize and o is self._area: self._fit()
        return False

    def sleep(self, on): self._asleep = bool(on); self.shown = not on; self.dirty = True

    def show_picture(self, comp, full):
        """Drawing thread: finish comp's picture (full = array H x W x 4 for the size of the scene) and hand it over in the size of the window."""
        W, H = self.size_px; self.dirty = False; k = min(W / comp.W, H / comp.H); w, h = max(1, int(round(comp.W * k))), max(1, int(round(comp.H * k)))
        with self._lock:
            a = next((q for q in self._free if q.shape[:2] == (h, w)), None); self._free = [q for q in self._free if q is not a and q.shape[:2] == (h, w)]
        if a is None: a = np.empty((h, w, 4), np.uint8)
        if (w, h) == (comp.W, comp.H): comp.picture(a)
        else: comp.picture(full); cv2.resize(full, (w, h), dst=a, interpolation=cv2.INTER_LINEAR)
        with self._lock:
            if self._new is not None: self._free.append(self._new)      # the window has not fetched the one before
            else: self.fresh.emit()
            self._new = a

    def _take(self):
        with self._lock:
            if self._new is None: return
            if self._now is not None and len(self._free) < 2: self._free.append(self._now)
            self._now = self._new; self._new = None
        self.update()

    def paintEvent(self, _):
        p = QPainter(self); a = self._now; r = self.devicePixelRatio()
        if a is None: p.fillRect(self.rect(), QColor(0, 0, 0)); return
        h, w = a.shape[:2]; W, H = self.width(), self.height(); im = QImage(a.data, w, h, w * 4, QImage.Format_RGB32); im.setDevicePixelRatio(r); x, y = (int(W * r) - w) // 2, (int(H * r) - h) // 2
        if x > 0 or y > 0:
            for q in ((0, 0, W, y / r + 1), (0, (y + h) / r - 1, W, H - (y + h) / r + 1), (0, 0, x / r + 1, H), ((x + w) / r - 1, 0, W - (x + w) / r + 1, H)):
                p.fillRect(int(q[0]), int(q[1]), int(q[2]) + 1, int(q[3]) + 1, QColor(0, 0, 0))
        p.drawImage(x / r, y / r, im) if r != 1 else p.drawImage(x, y, im)
