"""Where everything is - one place for Studio, Watch and the engine (17.12.).

Install folder (this repository):
  GameData/   the user drops the game's data folder here (com.dmm.johren.*legeclo*, containing files/resource) - found automatically
  Tools/      external programs, downloaded by the first-start setup (uv, Python, ffmpeg, vgmstream, node); the only place they are taken from
  Data/       program data (Watch texts, master tables, Studio state)
  _Temp/      temporary work folders (deleted after use)
  programs/  the program
Nothing outside the install folder is used.
"""
import re
import os
from pathlib import Path

APP = Path(__file__).resolve().parent          # programs/
INSTALL = APP.parent                           # install folder (repository root)
GAME_DATA = INSTALL / "GameData"
TOOLS = INSTALL / "Tools"
DATA = INSTALL / "Data"
TEMP = INSTALL / "_Temp"
MASTER_ZIP = DATA / "Master" / "Master_Tables.zip"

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


# Names up to version 6.4.0-test -> names since 0.1.0-beta (relative to the install folder)
_OLD_FOLDERS = (("Daten", "Data"), ("Berichte", "Reports"))
_OLD_FILES = {"Handy_Text": "Phone_Text", "fileInfo_Handy": "fileInfo_Phone", "Master_Tabellen.zip": "Master_Tables.zip", "szenen_namen.txt": "scene_titles.txt",
              "Misch_fileInfo.json": "Mixed_fileInfo.json", "Skript_Pruefung.json": "Script_Check.json", "bot_targets_voll.txt": "bot_targets_full.txt",
              "produktion_fehler.txt": "production_errors.txt"}
_OLD_CACHES = (("figur", "figures"), ("stimmen", "voices"))


def _merge(src, dst):
    """Move src into dst without overwriting anything; what already exists in dst stays there, the old copy stays in src."""
    dst.mkdir(parents=True, exist_ok=True)
    for p in list(src.iterdir()):
        t = dst / _OLD_FILES.get(p.name, p.name)
        if p.is_dir() and t.is_dir():
            _merge(p, t)
        elif not t.exists():
            p.rename(t)
    if not any(src.iterdir()):
        src.rmdir()


def _old_program_folder(root):
    """Up to 0.1.55-beta the program folder was called programme. Git moves the program files itself; what it does not know is brought along: the pictures and voices already converted. Python's own leftovers are removed, anything else stays."""
    old = root / "programme"
    if not old.is_dir() or old.is_symlink() or (old / "paths.py").exists(): return      # still a complete older version: not touched
    try:
        if (old / "watch_cache").is_dir(): _merge(old / "watch_cache", root / "programs" / "watch_cache")
        for d in sorted(old.rglob("__pycache__"), reverse=True):
            for f in d.glob("*.pyc"): f.unlink()
            if not any(d.iterdir()): d.rmdir()
        for n in ("encoder_detection.json", "kodierer_erkennung.json"): (old / n).unlink(missing_ok=True)      # found out again
        for d in sorted((x for x in old.rglob("*") if x.is_dir()), key=lambda x: len(x.parts), reverse=True):
            if not any(d.iterdir()): d.rmdir()
        if not any(old.iterdir()): old.rmdir()
    except OSError as ex:
        print("The old folder programme could not be cleared completely: %s" % ex, flush=True)


def _old_version_files(root):
    """A new version unpacked over an older folder: only the file Version_<version>.txt of the running version stays."""
    from version import STUDIO_VERSION
    if not (root / ("Version_%s.txt" % STUDIO_VERSION)).is_file(): return
    for f in root.glob("Version_*.txt"):
        if re.fullmatch(r"Version_\d+\.\d+\.\d+[-\w.]*\.txt", f.name) and f.name != "Version_%s.txt" % STUDIO_VERSION:
            try: f.unlink()
            except OSError: pass


def migrate(root=None):
    """Once after updating from 6.4.0-test: move the user's own data from the German folder names to the English ones. Never overwrites or deletes a file."""
    root = Path(root or INSTALL)
    _old_program_folder(root); _old_version_files(root)
    pairs = [(root / a, root / b) for a, b in _OLD_FOLDERS] + [(root / "programs" / "watch_cache" / a, root / "programs" / "watch_cache" / b) for a, b in _OLD_CACHES]
    for old, new in pairs:
        if old.is_dir() and not old.is_symlink():
            try:
                _merge(old, new)
            except OSError as ex:
                print("Could not move %s to %s completely: %s" % (old, new, ex), flush=True)
