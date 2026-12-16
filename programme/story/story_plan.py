"""Ablaufplan einer Story-Szene VOR der Produktion: alles, was fuer das Video noetig ist, mit Datei-Belegen.
Liefert (Markdown-Text, Liste fehlender Pflicht-Dateien). Die Zeiten sind die des Renderers (Text: Formel, Stimme darueber hinaus)."""
from pathlib import Path
import re

POS = {3: "links", 4: "Mitte", 5: "rechts", 6: "rechts aussen", 8: "links aussen"}
ANIM_IN = {12: "Einblenden (Alpha)", 13: "Einblenden (Alpha)", 0: "sofort"}
ANIM_OUT = {15: "rechts raus", 16: "nach unten/links raus", 0: "sofort"}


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
    files = ["## 1. Dateien (jede geprueft)", ""]
    bgs = []
    for e in ev:
        if e["k"] == "bg" and e["name"] not in bgs:
            bgs.append(e["name"])
    files.append("### Hintergruende")
    for b in [sc.bg0] + [x for x in bgs if x != sc.bg0]:
        if b in ("ab_997_black", "ab_998_white", "ab_999_clear"):
            files.append(f"- {b}: Farbflaeche (keine Datei noetig)"); continue
        d = next(iter(sorted((ROOT / "Bild/adv/back").glob(b + "*"))), None)
        f = (d / (d.name + ".png")) if d else None
        ok = bool(f and f.exists())
        files.append(f"- {b}: {'OK ' + str(f.relative_to(ROOT)) + ' (%d KB)' % (_sz(f) // 1024) if ok else 'FEHLT'}")
        if not ok: miss.append(f"Hintergrund {b}")
    files += ["", "### Musik und Effekte"]
    seen = set()
    for e in ev:
        if e["k"] != "audio" or e["op"] != "BGM_START":
            continue
        n = e["args"][0]
        if n in seen: continue
        seen.add(n); f = ROOT / "Sound/sound/native/bgm" / (n + "_1.wav"); ok = f.exists()
        files.append(f"- Musik {n}: {'OK ' + str(f.relative_to(ROOT)) + ' (%d KB)' % (_sz(f) // 1024) if ok else 'FEHLT'}")
        if not ok: miss.append(f"Musik {n}")
    se = sorted({e["args"][0] for e in ev if e["k"] == "audio" and e["op"] == "SE_START"})
    for n in se:
        f = ROOT / "Sound/sound/native/adv" / (n + "_1.wav"); ok = f.exists()
        files.append(f"- Effektton {n}: {'OK ' + f.name + ' (%d KB)' % (_sz(f) // 1024) if ok else 'NICHT GEFUNDEN (weder Export noch Spielordner sound/native/adv) - Szene laeuft an dieser Stelle ohne Effektton'}")
    files += ["", "### Figuren (Skelett, Atlas, Textur)"]
    ids = sorted({e.get("model", e["id"]) for e in ev if e["k"] == "show"})      # Modelle (charaID), nicht die Skript-Kennung
    for cid in ids:
        nm, d9, c = figm(cid)
        if c:
            sk = next(iter(Path(c["dir"]).glob(c["stem"] + ".skel*")), None)
            files.append(f"- {d9} {nm}: OK skel={'ja' if sk else 'NEIN'}, Textur {Path(c['tex']).name} ({_sz(c['tex']) // 1024} KB)")
            if not sk: miss.append(f"Figur {d9} Skelett")
        else:
            files.append(f"- {d9}: FEHLT (Skelett/Textur)"); miss.append(f"Figur {d9}")
    # Ausruestung, Mimik und Plaetze je Figur (Spiel: Muster = gespeicherte Ausruestungs-ID + 1; ohne ALTER_CHANGE_CHARA_ATTACHMENT ist die ID 0 -> Muster 1)
    files += ["", "### Ausruestung, Mimik und Plaetze je Figur", "",
              "| Figur | Ausruestungs-ID -> Muster (ab Zeit) | ausgeblendete Slots (aus facialexpressiondataasset.asset) | Mimiken (Nr. = Animation) | Plaetze |",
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
            hid.append(f"Muster {p + 1}: " + ("Datei fehlt (Annahme: alle AT_*-Slots verdeckt)" if (h is None or list(h) == ["AT_*"]) else (f"{len(h)} Slots: " + ", ".join(sorted(h)[:6]) + (" ..." if len(h) > 6 else "") if h else "keine")))
        try:
            an = s.anim_names(c["dir"], c["stem"]) if c else []
        except Exception:
            an = []
        exs = sorted({e["expr"] for e in ev if e["k"] == "show" and e.get("model", e["id"]) == cid})
        ex_txt = ", ".join(f"{x} ({an[x - 1] if an and 0 < x <= len(an) else '?'})" for x in exs)
        pos_txt = ", ".join(sorted({POS.get(e["pos"], str(e["pos"])) for e in ev if e["k"] == "show" and e.get("model", e["id"]) == cid}))
        files.append(f"| {d9} {nm} | {pat_txt} | {'; '.join(hid)} | {ex_txt} | {pos_txt} |")
    files += ["", "### Stimmen"]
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
            files.append(f"- {v}: FEHLT"); miss.append(f"Stimme {v}")
    for e in ev:
        if e["k"] == "voice":
            w = vwav(e["cue"])
            if w: files.append(f"- {e['cue']} (VOICE_START): OK {Path(w).name}, {e['len']:.2f} s")
            else: files.append(f"- {e['cue']} (VOICE_START): FEHLT"); miss.append(f"Stimme {e['cue']}")
    files.append(f"- Zeilen ohne Stimm-Eintrag im Skript (stumm, wie im Spiel): {sum(1 for e in texts if not e['voice'])}")
    movs = sorted({e["name"] for e in ev if e["k"] == "movie"})
    stl = sorted({e["name"] for e in ev if e["k"] == "still"})
    if movs or stl:
        files += ["", "### Filme und Standbilder"]
        for n in movs:
            p = sc.movie_path(n); files.append(f"- Film {n}: {'OK ' + p.name if p else 'FEHLT (weisser Platzhalter)'}")
            if not p: warn.append(f"Film {n}")
        for n in stl:
            ok = sc.still(n) is not None; files.append(f"- Standbild {n}: {'OK' if ok else 'FEHLT'}")
            if not ok: warn.append(f"Standbild {n}")

    pre = [e["args"] for e in ev if e["k"] == "op" and e["name"] == "FILE_PRELOAD"]
    if pre:
        files += ["", "### Abgleich mit der Ladeliste des Skripts (FILE_PRELOAD)"]
        for typ, nm_ in pre:
            nm_ = str(nm_)
            if typ == 0:
                ok = int(nm_) in ids; files.append(f"- Figur {int(nm_):09d}: {'im Plan' if ok else 'nur vorgeladen, nie gezeigt'}")
                if not ok: warn.append(f"Ladeliste Figur {nm_} (wird im Skript nie gezeigt, z. B. nur im Kampf) - kein Pflichtteil")
            else:
                ok = nm_ in bgs or nm_ == sc.bg0; files.append(f"- Hintergrund {nm_}: {'im Plan' if ok else 'nicht benutzt'}")
    # ---------- Zeitleiste ----------
    L += ["## 2. Zeitleiste (Renderer-Zeiten)", "", "| Zeit | Was | Einzelheiten |", "|---|---|---|"]
    vis = {}
    last_end = None
    for e in sorted(ev, key=lambda x: x["t"]):
        t, k = e["t"], e["k"]
        if k == "bg":
            L.append(f"| {t:.2f} | Hintergrund | {e['name']} |")
        elif k == "audio":
            if e["op"] == "BGM_START": L.append(f"| {t:.2f} | Musik Start | {e['args'][0]} |")
            elif e["op"] == "BGM_STOP": L.append(f"| {t:.2f} | Musik Stopp | |")
            elif e["op"] == "SE_START": L.append(f"| {t:.2f} | Effektton | {e['args'][0]} |")
        elif k == "show":
            fm_ = figm(e.get("model", e["id"])); nm = fm_[0]; vis[e["id"]] = nm
            try:
                an = fm_[2] and s.anim_names(fm_[2]["dir"], fm_[2]["stem"])
                an = an[e["expr"] - 1] if an and 0 < e["expr"] <= len(an) else "?"
            except Exception:
                an = "?"
            L.append(f"| {t:.2f} | Figur ein | {nm}: Mimik {e['expr']} ({an}), {POS.get(e['pos'], 'Pos ' + str(e['pos']))}, Ebene {e['z']}, {ANIM_IN.get(e['anim'], 'Anim ' + str(e['anim']))} {e['dur']:.2f} s |")
        elif k == "hide":
            nm = fig(e["id"])[0]; vis.pop(e["id"], None)
            L.append(f"| {t:.2f} | Figur aus | {nm}: {ANIM_OUT.get(e['anim'], 'Anim ' + str(e['anim']))} {e['dur']:.2f} s |")
        elif k == "attach":
            L.append(f"| {t:.2f} | Ausruestung | {fig(e['id'])[0]}: ID {e['pat']} -> Muster {e['pat'] + 1} |")
        elif k == "speaker":
            sp = [fig(i)[0] for i in e["ids"]]
            dim = [n for i, n in vis.items() if i not in e["ids"]]
            L.append(f"| {t:.2f} | Sprecher hell | {', '.join(sp) or 'Spieler/niemand'}; abgedunkelt: {', '.join(dim) or '-'} |")
        elif k == "text":
            v = e["voice"]; vl = vlen.get(v) if v else None
            form = (s.CHAR_FRAMES * len(e["text"]) + s.AUTO_FRAMES) / float(s.UPDATE_FPS)
            spk = e["spk"].replace("the captain", player)
            if last_end is not None and t - last_end > 0.25:
                L.append(f"| {last_end:.2f} | Pause | {t - last_end:.2f} s (Skript-Wartezeit/Uebergang) |")
            L.append(f"| {t:.2f}-{t + e['dur']:.2f} | Text {spk} | Zeile {e['dur']:.2f} s, Stimme {v or 'keine'}; Einzelheiten in Tabelle 3 |")
            last_end = t + e["dur"]
        elif k == "cover":
            L.append(f"| {t:.2f} | {'Ueberblendung/Fade ' + ('aus' if e['dir'] == 'out' else 'ein')} | {('RGB %s, Deckkraft max. %.0f %%' % (','.join('%d' % round(float(c_) * 255) for c_ in e['col']), e.get('mx', 1.0) * 100)) if hasattr(e['col'], '__len__') else ('weiss' if e['col'] else 'schwarz')}, {e['dur']:.2f} s |")
        elif k == "movie":
            L.append(f"| {t:.2f} | Film | {e['name']} |")
        elif k == "movie_stop":
            L.append(f"| {t:.2f} | Film Ende | |")
        elif k == "still":
            L.append(f"| {t:.2f} | Standbild | {e['name']} (Slot {e['slot']}) |")
        elif k == "op" and e["name"] != "FILE_PRELOAD":
            a = e["args"]; extra = ""
            if e["name"] == "CAMERA_ZOOM" and len(a) > 2:
                import struct
                extra = f" (Blickpunkt x {a[0]}, y {a[1]}, Faktor {struct.unpack('<f', struct.pack('<i', a[2]))[0]:.2f}, {a[3]} ms)"

            L.append(f"| {t:.2f} | Skript-Befehl {e['name']} | {a}{extra}{' - Kamera-Zoom auf Blickpunkt (x, y), Faktor, Dauer' if e['name'] == 'CAMERA_ZOOM' else (' - Kamera zurueck auf 1,0 in ms' if e['name'] == 'CAMERA_ZOOM_RESET' else (' - Bewegung: Sprung (Hoehe, ms)' if e['name'] == 'CHARA_ACTION_JUMP' else (' - Bewegung: zu Versatz x/y in ms' if e['name'] == 'CHARA_MOVE' else '')))} |")
        elif k == "shake":
            L.append(f"| {t:.2f} | Wackeln | {'Bild' if e['place'] == 0 else 'Textfenster (nicht im Bild)'}, {'senkrecht' if e['dir'] == 0 else 'waagerecht'}, {len(e['offs'])} Frames ({len(e['offs']) / 60.0:.2f} s), Spitze +-{max(abs(x) for x in e['offs']):.1f} Einheiten |")
        elif k == "cmove":
            L.append(f"| {t:.2f} | Figur bewegt | {fig(e['id'])[0]}: {len(e['track'])} Frames ({len(e['track']) / 60.0:.2f} s), Ziel x {e['track'][-1][0]:.1f}, y {e['track'][-1][1]:.1f} Einheiten |")
        elif k == "effect":
            L.append(f"| {t:.2f} | Effekt-Animation | {e['args'][1] if len(e['args']) > 1 else ''} |")
    hdr, rows = L[:4], L[4:]
    rows.sort(key=lambda r: float(r.split("|")[1].strip().split("-")[0]))
    L = hdr + rows
    total = max([e["t"] + e.get("dur", 0) for e in ev] + [sc.total])
    head = [f"# Ablaufplan {stem}", "",
            f"- Dauer: {total:.1f} s, Textzeilen: {len(texts)}, davon mit Stimme: {nv}",
            "- Textzeit (Spielcode): %d Frames je Zeichen + %d Frames Auto-Wartezeit bei %d fps; der Befehl endet erst, wenn auch die Stimme (volle ACB-Cue-Laenge) zu Ende ist." % (s.CHAR_FRAMES, s.AUTO_FRAMES, s.UPDATE_FPS),
            f"- Fehlende Pflicht-Dateien: {len(miss)}" + (": " + "; ".join(miss) if miss else ""),
            f"- Hinweise (Platzhalter): {len(warn)}" + (": " + "; ".join(warn) if warn else ""), ""]
    T = ["", "## 3. Textzeilen mit Stimme (Text und Stimme starten gleichzeitig; weiter erst, wenn die Sprache zu Ende ist)", "",
         "Stimmenlaenge = volle Cue-Laenge aus dem ACB (Spieldaten); keine zusaetzliche Pause nach Stimmende.", "",
         "| Nr | Beginn | Sprecher | Zeichen | Textdauer (Formel) | Stimme (Cue) | Datei | Dateilaenge | Sprechdauer | Sprache endet | Text bleibt zusaetzlich | WEITER bei | Text |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for n_, e in enumerate(texts, 1):
        v = e["voice"]; vl = vlen.get(v) if v else None
        fl = vlen.cue(v) if (v and hasattr(vlen, "cue")) else None
        w = vwav(v) if v else None
        form = (s.CHAR_FRAMES * len(e["text"]) + s.AUTO_FRAMES) / float(s.UPDATE_FPS); t0 = e["t"]; nx = t0 + e["dur"]
        spk = e["spk"].replace("the captain", player)
        T.append(f"| {n_} | {t0:.2f} | {spk} | {len(e['text'])} | {form:.2f} s | {v or 'keine'} | {Path(w).name if w else '-'} | {('%.2f s' % fl) if fl else '-'} | {('%.2f s' % vl) if vl else '-'} | {('%.2f' % (t0 + vl)) if vl else '-'} | {('%.2f s' % max(0.0, vl - form)) if vl else '-'} | {nx:.2f} | {e['text'][:45].replace('|', '/')} |")
    return "\n".join(head + files + [""] + L + T) + "\n", miss
