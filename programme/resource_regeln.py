#!/usr/bin/env python3
"""Gemeinsame Regeln fuer Live-Sync, Import und Resource-Abgleich (Stand 11.12., Entscheidung von Eric):
  JP-Fassung  : adv, movie, sound, characters, effectspine, background, battle, particleeffect, worldmap, guildquestex
                (Bilder, Videos, Stimmen, Abloeufe). Eine vorhandene lokale Datei wird von Handy/BlueStacks/Import NIE ersetzt; fehlt sie lokal und gibt es sie im
                JP-Ordner, wird sie von dort aufgefuellt (resource_abgleich.py --anwenden --nur-fehlende), nicht vom Handy geholt.
  Global      : ui (Oberflaeche/Bedienelemente mit englischen Beschriftungen) und font (Schriften der englischen Texte) = alles Textbasierte - gilt die Handy-Fassung; geholt wird, wenn die lokale Datei fehlt oder eine andere Groesse hat.
  Skripte     : adv/scenario/*.evsc.bytes - englischer TEXT gewinnt, japanischer ABLAUF (Befehle) aus dem JP-Ordner; die englische Fassung wird mit dem JP-Ablauf gemischt
                (evsc.zusammenfuehren), geht das nicht, bleibt die englische Datei. Lokales Englisch wird nie durch Nicht-Englisch ersetzt. Keine Backups.
  sonst       : alte Regel (fehlt lokal oder Handy-Datei groesser).
Ist der JP-Ordner nicht erreichbar (config 'jp_root'), gelten die alten Regeln unveraendert (aktiv = False).
Merker: Daten\\Misch_fileInfo.json (geschriebene/gemischte Dateien mit MD5 + Herkunft), Daten\\Skript_Pruefung.json (Handy-Skript-Version schon beurteilt)."""
__version__ = "1.0.0"
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import hashlib, json, os, time
from datetime import datetime
from pathlib import Path

JP_STANDARD = r"D:\Download\legeclox_cl\legeclox_cl\legeclox_cl_Data"
REGEL = {"adv": "JP", "movie": "JP", "sound": "JP", "characters": "JP", "effectspine": "JP", "background": "JP", "battle": "JP",
         "particleeffect": "JP", "worldmap": "JP", "guildquestex": "JP", "ui": "GLOBAL", "font": "GLOBAL"}
SKRIPT_PRAEFIX = "adv/scenario/"


def ist_skript(rel):
    r = str(rel).replace("\\", "/").lower()
    return r.startswith(SKRIPT_PRAEFIX) and r.endswith(".evsc.bytes")


def lade_liste(p):
    d = json.loads(Path(p).read_text(encoding="utf-8-sig"))
    return {x["Name"]: x for x in d["List"]}


def md5_von(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def ersetzen(tmp, ziel):
    """tmp -> ziel (atomar, mit Wiederholung falls die Datei gerade benutzt wird)."""
    import stat
    err = None
    for _ in range(8):
        try:
            try: os.chmod(ziel, stat.S_IREAD | stat.S_IWRITE)
            except OSError: pass
            os.replace(tmp, ziel); return
        except PermissionError as ex:
            err = ex; time.sleep(0.5)
    raise err


def _json_schreiben(pfad, obj):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_name(pfad.name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=0), encoding="utf-8")
    os.replace(tmp, pfad)


