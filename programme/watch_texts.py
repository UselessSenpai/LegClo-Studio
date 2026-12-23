"""Watch app: texts and scene lists from the game's master tables (nothing estimated, nothing typed in by hand).

Input : Data/Master/Master_Tables.zip (424 CSV tables of the game's master data; first data row = English header)
Output: Data/Watch_Texts/watch_main.json, watch_theater.json, watch_reprint.json

Sources (table -> what it gives):
  Story/StoryList.csv            StoryName + AdvResourceID (cs_<character>_NN) -> character story episodes; ButtonType 1..3 = plate A..C
  Character/CharacterStory.csv   StoryID -> CharacterID
  Character/Character.csv        CharacterName, Explanation, StandResourceID
  Character/CharacterProfileText Legend Record text (joined in Index order)
  Character/CharacterVoice.csv   VoiceName, CueSheetName, CueName(1..3), VoiceText(1..3), FaceType(1..3)
  Quest/Album.csv                Story Theater entries (QuestType 1 = main story with Part 1/2, 2 = sub story)
  Quest/MainQuest, SubQuest, EventQuest.csv   NormalAdvBeforeId / NormalAdvAfterId / BattleId of a quest
  SimulationEvent/SimulationEvent.csv         ContentType 1 + name *_koma = komageki of a battle (album player: _komagekiIdList)
  Event/Event.csv + Event/ReEventGroup.csv    Reprint events (name, release text, summary, logo, background, event character)
Scene order of one album entry = the game's album player (AlbumPlayerPageBehaviour): before-ADV list, komageki list, after-ADV list.

Usage: python watch_texts.py [Master_Tables.zip] [output folder]
"""
__version__ = "0.1.0"
import collections
import csv
import io
import json
import re
import sys
import zipfile
from pathlib import Path

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP))
import paths
ZIP_DEFAULT = paths.MASTER_ZIP      # 17.12.: master tables are part of the program (Data/Master); the personal save data is not
OUT_DEFAULT = paths.DATA / "Watch_Texts"
FILES = ("watch_main.json", "watch_theater.json", "watch_reprint.json")


class Tables:
    def __init__(self, zpath):
        self.z = zipfile.ZipFile(zpath)

    def rows(self, name):
        """[dict(column -> value)] for every data row (row 0 = Japanese header, row 1 = English header)."""
        with self.z.open(name) as f:
            r = list(csv.reader(io.TextIOWrapper(f, encoding="utf-8-sig")))
        h = r[1]
        return [dict(zip(h, x)) for x in r[2:]]


def _komageki(sim, battle):
    """Komageki scenes of a battle in UniqueId order (SimulationEvent ContentType 1, name ending in _koma)."""
    out = []
    for r in sim.get(battle, []):
        v = r["ContentValue"]
        if r["ContentType"] == "1" and v.endswith("_koma") and v not in out:
            out.append(v)
    return out


def _quest_scenes(q, sim):
    """Scenes of one quest like the album player: before, komageki of its battle, after (empty fields skipped)."""
    out = []
    for v in [q.get("NormalAdvBeforeId", "")] + _komageki(sim, q.get("BattleId", "")) + [q.get("NormalAdvAfterId", "")]:
        if v and v not in out:
            out.append(v)
    return out


