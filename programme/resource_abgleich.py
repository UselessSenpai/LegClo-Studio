#!/usr/bin/env python3
"""Resource_Abgleich (TROCKENLAUF - schreibt NICHTS in resource/JP-Ordner/Export, nur Bericht + Liste).

Zweck: den lokalen resource-Ordner mit dem JP-PC-Ordner (JP-Stammordner, wird nie veraendert) und der Global-Dateiliste (Handy) vergleichen und zeigen,
was das Studio tun WUERDE (Regeln: Bilder/Videos/Stimmen/Abloeufe = JP-Fassung; Untertitel = englisch; Oberflaeche (ui) = Global-Fassung).
Welche Fassung eine lokale Datei ist, steht in der fileInfo: 'Hash' = MD5 der Datei. JP-fileInfo und Global-fileInfo werden mit dem MD5 der lokalen Datei verglichen
(MD5 wird nur gerechnet, wenn die Groesse zu einer der beiden Listen passt).
Skripte (adv/scenario): Sprache jedes lokalen Skripts, Abgleich mit dem japanischen Skript im JP-Ordner (evsc.zusammenfuehren: JP-Ablauf + englischer Text),
englische Fassungen in den vorhandenen Quellen (Handy_Text-Kopie, extra_source).
Bericht: Berichte\\Resource_Abgleich_Bericht.txt, Liste: Berichte\\Resource_Abgleich.csv
Mit --anwenden werden die Aktionen AUSGEFUEHRT (keine Backups; der JP-Ordner bleibt die Quelle): JP-Fassung nach resource kopieren (Groesse + MD5 gegen die JP-fileInfo geprueft, erst dann ersetzt),
Skripte mit JP-Ablauf + englischem Text in das Buendel schreiben (Gegenprobe Byte fuer Byte), englische Skripte aus der Handy-Kopie einsetzen. Jede geschriebene Datei steht danach
mit MD5 und Herkunft in Daten\\Misch_fileInfo.json (Aufbau wie fileInfo + Herkunft/Quelle/Zeit). Global-Dateien (ui) kommen weiter nur vom Handy/BlueStacks.
Aufruf : resource_abgleich.py [--anwenden] [--jp <JP-Stammordner>] [--resource <resource>] [--handy <fileInfo_Handy>] [--nur-groesse] [--ausgabe <Ordner>]"""
__version__ = "0.4.1"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import argparse, csv, hashlib, json, os, shutil, stat, subprocess, sys, time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parent
HERE = APP.parent
JP_STANDARD = r"D:\Download\legeclox_cl\legeclox_cl\legeclox_cl_Data"

# Regeln je oberstem Ordner (Entscheidung von Eric, 11.12.): JP-Fassung / Global-Fassung / offen (noch nicht entschieden: nur gezaehlt)
REGEL = {"adv": "JP", "movie": "JP", "sound": "JP", "characters": "JP", "effectspine": "JP", "background": "JP", "battle": "JP",
         "particleeffect": "JP", "worldmap": "JP", "guildquestex": "JP", "ui": "GLOBAL", "font": "GLOBAL"}
SKRIPT_PRAEFIX = "adv/scenario/"


def log(s):
    print(f"[{datetime.now():%H:%M:%S}] {s}", flush=True)


def lade_liste(p):
    d = json.loads(Path(p).read_text(encoding="utf-8-sig"))
    return {x["Name"]: x for x in d["List"]}


