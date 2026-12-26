"""Versions: one version for LegeClo Studio and Watch (STUDIO_VERSION) and the version of each program file.
Rule: raise the __version__ of a file with every change to it. Every change is described in CHANGELOG_<version>.md, next to README.md and USER_GUIDE.md.
With a new STUDIO_VERSION also rename CHANGELOG_<version>.md and correct its link in README.md."""
import re
from pathlib import Path

__version__ = "0.1.0"
STUDIO_VERSION = "0.1.56-beta"      # new counting from the bug fixes of 23 Dec 2026 on (before: 6.4.0-test)
APP = Path(__file__).resolve().parent


def module_versions():
    """Reads __version__ of every program file directly from the text (without importing it)."""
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