def extract(zpath=ZIP_DEFAULT, out=OUT_DEFAULT):
    T = Tables(zpath)
    out = Path(out); out.mkdir(parents=True, exist_ok=True)

    # ---- Character story ----
    story = T.rows("Story/StoryList.csv")
    sid2char = {r["StoryID"]: r["CharacterID"] for r in T.rows("Character/CharacterStory.csv")}
    chars = {r["CharacterID"]: r for r in T.rows("Character/Character.csv")}
    prof = collections.defaultdict(list)
    for r in T.rows("Character/CharacterProfileText.csv"):
        prof[r["CharacterID"]].append((int(r["Index"] or 0), r["ProfileText"]))
    voices = collections.defaultdict(list)
    for r in T.rows("Character/CharacterVoice.csv"):
        parts = []
        for k in ("", "2", "3"):
            cue = r.get("CueName" + k, "").strip()
            if cue:
                parts.append({"cue": cue, "text": r.get("VoiceText" + k, ""), "face": r.get("FaceType" + k, "")})
        if r["VoiceName"].strip() and parts:
            voices[r["CharacterID"]].append((int(r["Index"] or 0), {"name": r["VoiceName"].strip(), "sheet": r["CueSheetName"], "parts": parts}))
    groups = collections.OrderedDict()
    for r in story:
        adv = r["AdvResourceID"]
        if not adv.startswith("cs_"):
            continue
        m = re.match(r"(cs_.+?)_(\d+)$", adv)
        groups.setdefault(m.group(1) if m else adv, []).append((int(m.group(2)) if m else 0, adv, r["StoryName"], r["StoryId"], int(r.get("ButtonType") or 1)))
    main = []
    for base, eps in groups.items():
        eps.sort()
        cid = sid2char.get(eps[0][3], "")
        c = chars.get(cid, {})
        main.append({"base": base, "cid": cid, "name": c.get("CharacterName", ""), "stand": c.get("StandResourceID", ""),
                     "episodes": [{"adv": a, "title": t, "button": b} for _, a, t, _s, b in eps],
                     "voices": [v for _, v in sorted(voices.get(cid, []), key=lambda x: x[0])],
                     "desc": " ".join(t for _, t in sorted(prof.get(cid, []))) or c.get("Explanation", "")})
    byname = collections.defaultdict(list)
    for r in main:
        byname[r["name"]].append(r)
    for rs in byname.values():      # version label = the part of the scene name that differs between characters of the same name (cs_jeanne_mizugi -> mizugi)
        toks = {r["base"]: r["base"].split("_")[1:] for r in rs}
        n = min(len(t) for t in toks.values())
        for r in rs:
            r["version"] = "_".join(toks[r["base"]][n:]) or "base"
    main.sort(key=lambda r: (r["name"].lower(), r["version"]))

    # ---- Story Theater ----
    sim = collections.defaultdict(list)
    for r in T.rows("SimulationEvent/SimulationEvent.csv"):
        sim[r["BattleId"]].append(r)
    for v in sim.values():
        v.sort(key=lambda r: int(r["UniqueId"] or 0))
    quests = {}
    for t in ("Quest/MainQuest.csv", "Quest/SubQuest.csv", "Quest/EventQuest.csv"):
        for r in T.rows(t):
            quests[r["QuestId"]] = r
    theater = {"main1": [], "main2": [], "sub": []}
    for r in T.rows("Quest/Album.csv"):
        key = {("1", "1"): "main1", ("1", "2"): "main2"}.get((r["QuestType"], r["Part"])) if r["QuestType"] == "1" else ("sub" if r["QuestType"] == "2" else None)
        if not key:
            continue
        q = quests.get(r["QuestId"], {})
        theater[key].append({"no": r["SctionId"], "title": r["Title"], "summary": r["Summary"], "thumb": r["ThumbnailImageId"], "screen": r["ScreenImageId"],
                             "quest": r["QuestId"], "scenes": _quest_scenes(q, sim)})

    # ---- Reprint events ----
    events = {r["EventId"]: r for r in T.rows("Event/Event.csv")}
    eq = collections.defaultdict(list)
    for r in T.rows("Quest/EventQuest.csv"):
        eq[r["QuestGroupId"]].append(r)
    reprint = collections.OrderedDict()
    for g in T.rows("Event/ReEventGroup.csv"):
        e = events.get(g["EventId"])
        if not e:
            continue
        scenes = [e["AdvId"]] if e.get("AdvId") else []
        for q in eq.get(e["QuestGroupId"], []):
            for s in _quest_scenes(q, sim):
                if s not in scenes:
                    scenes.append(s)
        m = re.match(r"(\d{4})", g["ReleaseDateText"])
        reprint.setdefault(m.group(1) if m else "", []).append({
            "id": e["EventId"], "name": e["EventName"], "release": g["ReleaseDateText"], "summary": g["Summary"], "group": g["ReleaseGroupDateText"],
            "logo": e["LogoResourceId"], "bg": e["BgResourceId"], "chara": e["CharacterId"], "scenes": scenes})

    # ---- events the game never listed under Reprint Events: put in their place by the start date of the event table ----
    done = {e["id"] for l in reprint.values() for e in l}; seen = {s for l in reprint.values() for e in l for s in e["scenes"]}
    flat = [e for l in reprint.values() for e in l]
    for e in sorted(events.values(), key=lambda r: r["EventId"]):
        if e["EventId"] in done:
            continue
        scenes = [e["AdvId"]] if e.get("AdvId") else []
        for q in eq.get(e["QuestGroupId"], []):
            scenes += [s for s in _quest_scenes(q, sim) if s not in scenes]
        if any(s.startswith("sc_") and s not in seen for s in scenes):
            seen.update(scenes)
            flat.append({"id": e["EventId"], "name": e["EventName"], "release": "", "summary": "", "group": "", "logo": e["LogoResourceId"], "bg": e["BgResourceId"], "chara": e["CharacterId"], "scenes": scenes})
    day = lambda s: "-".join(x.zfill(2) for x in re.findall(r"\d+", s)[:3])      # 2025/08/21 and 2025-08-21 occur
    dated = []; undated = []
    for e in flat:
        s, z = day(events[e["id"]]["Start"]), day(events[e["id"]]["End"])
        if s[:4] > "2100":      # placeholder date of an event that was never released: placed by its number behind the last released one
            e["release"] = ""; undated.append(e); continue
        if not e["release"].startswith(s): e["release"] = "%s ~ %s held" % (s, z)      # not listed by the game, or the list names the wrong year (events 71 to 78)
        dated.append((s, e))
    dated.sort(key=lambda x: x[0]); reprint = collections.OrderedDict()
    for s, e in dated: reprint.setdefault(s[:4], []).append(e)
    if undated: reprint[list(reprint)[-1] if reprint else ""] += undated

    for name, data in zip(FILES, (main, theater, reprint)):
        tmp = out / (name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=0), encoding="utf-8")
        tmp.replace(out / name)
    return len(main), sum(len(v) for v in theater.values()), sum(len(v) for v in reprint.values())


def ensure(zpath=ZIP_DEFAULT, out=OUT_DEFAULT):
    """Texts present? Else build them from the master tables when the zip exists. Returns the output folder or None."""
    out = Path(out)
    if all((out / f).is_file() for f in FILES):
        return out
    if Path(zpath).is_file():
        extract(zpath, out)
        return out
    return None


if __name__ == "__main__":
    z = Path(sys.argv[1]) if len(sys.argv) > 1 else ZIP_DEFAULT
    o = Path(sys.argv[2]) if len(sys.argv) > 2 else OUT_DEFAULT
    print("characters %d, theater entries %d, reprint events %d" % extract(z, o))
