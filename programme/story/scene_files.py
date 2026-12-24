"""Fetch the picture files of one scene from the game folder into a temporary export folder (LegeClo Translate: no sound track, no pre-check, no rendering).
Call: scene_files.py <script> <project folder> <export folder> <resource> <width> <height>. Runs as an own process, so that the window stays quick. Prints what is missing."""
__version__ = "0.1.0"
import os
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent)]


def still_pictures_only(s):
    """A missing voice file does not stop a still picture: its length only matters for the sound track, which is not made here."""
    real = s._VoiceLen.get
    if getattr(real, "still", False): return
    def get(self, v, default=None):
        r = real(self, v, default); return 0.0 if r is None and v else r
    get.still = True; s._VoiceLen.get = get


def main(script, root, export, resource, w, h):
    import paths
    import story_assets
    import story_render as s
    os.environ["PATH"] = os.pathsep.join(paths.tool_dirs() + [os.environ.get("PATH", "")])
    s.set_root(root); s.set_export(export); s.set_res(resource); s.set_size(int(w), int(h)); s.ensure_node(); still_pictures_only(s)
    for m in story_assets.ensure(script, s.ROOT, resource, lambda x: print(x, flush=True), sound=False):
        if not m.startswith(("Voices", "Character voice", "Sound effect", "Card sound", "Battle sound", "Music")): print("Missing: %s" % m, flush=True)


if __name__ == "__main__":
    try: main(*sys.argv[1:7])
    except Exception as ex:      # noqa: BLE001  (the window shows the reason and works on without the picture)
        print("Stopped: %s: %s" % (type(ex).__name__, ex), flush=True); sys.exit(3)
