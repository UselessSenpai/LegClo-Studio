"""Watch app: play a character voice like the game's voice list (CharacterVoice.csv: CueSheetName + CueName 1..3).

The cue sheet is resource/sound/native/chs/<sheet>.acb.bytes (Unity bundle with the ACB as TextAsset); the cue's wave number comes from the ACB itself (acbcues.name_map,
real chain Cue -> Sequence -> Track -> Synth -> Waveform) and is decoded with vgmstream-cli into programme/watch_cache/voices.
A cue that the ACB does not contain is not played (message instead, no substitute).
"""
__version__ = "0.1.0"
import shutil
import subprocess
import threading
from pathlib import Path

APP = Path(__file__).resolve().parent
VOICE_CACHE = APP / "watch_cache" / "voices"


def _vgm():
    import paths
    return paths.tool("vgmstream-cli")      # only from Tools (first-start setup)


def acb_path(resource, sheet):
    for folder in ("chs", "adv", "chc"):      # voice list, voices of a scene, short voices of a character in a scene
        d = Path(resource) / "sound" / "native" / folder
        for name in (sheet + ".acb.bytes", sheet + ".acb"):
            if (d / name).is_file():
                return d / name
        if d.is_dir():      # scripts do not always spell the name like the file
            for p in d.iterdir():
                if p.name.lower() in (sheet.lower() + ".acb.bytes", sheet.lower() + ".acb"):
                    return p
    return None


_ONE = threading.RLock()


def wav(resource, sheet, cue):
    """WAV file of one cue (decoded once, then cached). Raises RuntimeError with the reason. One at a time: two requests for the same file at once (quick clicks) got into each other's way, and one of them failed."""
    with _ONE: return _wav(resource, sheet, cue)


def _wav(resource, sheet, cue):
    out = VOICE_CACHE / sheet / (cue + ".wav")
    if out.is_file() and out.stat().st_size > 44:
        return out
    acb = acb_path(resource, sheet)
    if not acb:
        raise RuntimeError("cue sheet %s missing in resource\\sound\\native" % sheet)
    import acbcues
    m = acbcues.name_map(str(acb))
    if m and cue not in m:      # as in story_render._VoiceLen: upper and lower case do not matter, and an ending may be missing if only one cue begins like this
        near = [k for k in m if k.lower() == cue.lower()] or [k for k in m if k.lower().startswith(cue.lower() + "_")]
        if len(near) == 1: return _wav(resource, sheet, near[0])
    if not m or cue not in m:
        raise RuntimeError("cue %s is not in %s" % (cue, acb.name))
    vg = _vgm()
    if not vg:
        raise RuntimeError("vgmstream-cli missing in Tools\\vgmstream - run the setup (start Watch again)")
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
