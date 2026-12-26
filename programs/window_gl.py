"""Watch: picture surface inside the player window that the graphics card draws into directly (real-time playback).

Before, every finished picture was copied from the graphics card into the main memory, scaled by the CPU and painted by Qt. Here the OpenGL context
belongs to the window, so the picture never leaves the graphics card. Everything of the context happens in the drawing thread; only the surfaces are
created in the GUI thread (Qt rule). If a system does not offer this, available() stays False and the player uses the former way.
"""
__version__ = "0.1.3"
import os
import threading
import time

from PySide6.QtCore import QEvent
from PySide6.QtGui import QGuiApplication, QOffscreenSurface, QOpenGLContext, QSurfaceFormat, QWindow

_S = dict(off=None, ctx=None, mgl=None, why="not started")


def _format():
    f = QSurfaceFormat(); f.setRenderableType(QSurfaceFormat.OpenGL); f.setVersion(3, 3); f.setProfile(QSurfaceFormat.CoreProfile)
    f.setSwapBehavior(QSurfaceFormat.DoubleBuffer); f.setSwapInterval(1); f.setDepthBufferSize(0); f.setStencilBufferSize(0); f.setSamples(0)
    return f


def prepare():
    """GUI thread, before the first scene: helper surface and hook for raster_gl. False = the former way is used (reason in reason())."""
    if os.environ.get("LEGECLO_DIRECT", "1") == "0":
        _S["why"] = "switched off (LEGECLO_DIRECT=0)"; return False
    if QGuiApplication.platformName() in ("offscreen", "minimal"):
        _S["why"] = "no screen"; return False
    if _S["off"] is None:
        s = QOffscreenSurface(); s.setFormat(_format()); s.create()
        if not s.isValid():
            _S["why"] = "no OpenGL surface"; return False
        _S["off"] = s
    return True


def _create():
    """Drawing thread: called by raster_gl when it needs its context. None = raster_gl creates its own one without a window."""
    import moderngl
    try:
        c = QOpenGLContext(); c.setFormat(_format())
        if not c.create() or not c.makeCurrent(_S["off"]):
            _S["why"] = "OpenGL 3.3 context refused"; return None
        m = None
        for kw in ({}, {"backend": "egl"}):
            try:
                m = moderngl.create_context(**kw); break
            except Exception as ex:      # noqa: BLE001
                _S["why"] = str(ex)
        if m is None or m.version_code < 330:
            c.doneCurrent(); return None
        _S["ctx"] = c; _S["mgl"] = m; _S["why"] = ""
        return m
    except Exception as ex:      # noqa: BLE001
        _S["why"] = "%s: %s" % (type(ex).__name__, ex); return None


def attach(raster_gl):
    """Drawing thread: find the way of drawing that works on this computer (see hardware.py). raster_gl keeps the context for the whole program."""
    way = _attach(raster_gl)
    if raster_gl is not None and "speed" not in _S:      # how fast is this way? (live_size.py: first size of the pictures)
        try:
            import drawing_check, hardware
            d = _S.get("drawn") or {}; ms = d.get("cpu" if way == "processor" else "card")
            if ms is None and way == "processor": ms = drawing_check.processor_ms()
            h = hardware.detect(); name = raster_gl._ctx.info.get("GL_RENDERER", "") + "|" + raster_gl._ctx.info.get("GL_VERSION", "") if raster_gl._ctx is not None else ""
            _S["speed"] = ("|".join((way, name, str(h["cpu"]), str(h["threads"]))), ms)
        except Exception: _S["speed"] = (way, None)      # noqa: BLE001  (then the full size and what the scenes show)
    return way


def speed():
    """(text that names this computer and its way of drawing, ms for the test picture in 1920x1080 or None), or None as long as nothing has been tried."""
    return _S.get("speed")


def _attach(raster_gl):
    if raster_gl is None: return "processor"
    if raster_gl.soft is not None: return "processor"
    try:
        if raster_gl._ctx is None and _S["off"] is not None and _S["ctx"] is None: raster_gl.context_source = _create
        raster_gl._init()
    except Exception as ex:      # noqa: BLE001  (no OpenGL at all)
        _S["why"] = "%s: %s" % (type(ex).__name__, ex); raster_gl.use_processor(); return "processor"
    way = os.environ.get("LEGECLO_DRAW", "")      # "processor" or "opengl" forces a way (for tests)
    if way == "processor" or way != "opengl" and raster_gl.software():      # OpenGL only imitated by the processor: the own drawing core is several times faster
        if raster_gl.use_processor(): _S["why"] = "chosen by LEGECLO_DRAW" if way == "processor" else "OpenGL is only imitated by the processor"; return "processor"
    elif way == "":      # old or built-in graphics: is the picture right, and is the card faster than the processor? (measured once, then kept)
        import drawing_check
        d = drawing_check.result(raster_gl); _S["check"] = drawing_check.line(d); _S["drawn"] = d
        if d["way"] == "processor" and raster_gl.use_processor(): _S["why"] = d["why"]; return "processor"
    return "direct" if available() else "copy"


