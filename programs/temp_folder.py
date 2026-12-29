"""Place for everything temporary (work folders, parts, scene plans): _Temp inside the install folder instead of %TEMP% on C:
(16 Dec: C: had only 0.4 GB left -> "No space left on device"). Everything in it is deleted after use.
activate() points tempfile and TEMP/TMP (for sub processes) to it."""
import os, shutil, tempfile, threading, time
from pathlib import Path
import paths


def base():
    """17.12.: _Temp inside the install folder (before: _Temp_LegeClo in the project folder above it)."""
    d = paths.TEMP; d.mkdir(exist_ok=True); return d


def activate():
    d = str(base()); tempfile.tempdir = d; os.environ['TEMP'] = os.environ['TMP'] = d; return d


# Work folders of Watch: legeclo_<kind>_<process id>_<random>, so that a later start recognises what an ended Watch has left behind
_KINDS = ("legeclo_files_", "legeclo_translate_", "legeclo_realtime_", "legeclo_watch_work_", "legeclo_watch_", "legeclo_voice_")


def work_dir(kind):
    return tempfile.mkdtemp(prefix="%s%d_" % (kind, os.getpid()))


def remove(folder, wait=30.0):
    """Delete a work folder. If Windows still holds a file of it (the sound of the scene just closed), try again in the background until it is free."""
    if not folder: return
    shutil.rmtree(folder, ignore_errors=True)
    if not os.path.exists(folder): return

    def again():
        end = time.monotonic() + wait
        while os.path.exists(folder) and time.monotonic() < end:
            time.sleep(0.5); shutil.rmtree(folder, ignore_errors=True)
    threading.Thread(target=again, daemon=True).start()


_FILES = []; _LOCK = threading.Lock()


def file_cache():
    """Folder for converted game files of this Watch (figures, sounds, backgrounds), so that the next scene does not convert them again. Deleted when Watch is closed or started the next time."""
    with _LOCK:
        if not _FILES: _FILES.append(work_dir("legeclo_files_"))
        return _FILES[0]


def trim(folder, limit=1500 * 1024 * 1024):
    """Keep the converted files below the limit (bytes): the ones not used for the longest time go first. A scene that still uses them has its own links."""
    try:
        l = [(d.stat().st_mtime, d) for d in Path(folder).iterdir() if d.is_dir() and not d.name.startswith("new_")]; l.sort(reverse=True, key=lambda x: x[0]); size = n = 0
        for _, d in l:
            size += sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
            if size > limit: shutil.rmtree(d, ignore_errors=True); n += 1
        return n
    except OSError: return 0


def _running(pid):
    if os.name != "nt":
        try: os.kill(pid, 0); return True
        except ProcessLookupError: return False
        except OSError: return True
    import ctypes
    k = ctypes.windll.kernel32; k.OpenProcess.restype = ctypes.c_void_p; h = k.OpenProcess(0x1000, False, pid)      # PROCESS_QUERY_LIMITED_INFORMATION
    if not h: return k.GetLastError() == 5      # 5 = access denied: it exists
    code = ctypes.c_ulong(); k.GetExitCodeProcess(ctypes.c_void_p(h), ctypes.byref(code)); k.CloseHandle(ctypes.c_void_p(h))
    return code.value == 259      # STILL_ACTIVE


def clean_old():
    """At the start of Watch: delete work folders of an ended Watch (crash, closed during a scene, versions before 0.1.1). Returns (folders, bytes)."""
    n = size = 0
    for d in base().glob("legeclo_*"):
        kind = next((k for k in _KINDS if d.name.startswith(k)), None)
        if kind is None or not d.is_dir(): continue
        pid = d.name[len(kind):].split("_")[0]
        try:
            if d.name[len(kind):].count("_") and pid.isdigit():
                if _running(int(pid)): continue
            elif time.time() - d.stat().st_mtime < 3600: continue      # name without process id (before 0.1.1): could be in use by an older Watch
            b = sum(f.stat().st_size for f in d.rglob("*") if f.is_file()); shutil.rmtree(d, ignore_errors=True)
            if not d.exists(): n += 1; size += b
        except OSError: pass
    return n, size
