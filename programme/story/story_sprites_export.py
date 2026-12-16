"""Schneidet die Sprites der Charakter-Story-Seite aus data.unity3d (APK) einzeln als PNG aus (nur lesen).
  python story_sprites_export.py --root "D:\\Download\\LegeClo Project"
Ausgabe: Engine_Test\\Viewer_Assets\\story\\<Name>.png + story_namen.txt (Name, Groesse, Atlas)."""
import argparse, re, sys
from pathlib import Path

NAMEN = re.compile(r"^(CharaStory|Tab(Story|Voice|Gift)|ui_font_|TextStoryPlate|StoryButton|StoryOnly|Episode|NormalVoice|ActiveVoice|reprint_story|VoicePlay|Story)", re.I)


def sicher(n):
    return re.sub(r'[\\/:*?"<>|]', "_", n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    a = ap.parse_args()
    root = Path(a.root)
    du = root / "legeclo-x_95" / "assets" / "bin" / "Data" / "data.unity3d"
    if not du.exists():
        sys.exit(f"nicht gefunden: {du}")
    import UnityPy
    env = UnityPy.load(str(du))
    # Atlas-Mitglieder (UIStoryAtlas)
    im_atlas = set()
    for o in env.objects:
        if o.type.name == "SpriteAtlas":
            try:
                d = o.read()
                if "Story" in (d.m_Name or ""):
                    for ps in getattr(d, "m_PackedSprites", []):
                        try:
                            im_atlas.add(ps.path_id if hasattr(ps, "path_id") else ps.get_obj().path_id)
                        except Exception:
                            pass
            except Exception:
                pass
    out = root / "Engine_Test" / "Viewer_Assets" / "story"
    out.mkdir(parents=True, exist_ok=True)
    zeilen = []
    n = 0
    for o in env.objects:
        if o.type.name != "Sprite":
            continue
        try:
            s = o.read()
            nm = s.m_Name
        except Exception:
            continue
        atlas = o.path_id in im_atlas
        if not (NAMEN.search(nm or "") or atlas):
            continue
        try:
            im = s.image
        except Exception as e:  # noqa: BLE001
            zeilen.append(f"FEHLER {nm}: {e}")
            continue
        f = out / (sicher(nm) + ".png")
        k = 1
        while f.exists():
            k += 1
            f = out / (sicher(nm) + f"__{k}.png")
        im.save(f)
        n += 1
        zeilen.append(f"{nm}\t{im.size[0]}x{im.size[1]}\t{'UIStoryAtlas' if atlas else ''}")
    (out.parent / "story_namen.txt").write_text("\n".join(sorted(zeilen)) + "\n", encoding="utf-8")
    print(f"{n} Sprites -> {out}  (Liste: story_namen.txt, im Atlas: {len(im_atlas)})")


if __name__ == "__main__":
    main()
