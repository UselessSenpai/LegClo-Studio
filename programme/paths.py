"""Where everything is - one place for Studio, Watch and the engine (17.12.).

Install folder (this repository):
  GameData/   the user drops the game's data folder here (com.dmm.johren.*legeclo*, containing files/resource) - found automatically
  Tools/      external programs, downloaded by the first-start setup (uv, Python, ffmpeg, vgmstream, node); the only place they are taken from
  Daten/      program data (Watch texts, master tables, Studio state)
  _Temp/      temporary work folders (deleted after use)
  programme/  the program
Nothing outside the install folder is used.
"""
import os
from pathlib import Path

APP = Path(__file__).resolve().parent          # programme/
INSTALL = APP.parent                           # install folder (repository root)
GAME_DATA = INSTALL / "GameData"
TOOLS = INSTALL / "Tools"
DATA = INSTALL / "Daten"
TEMP = INSTALL / "_Temp"
MASTER_ZIP = DATA / "Master" / "Master_Tabellen.zip"

# programs the setup downloads: name -> sub folder of Tools (the exe is searched below it)
TOOL_EXES = {"ffmpeg": "ffmpeg", "ffprobe": "ffmpeg", "vgmstream-cli": "vgmstream", "node": "node", "uv": "uv", "adb": "adb"}


def _is_resource(p):
    return (p / "fileInfo").is_file() and (p / "adv").is_dir()


def game_folders():
    """Game data folders in GameData (any publisher: com.dmm.johren.ntk.legeclo, .en., .el_en. ...), each = the folder that contains files/resource."""
    out = []
    if GAME_DATA.is_dir():
        for d in sorted(GAME_DATA.iterdir()):
            if d.is_dir() and _is_resource(d / "files" / "resource"):
                out.append(d)
    return out


def resource_dir(configured=None):
    """The game's resource folder: the game data in GameData first (found automatically), else a configured folder if it is valid. None if neither."""
    for d in game_folders():
        return d / "files" / "resource"
    if GAME_DATA.is_dir():      # also accept the resource folder itself dropped into GameData
        for d in [GAME_DATA] + [x for x in GAME_DATA.iterdir() if x.is_dir()]:
            if _is_resource(d):
                return d
    if configured and _is_resource(Path(configured)):
        return Path(configured)
    return None


def tool(name):
    """Full path of an external program from Tools (None if the setup has not downloaded it)."""
    sub = TOOLS / TOOL_EXES.get(name, name)
    if not sub.is_dir():
        return None
    exe = name + (".exe" if os.name == "nt" else "")
    hit = next(iter(sorted(sub.rglob(exe))), None)
    return str(hit) if hit else None


def tool_dirs():
    """Folders of all downloaded programs (for PATH of sub processes)."""
    out = []
    for n in TOOL_EXES:
        t = tool(n)
        if t and str(Path(t).parent) not in out:
            out.append(str(Path(t).parent))
    return out


def tool_env(env=None):
    """Environment with the Tools folders in front of PATH (sub processes find ffmpeg etc. only there)."""
    e = dict(os.environ if env is None else env)
    e["PATH"] = os.pathsep.join(tool_dirs() + [e.get("PATH", "")])
    return e


def missing_tools(names=("ffmpeg", "ffprobe", "vgmstream-cli", "node")):
    return [n for n in names if not tool(n)]
