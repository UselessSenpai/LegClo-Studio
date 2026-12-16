#!/usr/bin/env python3
"""Auswahlmenue-Test (Watch-Weg ohne Fenster): bereitet die Szenen mit BRANCH_DISP wie Watch vor (je Wahl-Variante Ton + Untertitel),
legt je Variante die Szene an und prueft: (1) Ton bis zum Menue in allen Varianten gleich, (2) Bilder bis zum Menue gleich (Stichproben),
(3) nach dem Menue: Varianten zeichnen bis zum Ende ohne Fehler (Stichproben), (4) ohne Wahl bricht das Video weiter mit Grund ab.
Bericht: Berichte\\Wahl_Test.txt. Aufruf: python wahl_test.py --resource <resource> [--szenen ...]"""
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent)); _s0.path.insert(0, str(_p0.Path(__file__).resolve().parent / "story"))
import utf8fix  # noqa
import argparse, hashlib, shutil, time, wave
from pathlib import Path
import watch_qt as W


class _Sig:
    def __init__(self): self.f = []
    def emit(self, *a): [f(*a) for f in self.f]
    def connect(self, f): self.f.append(f)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--resource', required=True); ap.add_argument('--szenen', default='cs_yamatotakeru_01,cs_charlotte_corday_01,cs_nyarlathotep_01')
    ap.add_argument('--size', default='1280x720'); ap.add_argument('--fps', type=int, default=30)
    a = ap.parse_args(); Wd, Hd = [int(x) for x in a.size.split('x')]
    L = ['Wahl-Test %s (%s, %d fps)' % (time.strftime('%Y-%m-%d %H:%M:%S'), a.size, a.fps)]; rep = W.APP.parent / 'Berichte' / ('Wahl_Test.txt' if a.szenen == ap.get_default('szenen') else 'Wahl_Test_2.txt'); alle = True
    import story_render as s
    for n in [x.strip() for x in a.szenen.split(',') if x.strip()]:
        L.append(''); L.append('== %s ==' % n); erg_ = {}
        try:
            v = W.Vorbereitung.__new__(W.Vorbereitung); v.zeile = _Sig(); v.fertig = _Sig(); zl = []
            v.zeile.connect(lambda z: zl.append(z)); v.fertig.connect(lambda nm, e: erg_.update(e))
            cfg = dict(resource=a.resource, fps=a.fps, quality='large', size=a.size, player='the captain', subs='sidecar', jobs=0, musik=50, stimme=50, effekt=50)
            t0 = time.time(); W.Vorbereitung._lauf(v, cfg, n, True)      # niedrig=True: keine parallele Szene (hier selbst angelegt)
            if erg_.get('code') != 0: L.append('Vorbereitung Code %s' % erg_.get('code')); L += ['  ' + z for z in zl[-8:]]; alle = False; continue
            vs = erg_['varianten']; L.append('Vorbereitung %.1f s, %d Varianten: %s' % (time.time() - t0, len(vs), ', '.join(str(x['wahl']) for x in vs)))
            s.set_root(W.PROJEKT); s.set_export(erg_['export']); s.set_res(a.resource); s.set_size(Wd, Hd); s.ensure_node(); s.P['SPR_FPS'] = a.fps
            sz = [s.Scene(erg_['skript'], 'ab_997_black', pruefen=True, wahl=x['wahl'] or None) for x in vs]
            mt = [e['t'] for e in sz[0].ev if e['k'] == 'branch']
            L.append('Menue(s) bei %s s; Laenge je Variante %s s' % (['%.2f' % x for x in mt], ['%.1f' % x.total for x in sz]))
            ok = True
            # (1) Ton bis zum Menue gleich
            def pcm(p_, bis):
                w_ = wave.open(p_, 'rb'); fr_ = w_.getframerate(); n_ = int(bis * fr_); r_ = w_.readframes(n_); w_.close(); return r_
            h_ = {hashlib.sha1(pcm(x['wav'], mt[0])).hexdigest() for x in vs} if mt else set()
            L.append('Ton bis zum Menue: %s' % ('gleich' if len(h_) == 1 else 'VERSCHIEDEN (%d)' % len(h_))); ok &= len(h_) == 1
            # (2) Bilder vor dem Menue gleich, (3) danach zeichenbar
            def bild(sc_, tq_):
                b0_ = s.Scene.frame8(sc_, tq_)
                if hasattr(b0_, 'holen'): b0_ = b0_.holen()
                if b0_ is None: import numpy as np; b0_ = np.ascontiguousarray(s.Scene.frame(sc_, tq_)[0]).tobytes()
                return bytes(b0_)
            vor = [mt[0] * f for f in (0.1, 0.35, 0.6, 0.85, 0.99)]
            gl = 0
            for tq in vor:
                b_ = [bild(x, tq) for x in sz]
                gl += len({hashlib.sha1(x).hexdigest() for x in b_}) == 1
            L.append('Bilder vor dem Menue gleich: %d/%d' % (gl, len(vor))); ok &= gl == len(vor)
            for x, sc in zip(vs, sz):
                nach = [mt[0] + (sc.total - mt[0]) * f for f in (0.01, 0.25, 0.5, 0.75, 0.98)]; fe = 0
                for tq in nach:
                    try: bild(sc, tq)
                    except Exception as ex: fe += 1; L.append('  Wahl %s t=%.1f: %s: %s' % (x['wahl'], tq, type(ex).__name__, str(ex)[:150]))  # noqa: BLE001
                br_ = [e for e in sc.ev if e['k'] == 'branch']
                L.append('Wahl %s (%s): Bilder nach dem Menue %d/%d gezeichnet' % (x['wahl'], ' / '.join(e['texte'][e['wahl']] for e in br_), len(nach) - fe, len(nach))); ok &= fe == 0
            # (4) Video ohne Wahl (Festlegung Eric): Menue MENUE_VIDEO_S sichtbar, dann erste Option; echtes Video-Fenster um das Menue mit story_build
            sa = s.Scene(erg_['skript'], 'ab_997_black', pruefen=True); ba = [e for e in sa.ev if e['k'] == 'branch']
            ok4 = bool(ba) and ba[0]['dur'] == s.MENUE_VIDEO_S and ba[0]['wahl'] == s.MENUE_VIDEO_WAHL and abs(sa.total - (sz[0].total + s.MENUE_VIDEO_S)) < 1e-6
            L.append('Video ohne Wahl: Menue %.1f s ab %.2f s, Wahl %s, Laenge %.1f s (= Variante 0 + %.1f s): %s' % (ba[0]['dur'] if ba else -1, ba[0]['t'] if ba else -1, ba[0]['wahl'] if ba else '-', sa.total, s.MENUE_VIDEO_S, 'ok' if ok4 else 'FALSCH')); ok &= ok4
            import subprocess, os, numpy as np, cv2
            t0_ = max(0.0, ba[0]['t'] - 1.0); t1_ = ba[0]['t'] + ba[0]['dur'] + 1.0; mp4 = Path(erg_['arbeit']) / (n + '_menue.mp4')
            env = dict(os.environ, PYTHONUNBUFFERED='1'); tools = [str(W.APP / 'tools')] + [str(p_) for p_ in (W.APP / 'tools').glob('*') if p_.is_dir()]; env['PATH'] = os.pathsep.join(tools) + os.pathsep + env.get('PATH', '')
            cfg2 = dict(cfg, subs='none'); r_ = subprocess.run(W.baue_befehl(cfg2, Path(erg_['skript']), mp4, erg_['arbeit']) + ['--t0', '%.3f' % t0_, '--t1', '%.3f' % t1_], capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
            if r_.returncode != 0 or not mp4.is_file(): L.append('Video-Fenster: Code %s' % r_.returncode); L += ['  ' + z for z in (r_.stdout or '').splitlines()[-6:]]; ok = False
            else:
                ffx = next((z_.split(':', 1)[1].strip() for z_ in (r_.stdout or '').splitlines() if z_.startswith('ffmpeg gefunden:')), None) or shutil.which('ffmpeg', path=env['PATH']) or 'ffmpeg'
                def vbild(sek):
                    ff = subprocess.run([ffx, '-v', 'error', '-ss', '%.3f' % sek, '-i', str(mp4), '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, env=env)
                    return np.frombuffer(ff.stdout, np.uint8).reshape(Hd, Wd, 3) if len(ff.stdout) == Hd * Wd * 3 else None
                vor_, mit_, nach_ = vbild(0.5), vbild(1.0 + ba[0]['dur'] / 2), vbild(t1_ - t0_ - 0.4)
                if vor_ is None or mit_ is None or nach_ is None: L.append('Video-Fenster: Bilder nicht lesbar'); ok = False
                else:
                    ref = np.clip(s.Scene.frame(sa, ba[0]['t'] + ba[0]['dur'] / 2)[0] * 255 + 0.5, 0, 255).astype(np.uint8)
                    d_ = float(np.abs(mit_.astype(np.int16) - ref.astype(np.int16)).mean())
                    L.append('Video-Fenster %.1f-%.1f s: Menue-Bild im Video vs. Engine (CPU) mittlere Abweichung %.2f Stufen (Kodierung); Menue vor/nach sichtbar? vor %.1f, nach %.1f (Abstand zum Menue-Bild)' % (t0_, t1_, d_, float(np.abs(vor_.astype(np.int16) - mit_.astype(np.int16)).mean()), float(np.abs(nach_.astype(np.int16) - mit_.astype(np.int16)).mean())))
                    cv2.imwrite(str(W.APP.parent / 'Berichte' / ('Wahl_Menue_%s.png' % n)), cv2.cvtColor(mit_, cv2.COLOR_RGB2BGR)); ok &= d_ < 4.0
            L.append('ERGEBNIS: %s' % ('OK' if ok else 'FEHLER')); alle &= ok
        except Exception:      # noqa: BLE001
            import traceback; L.append('FEHLER'); L.append(traceback.format_exc()[-1500:]); alle = False
        finally:
            if erg_.get('arbeit'): shutil.rmtree(erg_['arbeit'], ignore_errors=True)
            rep.write_text('\n'.join(L) + '\n', encoding='utf-8')
    L.append(''); L.append('GESAMT: %s' % ('ALLES OK' if alle else 'FEHLER'))
    rep.write_text('\n'.join(L) + '\n', encoding='utf-8'); print('\n'.join(L))


if __name__ == '__main__':
    main()
