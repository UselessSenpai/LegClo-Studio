"""Portable Node.js (nur fuer die Spine-Posen der Story-Szenen) - kein Admin noetig. Laedt einmalig nach programme/tools/node."""
import io, shutil, sys, urllib.request, zipfile
from pathlib import Path
VER = "v22.11.0"
def ensure_node():
    if shutil.which("node"):
        return shutil.which("node")
    dst = Path(__file__).resolve().parent.parent / "tools" / "node"
    exe = dst / "node.exe"
    if exe.exists():
        return str(exe)
    url = f"https://nodejs.org/dist/{VER}/node-{VER}-win-x64.zip"
    print("Lade portables Node.js (einmalig, ca. 30 MB):", url, flush=True)
    data = urllib.request.urlopen(url, timeout=120).read()
    dst.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for n in z.namelist():
            if n.endswith("/node.exe"):
                exe.write_bytes(z.read(n))
                break
    return str(exe) if exe.exists() else None
if __name__ == "__main__":
    print(ensure_node())
