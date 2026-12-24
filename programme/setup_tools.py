"""First-start setup: downloads the external programs into Tools/ of the install folder (asks first). They are not part of the
repository (licences / size) and are only ever taken from Tools/.

  ffmpeg + ffprobe   video and audio (BtbN FFmpeg build, GPL)             Tools/ffmpeg
  vgmstream-cli      game sound (ACB/AWB) to WAV                          Tools/vgmstream
  node               Spine poses of the characters                         Tools/node
  adb                Android platform-tools (only Studio's phone sync)     Tools/adb      (optional)
Python and the Python packages come through uv (Tools/uv, Tools/python, Tools/uv-cache), set up by the start files.

Usage: python setup_tools.py --check            exit code 0 = everything there, 1 = something missing (names printed)
       python setup_tools.py --download [names]  download without asking (all missing required ones when no names)
       python setup_tools.py --gui [--studio]     dialog: shows what is missing and asks before downloading
"""
__version__ = "0.1.0"
import io
import os
import shutil
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP))
import paths      # noqa: E402

NODE_VER = "v22.11.0"
# name -> (sub folder in Tools, exes it provides, Windows download, approx. size MB, licence / source, required for)
TOOLS = {
    "ffmpeg": ("ffmpeg", ["ffmpeg", "ffprobe"], "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-n8.1-latest-win64-gpl-8.1.zip",      # 8.1: works with NVIDIA drivers from 570 on; the newest builds need 610, which GTX 900 and 1000 cards never get
               200, "FFmpeg (GPL), build by BtbN on GitHub", "Watch + Studio"),
    "vgmstream": ("vgmstream", ["vgmstream-cli"], "https://github.com/vgmstream/vgmstream/releases/latest/download/vgmstream-win64.zip",
                  10, "vgmstream (ISC licence), GitHub", "Watch + Studio"),
    "node": ("node", ["node"], "https://nodejs.org/dist/%s/node-%s-win-x64.zip" % (NODE_VER, NODE_VER),
             30, "Node.js %s (MIT), nodejs.org" % NODE_VER, "Watch + Studio"),
    "adb": ("adb", ["adb"], "https://dl.google.com/android/repository/platform-tools-latest-windows.zip",
            10, "Android SDK Platform-Tools (Google licence), dl.google.com", "Studio phone sync only"),
}
REQUIRED = ["ffmpeg", "vgmstream", "node"]
OTHER = {"ffmpeg": ["https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"]}      # taken if the first address no longer exists


def missing(names=None):
    """Tools (keys of TOOLS) whose programs are not in Tools/ yet."""
    return [n for n in (names or REQUIRED) if any(not paths.tool(e) for e in TOOLS[n][1])]


def _fetch(url, dst, progress):
    req = urllib.request.Request(url, headers={"User-Agent": "LegeClo-Setup"})
    with urllib.request.urlopen(req, timeout=60) as r, open(dst, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0); done = 0
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b); done += len(b)
            progress(done, total)


def download(name, progress=lambda d, t: None, url=None):
    """Download and unpack one tool into Tools/<sub>. Raises on failure; Tools/<sub> is only replaced when unpacking worked."""
    sub, exes, url_win, _mb, _lic, _for = TOOLS[name]
    if url is None and OTHER.get(name):
        for u in [url_win] + OTHER[name]:
            try: return download(name, progress, u)
            except urllib.error.HTTPError as ex:
                if ex.code != 404 or u == OTHER[name][-1]: raise
    url = url or url_win
    paths.TOOLS.mkdir(parents=True, exist_ok=True)
    tmpd = Path(tempfile.mkdtemp(prefix="dl_", dir=str(paths.TOOLS)))
    try:
        arc = tmpd / url.rsplit("/", 1)[-1].split("?")[0]
        _fetch(url, arc, progress)
        out = tmpd / "out"; out.mkdir()
        if arc.name.endswith(".zip"):
            with zipfile.ZipFile(arc) as z:
                z.extractall(out)
        else:
            with tarfile.open(arc) as t:
                t.extractall(out)
        if name == "node":      # only node.exe is needed (like before)
            hit = next(iter(sorted(out.rglob("node.exe"))), None) or next(iter(sorted(out.rglob("bin/node"))), None)
            keep = tmpd / "keep"; keep.mkdir()
            if hit:
                shutil.copy2(hit, keep / hit.name)
            out = keep
        for p in list(out.rglob("ffplay*")):      # not used by LegeClo (saves ~200 MB)
            p.unlink()
        dst = paths.TOOLS / sub
        if dst.exists():
            shutil.rmtree(dst)
        shutil.move(str(out), str(dst))
        if os.name != "nt":
            for p in dst.rglob("*"):
                if p.is_file() and p.name in exes:
                    p.chmod(0o755)
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)
    still = [e for e in exes if not paths.tool(e)]
    if still:
        raise RuntimeError("%s: %s not found after unpacking %s" % (name, ", ".join(still), url))


