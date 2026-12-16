"""Messung (nur Auswertung, erzeugt kein Video): wie lange braucht ein Bild der Story-Szene, aufgeteilt nach Spine-Pose (Node) und Rest (Zeichnen/Umrechnen)?
Zweck: Beleg, ob eine Echtzeit-Wiedergabe moeglich ist (Bildzeit < 1/60 s) und wo die Zeit hingeht. Nichts davon geht in die Produktion.
Aufruf (wie story_build, gleiche Umgebung/PATH):
  python engine_profil.py <szene.evsc> --root <LegeClo Project> --resource <resource-Ordner> [--fps 60] [--sek 6] [--ab-reward]
Ausgabe: Konsole + <root>\\Szene_Voll_Test\\engine_profil.txt"""
import sys, os, time, json, argparse, statistics
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import story_render as s


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(round(p / 100.0 * (len(v) - 1))))] if v else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scene"); ap.add_argument("--root", required=True); ap.add_argument("--resource", default="")
    ap.add_argument("--fps", type=float, default=60.0); ap.add_argument("--sek", type=float, default=6.0)
    ap.add_argument("--ab-reward", action="store_true", help="zusaetzlich Fenster ab Beginn der Belohnungsszene (erstes Standbild/Film laut Skript)")
    a = ap.parse_args()
    s.set_root(a.root); s.set_res(a.resource); s.ensure_node()
    FPS = a.fps; s.P['SPR_FPS'] = FPS
    sc = s.Scene(a.scene, 'ab_997_black', pruefen=True)
    tot = sc.total
    info = []
    try:
        import moderngl
        c = moderngl.create_standalone_context(); info.append('GL: %s | %s' % (c.info.get('GL_RENDERER'), c.info.get('GL_VERSION'))); c.release()
    except Exception as e:
        info.append('GL: nicht verfuegbar (%s) - CPU-Notloesung' % e)
    info.append('Szene %s, Laenge %.2f s, %dx%d, %g fps, Fenster %.1f s' % (Path(a.scene).stem, tot, s.P['W'], s.P['H'], FPS, a.sek))
    # Zeit in run_pose (Node-Aufruf) getrennt messen
    pose_t = [0.0, 0]
    _orig = s.run_pose
    def timed(*x, **k):
        t0 = time.perf_counter()
        try: return _orig(*x, **k)
        finally: pose_t[0] += time.perf_counter() - t0; pose_t[1] += 1
    s.run_pose = timed
    starts = [min(5.0, tot / 10)] + [tot * f for f in (0.25, 0.5, 0.75)]
    if a.ab_reward:
        rs = [e['t'] for e in sc.ev if e['k'] in ('still', 'movie')]
        if rs: starts.append(min(rs))
    n = int(round(a.sek * FPS)); lines = list(info)
    alle = []
    for t_s in starts:
        t_s = max(0.0, min(t_s, tot - a.sek - 0.1))
        fr = []; pose_t[0] = 0.0; pose_t[1] = 0
        for k in range(n):
            t0 = time.perf_counter()
            f = s.Scene.frame(sc, t_s + k / FPS)[0]
            t1 = time.perf_counter()
            import numpy as np
            b = np.clip(f * 255, 0, 255).astype(np.uint8).tobytes()
            t2 = time.perf_counter()
            fr.append((t1 - t0, t2 - t1))
        tot_ms = [(x + y) * 1000 for x, y in fr]
        lines.append('ab %.2f s: Bild gesamt Median %.1f ms, 95%% %.1f ms, max %.1f ms | davon frame() Median %.1f ms, Umrechnung Median %.1f ms | Bilder > 16,7 ms: %d von %d (%.0f %%) | Node-Aufrufe %d, %.2f s (%.1f ms/Bild im Schnitt)' % (
            t_s, statistics.median(tot_ms), pct(tot_ms, 95), max(tot_ms), statistics.median([x * 1000 for x, _ in fr]), statistics.median([y * 1000 for _, y in fr]),
            sum(1 for v in tot_ms if v > 1000.0 / 60), n, 100.0 * sum(1 for v in tot_ms if v > 1000.0 / 60) / n, pose_t[1], pose_t[0], pose_t[0] * 1000 / n))
        alle += tot_ms
        print(lines[-1], flush=True)
    lines.append('ALLE: Median %.1f ms, 95%% %.1f ms, Bilder > 16,7 ms: %.0f %% (Echtzeit bei %g fps braucht < %.1f ms je Bild)' % (
        statistics.median(alle), pct(alle, 95), 100.0 * sum(1 for v in alle if v > 1000.0 / FPS) / len(alle), FPS, 1000.0 / FPS))
    print(lines[-1], flush=True)
    out = Path(a.root) / 'Szene_Voll_Test' / 'engine_profil.txt'
    try:
        out.parent.mkdir(exist_ok=True); out.write_text('\n'.join(lines) + '\n', encoding='utf8'); print('Gespeichert:', out, flush=True)
    except OSError as e:
        print('Nicht gespeichert:', e)


if __name__ == '__main__':
    main()
