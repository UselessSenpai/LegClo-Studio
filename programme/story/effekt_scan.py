"""Welche Skripte (Export/Text/adv/scenario/*.evsc) benutzen welche ADV-Effekte (CHARA_EFFECT_ANIMATION)?
Gruppiert nach Effekt, mit Art aus der AdvEffectTypeList (Spine/Shuriken/Prefab) und Prefab-/Spine-Befund.
Aufruf: python effekt_scan.py --root <Projektordner mit Export> [--resource <Spielordner resource>] [--nur ae_kaji_all]
Schreibt <root>/Export/effekte_bericht.txt. Nichts wird veraendert."""
__version__ = "1.0.0-test"
import os, sys, json, argparse, collections
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ARTEN = {0: "Spine", 1: "Shuriken", 2: "Prefab"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--resource", default="")
    ap.add_argument("--nur", default="")
    a = ap.parse_args()
    root = Path(a.root); export = root / "Export"
    os.environ["LEGECLO_ROOT"] = str(root)
    import story_render as s
    import story_need as n
    s.set_root(root)
    types = {e["effect"]: e for e in json.load(open(HERE / "effect_types.json", encoding="utf-8"))}
    files = sorted((export / "Text/adv/scenario").glob("*.evsc"))
    use = collections.defaultdict(set); fehler = []
    for i, f in enumerate(files, 1):
        try:
            ev, _ = s.compile_script(str(f), lengths=False)
        except Exception as e:
            fehler.append(f"{f.stem}: {type(e).__name__}: {e}"); continue
        for e in ev:
            if e["k"] == "effect":
                use[str(e["args"][1])].add(f.stem)
        if i % 200 == 0:
            print(f"{i}/{len(files)} ...", flush=True)
    res = a.resource or None
    out = [f"Effekt-Bericht - {len(files)} Skripte, {len(fehler)} nicht lesbar", ""]
    for nm in sorted(use):
        if a.nur and a.nur not in nm:
            continue
        t = types.get(nm)
        art = ARTEN.get(t["kind"], "?") if t else "NICHT in AdvEffectTypeList"
        ok = n._effekt_ok(export, nm, res)
        out.append(f"{nm}  [{art}{', hinten' if t and t['back'] else ''}]  Dateien: {'ok' if ok else 'fehlen'}  Skripte: {len(use[nm])}")
        for st in sorted(use[nm]):
            out.append("    " + st)
    if fehler:
        out += ["", "Nicht lesbar:"] + ["    " + x for x in fehler]
    txt = "\n".join(out)
    (export / "effekte_bericht.txt").write_text(txt, encoding="utf-8")
    print(txt if len(txt) < 20000 else txt[:20000] + "\n... (Rest in effekte_bericht.txt)")


if __name__ == "__main__":
    main()
