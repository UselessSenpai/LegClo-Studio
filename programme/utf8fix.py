"""Textausgabe von Unterprozessen (ffprobe, adb, node ...) immer als UTF-8 lesen, unlesbare Bytes ersetzen.
Ohne das nimmt Windows cp1252 und der Reader-Thread bricht bei Bytes wie 0x81 mit UnicodeDecodeError ab."""
import subprocess

if not getattr(subprocess.Popen, "_utf8fix", False):
    _orig = subprocess.Popen.__init__

    def _init(self, *a, **k):
        if k.get("text") or k.get("universal_newlines") or k.get("encoding") or k.get("errors"):
            k.setdefault("encoding", "utf-8")
            k.setdefault("errors", "replace")
        _orig(self, *a, **k)

    subprocess.Popen.__init__ = _init
    subprocess.Popen._utf8fix = True
