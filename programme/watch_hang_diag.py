"""Diagnosis for the Watch real-time hang: runs the same preparation as Watch (Vorbereitung._lauf) for given scenes, without a window,
and writes every line with a time stamp plus the stack of every thread when something takes longer than 45 s.
story_build runs through a small wrapper so its own threads are dumped too.
Usage: python watch_hang_diag.py <scene> [<scene> ...]   (settings = the Watch settings stored in QSettings LegeClo/WatchRender)
Report: Berichte/Watch_Hang_Diag.txt"""
import faulthandler
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP)); sys.path.insert(0, str(APP / "story"))
REPORT = APP.parent / "Berichte" / "Watch_Hang_Diag.txt"
WRAP = r'''
import faulthandler, runpy, sys
faulthandler.dump_traceback_later(45, repeat=True, file=sys.stdout)
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
'''


def main():
    import utf8fix  # noqa: F401
    import temp_ort  # noqa: F401
    from PySide6.QtCore import QSettings
    import watch_qt as w
    q = QSettings("LegeClo", "WatchRender")
    cfg = dict(resource=q.value("res", ""), fps=int(q.value("fps", 60)), quality=q.value("qual", "large"), size=q.value("groesse", w.GROESSEN[0]), player=q.value("name", "the captain") or "the captain",
               subs="sidecar", jobs=0, musik=int(q.value("vm", 50)), stimme=int(q.value("vs", 50)), effekt=int(q.value("ve", 50)))
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    rep = open(REPORT, "w", encoding="utf-8", buffering=1)
    t0 = time.time()

    def log(s):
        rep.write("%7.2f  %s\n" % (time.time() - t0, s))

    log("settings: %r" % cfg)
    faulthandler.dump_traceback_later(45, repeat=True, file=rep)      # this process (scene build thread included)
    wrap = Path(tempfile.gettempdir()) / "watch_hang_wrap.py"; wrap.write_text(WRAP, encoding="utf-8")
    for n in sys.argv[1:] or ["cs_agnes_boulanger_02"]:
        arbeit = Path(tempfile.mkdtemp(prefix="legeclo_diag_"))
        log("== %s  (work folder %s)" % (n, arbeit))
        evsc = w.skript_bereitstellen(cfg["resource"], arbeit, n)
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", LEGECLO_ZEITEN="1"); (arbeit / "tmp").mkdir(exist_ok=True); env["TEMP"] = env["TMP"] = str(arbeit / "tmp")
        tools = [str(APP / "tools")] + [str(p) for p in (APP / "tools").glob("*") if p.is_dir()]; env["PATH"] = os.pathsep.join(tools) + os.pathsep + env.get("PATH", "")
        wav = arbeit / (n + ".wav")
        cmd = w.baue_befehl(cfg, evsc, wav, arbeit) + ["--audio-only"]
        cmd = [cmd[0], "-u", str(wrap)] + cmd[2:]
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=env,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        bau = {}
        timer = threading.Timer(600, lambda: (log("TIMEOUT 600 s - story_build killed"), p.kill())); timer.start()
        for l in p.stdout:
            log("build| " + l.rstrip())
            if not bau and l.startswith("Ablaufplan (voruebergehend)"):
                def _bau():
                    ts = time.time()
                    try:
                        w.Vorbereitung.szene_anlegen(cfg, arbeit, evsc, None); log("scene build in Watch process done after %.1f s" % (time.time() - ts))
                    except Exception as ex:      # noqa: BLE001
                        log("scene build error: %s: %s" % (type(ex).__name__, ex))
                bau["t"] = threading.Thread(target=_bau, daemon=True); bau["t"].start(); log("scene build thread started (as in Watch)")
        code = p.wait(); timer.cancel()
        log("story_build exit code %s, wav exists %s" % (code, wav.is_file()))
        if bau.get("t"):
            bau["t"].join(600); log("scene build thread alive after join: %s" % bau["t"].is_alive())
    faulthandler.cancel_dump_traceback_later()
    log("done")
    os._exit(0)


if __name__ == "__main__":
    main()