def check():
    """The result of drawing_check for the log, or an empty text."""
    return _S.get("check", "")


def available():
    return _S["mgl"] is not None


def reason():
    return _S["why"]


def _dwm():
    if os.name != "nt": return None
    try:
        import ctypes
        return ctypes.windll.dwmapi.DwmFlush
    except (AttributeError, OSError):
        return None


_FLUSH = _dwm()


def wait_for_screen():
    """Wait here until Windows has taken over the picture. Otherwise the graphics driver waits in the next drawing command, and that one holds up all of Python
    (window, sound position, calculation of the next poses) for up to a whole picture; this call lets the other threads go on."""
    if _FLUSH is not None: _FLUSH()


def release():
    """Drawing thread: leave the window (before it is closed)."""
    if _S["ctx"] is not None:
        _S["ctx"].makeCurrent(_S["off"])


class Surface(QWindow):
    """The native picture surface. size_px and shown are written by the GUI thread and read by the drawing thread."""

    def __init__(self, keys, mouse=None, double_click=None):
        super().__init__(); self.setSurfaceType(QWindow.OpenGLSurface); self.setFormat(_format())
        self.size_px = (0, 0); self.shown = False; self.asleep = False; self.dirty = True; self.lock = threading.Lock(); self.closed = False; self.cut = 0; self._keys = keys; self._mouse = mouse; self._double = double_click; self._fbo = None

    def show_in(self, area):
        """GUI thread: fill the widget area (it must have its own native window) and follow its size."""
        self._area = area; self.setParent(area.windowHandle()); area.installEventFilter(self); self._fit(); self.show()

    def _fit(self):
        """Fill the area - but never the whole screen: if an OpenGL surface covers it exactly, the graphics driver takes over the screen on Windows, and nothing
        lying above it is shown any more (controls, choice menu; black picture when switching). The lowest row of points is left out, the picture keeps its size."""
        a = self._area; self.cut = 1 if a.window().isFullScreen() else 0; self.setGeometry(0, 0, a.width(), a.height() - self.cut)

    def eventFilter(self, o, e):
        if e.type() == QEvent.Resize and o is getattr(self, "_area", None): self._fit()
        return False

    def sleep(self, on):
        """GUI thread: window minimised (nothing is drawn) or back."""
        self.asleep = bool(on); self._measure()

    def leave(self):
        """GUI thread, after the drawing thread has finished: out of the widget before Qt deletes that."""
        a = getattr(self, "_area", None)
        if a is not None: a.removeEventFilter(self); self._area = None
        self.hide(); self.setParent(None); self.destroy()

    def _measure(self):
        r = self.devicePixelRatio(); self.size_px = (max(1, int(round(self.width() * r))), max(1, int(round(self.height() * r)))); self.shown = self.isExposed() and not self.asleep; self.dirty = True

    def exposeEvent(self, e):
        self._measure()

    def resizeEvent(self, e):
        self._measure()

    def event(self, e):
        if e.type() == QEvent.KeyPress:      # the surface has taken the keyboard focus (click into the picture): keys still control the player
            self._keys(e); return True
        if e.type() == QEvent.MouseMove and self._mouse is not None: self._mouse(e.globalPosition().toPoint())
        if e.type() == QEvent.MouseButtonDblClick and self._double is not None: self._double(); return True
        return super().event(e)

    def close_surface(self):
        """GUI thread, before the window disappears: no more drawing into it."""
        with self.lock:
            self.closed = True; self.shown = False

    def show_picture(self, comp):
        """Drawing thread: comp's finished picture into the window, centred with black borders. Returns the time until the swap in s (without waiting for the screen), None = window not visible."""
        with self.lock:
            if self.closed or not self.shown: return None
            a = time.perf_counter(); c, m = _S["ctx"], _S["mgl"]
            if not c.makeCurrent(self): return None
            W, H = self.size_px; self.dirty = False
            if self._fbo is None or self._fbo[0] != (W, H): self._fbo = ((W, H), m.detect_framebuffer(c.defaultFramebufferObject()))
            f = self._fbo[1]; full = H + self.cut; k = min(W / comp.W, full / comp.H); w, h = max(1, int(round(comp.W * k))), max(1, int(round(comp.H * k)))
            f.viewport = (0, 0, W, H); f.clear(0.0, 0.0, 0.0, 1.0); comp.present(f, (W - w) // 2, (full - h) // 2 - self.cut, w, h)
            d = time.perf_counter() - a; c.swapBuffers(self)
        wait_for_screen()
        return d
