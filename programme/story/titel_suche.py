"""Sucht, wo die Spieltitel der Charakter-Story-Szenen (z. B. 'Stop being a dog') in den Spieldaten stehen.
Nur lesen, nichts aendern. Aufruf:
  python titel_suche.py --root "D:\\Download\\LegeClo Project" [--alle] [--text "weiterer Suchtext" ...]
Ergebnis: Szene_Voll_Test\\titel_suche.txt (Datei, Fundort, Ausschnitt)."""
import argparse, os, re, sys, time
from pathlib import Path

STANDARD = ["Stop being a dog", "Can't resist", "Under the stars", "The Sin of Another", "Myself But Not Myself", "Endless Atonement"]
GRAFIK = {"characters", "background", "battle", "effectspine", "particleeffect", "worldmap", "font", "guildquestex", "sound", "movie"}
MAXB = 400 * 1024 * 1024


def muster(texte):
    out = []
    for t in texte:
        for enc in ("utf-8", "utf-16le"):
            out.append((t, enc, t.encode(enc)))
        if "'" in t:
            t2 = t.replace("'", "\u2019")
            for enc in ("utf-8", "utf-16le"):
                out.append((t2, enc, t2.encode(enc)))
    return out


def treffer_in(b, pats):
    res = []
    for t, enc, p in pats:
        i = b.find(p)
        if i >= 0:
            lo = max(0, i - 60); hi = min(len(b), i + len(p) + 60)
            ctx = b[lo:hi]
            try:
                s = ctx.decode(enc, errors="replace")
            except Exception:
                s = repr(ctx)
            res.append((t, enc, i, s.replace("\n", " ").replace("\r", " ")))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--alle", action="store_true", help="auch Grafik-/Ton-/Film-Ordner durchsuchen (langsam)")
    ap.add_argument("--text", action="append", default=[])
    a = ap.parse_args()
    root = Path(a.root)
    pats = muster(STANDARD + a.text)
    try:
        import UnityPy
    except Exception:
        UnityPy = None
    wurzeln = []
    g = root / "com.dmm.johren.ntk.legeclo" / "files"
    if g.exists():
        wurzeln.append(g)
    for n in ("legeclo-x_95", "Export/Text", "Skripte_JP", "Skripte_Video"):
        if (root / n).exists():
            wurzeln.append(root / n)
    out = root / "Szene_Voll_Test" / "titel_suche.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    zeilen = []
    n_dat = n_bund = 0
    t0 = time.time()
    for w in wurzeln:
        for dp, dn, fn in os.walk(w):
            rel = Path(dp).relative_to(w).parts
            if not a.alle and rel and rel[0].lower() in GRAFIK and w.name == "files":
                dn[:] = []
                continue
            if not a.alle and len(rel) >= 2 and rel[0] == "resource" and rel[1].lower() in GRAFIK:
                dn[:] = []
                continue
            for f in fn:
                p = Path(dp) / f
                try:
                    sz = p.stat().st_size
                except OSError:
                    continue
                if sz > MAXB or sz == 0 or f.lower().endswith((".png", ".jpg", ".mp4", ".usm", ".wav", ".ogg", ".acb", ".awb", ".bin")):
                    continue
                n_dat += 1
                try:
                    b = p.read_bytes()
                except OSError:
                    continue
                for t, enc, i, s in treffer_in(b, pats):
                    zeilen.append(f"ROH   {p}  [{enc} @{i}]  {t!r}  ...{s}...")
                if UnityPy is not None and b[:7] == b"UnityFS":
                    n_bund += 1
                    try:
                        env = UnityPy.load(str(p))
                    except Exception as e:
                        zeilen.append(f"FEHLER {p}: {e}")
                        continue
                    for o in env.objects:
                        if o.type.name not in ("TextAsset", "MonoBehaviour"):
                            continue
                        try:
                            rb = bytes(o.get_raw_data())
                        except Exception:
                            continue
                        for t, enc, i, s in treffer_in(rb, pats):
                            nm = ""
                            try:
                                nm = o.read().m_Name
                            except Exception:
                                pass
                            zeilen.append(f"BUNDLE {p}  [{o.type.name} {nm!r} @{i} {enc}]  {t!r}  ...{s}...")
            if time.time() - t0 > 1:
                print(f"\r{n_dat} Dateien, {n_bund} Buendel, {len(zeilen)} Treffer  {Path(dp).name[:40]:40}", end="", flush=True)
                t0 = time.time()
    print()
    kopf = [f"Suche nach: {[t for t in STANDARD + a.text]}", f"Dateien: {n_dat}, Buendel: {n_bund}, Treffer: {len(zeilen)}", f"Wurzeln: {[str(w) for w in wurzeln]}", ""]
    out.write_text("\n".join(kopf + zeilen) + "\n", encoding="utf-8")
    print("\n".join(kopf))
    print("\n".join(z[:300] for z in zeilen[:40]))
    print("->", out)


if __name__ == "__main__":
    main()
