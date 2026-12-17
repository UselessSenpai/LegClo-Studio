"""Check of the drawing thread (17.12.): raster_gl used by scene 1 and then scene 2.
'one thread per scene' = the way before 17.12. (fails from the 2nd scene: context current only in its own thread),
'shared drawing thread' = echtzeit_player.Zeichner now. Report Berichte/GL_Thread_Test.txt."""
import os, sys, threading, time
from pathlib import Path
APP = Path(__file__).resolve().parent; sys.path.insert(0, str(APP)); sys.path.insert(0, str(APP / "story"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np
out = []


def scene(label):
    import raster_gl as RG
    try:
        RG._init(); RG._texture(np.full((8, 8, 4), len(out) % 255, np.uint8)); RG.get_comp(64, 36)
        out.append("%s: texture + compositor ok" % label)
    except Exception as ex:      # noqa: BLE001
        out.append("%s: ERROR %s: %s" % (label, type(ex).__name__, ex))


def main():
    from PySide6.QtCore import QCoreApplication
    app = QCoreApplication(sys.argv)
    mode = sys.argv[1] if len(sys.argv) > 1 else "shared"
    if mode == "own":
        for k in (1, 2):
            th = threading.Thread(target=scene, args=("one thread per scene, scene %d" % k,)); th.start(); th.join()
    else:
        import echtzeit_player as ep
        for k in (1, 2, 3):
            z = ep.Zeichner({}, None); z.run = (lambda k=k: scene("shared drawing thread, scene %d" % k)); z.start(); z.wait(10000)
    with open(APP.parent / "Berichte" / "GL_Thread_Test.txt", "a", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
