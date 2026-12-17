"""Portable Node.js (only for the Spine poses of the story scenes), no admin rights. Downloads once into Tools/node (called by the first-start setup)."""
import io, sys, urllib.request, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import paths
VER = "v22.11.0"
URL = f"https://nodejs.org/dist/{VER}/node-{VER}-win-x64.zip"


def ensure_node(progress=print):
    t = paths.tool("node")
    if t:
        return t
    dst = paths.TOOLS / "node"
    exe = dst / "node.exe"
    progress("Downloading Node.js %s: %s" % (VER, URL))
    data = urllib.request.urlopen(URL, timeout=300).read()
    dst.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for n in z.namelist():
            if n.endswith("/node.exe"):
                exe.write_bytes(z.read(n))
                break
    return str(exe) if exe.exists() else None


if __name__ == "__main__":
    print(ensure_node())
