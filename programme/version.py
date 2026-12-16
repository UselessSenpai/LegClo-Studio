"""Versionen: Gesamtversion des Studios und Version jedes Programms.
Regel: Bei jeder Aenderung an einer Datei deren __version__ erhoehen und in Aenderungen.txt eintragen."""
import re
from pathlib import Path

__version__ = "6.2.3"
STUDIO_VERSION = "6.4.0-test"
APP = Path(__file__).resolve().parent


def module_versions():
    """Liest __version__ jeder Programmdatei direkt aus dem Text (ohne Import)."""
    out = {}
    for p in sorted(APP.glob("*.py")):
        try:
            m = re.search(r'^__version__\s*=\s*"([^"]+)"', p.read_text(encoding="utf-8", errors="replace"), flags=re.M)
        except OSError:
            continue
        out[p.name] = m.group(1) if m else "-"
    return out


def summary():
    v = module_versions()
    return "LegeClo Studio %s  |  " % STUDIO_VERSION + ", ".join("%s %s" % (k[:-3], x) for k, x in v.items() if k != "version.py")
