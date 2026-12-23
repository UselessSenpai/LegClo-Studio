"""Prueft den Export-Ordner gegen die fileInfo des Spiels (Wahrheit fuer die Ablage) und raeumt auf. Nur Standardbibliothek + fileinfo.py.

Ablage-Regel (aus game_extract.py): Eine Datei der fileInfo  <Ordner>/<name>  erzeugt Ausgabedateien in  Export/<Art>/<Ordner>/  oder, bei Unity-Buendeln mit
mehreren Objekten, in  Export/<Art>/<Ordner>/<name ohne Endung>/  (Sound auch _unkonvertiert). Jede Datei im Export muss in einem solchen Ordner liegen.

Pruefung (ohne --anwenden, aendert nichts):
  A  'umlegbar'  : Ordner liegt NICHT an einem fileInfo-Ordner, aber genau EIN fileInfo-Ordner ist einen Ordner zu viel/zu wenig entfernt
                   (Dateiname entscheidet bei mehreren) -> beim Anwenden dorthin VERSCHOBEN
  B  'Zwilling'  : Datei im falschen Ordner, dieselbe Datei liegt schon im richtigen/naechsten Ordner -> beim Anwenden geloescht, wenn BYTE-GLEICH (SHA-256)
  C  'verdaechtig': Datei liegt in einem fileInfo-Ordner, ihr Name gehoert aber laut fileInfo eindeutig in einen anderen Ordner -> nur mit byte-gleichem Zwilling
                   dort wird die falsche Kopie geloescht, sonst nur gemeldet
  D  'unklar'    : alles andere -> NICHT angefasst, nur gemeldet
  E  resource-Dateien, die die fileInfo nicht kennt -> nur gemeldet
Grob (--grob, zusaetzlich zu --anwenden): Reste aus D werden nach bester Naehe einsortiert (ein Ordner zu viel/zu wenig, auch wenn der Zielordner nur auf der Platte existiert; sonst der gueltige fileInfo-Ordner mit den meisten gleichen letzten zwei Ordnernamen, wenn eindeutig). Nur VERSCHIEBEN, nie ueberschreiben; jede Verschiebung steht in Verschiebe_Protokoll.txt (alt -> neu).
Anwenden (--anwenden): A, B, C wie oben; danach leere Ordner entfernen (rmdir loescht nie Inhalt). Falsch abgelegte Dateien mit ANDEREM Inhalt als die Kopie am richtigen Ort (aeltere Fassung) gehen nach Export/_Duplikate (nichts geht verloren).
"""
__version__ = "0.1.0"
import hashlib
import os
import shutil
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fileinfo import Manifest, clean_stem, stem_match  # noqa: E402

KINDS = ("Bild", "Spine", "Text", "Video", "Sound")
SKIP_TOP = {"_Duplikate"}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def quarantine(export, kind, parts, nm):
    """Falsch abgelegte Datei mit ANDEREM Inhalt als der Kopie am richtigen Ort -> Export/_Duplikate/<Art>/<alter Pfad> (nichts geht verloren)."""
    src = Path(export, kind, *parts, nm); dst = Path(export, "_Duplikate", kind, *parts, nm)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()
    shutil.move(str(src), str(dst))


def same(a, b):
    return a.stat().st_size == b.stat().st_size and sha(a) == sha(b)


