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
  SimulationEvent/SimulationEvent.csv         ContentType 1 = scenes during a battle (album player SetAdvId 0x2899aa8: _komagekiIdList; the name does not matter)
  Event/Event.csv + Event/ReEventGroup.csv    Reprint events (name, release text, summary, logo, background, event character)
Scene order of one album entry = the game's album player (AlbumPlayerPageBehaviour): before-ADV list, komageki list, after-ADV list.

Japanese-only entries: Data/Watch_Texts/watch_jp.json, made once from the master tables of the Japanese version (same tables, same columns; the tables themselves are not
part of the program). It holds only what the global tables do not have; watch_extra.py uses an entry when its scenes are in the game folder.

Usage: python watch_texts.py [Master_Tables.zip] [output folder]
       python watch_texts.py --jp <zip with the Japanese tables>
       python watch_texts.py --originals <zip with the Japanese tables> [folder]      (Japanese texts of all pages for LegeClo Translate)
"""
__version__ = "0.1.10"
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
FILE_JP = "watch_jp.json"


class Tables:
    """Tables of a zip file; the tables may lie in a folder of the zip (master/...)."""
    def __init__(self, zpath):
        self.z = zipfile.ZipFile(zpath); n = next((x for x in self.z.namelist() if x.endswith("Quest/Album.csv")), "Quest/Album.csv"); self.top = n[:-len("Quest/Album.csv")]

    def rows(self, name):
        """[dict(column -> value)] for every data row (row 0 = Japanese header, row 1 = English header)."""
        with self.z.open(self.top + name) as f:
            r = list(csv.reader(io.TextIOWrapper(f, encoding="utf-8-sig")))
        h = r[1]
        return [dict(zip(h, x)) for x in r[2:]]


def _komageki(sim, battle):
    """Komageki scenes of a battle in UniqueId order (SimulationEvent ContentType 1; the older ones have names without _koma)."""
    out = []
    for r in sim.get(battle, []):
        v = r["ContentValue"]
        if r["ContentType"] == "1" and v and v not in out:
            out.append(v)
    return out


def _quest_scenes(q, sim):
    """Scenes of one quest like the album player: before, komageki of its battle, after (empty fields skipped)."""
    out = []
    for v in [q.get("NormalAdvBeforeId", "")] + _komageki(sim, q.get("BattleId", "")) + [q.get("NormalAdvAfterId", "")]:
        if v and v not in out:
            out.append(v)
    return out


def _event_scenes(e, quests, sim):
    """Scenes of an event in game order and its episodes [[number, [scenes]], ...]. The game shows one episode per quest: the scenes before, during and after its battle.
    The number stands at the end of the quest's name; quests without a scene of their own (only a battle, or the same quest at another difficulty) are no episode."""
    scenes = [e["AdvId"]] if e.get("AdvId") else []; parts = []
    for q in quests:
        l = [s for s in _quest_scenes(q, sim) if s not in scenes]
        if l:
            m = re.search(r"(\d+)\D*$", q["Name"]); scenes += l; parts.append([int(m.group(1)) if m else len(parts) + 1, l])
    return scenes, parts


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
            v = {"name": r["VoiceName"].strip(), "sheet": r["CueSheetName"], "parts": parts}
            if r["VoiceType"] in ("4", "5"): v["tap"] = [r["StartDateTime"], r["EndDateTime"]] if r["VoiceType"] == "5" else []      # said when the character is tapped: My Page always, Season on its days (GetMyPageSeasonVoice 0x2c10e38)
            voices[r["CharacterID"]].append((int(r["Index"] or 0), v))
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
                     "records": [t for _, t in sorted(prof.get(cid, []))] or [t for t in [c.get("Explanation", "")] if t]})      # Legend Record 1 to 3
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
    group = {}      # the chapters of a group (AlbumGroupId, one picture) share a summary. In the English tables Ch.5 to Ch.8 have the one of the group before; the Japanese ones have that of Ch.4
    for r in T.rows("Quest/Album.csv"):
        key = {("1", "1"): "main1", ("1", "2"): "main2"}.get((r["QuestType"], r["Part"])) if r["QuestType"] == "1" else ("sub" if r["QuestType"] == "2" else None)
        if not key:
            continue
        q = quests.get(r["QuestId"], {})
        theater[key].append({"no": r["SctionId"], "title": r["Title"], "summary": group.setdefault((key, r["AlbumGroupId"]), r["Summary"]), "thumb": r["ThumbnailImageId"], "screen": r["ScreenImageId"],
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
        scenes, parts = _event_scenes(e, eq.get(e["QuestGroupId"], []), sim)
        m = re.match(r"(\d{4})", g["ReleaseDateText"])
        reprint.setdefault(m.group(1) if m else "", []).append({
            "id": e["EventId"], "name": e["EventName"], "release": g["ReleaseDateText"], "summary": g["Summary"], "group": g["ReleaseGroupDateText"],
            "logo": e["LogoResourceId"], "bg": e["BgResourceId"], "chara": e["CharacterId"], "prefab": e["PrefabPath"], "scenes": scenes, "parts": parts})

    # ---- events the game never listed under Reprint Events: put in their place by the start date of the event table ----
    done = {e["id"] for l in reprint.values() for e in l}; seen = {s for l in reprint.values() for e in l for s in e["scenes"]}
    flat = [e for l in reprint.values() for e in l]
    for e in sorted(events.values(), key=lambda r: r["EventId"]):
        if e["EventId"] in done:
            continue
        scenes, parts = _event_scenes(e, eq.get(e["QuestGroupId"], []), sim)
        if any(s.startswith("sc_") and s not in seen for s in scenes):
            seen.update(scenes)
            flat.append({"id": e["EventId"], "name": e["EventName"], "release": "", "summary": "", "group": "", "logo": e["LogoResourceId"], "bg": e["BgResourceId"], "chara": e["CharacterId"], "prefab": e["PrefabPath"], "scenes": scenes, "parts": parts})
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


def _versions(chars, own):
    """Version label of the characters in own: the part of the scene name behind what all characters of the same name have in common (cs_littley_legend, cs_littley_mizugi -> mizugi)."""
    byname = collections.defaultdict(list)
    for c in chars: byname[c["name"]].append(c["base"].split("_")[1:])
    for c in own:
        l = byname[c["name"]]; n = 0
        while all(len(x) > n and x[n] == l[0][n] for x in l): n += 1
        c["version"] = "_".join(c["base"].split("_")[1:][max(1, n):]) or "base" if len(l) > 1 else "base"


def extract_jp(zjp, out=OUT_DEFAULT, zpath=ZIP_DEFAULT):
    """Texts of the entries that only the Japanese version has -> watch_jp.json. Names of characters and voice lines that also exist in English are taken over in English
    (same character id / same line number in both versions); a character without an English name gets the name of its files with the Japanese name behind it."""
    import tempfile
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        extract(zpath, a); extract(zjp, b); (gm, gt, gr), (jm, jt, jr) = ([json.loads((Path(d) / f).read_text(encoding="utf-8")) for f in FILES] for d in (a, b))
    known = {s.lower() for l in gt.values() for e in l for s in e["scenes"]} | {s.lower() for l in gr.values() for e in l for s in e["scenes"]}; new = lambda e: bool(e["scenes"]) and not any(s.lower() in known for s in e["scenes"])
    chapters = [dict(e, no="Ch." + re.match(r"\d+", e["no"]).group(0), jp=True) for e in jt["main2"] if new(e)]
    events = []; dates = {e["EventId"]: e for e in Tables(zjp).rows("Event/Event.csv")}; day = lambda s: "-".join(x.zfill(2) for x in re.findall(r"\d+", s)[:3])
    for e in (e for l in jr.values() for e in l if new(e)): d = dates[e["id"]]; events.append(dict(e, release="%s ~ %s (Japan)" % (day(d["Start"]), day(d["End"])), jp=True))
    G, J = Tables(zpath), Tables(zjp); english = {}; line = collections.defaultdict(collections.Counter); jname = {r["CharacterID"]: r["CharacterName"] for r in J.rows("Character/Character.csv")}
    for r in G.rows("Character/Character.csv"):
        if jname.get(r["CharacterID"]) and r["CharacterName"].strip(): english.setdefault(jname[r["CharacterID"]], collections.Counter())[r["CharacterName"].strip()] += 1
    jv = {(r["CharacterID"], r["Index"]): r["VoiceName"].strip() for r in J.rows("Character/CharacterVoice.csv")}
    for r in G.rows("Character/CharacterVoice.csv"):
        n = jv.get((r["CharacterID"], r["Index"]))
        if n and r["VoiceName"].strip(): line[n][r["VoiceName"].strip()] += 1
    have = {c["base"].lower() for c in gm}; chars = [c for c in jm if c["base"].lower() not in have]
    for c in chars:
        files = " ".join(x.capitalize() for x in c["base"].split("_")[1:]); c["jp"] = True
        c["name"] = english[c["name"]].most_common(1)[0][0] if c["name"] in english else "%s (%s)" % (files, c["name"]) if c["name"] else files
        for v in c["voices"]: v["name"] = line[v["name"]].most_common(1)[0][0] if v["name"] in line else v["name"]
    more = {}; own = {c["base"].lower(): {q["cue"] for v in c["voices"] for q in v["parts"]} for c in gm}      # voice lines of a known character that only the Japanese version has (Asklepios: Engage Voice 1 to 3)
    for c in jm:
        l = [v for v in c["voices"] if not any(q["cue"] in own[c["base"].lower()] for q in v["parts"])] if own.get(c["base"].lower()) else []
        if l: more[c["base"]] = [dict(v, name=line[v["name"]].most_common(1)[0][0] if v["name"] in line else v["name"]) for v in l]
    _versions(gm + chars, chars); p = Path(out) / FILE_JP; p.write_text(json.dumps({"chapters": chapters, "events": events, "characters": chars, "voices": more}, ensure_ascii=False, indent=0), encoding="utf-8")
    return len(chapters), len(events), len(chars)


def originals(zjp, out):
    """Japanese texts of the pages for LegeClo Translate -> out/page_texts.json. Every text is found by the number or file name both versions share (scene, sound, quest, event), never by its place in a list.
    The file is part of the program (Translate/Originals); the tables themselves are not."""
    import tempfile
    with tempfile.TemporaryDirectory() as b: extract(zjp, b); main, theater, reprint = (json.loads((Path(b) / f).read_text(encoding="utf-8")) for f in FILES)
    d = {"characters": {}, "chapters": {}, "events": {}}
    for c in main:
        d["characters"][c["base"].lower()] = {"name": c["name"], "records": c["records"], "episodes": {e["adv"].lower(): e["title"] for e in c["episodes"]}, "voices": {q["cue"].lower(): [v["name"], q["text"]] for v in c["voices"] for q in v["parts"]}}
    for l in theater.values():
        for e in l: d["chapters"][e["quest"]] = {"title": e["title"], "summary": e["summary"]}
    for l in reprint.values():
        for e in l: d["events"][e["id"]] = {"name": e["name"], "summary": e["summary"]}
    p = Path(out) / "page_texts.json"; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(d, ensure_ascii=False, indent=0), encoding="utf-8")
    return len(d["characters"]), len(d["chapters"]), len(d["events"])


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
    if sys.argv[1:2] == ["--originals"]:      # --originals <zip with the Japanese tables> [folder]
        print("Japanese page texts: %d characters, %d chapters, %d events" % originals(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else paths.INSTALL / "Translate" / "Originals")); raise SystemExit
    if sys.argv[1:2] == ["--jp"]:
        print("Japanese only: %d chapters, %d events, %d characters" % extract_jp(sys.argv[2])); raise SystemExit
    z = Path(sys.argv[1]) if len(sys.argv) > 1 else ZIP_DEFAULT
    o = Path(sys.argv[2]) if len(sys.argv) > 2 else OUT_DEFAULT
    print("characters %d, theater entries %d, reprint events %d" % extract(z, o))
