"""Second way to the sound output on Windows: waveOut (winmm.dll). Windows converts the format itself there, so it also plays on devices that refuse every format Qt offers ("OpenError", seen with a wireless headset).
Used by LegeClo Translate only if Qt cannot open the output. One line at a time; the samples are 48000 Hz, 2 channels, 16 bit."""
__version__ = "0.1.0"
import ctypes as C
import os
import threading

RATE, CHANNELS = 48000, 2
MAPPER = 0xFFFFFFFF; DONE, BEGIN, END = 1, 4, 8; TIME_SAMPLES = 2


class Format(C.Structure):
    _pack_ = 1; _layout_ = "ms"
    _fields_ = [("tag", C.c_uint16), ("channels", C.c_uint16), ("rate", C.c_uint32), ("bytes", C.c_uint32), ("block", C.c_uint16), ("bits", C.c_uint16), ("extra", C.c_uint16)]


class Header(C.Structure):
    _fields_ = [("data", C.c_void_p), ("length", C.c_uint32), ("recorded", C.c_uint32), ("user", C.c_size_t), ("flags", C.c_uint32), ("loops", C.c_uint32), ("next", C.c_void_p), ("reserved", C.c_size_t)]


class Time(C.Structure):
    _fields_ = [("kind", C.c_uint32), ("value", C.c_uint32), ("more", C.c_uint32)]


def library():
    """winmm.dll with the types of its functions, or None on other systems (tests name a file in LEGECLO_WINMM)."""
    name = os.environ.get("LEGECLO_WINMM") or ("winmm.dll" if os.name == "nt" else "")
    if not name: return None
    try: w = C.WinDLL(name) if hasattr(C, "WinDLL") else C.CDLL(name)
    except OSError: return None
    h, u, p = C.c_void_p, C.c_uint32, C.c_void_p
    for f, a in (("waveOutOpen", (C.POINTER(h), u, C.POINTER(Format), C.c_size_t, C.c_size_t, u)), ("waveOutPrepareHeader", (h, p, u)), ("waveOutUnprepareHeader", (h, p, u)), ("waveOutWrite", (h, p, u)), ("waveOutReset", (h,)),
                 ("waveOutClose", (h,)), ("waveOutPause", (h,)), ("waveOutRestart", (h,)), ("waveOutGetPosition", (h, C.POINTER(Time), u)), ("waveOutGetErrorTextW", (u, C.c_wchar_p, u))): x = getattr(w, f); x.argtypes = a; x.restype = u
    return w


class Output:
    """One open waveOut device."""
    def __init__(self, lib):
        self.w = lib; self.h = C.c_void_p(); self.header = None; f = Format(1, CHANNELS, RATE, RATE * CHANNELS * 2, CHANNELS * 2, 16, 0); self._ask(lib.waveOutOpen(C.byref(self.h), MAPPER, C.byref(f), 0, 0, 0))

    def _ask(self, code):
        if code:
            t = C.create_unicode_buffer(256); self.w.waveOutGetErrorTextW(code, t, 256); raise RuntimeError("waveOut %d %s" % (code, t.value.strip()))

    def write(self, data, loop=False):
        self.reset(); self.data = C.create_string_buffer(data, len(data)); x = self.header = Header(C.cast(self.data, C.c_void_p), len(data)); n = C.sizeof(x)
        self._ask(self.w.waveOutPrepareHeader(self.h, C.byref(x), n))
        if loop: x.flags |= BEGIN | END; x.loops = 0xFFFFFFFF
        self._ask(self.w.waveOutWrite(self.h, C.byref(x), n))

    def reset(self):
        self.w.waveOutReset(self.h)
        if self.header is not None: self.w.waveOutUnprepareHeader(self.h, C.byref(self.header), C.sizeof(self.header)); self.header = None

    def pause(self, on): (self.w.waveOutPause if on else self.w.waveOutRestart)(self.h)

    def played(self):
        """Samples (per channel) played since the last write."""
        t = Time(TIME_SAMPLES)
        if self.w.waveOutGetPosition(self.h, C.byref(t), C.sizeof(t)): return 0
        return t.value if t.kind == TIME_SAMPLES else t.value // (CHANNELS * 2) if t.kind == 4 else 0

    def close(self): self.reset(); self.w.waveOutClose(self.h)


class Player:
    """Plays finished samples; a second output with silence keeps the device awake (wireless headphones need up to a second)."""
    def __init__(self, lib=None):
        lib = lib or library()
        if lib is None: raise RuntimeError("no waveOut on this system")
        self.lock = threading.RLock(); self.closed = False; self.out = Output(lib); self.quiet = None; self.data = b""; self.from_ = 0; self.volume = 1.0; self.paused = False
        try: self.quiet = Output(lib); self.quiet.write(bytes(RATE * CHANNELS * 2), True)
        except RuntimeError: self.quiet = None      # plays without it as well

    def _write(self):
        import numpy as np
        d = np.frombuffer(self.data, np.int16)[self.from_ * CHANNELS:]
        if not len(d): return
        self.out.write((d.astype(np.float32) * self.volume).astype(np.int16).tobytes())
        if self.paused: self.out.pause(True)

    def play(self, data, volume):
        with self.lock:
            if self.closed: return
            self._stop(); self.data = data; self.from_ = 0; self.volume = volume; self._write()

    def _stop(self):
        if self.paused: self.paused = False; self.out.pause(False)
        self.out.reset(); self.data = b""

    def stop(self):
        with self.lock:
            if not self.closed: self._stop()

    def pause(self, on):
        with self.lock:
            if not self.closed: self.paused = bool(on); self.out.pause(on)

    def loud(self, v):
        """New loudness at once: the rest of the line is written again."""
        with self.lock:
            if self.closed or abs(v - self.volume) < 1e-6: return
            if self.data: self.from_ += self.out.played()
            self.volume = v
            if self.data: self._write()

    def close(self):
        with self.lock:
            if self.closed: return
            self._stop(); self.closed = True; self.out.close()
            if self.quiet is not None: self.quiet.close(); self.quiet = None
