"""Watch app: play a character voice like the game's voice list (CharacterVoice.csv: CueSheetName + CueName 1..3).

The cue sheet is resource/sound/native/chs/<sheet>.acb.bytes (Unity bundle with the ACB as TextAsset); the cue's wave number comes from the ACB itself (acbcues.name_map,
real chain Cue -> Sequence -> Track -> Synth -> Waveform) and is decoded with vgmstream-cli into programme/watch_cache/stimmen.
A cue that the ACB does not contain is not played (message instead, no substitute).
"""
__version__ = "1.0.0"
import shutil
import subprocess
from pathlib import Path

APP = Path(__file__).resolve().parent
VOICE_CACHE = APP / "watch_cache" / "stimmen"


def _vgm():
    import os
    try:
        import studio_core
        path = os.pathsep.join(studio_core.tool_dirs()) + os.pathsep + os.environ.get("PATH", "")
    except Exception:      # noqa: BLE001
        path = os.environ.get("PATH", "")
    tools = APP / "tools"
    if tools.is_dir():
        path = os.pathsep.join([str(tools)] + [str(p) for p in tools.glob("*") if p.is_dir()]) + os.pathsep + path
    return shutil.which("vgmstream-cli", path=path)


def acb_path(resource, sheet):
    for rel in ("sound/native/chs/%s.acb.bytes" % sheet, "sound/native/chs/%s.acb" % sheet):
        p = Path(resource) / rel
        if p.is_file():
            return p
    return None


def wav(resource, sheet, cue):
    """WAV file of one cue (decoded once, then cached). Raises RuntimeError with the reason."""
    out = VOICE_CACHE / sheet / (cue + ".wav")
    if out.is_file() and out.stat().st_size > 44:
        return out
    acb = acb_path(resource, sheet)
    if not acb:
        raise RuntimeError("cue sheet %s missing in resource\\sound\\native\\chs" % sheet)
    import acbcues
    m = acbcues.name_map(str(acb))
    if not m or cue not in m:
        raise RuntimeError("cue %s is not in %s" % (cue, acb.name))
    vg = _vgm()
    if not vg:
        raise RuntimeError("vgmstream-cli not found (programme\\tools)")
    out.parent.mkdir(parents=True, exist_ok=True)
    raw = out.parent / (sheet + ".acb")      # the resource file is a Unity bundle (TextAsset): the ACB inside it, as vgmstream reads it
    if not raw.is_file():
        d = acbcues.acb_bytes(str(acb))
        if not d:
            raise RuntimeError("no ACB inside %s" % acb.name)
        raw.with_suffix(".tmp").write_bytes(d); raw.with_suffix(".tmp").replace(raw)
    tmp = out.with_suffix(".tmp.wav")
    r = subprocess.run([vg, "-s", str(m[cue]), "-o", str(tmp), str(raw)], capture_output=True, text=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0 or not tmp.is_file():
        raise RuntimeError("vgmstream: %s" % (r.stderr or r.stdout).strip()[:200])
    tmp.replace(out)
    return out
