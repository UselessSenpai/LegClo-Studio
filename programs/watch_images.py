"""Watch app: pictures straight from the game files (nothing drawn by hand).

- UI sprites by name from the APK, with the sprite's 9-slice border (m_Border): shipped in programs/watch_assets (cut from
  legeclo-x_95/assets/bin/Data/data.unity3d; rebuilt only if missing and the APK data lies in GameData/legeclo-x_95).
- Textures from resource bundles (album thumbnails, event logos, backgrounds), found by the game's own file list (resource/fileInfo).
Resource textures are cached as PNG in programs/watch_cache/ (not published; rebuilt from the game files when missing).
QImage only (thread-safe); the window turns them into QPixmap.
"""
__version__ = "0.1.1"
import json
import threading
from pathlib import Path

from PySide6.QtGui import QImage

from unity_names import md4 as _md4

APP = Path(__file__).resolve().parent
CACHE = APP / "watch_cache"           # textures from the user's resource folder (not published, rebuilt when missing)
ASSETS = APP / "watch_assets"         # UI sprites cut from the APK (part of the program; rebuilt from data.unity3d only when missing)

# every UI sprite the Watch pages use (names as in the game's atlases)
SPRITES = """CommonButtonReturn CommonHeaderTitleLine CharaListPlate01_rep CharaStoryEpisodeListPlateA CharaStoryEpisodeListPlateB CharaStoryEpisodeListPlateC
NormalVoicePlate ActiveVoicePlate
ui_tab_white_02 ui_tab_red_02 ui_icon_episode_on ui_icon_episode_off ui_font_episode_on ui_font_episode_off ui_icon_voice_on ui_icon_voice_off
ui_font_voice_on ui_font_voice_off ButtonConfigIcon ui_Album_btn reprint_event_list_button ui_tab_legend_01 ui_icon_legend_on ui_font_legend01_on
ui_font_legend01_off ui_font_legend02_on ui_font_legend02_off ui_font_legend03_on ui_font_legend03_off ui_icon_legend_off ui_tab_legend_off ui_decoration_legend_02
SearchIcon CommonButtonClose CommonButtonAM CommonButtonBM CommonButtonCM CommonPlateLabelA ToggleSwitchOn ToggleSwitchOff ToggleSwitchButton
ui_window_legend ui_decoration_legend_01 CommonScrollBarPlateL2 CommonScrollBarL2 CommonSelectButton
ui_Album_curtain_L ui_Album_curtain_R ui_Album_main_1st_on ui_Album_main_1st_off ui_Album_main_2nd_on ui_Album_main_2nd_off ui_Album_sub_on ui_Album_sub_off
ui_Album_button ui_Album_Block_Btn ui_Album_dai ui_Album_Edge ui_Album_line ui_Album_Film_01 ui_Album_film_on ui_Album_button_Plate
reprint_pattern dot_pattern_side reevent_title_plate reprint_detail_icon masterrank_page_mask_01 reprint_event_baloon reprint_littly
reprint_littly_wing_left reprint_littly_wing_right reprint_label reprint_story_button Guild_Effect_LowerGradation CommonPlateWhite CommonSubPlateC02 TitleLogo TitleFont buttongamestart""".split()


