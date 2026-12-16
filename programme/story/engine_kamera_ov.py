"""Nur Lesen: wo trifft Kamera-Zoom auf Standbild/Film (Scene.frame bricht dort ab)?  Zeigt Zeitraeume, Art/Name der Ebene, Kamerawerte und die Skript-Ereignisse in der Naehe.
Aufruf:  python engine_kamera_ov.py <szene oder Name> --root <LegeClo Project> [--resource <Ordner>]     Ergebnis auch in <root>\\Szene_Voll_Test\\engine_kamera_ov.txt"""
import sys, argparse
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import story_render as s


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("scene"); ap.add_argument("--root", required=True); ap.add_argument("--resource", default="")
    a = ap.parse_args()
    if not Path(a.scene).is_file():
        nm = Path(a.scene).stem
        for sub in ('Skripte_Video', 'Skripte_JP', 'com.dmm.johren.ntk.legeclo', 'Export'):
            f_ = [x for x in (Path(a.root) / sub).rglob(nm + '.evsc*') if 'Sicherung' not in str(x)] if (Path(a.root) / sub).exists() else []
            if f_: a.scene = str(f_[0]); break
        else: sys.exit('Szene nicht gefunden')
    s.set_root(a.root); s.set_res(a.resource); s.ensure_node(); s.P['SPR_FPS'] = 60.0
    sc = s.Scene(a.scene, 'ab_997_black', pruefen=True)
    out = ['Szene %s, %.2f s' % (Path(a.scene).stem, sc.total), '', 'Kamera-Zoom-Ereignisse (Start s, Ende s, Zoom Anfang -> Ende):']
    for e in sc.ev:
        if e['k'] == 'czoom':
            tr = e['track']; z0 = tr[0][2] if tr else 1.0; z1 = tr[-1][2] if tr else 1.0
            out.append('  %8.3f - %8.3f s   Zoom %.3f -> %.3f   (%d Spielbilder)' % (e['t'], e['t'] + len(tr) / s.UPDATE_FPS, z0, z1, len(tr)))
    runs = []; step = 1.0 / 60
    n = int(sc.total / step)
    for i in range(n):
        t = i * step; st = sc.state(t); k = sc.camera(t)
        z = abs(k[0] - 1.0) > 1e-6 or k[1] or k[2]
        key = (st['ov'][0], str(st['ov'][1])) if (z and st['ov']) else None
        if key:
            if runs and runs[-1][0] == key and t - runs[-1][2] < 2 * step: runs[-1][2] = t; runs[-1][4] = k
            else: runs.append([key, t, t, k, k])
    out += ['', 'Kamera-Zoom zusammen mit Standbild/Film (Abbruch-Stellen in Scene.frame):']
    if not runs: out.append('  keine')
    for key, t0, t1, k0, k1 in runs:
        out.append('  %8.3f - %8.3f s  Ebene: %s %s   Kamera %.3f/%.1f/%.1f -> %.3f/%.1f/%.1f' % (t0, t1 + step, key[0], key[1], k0[0], k0[1], k0[2], k1[0], k1[1], k1[2]))
        out.append('     Ereignisse 1,5 s davor bis 0,5 s danach:')
        for e in sc.ev:
            if t0 - 1.5 <= e['t'] <= t1 + 0.5: out.append('       %8.3f s  %-10s %s' % (e['t'], e['k'], str(e.get('args', ''))[:70]))
    txt = '\n'.join(out); print(txt)
    o = Path(a.root) / 'Szene_Voll_Test' / 'engine_kamera_ov.txt'
    try: o.parent.mkdir(exist_ok=True); o.write_text(txt + '\n', encoding='utf8'); print('Gespeichert:', o)
    except OSError as ex: print('Nicht gespeichert:', ex)


if __name__ == '__main__':
    main()