def main(argv):
    apply = "--apply" in argv
    grob = "--rough" in argv
    args = [a for a in argv if not a.startswith("--")]
    here = Path(__file__).resolve().parent.parent
    export = Path(args[0]) if args else here.parent / "Export"
    res = Path(args[1]) if len(args) > 1 else here.parent / "com.dmm.johren.ntk.legeclo" / "files" / "resource"
    rep = Path(args[2]) if len(args) > 2 else here / "Reports" / "Duplicates_Report.txt"
    rep.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    if apply and grob:       # Korrektur eines Fehlers aus 2.2-2.5.0: Dateien, die direkt unter <Art>/<Ordner> gelandet sind (nie ein fileInfo-Ordner), zurueck an den alten Platz
        pf = rep.parent / "Move_Log.txt"
        if pf.is_file():
            nb_ = 0
            for ln in pf.read_text(encoding="utf-8", errors="replace").splitlines():
                if "  ->  " not in ln:
                    continue
                old_, new_ = ln.split("  ->  ", 1)
                o_, n_ = old_.split("/"), new_.split("/")
                if len(n_) == 3 and o_[0] == n_[0] and o_[0] in KINDS:
                    ns_, os_ = Path(export, *n_), Path(export, *o_)
                    if ns_.is_file() and not os_.exists():
                        os_.parent.mkdir(parents=True, exist_ok=True); shutil.move(str(ns_), str(os_)); nb_ += 1
                        try:
                            ns_.parent.rmdir()
                        except OSError:
                            pass
            if nb_:
                print("Correction: %d files sorted too shallow moved back" % nb_)

    def log(s=""):
        print(s, flush=True); lines.append(s)
    log("Export:   %s" % export); log("resource: %s" % res)
    mf = Manifest(res)
    if not export.is_dir() or not mf:
        log("ERROR: export folder or resource\\fileInfo not found/readable"); open(rep, "w", encoding="utf-8").write("\n".join(lines) + "\n"); return 2
    V = mf.export_dirs()
    log("fileInfo: %d files, %d valid export folders" % (len(mf.paths), len(V)))
    W = defaultdict(set)                 # Kette mit einem Ordner weniger -> laengere gueltige Ketten
    for v in V:
        for i in range(len(v)):
            W[v[:i] + v[i + 1:]].add(v)
    STEM = defaultdict(set)              # Stamm (klein) -> Ordner, in denen die fileInfo ihn kennt
    for n in mf.paths:
        parts = n.lower().split("/")
        STEM[clean_stem(parts[-1]).lower()].add(tuple(parts[:-1]))

    def cands(p):
        c = set()
        for i in range(len(p)):
            q = p[:i] + p[i + 1:]
            if q in V:
                c.add(q)
        return c | W.get(p, set())

    def pick(p, fname):
        c = cands(p)
        if len(c) == 1:
            return next(iter(c))
        m = [x for x in c if V[x] is not None and stem_match(fname, V[x])]
        return m[0] if len(m) == 1 else None

    def where_stem(chain, fname):
        """Gehoert der Name laut fileInfo EINDEUTIG in einen anderen Ordner? -> Zielkette (Ordner oder Ordner/Stamm) oder None."""
        s = fname.lower(); hit = None
        while True:
            if s in STEM:
                hit = (s, STEM[s]); break
            i = max(s.rfind("."), s.rfind("_"))
            if i <= 0:
                break
            s = s[:i]
        if not hit or len(hit[1]) != 1:
            return None
        d = next(iter(hit[1]))
        return None if d == chain else (d, hit[0])

    bad = defaultdict(list)      # (Art, Teile) -> Namen   (Ordner nicht in der fileInfo)
    verd = []                    # (Art, Teile, Name, Zielkette(n))   (Ordner ok, Name passt nicht)
    n = ok = 0
    for kind in KINDS:
        base = export / kind
        if not base.is_dir():
            continue
        for dp, dn, fn in os.walk(base):
            dn[:] = [d for d in dn if d not in SKIP_TOP]
            parts = Path(dp).relative_to(base).parts
            chain = tuple(x.lower() for x in parts)
            for f in fn:
                n += 1
                if chain not in V:
                    bad[(kind, parts)].append(f); continue
                ok += 1
                if V[chain] is not None and not stem_match(f, V[chain]):
                    w = where_stem(chain, f)
                    if w:
                        verd.append((kind, parts, f, w))
        log("  %s read (%d files so far)" % (kind, n))
    nb = sum(len(v) for v in bad.values())
    log("Files in the export: %d; in a fileInfo folder: %d; NOT (folder unknown): %d in %d folders; name does not fit the folder: %d" % (n, ok, nb, len(bad), len(verd)))

    plan = []; strays = []       # strays: (Art, Teile, Name, [Zielketten zum Zwillings-Vergleich])
    unklar = defaultdict(list)
    for (kind, parts), names in bad.items():
        low = tuple(x.lower() for x in parts)
        grp = defaultdict(list)
        for nm in names:
            t = pick(low, nm)
            if t:
                grp[t].append(nm)
            else:                # kein eindeutiges Ziel: Zwilling in einem Ordner weniger?
                tw = [low[:i] + low[i + 1:] for i in range(len(low))]
                strays.append((kind, parts, nm, tw))
        for t, nms in grp.items():
            plan.append((kind, parts, t, nms))
    for kind, parts, f, (d, st) in verd:
        strays.append((kind, parts, f, [d + (st,), d]))

    def twin_path(kind, chain, nm):
        p = Path(export, kind, *chain, nm)
        return p if p.is_file() else None
    # Vorschau: Zwillinge gleicher Groesse
    zw = defaultdict(int); rest = defaultdict(list); verd_rest = []; rest_items = []
    vk = {(k, p, f): w for k, p, f, w in verd}
    for kind, parts, nm, tdirs in strays:
        src = Path(export, kind, *parts, nm); hit = None
        for td in tdirs:
            t = twin_path(kind, td, nm)
            if t and src.exists() and t.stat().st_size == src.stat().st_size:
                hit = td; break
        if hit is not None:
            zw[(kind, "/".join(parts))] += 1
        elif (kind, parts, nm) in vk:
            verd_rest.append((kind, parts, nm))
        else:
            rest[(kind, "/".join(parts))].append(nm); rest_items.append((kind, parts, nm))
    def grob_target(kind, parts):
        """Naechster Zielordner fuer einen Rest (Kette, klein) oder None. 1) genau ein Ordner zu viel/zu wenig, Zielordner gueltig ODER auf der Platte vorhanden;
        2) sonst der gueltige fileInfo-Ordner mit den meisten gleichen LETZTEN Ordnernamen (mind. 2, eindeutig)."""
        low = tuple(x.lower() for x in parts)
        c = set()
        for i in range(len(low)):
            if i == len(low) - 1 and not (i > 0 and low[i] == low[i - 1]):
                continue                  # letzten Ordner (z. B. Buendel-Unterordner) nie entfernen, ausser er doppelt den davor
            q = low[:i] + low[i + 1:]
            if q and (q in V or Path(export, kind, *q).is_dir() or (i < len(low) - 1 and len(q) >= 3 and q[:-1] in V)):   # Ziel gueltig, auf der Platte da, oder Buendel-Unterordner unter gueltigem fileInfo-Ordner
                c.add(q)
        if len(c) == 1:
            return next(iter(c))
        if len(c) > 1:
            return None
        best, top = 1, []
        for v in V:
            k = 0
            for x, y in zip(low[::-1], v[::-1]):
                if x != y:
                    break
                k += 1
            if k > best:
                best, top = k, [v]
            elif k == best and k >= 2:
                top.append(v)
        return top[0] if len(top) == 1 and best >= 2 else None
    gp = defaultdict(int); gcache = {}
    for kind, parts, nm in rest_items:
        key = (kind, parts)
        if key not in gcache:
            gcache[key] = grob_target(kind, parts)
        if gcache[key]:
            gp[(kind, "/".join(parts), "/".join(gcache[key]))] += 1
    nplan = sum(len(x[3]) for x in plan)
    log(); log("=== A movable (right place is clear): %d files in %d folders ===" % (nplan, len(plan)))
    roots = defaultdict(int)
    for kind, parts, t, names in plan:
        r = len(parts)
        for i in range(1, len(parts)):
            if parts[i].lower() == parts[i - 1].lower():
                r = i + 1; break
        roots["%s/%s" % (kind, "/".join(parts[:min(r, 3)]))] += len(names)
    for k, v in sorted(roots.items(), key=lambda x: -x[1])[:60]:
        log("  %6d  %s" % (v, k))
    log(); log("=== B/C twins of the same size (the wrong copy is deleted when applying, if byte-identical): %d files in %d folders ===" % (sum(zw.values()), len(zw)))
    for (k, d), c in sorted(zw.items(), key=lambda x: -x[1])[:60]:
        log("  %6d  %s/%s" % (c, k, d))
    log(); log("=== C name belongs elsewhere according to fileInfo, no twin there - only reported: %d ===" % len(verd_rest))
    for kind, parts, f in verd_rest[:60]:
        log("  %s/%s/%s  -> fileInfo folder: %s" % (kind, "/".join(parts), f, "/".join(vk[(kind, parts, f)][0])))
    log(); log("=== D unclear - NOT touched: %d files in %d folders ===" % (sum(len(v) for v in rest.values()), len(rest)))
    for (k, d), nms in sorted(rest.items())[:300]:
        log("  %s/%s  (%d files)" % (k, d, len(nms)))
    if len(rest) > 300:
        log("  ... %d more folders" % (len(rest) - 300))
    log(); log("=== D2 can be sorted with --rough (best match, not certain): %d files in %d folders ===" % (sum(gp.values()), len(gp)))
    for (k, d, t), c in sorted(gp.items(), key=lambda x: -x[1])[:80]:
        log("  %6d  %s/%s  ->  %s/%s" % (c, k, d, k, t))
    log(); log("=== E resource: files that fileInfo does not know ===")
    LB = defaultdict(list)                       # Dateiname (klein) -> fileInfo-Pfade
    LS = defaultdict(list)                       # Stamm ohne Endung (klein) -> fileInfo-Pfade
    for pth in mf.paths:
        LB[pth.rsplit("/", 1)[-1].lower()].append(pth)
        LS[clean_stem(pth.rsplit("/", 1)[-1]).lower()].append(pth)
    EXT = defaultdict(set)                       # volle Endung (z. B. evsc.bytes) -> fileInfo-Ordner
    for pth in mf.paths:
        b_ = pth.rsplit("/", 1)[-1].lower()
        if "." in b_:
            EXT[b_.split(".", 1)[1]].add(pth.rsplit("/", 1)[0])
    unk = []
    for dp, dn, fn in os.walk(res):
        for f in fn:
            r = (Path(dp) / f).relative_to(res).as_posix()
            if r != "fileInfo" and not mf.known(r):
                unk.append(r)
    e_move = []; e_type = []; e_dup = []; e_diff = []; e_sim = []; e_none = []
    for r in sorted(unk):
        nm = r.rsplit("/", 1)[-1].lower(); sp = Path(res, *r.split("/"))
        c = LB.get(nm, [])
        if len(c) > 1:
            t = mf.place(r); c = [t] if t else c
        if len(c) == 1:
            tp = Path(res, *c[0].split("/"))
            if tp.is_file():
                (e_dup if sp.stat().st_size == tp.stat().st_size and sha(sp) == sha(tp) else e_diff).append((r, c[0]))
            else:
                e_move.append((r, c[0]))
        elif len(c) > 1:
            e_sim.append((r, "several with the same name: %s" % ", ".join(c[:3])))
        else:
            ext = nm.split(".", 1)[1] if "." in nm else ""
            ed = EXT.get(ext, set()); cur = r.rsplit("/", 1)[0] if "/" in r else ""
            dd_ = []
            for x_ in cur.lower().split("/"):
                if not dd_ or dd_[-1] != x_:
                    dd_.append(x_)
            dd_ = "/".join(dd_)
            tgt = None
            if ext and len(ed) == 1:
                tgt = next(iter(ed))                       # diese Dateiart kommt in der fileInfo nur in EINEM Ordner vor
            elif ext and dd_ in ed:
                tgt = dd_                                   # Ordner nach Zusammenziehen doppelter Namen (ui/ui -> ui) ist ein fileInfo-Ordner dieser Dateiart
            if tgt is not None and tgt != cur.lower():
                dp_ = Path(res, *tgt.split("/"), nm)
                if not dp_.exists():
                    e_type.append((r, tgt + "/" + nm)); continue
                if sp.stat().st_size == dp_.stat().st_size and sha(sp) == sha(dp_):
                    e_dup.append((r, tgt + "/" + nm)); continue
                e_diff.append((r, tgt + "/" + nm)); continue
            sm = [x for x in LS.get(clean_stem(nm).lower(), [])]
            if sm:
                e_sim.append((r, "similar (same name, other extension): %s" % sm[0]))
            else:
                e_none.append(r)
    log("  %d files: sorted by name %d | by file type %d | byte-identical duplicate at the fileInfo place %d | other version there %d | similar one present %d | without counterpart in fileInfo %d" % (len(unk), len(e_move), len(e_type), len(e_dup), len(e_diff), len(e_sim), len(e_none)))
    try:
        with open(rep.parent / "Resource_Unknown.txt", "w", encoding="utf-8") as uf:
            uf.write("resource files that fileInfo does not know (%d)\n\n" % len(unk))
            for tit, items in (("SORT by file name (fileInfo knows the name in exactly one place and the file is missing there)", e_move), ("SORT by file type (extension occurs in fileInfo only in this folder, or folder after merging double names)", e_type), ("BYTE-IDENTICAL DUPLICATE (already at the fileInfo place)", e_dup),
                               ("OTHER VERSION is at the fileInfo place", e_diff), ("SIMILAR / AMBIGUOUS", e_sim)):
                uf.write("=== %s: %d ===\n" % (tit, len(items)))
                for a_, b_ in items:
                    uf.write("%s  ->  %s\n" % (a_, b_))
                uf.write("\n")
            uf.write("=== WITHOUT COUNTERPART in fileInfo (stay): %d ===\n" % len(e_none))
            for a_ in e_none:
                uf.write("%s  (%d Bytes)\n" % (a_, Path(res, *a_.split("/")).stat().st_size))
        log("  complete list: Resource_Unknown.txt")
    except OSError:
        pass
    grp = defaultdict(int)
    for a_ in e_none:
        grp["/".join(a_.split("/")[:3])] += 1
    for k, v in sorted(grp.items(), key=lambda x: -x[1])[:25]:
        log("    without counterpart: %5d  %s" % (v, k))

    if apply and (plan or strays or e_move or e_type or e_dup or grob):
        log(); log("=== Apply ===")
        moved = dup = removed = quar = 0; conflicts = []; touched = set()
        for kind, parts, t, names in plan:
            sd = Path(export, kind, *parts); dd = Path(export, kind, *t)
            for nm in names:
                src = sd / nm
                if not src.exists():
                    continue
                dst = dd / nm
                if dst.exists():
                    if same(src, dst):
                        src.unlink(); dup += 1
                    else:
                        quarantine(export, kind, parts, nm); quar += 1; touched.add((kind, parts))
                else:
                    dd.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(src), str(dst)); moved += 1
            touched.add((kind, parts))
        for kind, parts, nm, tdirs in strays:
            src = Path(export, kind, *parts, nm)
            if not src.exists():
                continue
            for td in tdirs:
                t = twin_path(kind, td, nm)
                if t:
                    if same(src, t):
                        src.unlink(); dup += 1; touched.add((kind, parts))
                    elif tuple(x.lower() for x in parts) not in V:
                        quarantine(export, kind, parts, nm); quar += 1; touched.add((kind, parts))
                    else:
                        conflicts.append("%s/%s/%s  <->  %s/%s/%s (different content, both places valid)" % (kind, "/".join(parts), nm, kind, "/".join(td), nm))
                    break
        rm_ = rd_ = 0
        for r, t in e_move + e_type:
            src = Path(res, *r.split("/")); dst = Path(res, *t.split("/"))
            if src.is_file() and not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True); shutil.move(str(src), str(dst)); rm_ += 1
        for r, t in e_dup:
            src = Path(res, *r.split("/")); dst = Path(res, *t.split("/"))
            if src.is_file() and dst.is_file() and same(src, dst):
                src.unlink(); rd_ += 1
        log("resource: %d files sorted according to fileInfo, %d byte-identical duplicates deleted (the rest stays, see Resource_Unknown.txt)" % (rm_, rd_))
        if grob:
            gm = 0; prot = []
            for kind, parts, nm in rest_items:
                src = Path(export, kind, *parts, nm); t = gcache.get((kind, parts))
                if not t or not src.exists():
                    continue
                dst = Path(export, kind, *t, nm)
                if dst.exists():
                    if same(src, dst):
                        src.unlink(); dup += 1; touched.add((kind, parts))
                    else:
                        quarantine(export, kind, parts, nm); quar += 1; touched.add((kind, parts))
                    continue
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst)); gm += 1; touched.add((kind, parts))
                prot.append("%s/%s/%s  ->  %s/%s/%s" % (kind, "/".join(parts), nm, kind, "/".join(t), nm))
            if prot:
                with open(rep.parent / "Move_Log.txt", "w", encoding="utf-8") as pf:
                    pf.write("\n".join(prot) + "\n")
            log("Roughly sorted: %d files (log old -> new: Move_Log.txt)" % gm)
        if grob:       # Rettung: Dateien in Export/_Duplikate, die einen EINDEUTIGEN fileInfo-Ordner haben und dort noch fehlen (z. B. worldmap-Masken), dorthin zurueck
            qd = Path(export, "_Duplikate"); rs = 0
            if qd.is_dir():
                for kind in KINDS:
                    for dp, dn, fn in os.walk(qd / kind):
                        pr = Path(dp).relative_to(qd / kind).parts
                        if not pr:
                            continue
                        t = grob_target(kind, pr)
                        if not t or t not in V:
                            continue
                        for nm in fn:
                            src = Path(dp, nm); dst = Path(export, kind, *t, nm)
                            if not dst.exists():
                                dst.parent.mkdir(parents=True, exist_ok=True); shutil.move(str(src), str(dst)); rs += 1
                for dp, dn, fn in os.walk(qd, topdown=False):
                    try:
                        Path(dp).rmdir()
                    except OSError:
                        pass
            log("Rescue from _Duplikate: %d files back to the fileInfo folder" % rs)
        for kind, parts in sorted(touched, key=lambda x: -len(x[1])):
            for i in range(len(parts), 0, -1):
                try:
                    Path(export, kind, *parts[:i]).rmdir(); removed += 1
                except OSError:
                    break
        log("Moved: %d; byte-identical misplaced copies deleted: %d; differing misplaced ones moved to Export/_Duplikate: %d; empty folders removed: %d" % (moved, dup, quar, removed))
        if conflicts:
            log("Same name, DIFFERENT content - nothing changed (%d):" % len(conflicts))
            for c in conflicts[:100]:
                log("  " + c)
    elif plan or strays or e_move or e_type or e_dup:
        log(); log("Check only - nothing changed. To clean up, run again with --apply.")
    else:
        log(); log("Nothing to clean up.")
    open(rep, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