class Images:
    def __init__(self, project, resource):
        self.du = Path(project) / "legeclo-x_95" / "assets" / "bin" / "Data" / "data.unity3d"
        self.res = Path(resource) if resource else None
        self.lock = threading.Lock()
        self.meta = {}
        self.img = {}
        self._fi = None; self._event_bg = {}
        (ASSETS / "sprites").mkdir(parents=True, exist_ok=True)
        (CACHE / "res").mkdir(parents=True, exist_ok=True)
        mp = ASSETS / "sprites.json"
        if mp.is_file():
            try:
                self.meta = json.loads(mp.read_text(encoding="utf-8"))
            except ValueError:
                self.meta = {}

    # ---- UI sprites (APK) ----
    def missing_sprites(self):
        return [n for n in SPRITES if n not in self.meta or not (ASSETS / "sprites" / (n + ".png")).is_file()]

    def build_sprites(self):
        """Missing sprites from data.unity3d into the cache (one pass over the APK data). Returns the names still missing."""
        missing = set(self.missing_sprites())
        if not missing:
            return []
        if not self.du.is_file():
            return sorted(missing)
        import UnityPy
        env = UnityPy.load(str(self.du))
        for f in env.assets:
            for _pid, o in f.objects.items():
                if o.type.name != "Sprite" or not missing:
                    continue
                try:
                    n = o.peek_name()
                except Exception:      # noqa: BLE001
                    n = None
                if n not in missing:
                    continue
                s = o.read()
                s.image.save(str(ASSETS / "sprites" / (n + ".png")))
                b = s.m_Border
                self.meta[n] = {"l": b.x, "b": b.y, "r": b.z, "t": b.w}
                missing.discard(n)
        (ASSETS / "sprites.json").write_text(json.dumps(self.meta), encoding="utf-8")
        return sorted(missing)

    def sprite(self, name):
        """(QImage, border dict l/t/r/b) or (None, None) when the sprite is not in the cache."""
        k = "s:" + name
        if k not in self.img:
            p = ASSETS / "sprites" / (name + ".png")
            self.img[k] = QImage(str(p)) if p.is_file() else None
        im = self.img[k]
        return (im, self.meta.get(name)) if im is not None and not im.isNull() else (None, None)

    def sharp(self, name):
        """The same sprite with twice as many points in each direction, or None (sprites_2x, enlarged once with a network for drawings; made by tools of the Rust player)."""
        k = "s2:" + name
        if k not in self.img: p = ASSETS / "sprites_2x" / (name + ".png"); self.img[k] = QImage(str(p)) if p.is_file() else None
        im = self.img[k]; one = self.sprite(name)[0]; return im if im is not None and one is not None and im.width() == one.width() * 2 and im.height() == one.height() * 2 else None

    # ---- resource bundles ----
    def fileinfo(self):
        if self._fi is None:
            self._fi = {}
            try:
                for x in json.load(open(self.res / "fileInfo", encoding="utf-8"))["List"]:
                    n = x["Name"]; self._fi.setdefault(n.rsplit("/", 1)[-1].lower(), []).append(n)
            except (OSError, ValueError, KeyError, TypeError):
                pass
        return self._fi

    def find(self, rid, folder=None, suffixes=(".png", ".mat")):
        """Path (relative to resource) of a resource id, from fileInfo; ordner = preferred folder prefix."""
        fi = self.fileinfo()
        for e in suffixes:
            hits = fi.get(rid.lower() + e, [])
            if folder:
                hits = sorted(hits, key=lambda h: not h.startswith(folder))
            if hits:
                return hits[0]
        return None

    def event_background(self, rid):
        """Background picture of an event (relative path). The older ones are materials of their own. The newer ones exist only as a template (background/prefabs/<id>.prefab) whose picture lies in
        another bundle; the template names that bundle by its internal name CAB-<MD4 of the bundle name>, so the file list of the game says exactly which picture it is."""
        rel = self.find(rid, "background/materials", (".mat", ".png"))
        if rel or not self.res: return rel
        if rid not in self._event_bg:
            self._event_bg[rid] = None; pre = self.find(rid, "background/prefabs", (".prefab",))
            try:
                import UnityPy
                for f in (UnityPy.load(str(self.res / pre)).assets if pre and (self.res / pre).is_file() else []):
                    for o in f.objects.values():
                        s = o.read_typetree().get("m_Sprite") if o.type.name == "MonoBehaviour" else None
                        if s and 0 < s["m_FileID"] <= len(f.externals):
                            cab = f.externals[s["m_FileID"] - 1].path.rsplit("CAB-", 1)[-1].lower()
                            self._event_bg[rid] = next((n for l in self.fileinfo().values() for n in l if n.startswith(("adv/back/", "background/", "adv/still/")) and _md4(n.lower().encode()) == cab), None)
            except Exception:  # noqa: BLE001  (no picture as before)
                pass
        return self._event_bg[rid]

    def res_image(self, rel):
        """First texture of a resource bundle as QImage (cached as PNG). None if missing/unreadable."""
        if not rel or not self.res:
            return None
        k = "r:" + rel
        with self.lock:
            if k in self.img:
                return self.img[k]
        out = CACHE / "res" / (rel.replace("/", "__") + ".png")
        im = QImage(str(out)) if out.is_file() else None
        if im is None or im.isNull():      # not there yet, or damaged (Watch ended while it was written): made anew
            src = self.res / rel
            if src.is_file():
                try:
                    import UnityPy
                    env = UnityPy.load(str(src))
                    tex = [o for o in env.objects if o.type.name == "Texture2D"]
                    spr = [o for o in env.objects if o.type.name == "Sprite"]
                    obj = (spr or tex)[0] if (spr or tex) else None
                    if obj is not None:
                        part = out.with_name("%s.%d.part.png" % (out.stem, threading.get_ident())); obj.read().image.save(str(part)); part.replace(out)
                        im = QImage(str(out))
                except Exception:      # noqa: BLE001  (unreadable bundle: no picture)
                    im = None
        if im is not None and im.isNull():
            im = None
        with self.lock:
            self.img[k] = im
        return im