def gui(studio=False):
    """Dialog: what is missing, where it comes from, how big; downloads only after 'Download'. Returns True when everything needed is there."""
    from PySide6.QtCore import Qt, QThread, Signal
    from PySide6.QtWidgets import QApplication, QCheckBox, QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout
    app = QApplication.instance() or QApplication(sys.argv)
    names = REQUIRED + (["adb"] if studio else [])
    need = missing(names)
    if not need:
        return True

    class Worker(QThread):
        step = Signal(str, int); fertig = Signal(str)

        def __init__(self, todo):
            super().__init__(); self.todo = todo

        def run(self):
            err = []
            for n in self.todo:
                try:
                    download(n, lambda d, t, n=n: self.step.emit("%s: %.0f / %s MB" % (n, d / 1e6, ("%.0f" % (t / 1e6)) if t else "?"), int(d * 100 / t) if t else 0))
                except Exception as ex:      # noqa: BLE001
                    err.append("%s: %s" % (n, ex))
            self.fertig.emit("\n".join(err))

    d = QDialog(); d.setWindowTitle("LegeClo - first start setup"); d.setMinimumWidth(640); v = QVBoxLayout(d)
    v.addWidget(QLabel("<b>Programs that LegeClo needs are not installed yet.</b><br>They are downloaded into the <code>Tools</code> folder of LegeClo "
                       "(nothing is installed in Windows). Please choose and click <b>Download</b>."))
    boxes = {}
    for n in need:
        sub, exes, url, mb, lic, used = TOOLS[n]
        b = QCheckBox("%s  (~%d MB) - %s - for %s" % (n, mb, lic, used)); b.setChecked(n in REQUIRED); b.setToolTip(url); boxes[n] = b; v.addWidget(b)
    info = QLabel(""); info.setWordWrap(True); v.addWidget(info)
    bar = QProgressBar(); bar.setRange(0, 100); v.addWidget(bar)
    h = QHBoxLayout(); ok = QPushButton("Download"); no = QPushButton("Cancel"); h.addStretch(1); h.addWidget(ok); h.addWidget(no); v.addLayout(h)
    res = {"ok": False}

    def start():
        todo = [n for n, b in boxes.items() if b.isChecked()]
        if not todo:
            d.reject(); return
        ok.setEnabled(False); no.setEnabled(False)
        for b in boxes.values():
            b.setEnabled(False)
        w = Worker(todo); d._w = w
        w.step.connect(lambda s, p: (info.setText(s), bar.setValue(p)))

        def end(err):
            left = missing(REQUIRED)
            if err or left:
                info.setText("Download problem:\n%s\nStill missing: %s\nCheck the internet connection and start again." % (err, ", ".join(left) or "-"))
                no.setEnabled(True); no.setText("Close")
            else:
                res["ok"] = True; d.accept()
        w.fertig.connect(end); w.start()

    ok.clicked.connect(start); no.clicked.connect(d.reject)
    d.exec()
    return res["ok"] or not missing(REQUIRED)


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--check" in a:
        m = missing(REQUIRED + (["adb"] if "--studio" in a else []))
        print("missing: " + ", ".join(m) if m else "all tools present"); sys.exit(1 if m else 0)
    if "--download" in a:
        names = [x for x in a if x in TOOLS] or missing(REQUIRED)
        for n in names:
            print("downloading", n, flush=True); download(n, lambda d, t: None); print("  ok", flush=True)
        sys.exit(0)
    if "--gui" in a:
        sys.exit(0 if gui("--studio" in a) else 1)
    print(__doc__)