def md5_von(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def gruppe(name):
    return name.split("/")[0].lower() if "/" in name else "(Wurzel)"


def _ersetzen(tmp, ziel):
    """tmp -> ziel (atomar, mit Wiederholung falls die Datei gerade benutzt wird)."""
    err = None
    for _ in range(8):
        try:
            try: os.chmod(ziel, stat.S_IREAD | stat.S_IWRITE)
            except OSError: pass
            os.replace(tmp, ziel); return
        except PermissionError as ex:
            err = ex; time.sleep(0.5)
    raise err


def umwandeln(rels, res, erg, fehler):
    """Die in resource geschriebenen Dateien nach Export umwandeln (game_extract.py --overwrite). Ohne das blieben im Export die Dateien der alten (Global-)Fassung."""
    cfg = {}
    try: cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    except Exception: pass
    out = Path(cfg.get("export", "")) if cfg.get("export") else None
    if not out or not out.is_dir():
        fehler.append("Export-Ordner nicht gefunden (config 'export') - Umwandlung nach Export NICHT gemacht"); return
    import live_sync as LS
    env = os.environ.copy()
    env["PATH"] = os.pathsep.join(sorted(LS.exe_dirs())) + os.pathsep + env.get("PATH", "")
    vgm = shutil.which("vgmstream-cli", path=env["PATH"]) or "vgmstream-cli"
    batch = HERE / "umwandeln_batch"; shutil.rmtree(batch, ignore_errors=True)
    for r in rels:
        d = batch / r; d.parent.mkdir(parents=True, exist_ok=True)
        try: os.link(res / r, d)
        except OSError: shutil.copy2(res / r, d)
    log(f"Export nachziehen: {len(rels)} Dateien nach {out} umwandeln (--overwrite) ...")
    try:
        p = subprocess.run([sys.executable, "-u", str(APP / "game_extract.py"), str(batch), str(out), "--jobs", str(cfg.get("jobs", 4)), "--vgmstream", vgm, "--loop", "30", "--overwrite"]
                           + (["--manifest", str(res / "fileInfo")] if (res / "fileInfo").is_file() else []), env=env)
        erg["nach Export umgewandelt"] += len(rels) if p.returncode == 0 else 0
        if p.returncode != 0: fehler.append(f"game_extract Rueckgabecode {p.returncode} - Export nicht vollstaendig nachgezogen")
    finally:
        shutil.rmtree(batch, ignore_errors=True)


def anwenden(a, res, jp_res, JPL, todo, ausgabe, T, lade):
    """Fuehrt die Aktionen aus. Jede Datei: erst tmp schreiben + pruefen, dann ersetzen. Fehler stoppen nichts, sie stehen im Bericht."""
    busy = HERE / "sync_busy.flag"
    if busy.exists(): sys.exit("sync_busy.flag vorhanden (Sync/Rundlauf laeuft) - abgebrochen, nichts veraendert.")
    mf = HERE / "Daten" / "Misch_fileInfo.json"; (HERE / "Daten").mkdir(exist_ok=True)
    rec = {}
    if mf.is_file():
        try: rec = {x["Name"]: x for x in json.loads(mf.read_text(encoding="utf-8"))["List"]}
        except Exception: rec = {}

    def merke(n, p, herkunft, quelle):
        rec[n] = {"Name": n, "Size": p.stat().st_size, "Hash": md5_von(p), "Herkunft": herkunft, "Quelle": quelle, "Zeit": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

    def speichere():
        tmp = mf.with_name(mf.name + ".tmp")
        tmp.write_text(json.dumps({"List": sorted(rec.values(), key=lambda x: x["Name"])}, ensure_ascii=False, indent=0), encoding="utf-8")
        os.replace(tmp, mf)

    def buendel_schreiben(buendel, ziel, daten):
        """Buendel laden, TextAsset auf daten setzen, als ziel speichern; Gegenprobe."""
        e, o, t, cur = T.text_von_buendel(buendel)
        if o is None: raise RuntimeError("kein TextAsset im Buendel")
        t.m_Script = daten.decode("utf-8", "surrogateescape"); t.save()
        out = e.file.save(packer="lz4")
        tmp = ziel.with_name(ziel.name + ".tmp"); ziel.parent.mkdir(parents=True, exist_ok=True); tmp.write_bytes(out)
        _e, _o, _t, chk = T.text_von_buendel(tmp)
        if chk != daten:
            try: tmp.unlink()
            except OSError: pass
            raise RuntimeError("Gegenprobe fehlgeschlagen")
        _ersetzen(tmp, ziel)

    erg = Counter(); fehler = []; geschrieben = []
    try: busy.write_text(str(time.time()), encoding="utf-8")
    except OSError: pass
    try:
        if not todo:
            log("Nichts zu ergaenzen."); return
        log(f"Anwenden: {len(todo)} Aktionen")
        for i, t_ in enumerate(todo, 1):
            typ, n = t_[0], t_[1]
            ziel = res / n
            try:
                if typ == "jp_kopie":
                    quelle = jp_res / n; e = JPL[n]
                    ziel.parent.mkdir(parents=True, exist_ok=True)
                    tmp = ziel.with_name(ziel.name + ".tmp"); shutil.copyfile(quelle, tmp)
                    if tmp.stat().st_size != e["Size"] or (e.get("Hash") and md5_von(tmp) != e["Hash"].lower()):      # ohne Hash in der fileInfo: nur Groesse pruefbar
                        try: tmp.unlink()
                        except OSError: pass
                        raise RuntimeError("Groesse/MD5 der Kopie passt nicht zur JP-fileInfo")
                    _ersetzen(tmp, ziel); merke(n, ziel, "JP", "JP-Ordner"); erg["JP-Fassung kopiert"] += 1; geschrieben.append(n)
                elif typ == "misch":
                    _, _, bpfad, daten = t_
                    buendel_schreiben(bpfad, ziel, daten); merke(n, ziel, "MISCH", "JP-Ablauf + englischer Text"); erg["Skript gemischt"] += 1; geschrieben.append(n)
                elif typ == "skript_quelle":
                    _, _, qpfad, daten, qn = t_
                    if qpfad is None: raise RuntimeError("Quelldatei nicht gefunden")
                    d0, s0 = lade(Path(qpfad))
                    if d0 == daten:       # Ablauf schon wie JP: Buendel der Quelle unveraendert uebernehmen
                        ziel.parent.mkdir(parents=True, exist_ok=True)
                        tmp = ziel.with_name(ziel.name + ".tmp"); shutil.copyfile(qpfad, tmp); _ersetzen(tmp, ziel)
                        merke(n, ziel, "QUELLE", qn); erg["englisches Skript uebernommen"] += 1; geschrieben.append(n)
                    else:
                        buendel_schreiben(qpfad, ziel, daten); merke(n, ziel, "MISCH", f"JP-Ablauf + englischer Text ({qn})"); erg["englisches Skript uebernommen + gemischt"] += 1; geschrieben.append(n)
            except Exception as ex:  # noqa: BLE001
                fehler.append(f"{n}: {type(ex).__name__}: {ex}")
            if i % 500 == 0:
                speichere(); log(f"  {i}/{len(todo)}  Fehler: {len(fehler)}")
        speichere()
        if geschrieben:        # Export nachziehen: geschriebene Dateien (Hardlinks, sonst Kopie) per game_extract --overwrite nach Export umwandeln (sonst bliebe dort die alte Fassung)
            umwandeln(geschrieben, res, erg, fehler)
    finally:
        try: busy.unlink()
        except OSError: pass
    with open(ausgabe / "Resource_Abgleich_Anwenden.txt", "w", encoding="utf-8") as f:
        f.write(f"Resource_Abgleich --anwenden {__version__}  {datetime.now():%Y-%m-%d %H:%M:%S}\n")
        for k, v in erg.items(): f.write(f"  {k}: {v}\n")
        f.write(f"  Fehler: {len(fehler)}\n")
        for x in fehler: f.write("    " + x + "\n")
        f.write(f"\nMisch-fileInfo: {mf}  ({len(rec)} Eintraege)\nGlobal-Dateien (ui) kommen nur vom Handy/BlueStacks: Rundlauf starten.\n")
    log(f"Fertig: {dict(erg)};  Fehler: {len(fehler)}  -> {ausgabe / 'Resource_Abgleich_Anwenden.txt'}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jp"); ap.add_argument("--resource"); ap.add_argument("--handy"); ap.add_argument("--ausgabe")
    ap.add_argument("--anwenden", action="store_true", help="Aktionen wirklich ausfuehren (ohne: Trockenlauf)")
    ap.add_argument("--nur-fehlende", action="store_true", help="schneller Durchlauf fuer den Rundlauf: nur Dateien, die lokal FEHLEN (aus dem JP-Ordner auffuellen) und fehlende Skripte; keine MD5, keine Skriptpruefung")
    ap.add_argument("--nur-groesse", action="store_true", help="keine MD5, nur Dateigroesse vergleichen (schneller, ungenauer)")
    a = ap.parse_args()
    cfg = {}
    try: cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    except Exception: pass
    res = Path(a.resource or cfg.get("resource", ""))
    jp_root = Path(a.jp or cfg.get("jp_root") or JP_STANDARD)
    jp_res = jp_root / "resource"
    if not res.is_dir(): sys.exit(f"resource nicht gefunden: {res}")
    if not (jp_res / "fileInfo").is_file(): sys.exit(f"JP-fileInfo nicht gefunden: {jp_res / 'fileInfo'}")
    handy_fi = Path(a.handy) if a.handy else next((p for p in (HERE / "Daten" / "Handy_Text" / "fileInfo_Handy", HERE / "Handy_Text" / "fileInfo_Handy") if p.is_file()), None)
    if handy_fi is None or not Path(handy_fi).is_file(): sys.exit("Global-fileInfo (Handy_Text\\fileInfo_Handy) nicht gefunden - erst global_quellen.py mit Handy laufen lassen.")
    ausgabe = Path(a.ausgabe) if a.ausgabe else HERE / "Berichte"; ausgabe.mkdir(parents=True, exist_ok=True)
    log(f"resource : {res}"); log(f"JP-Ordner: {jp_root}  (nur lesen)"); log(f"Global   : {handy_fi}")
    JPL = lade_liste(jp_res / "fileInfo"); GLL = lade_liste(handy_fi)
    namen = sorted(set(JPL) | set(GLL))
    log(f"JP-Liste {len(JPL)}, Global-Liste {len(GLL)}, zusammen {len(namen)} Namen")

    # 1) Stat lokal + JP-Ordner (Vorhandensein, Groesse)
    lok = {}; jp_ok = {}; jp_fehlt = []; jp_groesse_falsch = []
    for n in namen:
        p = res / n
        try: lok[n] = p.stat().st_size if p.is_file() else None
        except OSError: lok[n] = None
    for n, e in JPL.items():
        p = jp_res / n
        try:
            s = p.stat().st_size if p.is_file() else None
        except OSError: s = None
        if s is None: jp_fehlt.append(n); jp_ok[n] = False
        elif s != e["Size"]: jp_groesse_falsch.append(n); jp_ok[n] = False
        else: jp_ok[n] = True
    log(f"JP-Ordner: {len(jp_fehlt)} Dateien der JP-Liste fehlen dort, {len(jp_groesse_falsch)} mit anderer Groesse")

    # 2) MD5 nur wo die Groesse zu einer Liste passt
    zu_pruefen = [] if a.nur_fehlende else [n for n in namen if lok[n] is not None and ((n in JPL and lok[n] == JPL[n]["Size"]) or (n in GLL and lok[n] == GLL[n]["Size"]))]
    md5 = {}
    if not a.nur_groesse:
        log(f"MD5 fuer {len(zu_pruefen)} lokale Dateien (Groesse passt zu JP oder Global) ...")
        t0 = time.time(); done = 0
        def job(n):
            try: return n, md5_von(res / n)
            except OSError: return n, None
        with ThreadPoolExecutor(max_workers=6) as ex:
            for n, h in ex.map(job, zu_pruefen):
                md5[n] = h; done += 1
                if done % 2000 == 0:
                    el = time.time() - t0; log(f"  {done}/{len(zu_pruefen)}  ({el:.0f} s, Rest ca. {el / done * (len(zu_pruefen) - done):.0f} s)")

    def ist(n):
        """Welche Fassung ist die lokale Datei? -> fehlt | JP | GLOBAL | GLEICH (JP und Global identisch) | ANDERS (unbekannt/veraendert)"""
        s = lok[n]
        if s is None: return "fehlt"
        if a.nur_fehlende: return "vorhanden"
        j, g = JPL.get(n), GLL.get(n)
        if a.nur_groesse:
            mj = j is not None and s == j["Size"]; mg = g is not None and s == g["Size"]
        else:
            h = md5.get(n)
            mj = j is not None and ((h is not None and h == j["Hash"].lower()) or (not j.get("Hash") and s == j["Size"]))      # fileInfo-Eintrag ohne Hash (kommt vor): nur die Groesse zaehlt
            mg = g is not None and ((h is not None and h == g["Hash"].lower()) or (not g.get("Hash") and s == g["Size"]))
        if mj and mg: return "GLEICH"
        if mj: return "JP"
        if mg: return "GLOBAL"
        return "ANDERS"

    # 3) Dateien (ohne Skripte)
    zeilen = []; todo = []; z = defaultdict(Counter); ist_z = defaultdict(Counter)
    for n in namen:
        if n.lower().startswith(SKRIPT_PRAEFIX): continue
        gr = gruppe(n); regel = REGEL.get(gr, "offen"); cls = ist(n)
        ist_z[gr][cls] += 1
        j, g = n in JPL, n in GLL
        akt = None
        if cls == "vorhanden": akt = None
        elif regel == "JP":
            if cls in ("JP", "GLEICH"): akt = None
            elif j and jp_ok.get(n): akt = "kopieren aus JP-Ordner" if cls == "fehlt" else "ersetzen durch JP-Fassung"
            elif j: akt = "JP-Datei im JP-Ordner fehlt/abweichend"
            else: akt = "nur Global: vom Handy/BlueStacks holen" if cls == "fehlt" else None
        elif regel == "GLOBAL":
            if cls in ("GLOBAL", "GLEICH"): akt = None
            elif g: akt = "vom Handy/BlueStacks holen (Global-Fassung)"
            elif j and jp_ok.get(n) and cls == "fehlt": akt = "nur JP vorhanden: aus JP-Ordner kopieren"
        else:
            if cls == "fehlt": akt = "offen (Ordner ohne Regel): fehlt lokal"
        if akt:
            z[gr][akt] += 1; zeilen.append([n, gr, cls, akt])
            if akt.startswith(("kopieren aus JP", "ersetzen durch JP", "nur JP vorhanden")): todo.append(("jp_kopie", n))

    # 4) Skripte
    import adv_text_englisch as T
    import evsc
    hs = None
    for p in (HERE / "Daten" / "Handy_Text" / "scenario", HERE / "Handy_Text" / "scenario"):
        if p.is_dir(): hs = p; break
    ex_dirs = []
    if cfg.get("extra_source"):
        for c in (Path(cfg["extra_source"]) / "adv" / "scenario", Path(cfg["extra_source"]) / "resource" / "adv" / "scenario"):
            if c.is_dir(): ex_dirs.append(c)
    quellen = ([("Handy-Kopie", hs)] if hs else []) + [("extra_source", d) for d in ex_dirs]
    skr = [n for n in namen if n.lower().startswith(SKRIPT_PRAEFIX) and n.lower().endswith(".evsc.bytes")]
    log(f"{len(skr)} Skripte pruefen (Quellen fuer Englisch: {[q[0] for q in quellen] or 'keine'}) ...")
    sz = Counter(); sk_z = Counter()

    def lade(p):
        try:
            e, o, t, b = T.text_von_buendel(p)
            return (b, T.sprache(b)[0]) if o is not None else (None, "fehler")
        except Exception: return (None, "fehler")
    for i, n in enumerate(skr, 1):
        stem = n.split("/")[-1]
        lp = res / n; jpp = jp_res / n
        if a.nur_fehlende and lok.get(n) is not None: continue            # schneller Lauf: vorhandene Skripte nicht pruefen
        ld, ls = lade(lp) if lok.get(n) is not None else (None, "fehlt")
        jd, js = lade(jpp) if (n in JPL and jp_ok.get(n)) else (None, "kein JP")
        sz[f"lokal {ls}"] += 1
        akt = None
        if ls == "en":
            if jd is not None and js == "ja":
                try:
                    out, k, unt = evsc.zusammenfuehren(jd, ld)
                    if out == ld: sk_z["englisch, Ablauf schon wie JP (nichts zu tun)"] += 1
                    else: akt = "mischen: JP-Ablauf + englischer Text in resource schreiben"; sk_z[akt] += 1; todo.append(("misch", n, str(lp), out))
                except evsc.NichtZuordenbar as ex_: akt = f"nicht mischbar (bleibt englisch; Export fuer Viewer): {ex_}"; sk_z["nicht mischbar (bleibt englisch)"] += 1
                except Exception as ex_: akt = f"Mischen: Fehler {type(ex_).__name__}: {ex_}"; sk_z["Mischen: Fehler"] += 1
            elif jd is None: akt = "kein JP-Skript im JP-Ordner (Ablauf nicht pruefbar)"; sk_z[akt] += 1
            else: sk_z["englisch, JP-Skript ist nicht japanisch"] += 1
        else:  # lokal nicht englisch oder fehlt
            gef = None
            for qn, qd in quellen:
                qp = qd / stem
                if qp.is_file():
                    d_, s_ = lade(qp)
                    if s_ == "en": gef = (qn, d_); break
            if gef:
                akt = f"ersetzen durch englisches Skript aus {gef[0]}"
                qpfad = None
                for qn, qd in quellen:
                    if qn == gef[0] and (qd / stem).is_file(): qpfad = str(qd / stem); break
                neu = gef[1]
                if jd is not None and js == "ja":
                    try:
                        out, k, unt = evsc.zusammenfuehren(jd, gef[1])
                        if out != gef[1]: akt += " + mit JP-Ablauf mischen"; neu = out
                        else: akt += " (Ablauf schon wie JP)"
                    except evsc.NichtZuordenbar: akt += " (nicht mischbar: bleibt englisch)"
                    except Exception: pass
                todo.append(("skript_quelle", n, qpfad, neu, gef[0]))
                sk_z["englisches Skript gefunden: ersetzen"] += 1
            else:
                akt = "kein Englisch in den Quellen"
                if ls == "fehlt":
                    akt += "; fehlt lokal" + (" -> JP-Skript aus JP-Ordner kopieren" if (jd is not None) else "")
                    sk_z["fehlt lokal, kein Englisch"] += 1
                    if jd is not None: todo.append(("jp_kopie", n))
                else: sk_z["kein Englisch gefunden (lokal " + ls + ")"] += 1
        if akt: zeilen.append([n, "adv/scenario", f"lokal {ls}, JP {js}", akt])
        if i % 500 == 0: log(f"  {i}/{len(skr)}")

    # 4b) Anwenden
    if a.anwenden:
        anwenden(a, res, jp_res, JPL, todo, ausgabe, T, lade)
        return

    # 5) Bericht
    with open(ausgabe / "Resource_Abgleich.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";"); w.writerow(["Datei", "Ordner", "Ist", "Aktion (Trockenlauf)"]); w.writerows(zeilen)
    with open(ausgabe / "Resource_Abgleich_Bericht.txt", "w", encoding="utf-8") as f:
        W = lambda s="": f.write(s + "\n")
        W(f"Resource_Abgleich {__version__}  {datetime.now():%Y-%m-%d %H:%M:%S}  (TROCKENLAUF, nichts veraendert; {'nur Groesse' if a.nur_groesse else 'MD5'})")
        W(f"resource: {res}\nJP-Ordner: {jp_root}\nGlobal-fileInfo: {handy_fi}")
        W(f"JP-Liste {len(JPL)}  Global-Liste {len(GLL)}  nur JP {len(set(JPL) - set(GLL))}  nur Global {len(set(GLL) - set(JPL))}")
        W(f"\nJP-Ordner selbst: {len(jp_fehlt)} Dateien der JP-Liste fehlen dort, {len(jp_groesse_falsch)} haben eine andere Groesse als in der Liste")
        for n in (jp_fehlt + jp_groesse_falsch)[:50]: W("   " + n)
        W("\n=== Skripte (adv/scenario) ===")
        for k, v in sorted(sz.items()): W(f"  {k}: {v}")
        W("  --")
        for k, v in sorted(sk_z.items(), key=lambda x: -x[1]): W(f"  {k}: {v}")
        W("\n=== Dateien nach Ordner: welche Fassung liegt lokal? (fehlt / JP / GLOBAL / GLEICH / ANDERS) ===")
        for gr in sorted(ist_z):
            c = ist_z[gr]; W(f"  {gr:16s} Regel {REGEL.get(gr, 'offen'):7s} " + "  ".join(f"{k} {c[k]}" for k in ("fehlt", "JP", "GLOBAL", "GLEICH", "ANDERS")))
        W("\n=== Was das Studio tun WUERDE (ohne Skripte) ===")
        for gr in sorted(z):
            W(f"  {gr}:")
            for k, v in z[gr].most_common(): W(f"      {k}: {v}")
        W("\nEinzelliste: Resource_Abgleich.csv")
    log(f"Fertig: {ausgabe / 'Resource_Abgleich_Bericht.txt'}")


if __name__ == "__main__":
    main()
