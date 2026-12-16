#!/usr/bin/env python3
"""Echtzeit-Test ohne Fenster: bereitet eine Szene wie Watch vor (story_build --audio-only im temporaeren Arbeitsordner), legt die Szene an und laesst die
Engine 20 s lang in Echtzeit zeichnen (wie das Echtzeit-Fenster). Misst Wartezeit bis zum ersten Bild, erreichte Bilder je Sekunde und ausgelassene Bilder.
Bericht: Berichte\\Echtzeit_Test.txt. Aufruf: python echtzeit_test.py --resource <resource> [--szenen cs_brunhild_03,cs_clreopatra_01] [--size 1920x1080] [--fps 60] [--dauer 20]"""
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import argparse, os, shutil, subprocess, tempfile, threading, time
from pathlib import Path
import watch_qt as W
VORWAERMEN = os.environ.get('LEGECLO_VORWAERMEN', '1') != '0'
PARALLEL = os.environ.get('LEGECLO_SZENE_PARALLEL', '1') != '0'      # Szene anlegen waehrend des Tonmischens (wie Watch)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--resource', required=True); ap.add_argument('--szenen', default='cs_brunhild_03,cs_clreopatra_01,cs_aera_01')
    ap.add_argument('--size', default='1920x1080'); ap.add_argument('--fps', type=int, default=60); ap.add_argument('--dauer', type=float, default=20.0)
    a = ap.parse_args(); Wd, Hd = [int(x) for x in a.size.split('x')]
    L = ['Echtzeit-Test %s (%s, %d fps, je %.0f s)' % (time.strftime('%Y-%m-%d %H:%M:%S'), a.size, a.fps, a.dauer)]
    import story_render as s
    _LOG = W.APP.parent / 'Berichte' / 'Echtzeit_Test_Lauf.log'
    try: _LOG.write_text('', encoding='utf-8')
    except Exception: pass  # noqa: BLE001
    def lauf(msg):
        try:
            with open(_LOG, 'a', encoding='utf-8') as f_: f_.write('%s %s\n' % (time.strftime('%H:%M:%S'), msg))
        except Exception: pass  # noqa: BLE001
    for n in [x.strip() for x in a.szenen.split(',') if x.strip()]:
        L.append(''); L.append('== %s ==' % n); arbeit = Path(tempfile.mkdtemp(prefix='legeclo_echtzeit_'))
        try:
            lauf('%s: Vorbereitung' % n); t0 = time.time(); evsc = W.skript_bereitstellen(a.resource, arbeit, n); wav = arbeit / (n + '.wav')
            cfg = dict(resource=a.resource, fps=a.fps, quality='large', size=a.size, player='the captain', subs='sidecar', jobs=0, musik=50, stimme=50, effekt=50)
            env = dict(os.environ, PYTHONUNBUFFERED='1'); (arbeit / 'tmp').mkdir(exist_ok=True); env['TEMP'] = env['TMP'] = str(arbeit / 'tmp'); env['LEGECLO_ZEITEN'] = '1'
            tools = [str(W.APP / 'tools')] + [str(p) for p in (W.APP / 'tools').glob('*') if p.is_dir()]; env['PATH'] = os.pathsep.join(tools) + os.pathsep + env.get('PATH', '')
            t_skript = time.time() - t0; ZL = []
            pp_ = subprocess.Popen(W.baue_befehl(cfg, evsc, wav, arbeit) + ['--audio-only'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', env=env)
            bau_ = {}
            for z_ in pp_.stdout:
                ZL.append('%5.1f s  %s' % (time.time() - t0, z_.rstrip()[:150]))
                if z_.startswith('ffmpeg gefunden:'): os.environ['PATH'] = str(Path(z_.split(':', 1)[1].strip()).parent) + os.pathsep + os.environ.get('PATH', '')
                if PARALLEL and not bau_ and z_.startswith('Ablaufplan (voruebergehend)'):      # wie Watch: Szene anlegen + vorwaermen, waehrend der Ton gemischt wird
                    def _bau(b_=bau_):
                        t_b = time.time()
                        try: b_['szene'] = W.Vorbereitung.szene_anlegen(cfg, arbeit, evsc)
                        except Exception as ex_: b_['fehler'] = '%s: %s' % (type(ex_).__name__, ex_)  # noqa: BLE001
                        b_['s'] = time.time() - t_b
                    bau_['faden'] = threading.Thread(target=_bau, daemon=True); bau_['faden'].start()
            pp_.wait()
            if bau_.get('faden'): bau_['faden'].join(); lauf('%s: Szene parallel angelegt in %.1f s %s' % (n, bau_.get('s', 0), bau_.get('fehler', '')))
            class _P: pass
            p = _P(); p.returncode = pp_.returncode; p.stdout = '\n'.join(z_[9:] for z_ in ZL)
            lauf('%s: Skript bereit nach %.1f s; Vorbereitung:\n    %s' % (n, t_skript, '\n    '.join(ZL)))
            for z in p.stdout.splitlines():
                if z.startswith('ffmpeg gefunden:'): os.environ['PATH'] = str(Path(z.split(':', 1)[1].strip()).parent) + os.pathsep + os.environ.get('PATH', '')
            t_ton = time.time() - t0
            if p.returncode != 0 or not wav.is_file(): L.append('Vorbereitung FEHLER Code %s' % p.returncode); L += ['  ' + z for z in p.stdout.splitlines()[-8:]]; continue
            s.set_root(W.PROJEKT); s.set_export(arbeit / 'Export'); s.set_res(a.resource); s.set_size(Wd, Hd); s.ensure_node(); s.P['SPR_FPS'] = a.fps
            sc = bau_.get('szene')
            if sc is None: sc = s.Scene(str(evsc), 'ab_997_black', pruefen=True); sc._vorausladen = True
            lauf('%s: Szene geladen, vorwaermen' % n)
            if VORWAERMEN and hasattr(sc, 'vorwaermen'):
                tv_ = time.time()
                if bau_.get('szene') is None: sc.vorwaermen()
                lauf('%s: gpu_vorwaermen' % n); sc.gpu_vorwaermen(); lauf('%s: Wiedergabe (Probebilder %s in %.1f s)' % (n, getattr(sc, '_probe_n', '?'), getattr(sc, '_probe_s', 0.0))); L.append('vorwaermen: %.1f s' % (time.time() - tv_))
            OPS = []      # Messung: welche Ladevorgaenge fallen in langsame Bilder
            import threading as _th
            def _mess(name, f):
                def w(*a_, **k_):
                    t0_ = time.perf_counter(); r_ = f(*a_, **k_); OPS.append((time.perf_counter(), name, (time.perf_counter() - t0_) * 1000, _th.current_thread() is _th.main_thread(), str(a_[0])[:30] if a_ else '')); return r_
                return w
            for nm_ in ('char', 'bg', 'bg_full', 'still', 'still8', 'movie_frame', 'effect', 'card_frame', '_pose_stapel'):
                if hasattr(s.Scene, nm_): setattr(sc, nm_, _mess(nm_, getattr(s.Scene, nm_).__get__(sc)))
            s.pose_daten = _mess('pose_daten', s.pose_daten)
            b = s.Scene.frame8(sc, 0.0); t_erst = time.time() - t0
            SP = []; VZ = [0.0]; dauer = min(a.dauer, sc.total); start = time.perf_counter(); zuletzt = -1; gez = 0; aus = 0; ms = []
            while True:
                t = time.perf_counter() - start
                if t >= dauer: break
                fi = int(t * a.fps)
                if fi == zuletzt: time.sleep(0.001); continue
                if zuletzt >= 0 and fi > zuletzt + 1: aus += fi - zuletzt - 1
                zuletzt = fi; hy0 = {k_: v_[1] for k_, v_ in (getattr(sc, '_hyb', None) or {}).items()}; a0 = time.perf_counter(); b = s.Scene.frame8(sc, fi / a.fps)
                if b is None: b = s.Scene.frame(sc, fi / a.fps)
                ms.append((time.perf_counter() - a0) * 1000); gez += 1
                if hasattr(sc, 'vorausschauen'): v0_ = time.perf_counter(); sc.vorausschauen_hinten(fi / a.fps + 0.5); VZ.append((time.perf_counter() - v0_) * 1000)
                if ms[-1] > 25:
                    ops_ = [o for o in OPS if o[0] >= a0 and o[3] and o[2] > 5]
                    ev_n = ','.join(sorted({str(e_.get('k')) + (':' + str(e_.get('op')) if e_.get('op') else '') for e_ in sc.ev if fi / a.fps - 0.05 < e_['t'] <= fi / a.fps + 1e-6}))
                    SP.append('  langsam t=%.2f s: %.0f ms [Ereignisse: %s] | %s' % (fi / a.fps, ms[-1], ev_n or '-', '; '.join('%s(%s) %.0f ms' % (o[1], o[4], o[2]) for o in ops_[:6]) or 'kein Ladevorgang im Hauptfaden') + ' | Schritte: ' + ', '.join('%s %.0f ms' % (k_, (v_[1] - hy0.get(k_, 0.0)) * 1000) for k_, v_ in sorted((getattr(sc, '_hyb', None) or {}).items(), key=lambda z_: -(z_[1][1] - hy0.get(z_[0], 0.0)))[:3]))
            ms.sort()
            L.append('Ton + Untertitel + Belege fertig nach %.1f s, erstes Bild nach %.1f s (Wartezeit vor dem Start)' % (t_ton, t_erst))
            L.append('%.0f s Echtzeit: %d Bilder gezeichnet (%.1f/s), %d ausgelassen; Engine je Bild: Mittel %.1f ms, 95%% %.1f ms, max %.1f ms' % (dauer, gez, gez / dauer, aus, sum(ms) / len(ms), ms[int(len(ms) * 0.95)], ms[-1]))
            L.append('vorausschauen je Bild: Mittel %.2f ms, max %.1f ms' % (sum(VZ) / len(VZ), max(VZ)))
            L += SP[:25]
            L.append('ERGEBNIS: %s' % ('ECHTZEIT OK' if aus <= dauer * a.fps * 0.01 else 'ZU LANGSAM (%.1f %% ausgelassen)' % (100.0 * aus / (dauer * a.fps))))
        except Exception:      # noqa: BLE001
            import traceback; L.append('FEHLER'); L.append(traceback.format_exc()[-1500:])
        finally:
            shutil.rmtree(arbeit, ignore_errors=True)
            lauf('%s: fertig' % n)
            try: (W.APP.parent / 'Berichte' / 'Echtzeit_Test.txt').write_text('\n'.join(L) + '\n', encoding='utf-8')
            except Exception: pass  # noqa: BLE001
    rep = W.APP.parent / 'Berichte' / 'Echtzeit_Test.txt'; rep.write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L))


if __name__ == '__main__':
    main()
