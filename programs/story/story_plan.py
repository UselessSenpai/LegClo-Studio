"""Ablaufplan einer Story-Szene VOR der Produktion: alles, was fuer das Video noetig ist, mit Datei-Belegen.
Liefert (Markdown-Text, Liste fehlender Pflicht-Dateien). Die Zeiten sind die des Renderers (Text: Formel, Stimme darueber hinaus)."""
from pathlib import Path
import re

POS = {3: "links", 4: "centre", 5: "rechts", 6: "far right", 8: "far left"}
ANIM_IN = {12: "Fade-in (alpha)", 13: "Fade-in (alpha)", 0: "sofort"}
ANIM_OUT = {15: "out to the right", 16: "out to the bottom/left", 0: "sofort"}


def _sz(p):
    try:
        return Path(p).stat().st_size
    except OSError:
        return -1


def make(sc, s, stem, vwav, vlen, player="the captain"):
    miss, warn, L = [], [], []
    ROOT = s.ROOT
    ev = sc.ev
    names = {}
    # Skript-Kennung (talkCharaId, 1. Argument von CHARA_DISP_REGISTRATION, z. B. 999/888) -> Modell (charaID, 2. Argument): der Renderer zeichnet das Modell
    # (story_render._char_params: mid = model), story_need prueft ebenfalls das Modell. Frueher suchte der Plan die Skript-Kennung als Figur -> "Figur 000000999" fehlte.
    mod = {}
    for e in ev:
        if e["k"] == "show":
            mod.setdefault(e["id"], set()).add(e.get("model", e["id"]))

    def fig(cid):
        """Beschriftung zu einer Skript-Kennung: das/die Modell(e) dieser Kennung (eindeutig -> wie figm)."""
        ms = sorted(mod.get(cid, {cid}))
        if len(ms) == 1:
            return figm(ms[0])
        pa = [figm(m_) for m_ in ms]
        return ("/".join(p_[0] for p_ in pa), "/".join(p_[1] for p_ in pa), None)

    def figm(cid):
        """Figur nach Modell-Kennung (charaID)."""
        if cid in names:
            return names[cid]
        c = None
        try:
            c = s.find_char(cid)
        except Exception:
            c = None
        d9 = f"{cid:09d}"
        nm = c["stem"].replace("st_", "") if c else "?"
        names[cid] = (nm, d9, c)
        return names[cid]

    # ---------- Dateien ----------
    files = ["## 1. Files (each one checked)", ""]
    bgs = []
    for e in ev:
        if e["k"] == "bg" and e["name"] not in bgs:
            bgs.append(e["name"])
    files.append("### Backgrounds")
    for b in [sc.bg0] + [x for x in bgs if x != sc.bg0]:
        if b in ("ab_997_black", "ab_998_white", "ab_999_clear"):
            files.append(f"- {b}: colour area (no file needed)"); continue
        d = next(iter(sorted((ROOT / "Bild/adv/back").glob(b + "*"))), None)
        f = (d / (d.name + ".png")) if d else None
        ok = bool(f and f.exists())
        files.append(f"- {b}: {'OK ' + str(f.relative_to(ROOT)) + ' (%d KB)' % (_sz(f) // 1024) if ok else 'MISSING'}")
        if not ok: miss.append(f"Background {b}")
    files += ["", "### Music and effects"]
    seen = set()
    for e in ev:
        if e["k"] != "audio" or e["op"] != "BGM_START":
            continue
        n = e["args"][0]
        if n in seen: continue
        seen.add(n); f = ROOT / "Sound/sound/native/bgm" / (n + "_1.wav"); ok = f.exists()
        files.append(f"- Music {n}: {'OK ' + str(f.relative_to(ROOT)) + ' (%d KB)' % (_sz(f) // 1024) if ok else 'MISSING'}")
        if not ok: miss.append(f"Music {n}")
    se = sorted({e["args"][0] for e in ev if e["k"] == "audio" and e["op"] == "SE_START"})
    for n in se:
        f = ROOT / "Sound/sound/native/adv" / (n + "_1.wav"); ok = f.exists()
        files.append(f"- Sound effect {n}: {'OK ' + f.name + ' (%d KB)' % (_sz(f) // 1024) if ok else 'NOT FOUND (neither Export nor game folder sound/native/adv) - the scene runs without a sound effect here'}")
    files += ["", "### Characters (skeleton, atlas, texture)"]
    ids = sorted({e.get("model", e["id"]) for e in ev if e["k"] == "show"})      # Modelle (charaID), nicht die Skript-Kennung
    for cid in ids:
        nm, d9, c = figm(cid)
        if c:
            sk = next(iter(Path(c["dir"]).glob(c["stem"] + ".skel*")), None)
            files.append(f"- {d9} {nm}: OK skel={'ja' if sk else 'NO'}, texture {Path(c['tex']).name} ({_sz(c['tex']) // 1024} KB)")
            if not sk: miss.append(f"Character {d9} Skelett")
        else:
            files.append(f"- {d9}: MISSING (skeleton/texture)"); miss.append(f"Character {d9}")
    # Ausruestung, Mimik und Plaetze je Figur (Spiel: Muster = gespeicherte Ausruestungs-ID + 1; ohne ALTER_CHANGE_CHARA_ATTACHMENT ist die ID 0 -> Muster 1)
    files += ["", "### Equipment, expressions and places per character", "",
              "| Character | Equipment ID -> pattern (from time) | hidden slots (from facialexpressiondataasset.asset) | expressions (no. = animation) | places |",
              "|---|---|---|---|---|"]
    for cid in ids:
        nm, d9, c = figm(cid)
        kn = {k_ for k_, ms_ in mod.items() if cid in ms_}      # Skript-Kennungen, die dieses Modell zeigen (Ausruestung/Mimik laufen ueber die Kennung)
        pats = [(0.0, 0)] + [(e["t"], e["pat"]) for e in ev if e["k"] == "attach" and e["id"] in kn]
        pat_txt = ", ".join(f"ID {p} -> Muster {p + 1} (ab {t_:.1f} s)" for t_, p in pats)
        hid = []
        for _, p in pats:
            try:
                h = sc.hidden_slots(cid, p + 1)
            except Exception:
                h = None
            hid.append(f"Muster {p + 1}: " + ("file missing (assumption: all AT_* slots hidden)" if (h is None or list(h) == ["AT_*"]) else (f"{len(h)} Slots: " + ", ".join(sorted(h)[:6]) + (" ..." if len(h) > 6 else "") if h else "none")))
        try:
            an = s.anim_names(c["dir"], c["stem"]) if c else []
        except Exception:
            an = []
        exs = sorted({e["expr"] for e in ev if e["k"] == "show" and e.get("model", e["id"]) == cid})
        ex_txt = ", ".join(f"{x} ({an[x - 1] if an and 0 < x <= len(an) else '?'})" for x in exs)
        pos_txt = ", ".join(sorted({POS.get(e["pos"], str(e["pos"])) for e in ev if e["k"] == "show" and e.get("model", e["id"]) == cid}))
        files.append(f"| {d9} {nm} | {pat_txt} | {'; '.join(hid)} | {ex_txt} | {pos_txt} |")
    files += ["", "### Voices"]
    texts = [e for e in ev if e["k"] == "text"]
    nv = 0
    for e in texts:
        v = e["voice"]
        if not v:
            continue
        w = vwav(v); nv += 1
        if w:
            files.append(f"- {v}: OK {Path(w).name}, {vlen.get(v) or 0:.2f} s")
        else:
            files.append(f"- {v}: MISSING"); miss.append(f"Voice {v}")
    for e in ev:
        if e["k"] == "voice":
            w = vwav(e["cue"])
            if w: files.append(f"- {e['cue']} (VOICE_START): OK {Path(w).name}, {e['len']:.2f} s")
            else: files.append(f"- {e['cue']} (VOICE_START): MISSING"); miss.append(f"Voice {e['cue']}")
    files.append(f"- Lines without a voice entry in the script (silent, as in the game): {sum(1 for e in texts if not e['voice'])}")
    movs = sorted({e["name"] for e in ev if e["k"] == "movie"})
    stl = sorted({e["name"] for e in ev if e["k"] == "still"})
    if movs or stl:
        files += ["", "### Movies and stills"]
        for n in movs:
            p = sc.movie_path(n); files.append(f"- Film {n}: {'OK ' + p.name if p else 'MISSING (white placeholder)'}")
            if not p: warn.append(f"Film {n}")
        for n in stl:
            ok = sc.still(n) is not None; files.append(f"- Still {n}: {'OK' if ok else 'MISSING'}")
            if not ok: warn.append(f"Still {n}")

    pre = [e["args"] for e in ev if e["k"] == "op" and e["name"] == "FILE_PRELOAD"]
    if pre:
        files += ["", "### Comparison with the load list of the script (FILE_PRELOAD)"]
        for typ, nm_ in pre:
            nm_ = str(nm_)
            if typ == 0:
                ok = int(nm_) in ids; files.append(f"- Character {int(nm_):09d}: {'in the plan' if ok else 'only preloaded, never shown'}")
                if not ok: warn.append(f"Load list character {nm_} (never shown in the script, e.g. only in battle) - not required")
            else:
                ok = nm_ in bgs or nm_ == sc.bg0; files.append(f"- Background {nm_}: {'in the plan' if ok else 'not used'}")
    # ---------- Zeitleiste ----------
    L += ["## 2. Timeline (renderer times)", "", "| Time | What | Details |", "|---|---|---|"]
    vis = {}
    last_end = None
    for e in sorted(ev, key=lambda x: x["t"]):
        t, k = e["t"], e["k"]
        if k == "bg":
            L.append(f"| {t:.2f} | Background | {e['name']} |")
        elif k == "audio":
            if e["op"] == "BGM_START": L.append(f"| {t:.2f} | Music start | {e['args'][0]} |")
            elif e["op"] == "BGM_STOP": L.append(f"| {t:.2f} | Music stop | |")
            elif e["op"] == "SE_START": L.append(f"| {t:.2f} | Sound effect | {e['args'][0]} |")
        elif k == "show":
            fm_ = figm(e.get("model", e["id"])); nm = fm_[0]; vis[e["id"]] = nm
            try:
                an = fm_[2] and s.anim_names(fm_[2]["dir"], fm_[2]["stem"])
                an = an[e["expr"] - 1] if an and 0 < e["expr"] <= len(an) else "?"
            except Exception:
                an = "?"
            L.append(f"| {t:.2f} | Character in | {nm}: expression {e['expr']} ({an}), {POS.get(e['pos'], 'Pos ' + str(e['pos']))}, layer {e['z']}, {ANIM_IN.get(e['anim'], 'Anim ' + str(e['anim']))} {e['dur']:.2f} s |")
        elif k == "hide":
            nm = fig(e["id"])[0]; vis.pop(e["id"], None)
            L.append(f"| {t:.2f} | Character out | {nm}: {ANIM_OUT.get(e['anim'], 'Anim ' + str(e['anim']))} {e['dur']:.2f} s |")
        elif k == "attach":
            L.append(f"| {t:.2f} | Equipment | {fig(e['id'])[0]}: ID {e['pat']} -> Muster {e['pat'] + 1} |")
        elif k == "speaker":
            sp = [fig(i)[0] for i in e["ids"]]
            dim = [n for i, n in vis.items() if i not in e["ids"]]
            L.append(f"| {t:.2f} | Speaker bright | {', '.join(sp) or 'player/nobody'}; darkened: {', '.join(dim) or '-'} |")
        elif k == "text":
            v = e["voice"]; vl = vlen.get(v) if v else None
            form = (s.CHAR_FRAMES * len(e["text"]) + s.AUTO_FRAMES) / float(s.UPDATE_FPS)
            spk = e["spk"].replace("the captain", player)
            if last_end is not None and t - last_end > 0.25:
                L.append(f"| {last_end:.2f} | Pause | {t - last_end:.2f} s (script waiting time/transition) |")
            L.append(f"| {t:.2f}-{t + e['dur']:.2f} | Text {spk} | Line {e['dur']:.2f} s, voice {v or 'none'}; details in table 3 |")
            last_end = t + e["dur"]
        elif k == "cover":
            L.append(f"| {t:.2f} | {'Crossfade/fade ' + ('aus' if e['dir'] == 'out' else 'ein')} | {('RGB %s, max. opacity %.0f %%' % (','.join('%d' % round(float(c_) * 255) for c_ in e['col']), e.get('mx', 1.0) * 100)) if hasattr(e['col'], '__len__') else ('weiss' if e['col'] else 'schwarz')}, {e['dur']:.2f} s |")
        elif k == "movie":
            L.append(f"| {t:.2f} | Film | {e['name']} |")
        elif k == "prefab":
            L.append(f"| {t:.2f} | Event picture | {e['name']} (animated, until the end mark or the next one) |")
        elif k == "prefab_stop":
            L.append(f"| {t:.2f} | Event picture end | |")
        elif k == "movie_stop":
            L.append(f"| {t:.2f} | Movie end | |")
        elif k == "still":
            L.append(f"| {t:.2f} | Still | {e['name']} (Slot {e['slot']}) |")
        elif k == "op" and e["name"] != "FILE_PRELOAD":
            a = e["args"]; extra = ""
            if e["name"] == "CAMERA_ZOOM" and len(a) > 2:
                import struct
                extra = f" (viewpoint x {a[0]}, y {a[1]}, factor {struct.unpack('<f', struct.pack('<i', a[2]))[0]:.2f}, {a[3]} ms)"

            L.append(f"| {t:.2f} | Script command {e['name']} | {a}{extra}{' - camera zoom to viewpoint (x, y), factor, duration' if e['name'] == 'CAMERA_ZOOM' else (' - camera back to 1.0 in ms' if e['name'] == 'CAMERA_ZOOM_RESET' else (' - movement: jump (height, ms)' if e['name'] == 'CHARA_ACTION_JUMP' else (' - movement: to offset x/y in ms' if e['name'] == 'CHARA_MOVE' else '')))} |")
        elif k == "shake":
            L.append(f"| {t:.2f} | Shake | {'Bild' if e['place'] == 0 else 'Text window (not in the picture)'}, {'senkrecht' if e['dir'] == 0 else 'waagerecht'}, {len(e['offs'])} Frames ({len(e['offs']) / 60.0:.2f} s), peak +-{max(abs(x) for x in e['offs']):.1f} units |")
        elif k == "cmove":
            L.append(f"| {t:.2f} | Character moves | {fig(e['id'])[0]}: {len(e['track'])} Frames ({len(e['track']) / 60.0:.2f} s), target x {e['track'][-1][0]:.1f}, y {e['track'][-1][1]:.1f} units |")
        elif k == "effect":
            L.append(f"| {t:.2f} | Effect animation | {e['args'][1] if len(e['args']) > 1 else ''} |")
    hdr, rows = L[:4], L[4:]
    rows.sort(key=lambda r: float(r.split("|")[1].strip().split("-")[0]))
    L = hdr + rows
    total = max([e["t"] + e.get("dur", 0) for e in ev] + [sc.total])
    head = [f"# Scene plan {stem}", "",
            f"- Length: {total:.1f} s, text lines: {len(texts)}, of which with voice: {nv}",
            "- Text time (game code): %d frames per character + %d frames automatic waiting time at %d fps; the command ends only when the voice (full ACB cue length) has ended too." % (s.CHAR_FRAMES, s.AUTO_FRAMES, s.UPDATE_FPS),
            f"- Missing required files: {len(miss)}" + (": " + "; ".join(miss) if miss else ""),
            f"- Notes (placeholders): {len(warn)}" + (": " + "; ".join(warn) if warn else ""), ""]
    T = ["", "## 3. Text lines with voice (text and voice start together; continues only when the voice has ended)", "",
         "Voice length = full cue length from the ACB (game data); no additional pause after the voice ends.", "",
         "| No | Start | Speaker | Characters | Text length (formula) | Voice (cue) | File | File length | Speech length | Voice ends | Text stays additionally | CONTINUES at | Text |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for n_, e in enumerate(texts, 1):
        v = e["voice"]; vl = vlen.get(v) if v else None
        fl = vlen.cue(v) if (v and hasattr(vlen, "cue")) else None
        w = vwav(v) if v else None
        form = (s.CHAR_FRAMES * len(e["text"]) + s.AUTO_FRAMES) / float(s.UPDATE_FPS); t0 = e["t"]; nx = t0 + e["dur"]
        spk = e["spk"].replace("the captain", player)
        T.append(f"| {n_} | {t0:.2f} | {spk} | {len(e['text'])} | {form:.2f} s | {v or 'none'} | {Path(w).name if w else '-'} | {('%.2f s' % fl) if fl else '-'} | {('%.2f s' % vl) if vl else '-'} | {('%.2f' % (t0 + vl)) if vl else '-'} | {('%.2f s' % max(0.0, vl - form)) if vl else '-'} | {nx:.2f} | {e['text'][:45].replace('|', '/')} |")
    return "\n".join(head + files + [""] + L + T) + "\n", miss
