"""Regressions- und Tempo-Test des GPU-Zusammensetzens (erzeugt kein Video): vergleicht Scene.frame (CPU, Float) mit Scene.frame8 (GPU, 8 Bit) Bild fuer Bild.
Aufruf:  python engine_gl_test.py <szene.evsc> --root <LegeClo Project> --resource <resource-Ordner> [--zeiten 5,20,40,60,80] [--bilder 60]
Je Zeitpunkt: Anteil der Bilder, die ueber die GPU laufen, groesste/mittlere Abweichung (in 8-Bit-Stufen), PSNR, Zeit je Bild (Median/95 %/99 %) fuer beide Wege.
Bei Abweichung > 3 Stufen wird <root>\\Szene_Voll_Test\\gpu_abw_<t>.png gespeichert (CPU | GPU | Differenz x8)."""
import sys, time, argparse
from pathlib import Path
import numpy as np, cv2
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import story_render as s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scene"); ap.add_argument("--root", required=True); ap.add_argument("--resource", default="")
    ap.add_argument("--bilder", type=int, default=60); ap.add_argument("--zeiten", default="5,20,40,60,80")
    a = ap.parse_args()
    if not Path(a.scene).is_file():      # nur Name angegeben (z. B. cs_astaroth_02): unter dem Projektordner suchen
        nm = Path(a.scene).stem
        for sub in ('Skripte_Video', 'Skripte_JP', 'com.dmm.johren.ntk.legeclo', 'Export'):
            f_ = [x for x in (Path(a.root) / sub).rglob(nm + '.evsc*') if 'Sicherung' not in str(x)] if (Path(a.root) / sub).exists() else []
            if f_: a.scene = str(f_[0]); print('Szene gefunden:', a.scene, flush=True); break
        else: sys.exit('Szene %s nicht gefunden - bitte vollen Pfad angeben' % nm)
    s.set_root(a.root); s.set_res(a.resource); s.ensure_node()
    FPS = 60.0; s.P['SPR_FPS'] = FPS
    sc = s.Scene(a.scene, 'ab_997_black', pruefen=True); W, H = s.P['W'], s.P['H']
    out = ['Szene %s, Bild %dx%d, Messlatte 16,7 ms' % (Path(a.scene).stem, W, H)]
    for t_s in [float(x) for x in a.zeiten.split(',') if x.strip()]:
        if t_s >= sc.total: continue
        for k in range(8): s.Scene.frame(sc, max(0.0, t_s - 8 / FPS + k / FPS)); s.Scene.frame8(sc, max(0.0, t_s - 8 / FPS + k / FPS))      # warmlaufen
        tc, tg = [], []; mx = 0; sm = 0.0; ps = []; ngpu = 0; worst = None
        for k in range(a.bilder):
            t = t_s + k / FPS
            t0 = time.perf_counter(); f = s.Scene.frame(sc, t)[0]; b_cpu = np.clip(f * 255, 0, 255).astype(np.uint8); tc.append(1000 * (time.perf_counter() - t0))
            t0 = time.perf_counter(); b = s.Scene.frame8(sc, t); tg.append(1000 * (time.perf_counter() - t0))
            if b is None: continue
            ngpu += 1; g = np.frombuffer(b, np.uint8).reshape(H, W, 3)
            d = np.abs(g.astype(np.int16) - b_cpu.astype(np.int16)); m_ = int(d.max()); mx = max(mx, m_); sm += float(d.mean())
            mse = float((d.astype(np.float32) ** 2).mean()); ps.append(99.0 if mse < 1e-9 else 10 * np.log10(255.0 ** 2 / mse))
            if m_ > 3 and (worst is None or m_ > worst[0]): worst = (m_, t, b_cpu, g, d)
        tc = np.array(tc); tg = np.array(tg)
        line = '=== t=%.1f s: GPU-Weg bei %d/%d Bildern | ' % (t_s, ngpu, a.bilder)
        if ngpu: line += 'Abweichung max %d Stufen, mittel %.3f, PSNR min %.1f dB | ' % (mx, sm / ngpu, min(ps))
        line += 'CPU: Median %.1f / 99%% %.1f ms | GPU-Weg: Median %.1f / 95%% %.1f / 99%% %.1f ms (nur gezaehlt, wenn er greift)' % (np.median(tc), np.percentile(tc, 99), np.median(tg), np.percentile(tg, 95), np.percentile(tg, 99))
        if ngpu: line += ' -> %s' % ('UNTER der Messlatte' if np.percentile(tg, 99) <= 16.7 else 'UEBER (%.1fx)' % (np.percentile(tg, 99) / 16.7))
        out.append(line); print(line, flush=True)
        if worst:
            m_, t, bc, g, d = worst; fn = Path(a.root) / 'Szene_Voll_Test' / ('gpu_abw_%d.png' % int(t_s))
            try: cv2.imwrite(str(fn), cv2.cvtColor(np.hstack([bc, g, np.clip(d * 8, 0, 255).astype(np.uint8)])[::2, ::2], cv2.COLOR_RGB2BGR)); out.append('   groesste Abweichung %d Stufen bei t=%.3f -> %s' % (m_, t, fn))
            except Exception as ex: out.append('   Bild nicht gespeichert: %s' % ex)
    txt = '\n'.join(out)
    o = Path(a.root) / 'Szene_Voll_Test' / 'engine_gl_test.txt'
    try: o.parent.mkdir(exist_ok=True); o.write_text(txt + '\n', encoding='utf8'); print('Gespeichert:', o)
    except OSError as e: print('Nicht gespeichert:', e)


if __name__ == '__main__':
    main()
