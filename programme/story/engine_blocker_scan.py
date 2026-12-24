"""Blocker-Inventur (nur Lesen, erzeugt kein Video): sucht in ALLEN Szenen jede Stelle, an der Scene.frame wegen "Zusammenspiel/Ebene nicht belegt" abbrechen wuerde - ohne zu rendern (nur Zustand je Bild).
Zusaetzlich: Fehler beim Aufbau der Szene (Befehle/Effekte/Figuren ohne Beleg) je Szene.
Aufruf:  python engine_blocker_scan.py --root <LegeClo Project> [--resource <Ordner>] [--ordner Skripte_Video] [--filter hs_] [--max N] [--genau]
  --ordner  Unterordner von root mit den .evsc (Standard Skripte_Video); mehrfach moeglich
  --genau   jedes Bild pruefen (Standard: jedes 2. Bild plus Ereigniszeitpunkte und das Bild danach)
Ergebnis: <root>\\Szene_Voll_Test\\engine_blocker_scan.txt (laufend aktualisiert)
Die Regeln sind eine Nachbildung der Abbruch-Pruefungen in Scene.frame (story_render.py, Abschnitt 'Szene %s: ... zusammen mit ...')."""
import sys, argparse, time, math
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import story_render as s


def konflikte(sc, t, W, H, shake_ev):
    """Liste (Regel, Einzelheit) fuer Zeit t; gleiche Bedingungen wie in Scene.frame."""
    st = sc.state(t); out = []
    if st['prefab']: return out      # event picture (PREFAB_PLAY) covers everything the rules below are about
    kg = sc.kg is not None and sc.kg.active(t); ov = st['ov']; film = bool(ov) and ov[0] != 'still'
    gy = st['gray']; gbg = gy.get(1, (0, 0.0))[1]; gst = gy.get(2, (0, 0.0))[1]
    dk = s.dark_factor(st['dark'], t); zk, zx, zy = sc.camera(t); cam = abs(zk - 1.0) > 1e-6 or zx or zy
    if gbg > 0 and kg: out.append(('GRAY_SCALE on background + battle card', ''))
    if dk > 0 and kg: out.append(('DARK_EFFECT + battle card', ''))
    if dk > 0 and film: out.append(('DARK_EFFECT + Film', str(ov[1])))
    if ov and gst > 0 and film: out.append(('GRAY_SCALE still layer + movie', str(ov[1])))
    fd = film and sc._film_deckt(st, t, W, H, fast=True)      # 16.12.: film covers everything zoomed/shaken (same rule as Scene.frame); 17.12.: fast = no picture decoding
    sdx, sdy = (0.0, 0.0) if fd else sc.buehne_d(t)      # gleiche Funktion wie Scene.frame (SHAKE + Zoom-Uebergaenge, libil2cpp-Reihenfolge)
    if (sdx or sdy) and (ov or kg and cam): out.append(('SHAKE + ' + '/'.join(n for n, c in (('Still/movie', ov), ('Battle card with camera zoom', kg and cam)) if c), ''))
    if (sdx or sdy) and cam and not (ov or kg):
        gr = sc.shake_zoom_grund(t)      # gleiche Regel wie Scene.frame (eine Funktion)
        if gr: out.append(('SHAKE + zoom transition (order without evidence)', gr[:90]))
    if cam and film and not fd: out.append(('Camera zoom + movie', str(ov[1])))
    if cam and not fd and sc.zoom_rand(t, W, H): out.append(('Camera zoom shows an area outside the picture', '%.3f/%.1f/%.1f' % (zk, zx, zy)))
    bfk = s.dark_factor(st['bf'], t) if st['bf'] else 0.0
    if bfk > 0 and kg: out.append(('BLACK_FRAME + battle card', ''))
    if bfk > 0 and film: out.append(('BLACK_FRAME + Film', str(ov[1])))
    return out


def quiet(sc, t, kinds):
    """True = none of the rules in konflikte can apply at time t, so the state of the scene is not needed: every rule needs a battle card, a camera zoom, a moved stage or a movie together with a darkening, grey or black frame."""
    if sc.kg is not None and sc.kg.active(t): return False
    if 'movie' in kinds:
        on = colour = False
        for e in sc.ev:
            if e['t'] > t: break
            if e['k'] == 'movie': on = True
            elif e['k'] == 'movie_stop': on = False
            elif e['k'] in ('dark', 'gray', 'bframe'): colour = True
        if on and colour: return False      # a movie alone is no conflict: it needs a darkening, a grey level or a black frame (camera and shake: below)
    if 'czoom' in kinds:
        zk, zx, zy = sc.camera(t)
        if abs(zk - 1.0) > 1e-6 or zx or zy: return False
    if 'czoom' in kinds or 'shake' in kinds:
        dx, dy = sc.buehne_d(t)
        if dx or dy: return False
    return True