class Regeln:
    def __init__(self, here, local, log=print, jp_root=None):
        self.here = Path(here); self.local = Path(local); self.log = log
        cfg = {}
        try: cfg = json.loads((self.here / "config.json").read_text(encoding="utf-8"))
        except Exception: pass
        self.jp_root = Path(jp_root or cfg.get("jp_root") or JP_STANDARD)
        self.jp_res = self.jp_root / "resource"
        self.jpl = {}; self.aktiv = False
        try:
            if (self.jp_res / "fileInfo").is_file():
                self.jpl = lade_liste(self.jp_res / "fileInfo"); self.aktiv = True
        except Exception as ex:  # noqa: BLE001
            log(f"Regeln: JP-fileInfo nicht lesbar ({ex})")
        if not self.aktiv:
            log(f"Regeln: JP-Ordner nicht erreichbar ({self.jp_root}) - es gelten die alten Regeln (Groesse).")
        self.misch_pfad = self.here / "Daten" / "Misch_fileInfo.json"
        self.pruef_pfad = self.here / "Daten" / "Skript_Pruefung.json"
        self.misch = {}; self.pruef = {}
        try: self.misch = {x["Name"]: x for x in json.loads(self.misch_pfad.read_text(encoding="utf-8"))["List"]}
        except Exception: pass
        try: self.pruef = json.loads(self.pruef_pfad.read_text(encoding="utf-8"))
        except Exception: pass
        self._lang = {}

    # ---------- Regeln fuer Dateien ----------
    def art(self, rel):
        r = str(rel).replace("\\", "/")
        if ist_skript(r): return "SKRIPT"
        return REGEL.get(r.split("/")[0].lower(), "offen") if "/" in r else "offen"

    def im_jp(self, rel):
        return rel in self.jpl

    def holen(self, rel, handy_groesse, lokal_groesse):
        """Soll die Handy-Datei geholt werden? lokal_groesse -1 = fehlt lokal."""
        alt = lokal_groesse < 0 or lokal_groesse < handy_groesse
        if not self.aktiv: return alt and not ist_skript(rel) or (lokal_groesse < 0)
        a = self.art(rel)
        if a == "SKRIPT": return self.skript_kandidat(rel, handy_groesse, lokal_groesse)
        if a == "JP":
            if lokal_groesse >= 0: return False                 # vorhandene JP-/lokale Datei bleibt
            return not self.im_jp(rel)                          # fehlt lokal: gibt es sie im JP-Ordner, wird von dort aufgefuellt; sonst (nur Global) vom Handy
        if a == "GLOBAL":
            return lokal_groesse < 0 or lokal_groesse != handy_groesse
        return alt

    # ---------- Skripte ----------
    def _sprache_lokal(self, pfad):
        k = str(pfad)
        if k not in self._lang:
            try:
                import adv_text_englisch as T
                e, o, t, b = T.text_von_buendel(pfad)
                self._lang[k] = T.sprache(b)[0] if o is not None else "fehler"
            except Exception: self._lang[k] = "fehler"
        return self._lang[k]

    def skript_kandidat(self, rel, handy_groesse, lokal_groesse):
        p = self.pruef.get(rel)
        if p and p.get("handy_groesse") == handy_groesse: return False       # diese Handy-Version wurde schon beurteilt
        if lokal_groesse < 0: return True                                  # fehlt lokal
        m = self.misch.get(rel)
        if m and m.get("Size") == lokal_groesse: return False             # lokal bereits von uns gesetzt (englisch/gemischt)
        if lokal_groesse == handy_groesse: return False
        if self._sprache_lokal(self.local / rel) == "en":
            self.pruef[rel] = {"handy_groesse": handy_groesse, "ergebnis": "lokal englisch - bleibt", "zeit": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
            return False
        return True

    def skript_vorbereiten(self, batch_datei, rel, handy_groesse):
        """Handy-/Import-Skript liegt im Zwischenordner (batch_datei). True = die Datei dort ist fertig (englisch, wenn moeglich mit JP-Ablauf gemischt) und darf nach resource;
        False = nicht uebernehmen (Skript nicht englisch / lokal schon englisch). Gibt (ok, Text) zurueck. Aendert die Datei im Zwischenordner, nie die in resource."""
        import adv_text_englisch as T
        import evsc
        zeit = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            e, o, t, data = T.text_von_buendel(batch_datei)
            if o is None: raise RuntimeError("kein TextAsset im Buendel")
        except Exception as ex:  # noqa: BLE001
            self.pruef[rel] = {"handy_groesse": handy_groesse, "ergebnis": f"nicht lesbar: {ex}", "zeit": zeit}
            return False, f"nicht lesbar ({ex})"
        lokal = self.local / rel
        lokal_vorhanden = lokal.is_file()
        if lokal_vorhanden and self._sprache_lokal(lokal) == "en":
            self.pruef[rel] = {"handy_groesse": handy_groesse, "ergebnis": "lokal englisch - bleibt", "zeit": zeit}
            return False, "lokal schon englisch"
        sp = T.sprache(data)[0]
        if sp != "en":
            if lokal_vorhanden:
                self.pruef[rel] = {"handy_groesse": handy_groesse, "ergebnis": f"Quelle nicht englisch ({sp})", "zeit": zeit}
                return False, f"Quelle nicht englisch ({sp})"
            self.pruef[rel] = {"handy_groesse": handy_groesse, "ergebnis": f"neu, nicht englisch ({sp})", "zeit": zeit}
            return True, f"neu ({sp})"                                    # fehlt lokal: uebernehmen, wie es ist
        text = "englisch uebernommen"
        jpp = self.jp_res / rel
        if self.aktiv and rel in self.jpl and jpp.is_file():
            try:
                je, jo, jt, jd = T.text_von_buendel(jpp)
                if jo is not None and T.sprache(jd)[0] == "ja":
                    out, n, unt = evsc.zusammenfuehren(jd, data)
                    if out != data:
                        t.m_Script = out.decode("utf-8", "surrogateescape"); t.save()
                        buf = e.file.save(packer="lz4")
                        tmp = Path(batch_datei).with_name(Path(batch_datei).name + ".mix")
                        tmp.write_bytes(buf)
                        _e, _o, _t, chk = T.text_von_buendel(tmp)
                        if chk != out:
                            try: tmp.unlink()
                            except OSError: pass
                            raise RuntimeError("Gegenprobe fehlgeschlagen")
                        ersetzen(tmp, Path(batch_datei)); text = "englisch + JP-Ablauf gemischt"
                    else: text = "englisch (Ablauf schon wie JP)"
            except evsc.NichtZuordenbar as ex:
                text = f"englisch, nicht mischbar ({ex})"
            except Exception as ex:  # noqa: BLE001
                self.log(f"  Mischen {rel}: {type(ex).__name__}: {ex} - englische Datei bleibt unveraendert")
                text = f"englisch, Mischen fehlgeschlagen ({type(ex).__name__})"
        self.pruef[rel] = {"handy_groesse": handy_groesse, "ergebnis": text, "zeit": zeit}
        return True, text

    # ---------- Merker ----------
    def merke(self, rel, pfad, herkunft, quelle):
        p = Path(pfad)
        self.misch[rel] = {"Name": rel, "Size": p.stat().st_size, "Hash": md5_von(p), "Herkunft": herkunft, "Quelle": quelle, "Zeit": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

    def speichern(self):
        try:
            _json_schreiben(self.misch_pfad, {"List": sorted(self.misch.values(), key=lambda x: x["Name"])})
            _json_schreiben(self.pruef_pfad, self.pruef)
        except OSError as ex:
            self.log(f"Regeln: Merker nicht gespeichert ({ex})")
