#!/usr/bin/env python3
"""Sind die Charakter-Stimmen (sound/native/chb, chc, chs - die Zeilen der Charakteransicht) vollstaendig da und exportiert?
Nur Lesen, nichts wird veraendert. Fuer jede Sprach-ACB der fileInfo:
  1. liegt sie im lokalen resource-Ordner mit der Groesse der fileInfo (mit --hash zusaetzlich MD5)?
  2. ist sie lesbar, und wie viele Wellenformen (= WAV-Dateien) enthaelt sie?
  3. liegen alle <name>_1.wav ... <name>_N.wav im Export (Export\\Sound\\sound\\native\\<kat>) und sind nicht leer?
Aufruf : stimmen_pruefen.py [--kat chb,chc,chs] [--hash] [--resource PFAD] [--export PFAD]
Ergebnis: Konsole + Berichte\\Stimmen_Pruefung.txt + Berichte\\Stimmen_Pruefung.csv"""
__version__ = "0.2.0"      # 0.2.0: abweichende Gross-/Kleinschreibung der WAV-Namen (z. B. *_China_1.wav zu ACB *_china) wird gefunden und gesondert gemeldet
import argparse, csv, hashlib, json, os, sys
from pathlib import Path

APP = Path(__file__).resolve().parent
HERE = APP.parent
sys.path.insert(0, str(APP))
import acbcues


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def wellen(path):
    """Anzahl Wellenformen der ACB (= Anzahl WAV-Dateien beim Export), None wenn nicht lesbar."""
    try:
        d = acbcues.acb_bytes(path)
        if not d:
            return None
        wf = acbcues.utf(bytes(acbcues.utf(d)[0]["WaveformTable"]))
        return len(wf)
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kat", default="chb,chc,chs")
    ap.add_argument("--hash", action="store_true")
    ap.add_argument("--resource")
    ap.add_argument("--export")
    a = ap.parse_args()
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8-sig"))
    res = Path(a.resource or cfg["resource"])
    exp = Path(a.export or cfg["export"])
    info = json.loads((res / "fileInfo").read_text(encoding="utf-8-sig"))["List"]
    kats = [k.strip() for k in a.kat.split(",") if k.strip()]
    out = []
    rows = []
    for kat in kats:
        pre = f"sound/native/{kat}/"
        eintr = [e for e in info if e["Name"].startswith(pre) and e["Name"].endswith(".acb.bytes")]
        wd = exp / "Sound" / "sound" / "native" / kat
        have = {}
        if wd.is_dir():
            with os.scandir(wd) as it:
                for x in it:
                    if x.name.lower().endswith(".wav"):
                        have[x.name] = x.stat().st_size
        hl = {k.lower(): v for k, v in have.items()}      # Gross-/Kleinschreibung egal (Windows unterscheidet sie nicht)
        z = dict(schreib=[], acb=len(eintr), lokal_fehlt=[], lokal_groesse=[], lokal_hash=[], unlesbar=[], ok=0, luecke=[], wavs=0)
        gebraucht = set()
        for e in sorted(eintr, key=lambda e: e["Name"]):
            stem = e["Name"].split("/")[-1].split(".")[0]
            p = res / e["Name"]
            if not p.is_file():
                z["lokal_fehlt"].append(stem)
                rows.append([kat, stem, "ACB fehlt lokal", "", "", ""])
                continue
            if p.stat().st_size != e["Size"]:
                z["lokal_groesse"].append(f"{stem} (lokal {p.stat().st_size}, fileInfo {e['Size']})")
            if a.hash and e.get("Hash") and md5(p) != e["Hash"].lower():
                z["lokal_hash"].append(stem)
            n = wellen(p)
            if n is None:
                z["unlesbar"].append(stem)
                rows.append([kat, stem, "ACB nicht lesbar", "", "", ""])
                continue
            fehlt = []
            abw = 0
            for i in range(1, n + 1):
                nm = f"{stem}_{i}.wav"
                gebraucht.add(nm.lower())
                if have.get(nm, 0) > 44:
                    continue
                if hl.get(nm.lower(), 0) > 44:
                    abw += 1
                else:
                    fehlt.append(i)
            if abw:
                z["schreib"].append(f"{stem}: {abw} von {n} Dateien mit anderer Schreibweise im Export (z. B. {[k for k in have if k.lower() == (stem + '_1.wav').lower()][:1]})")
            z["wavs"] += n
            if fehlt:
                z["luecke"].append(f"{stem}: {len(fehlt)} von {n} fehlen/leer (Nr. {', '.join(map(str, fehlt[:12]))}{' ...' if len(fehlt) > 12 else ''})")
                rows.append([kat, stem, "WAV-Luecke", n, len(fehlt), ",".join(map(str, fehlt))])
            else:
                z["ok"] += 1
                rows.append([kat, stem, "ok (Schreibweise abweichend)" if abw else "ok", n, 0, ""])
        fremd = sorted(n for n in have if n.lower() not in gebraucht)
        out.append(f"== {kat}: {z['acb']} ACB in der fileInfo, {z['wavs']} WAV-Dateien erwartet, {len(have)} im Export")
        out.append(f"   vollstaendig exportiert: {z['ok']}")
        out.append(f"   ACB fehlt lokal: {len(z['lokal_fehlt'])}   Groesse weicht ab: {len(z['lokal_groesse'])}   nicht lesbar: {len(z['unlesbar'])}" + (f"   MD5 weicht ab: {len(z['lokal_hash'])}" if a.hash else ""))
        out.append(f"   davon mit abweichender Schreibweise der WAV-Namen: {len(z['schreib'])}")
        out.append(f"   mit WAV-Luecken: {len(z['luecke'])}   WAV im Export ohne ACB-Zuordnung: {len(fremd)}")
        for t, lst in (("ACB fehlt lokal", z["lokal_fehlt"]), ("Groesse weicht ab", z["lokal_groesse"]), ("nicht lesbar", z["unlesbar"]), ("MD5 weicht ab", z["lokal_hash"]), ("WAV-Luecken", z["luecke"]), ("Schreibweise abweichend", z["schreib"]), ("WAV ohne Zuordnung", fremd)):
            if lst:
                out.append(f"   -- {t} ({len(lst)}):")
                out += [f"      {x}" for x in lst[:60]] + ([f"      ... +{len(lst) - 60}"] if len(lst) > 60 else [])
    txt = f"Stimmen_Pruefung {__version__}  resource={res}  export={exp}\n" + "\n".join(out)
    print(txt)
    ber = HERE / "Berichte"
    try:
        ber.mkdir(exist_ok=True)
        (ber / "Stimmen_Pruefung.txt").write_text(txt + "\n", encoding="utf-8")
        with open(ber / "Stimmen_Pruefung.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Kategorie", "ACB", "Status", "Wellenformen", "fehlend", "Nummern"])
            w.writerows(rows)
        print(f"\nBericht: {ber / 'Stimmen_Pruefung.txt'}")
    except OSError as e:
        print(f"Bericht nicht geschrieben: {e}")


if __name__ == "__main__":
    main()
