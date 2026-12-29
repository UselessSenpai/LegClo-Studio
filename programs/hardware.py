"""Hardware detection at the start of Watch: processor (type, cores, x64 or ARM), all graphics cards, and which card OpenGL really uses.
The way of drawing is chosen by what works on this computer, tried out and not assumed from a name:
  direct     the graphics card draws straight into the window (NVIDIA, AMD, Intel, Qualcomm - every driver with OpenGL 3.3)
  copy       the graphics card draws, the finished picture is copied through the main memory (no OpenGL in windows)
  processor  no usable graphics card: everything is drawn by all cores of the processor (raster_soft, same picture)"""
__version__ = "0.1.4"
import os
import platform
import sys

WAYS = {"direct": "graphics card, straight into the window", "copy": "graphics card, copied through the main memory", "processor": "processor alone, all cores"}
_VENDORS = (("NVIDIA", ("nvidia", "geforce", "quadro", "rtx")), ("AMD", ("amd", "radeon", "ati ")), ("Intel", ("intel",)), ("Qualcomm", ("qualcomm", "adreno")),
            ("ARM", ("mali", "immortalis")), ("Apple", ("apple",)), ("software", ("llvmpipe", "softpipe", "gdi generic", "swiftshader", "basic render", "software")))


def vendor(name):
    n = str(name).lower()
    return next((v for v, keys in _VENDORS if any(k in n for k in keys)), "unknown")


def _registry_cards():
    import winreg
    out = []
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}") as k:
        for i in range(winreg.QueryInfoKey(k)[0]):
            n = winreg.EnumKey(k, i)
            if not n.isdigit(): continue
            try:
                with winreg.OpenKey(k, n) as c: out.append((winreg.QueryValueEx(c, "DriverDesc")[0], winreg.QueryValueEx(c, "DriverVersion")[0]))
            except OSError: pass
    return list(dict.fromkeys(out))


def _arch():
    """Real processor type, also when Python runs in the x64 emulation of Windows on ARM."""
    m = platform.machine()
    if os.name == "nt":
        try:
            import ctypes
            k = ctypes.windll.kernel32; k.GetCurrentProcess.restype = ctypes.c_void_p; p = ctypes.c_ushort(); n = ctypes.c_ushort()
            if k.IsWow64Process2(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.byref(p), ctypes.byref(n)): m = {0x8664: "x64", 0xAA64: "ARM64", 0x14C: "x86"}.get(n.value, m)
        except Exception:      # noqa: BLE001
            pass
    return {"AMD64": "x64", "x86_64": "x64", "aarch64": "ARM64", "arm64": "ARM64"}.get(m, m)


_CACHE = {}


def detect():
    """dict(cpu, arch, threads, ram, cards=[(name, driver)]) - read once per program start."""
    if _CACHE: return _CACHE
    cpu = platform.processor() or platform.machine(); ram = 0.0; cards = []
    try:
        if os.name == "nt":
            import ctypes
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k: cpu = winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()

            class M(ctypes.Structure):
                _fields_ = [("n", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(x, ctypes.c_ulonglong) for x in "abcdefg"]
            m = M(); m.n = ctypes.sizeof(m); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)); ram = m.a / 2 ** 30
            cards = _registry_cards()
        else:
            ram = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2 ** 30
    except Exception:      # noqa: BLE001  (missing details must not stop the program)
        pass
    _CACHE.update(cpu=cpu, arch=_arch(), threads=os.cpu_count() or 1, ram=ram, cards=cards)
    return _CACHE


def free_mb():
    """Memory of the computer that is free now, in MB (2000 if the system does not say)."""
    try:
        if os.name == "nt":
            import ctypes

            class M(ctypes.Structure):
                _fields_ = [("n", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(x, ctypes.c_ulonglong) for x in "abcdefg"]
            m = M(); m.n = ctypes.sizeof(m); return int(m.b >> 20) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)) else 2000
        with open("/proc/meminfo") as f: return next(int(l.split()[1]) >> 10 for l in f if l.startswith("MemAvailable"))
    except Exception: return 2000      # noqa: BLE001


def report(way, renderer, version, reason=""):
    """Lines for the log: what was found, what is used."""
    h = detect(); used = vendor(renderer)
    o = ["Processor: %s, %s, %d threads, %.0f GB memory" % (h["cpu"], h["arch"], h["threads"], h["ram"])]
    if h["cards"]: o.append("Graphics cards: " + ", ".join("%s (driver %s)" % c for c in h["cards"]))
    o.append("Used: %s [%s], OpenGL %s" % (renderer or "none", used, version or "-"))
    o.append("Drawing: %s%s" % (WAYS[way], " - %s" % reason if reason and way != "direct" else ""))
    if way == "processor":
        rs = sys.modules.get("raster_soft"); lib = rs.lib() if rs is not None else None
        o.append("Drawing core: %s" % ("%s, %d threads" % (lib.name, lib.threads) if lib is not None else "not usable (%s), slow way" % (rs.why() if rs is not None else "not loaded")))
    strong = [c[0] for c in h["cards"] if vendor(c[0]) in ("NVIDIA", "AMD") and vendor(c[0]) != used]
    if used in ("Intel", "software") and strong:
        o.append("Note: Windows runs Watch on this one although there is also: %s. Windows Settings > System > Display > Graphics: set python.exe of the Tools folder to 'High performance'." % ", ".join(strong))
    if used == "software": o.append("Note: no graphics driver with OpenGL 3.3 active - install the driver of the graphics card manufacturer.")
    return o