def scan_scene(sc, genau, t0=0.0, t1=None):
    """Konflikt-Laeufe der Szene (nur im Zeitfenster t0..t1, Standard ganze Szene); wird auch von story_build VOR dem Rendern benutzt."""
    W, H = s.P['W'], s.P['H']; step = 1 if genau else 2
    shake_ev = [e for e in sc.ev if e['k'] == 'shake' and e['place'] == 0]
    frames = set(range(0, int(sc.total * 60) + 1, step)); full = set(); kinds = {e['k'] for e in sc.ev}      # full: pictures around every command, always checked completely (that also finds commands without evidence)
    for e in sc.ev:
        f0 = int(round(e['t'] * 60))
        frames.update((f0 - 1, f0, f0 + 1, f0 + 2)); full.update((f0 - 1, f0, f0 + 1, f0 + 2))
        if e['k'] == 'czoom': frames.update(range(f0, f0 + len(e['track']) + 2, 1 if genau else 3))
    runs = {}; f0_ = int(math.floor(t0 * 60 + 1e-6)); f1_ = int(math.ceil((sc.total if t1 is None else t1) * 60 - 1e-6))
    for f in sorted(x for x in frames if x >= 0 and f0_ <= x <= f1_):
        t = f / 60.0
        try: ks = [] if f not in full and quiet(sc, t, kinds) else konflikte(sc, t, W, H, shake_ev)
        except Exception as ex: ks = [('ERROR while checking: ' + type(ex).__name__ + ' ' + str(ex)[:70], '')]
        for name, det in ks:
            r = runs.setdefault(name, [])
            if r and t - r[-1][1] <= 3.5 / 60 and r[-1][2] == det: r[-1][1] = t
            else: r.append([t, t, det])
    return runs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True); ap.add_argument("--resource", default=""); ap.add_argument("--folder", "--ordner", dest="ordner", metavar="FOLDER", action="append"); ap.add_argument("--filter", default="")
    ap.add_argument("--max", type=int, default=0); ap.add_argument("--exact", "--genau", dest="genau", action="store_true")
    a = ap.parse_args(); root = Path(a.root)
    s.set_root(a.root); s.set_res(a.resource); s.ensure_node(); s.P['SPR_FPS'] = 60.0
    files = []
    for sub in (a.ordner or ['Skripte_Video']):
        files += sorted(x for x in (root / sub).rglob('*.evsc*') if 'Sicherung' not in str(x) and a.filter in x.name)
    seen = set(); fl = []
    for f in files:
        k = f.name.split('.evsc')[0]
        if k not in seen: seen.add(k); fl.append(f)
    if a.max: fl = fl[:a.max]
    print('%d scenes' % len(fl), flush=True)
    ok = 0; bau = []; konf = {}; fehl = []; t0 = time.perf_counter(); outp = root / 'Szene_Voll_Test' / 'engine_blocker_scan.txt'; status = {}
    def schreibe(fertig):
        L = ['Blocker inventory %s: %d of %d scenes, %.0f s' % ('DONE' if fertig else 'running', ok + len(bau) + len(fehl), len(fl), time.perf_counter() - t0), '']
        L.append('A) Scenes without any blocker: %d' % ok); L.append('')
        L.append('B) Scenes that stop already while being set up (command/effect/character without evidence): %d' % len(bau))
        for nm, msg in bau: L.append('   %-44s %s' % (nm, msg[:230]))
        L += ['', 'C) Interaction blockers while rendering (rule: scenes, first time):']
        if not konf: L.append('   none')
        for rule, d in sorted(konf.items(), key=lambda x: -len(x[1])):
            L.append('   %-60s %d scene(s)' % (rule, len(d)))
            for nm, runs in sorted(d.items())[:60]: L.append('        %-40s %s' % (nm, '; '.join('%.2f-%.2f s%s' % (x0, x1 + 1 / 60, (' [' + det + ']') if det else '') for x0, x1, det in runs[:4]) + (' ...' if len(runs) > 4 else '')))
            if len(d) > 60: L.append('        ... and %d more' % (len(d) - 60))
        L += ['', 'D) Scenes that could not be checked (error in the tool): %d' % len(fehl)]
        for nm, msg in fehl[:40]: L.append('   %-44s %s' % (nm, msg[:200]))
        try:
            outp.parent.mkdir(exist_ok=True); outp.write_text('\n'.join(L) + '\n', encoding='utf8')
            import json      # maschinenlesbar je Szene (fuer Bibliothek/Rundlauf): baubar | abbruch + Gruende
            outp.with_suffix('.json').write_text(json.dumps(status, ensure_ascii=False, indent=1, sort_keys=True), encoding='utf8')
        except OSError: pass
        return '\n'.join(L)
    for i, f in enumerate(fl):
        nm = f.name.split('.evsc')[0]
        try: sc = s.Scene(str(f), 'ab_997_black', pruefen=True)
        except s.LayoutNichtBelegt as ex: bau.append((nm, str(ex))); status[nm] = dict(baubar=False, art='Setup', gruende=[str(ex)[:300]]); continue
        except Exception as ex: fehl.append((nm, type(ex).__name__ + ': ' + str(ex))); status[nm] = dict(baubar=None, art='Tool error', gruende=[(type(ex).__name__ + ': ' + str(ex))[:300]]); continue
        try: runs = scan_scene(sc, a.genau)
        except Exception as ex: fehl.append((nm, 'Check: ' + type(ex).__name__ + ': ' + str(ex))); status[nm] = dict(baubar=None, art='Tool error', gruende=[('Check: ' + type(ex).__name__ + ': ' + str(ex))[:300]]); continue
        status[nm] = dict(baubar=not runs, art='' if not runs else 'Interaction', gruende=['%s @ %.2f s' % (r_, v_[0][0]) for r_, v_ in runs.items()])
        if not runs: ok += 1
        for rule, rr in runs.items(): konf.setdefault(rule, {})[nm] = rr
        if (i + 1) % 25 == 0: print('%d/%d  (%.0f s)' % (i + 1, len(fl), time.perf_counter() - t0), flush=True); schreibe(False)
    print(schreibe(True)); print('Saved:', outp)


if __name__ == '__main__':
    main()
