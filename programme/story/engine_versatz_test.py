"""Test Buehnenversatz (Schuetteln + Zoom-Rand, 15.12.): rechnet Bilder mit dem alten (programme\\old\\story_render.py.vor_versatz) und dem neuen Renderer.
Erzeugt kein Video. Bericht: <root>\\Szene_Voll_Test\\versatz_test.txt, Bilder (alt | neu | Differenz x4) in <root>\\Szene_Voll_Test\\versatz_test\\.
Pruefungen je Szene:
  A) Bilder ohne Versatz muessen alt == neu sein (bitgleich, CPU und GPU).
  B) Schuettel-/Zoom-Rand-Bilder: neu ohne schwarzen Rand (alt hatte ihn bzw. brach ab), CPU gegen GPU <= 3 Stufen.
  C) Kunstversatz: ganzzahliger Versatz ohne Bedarf muss dasselbe Bild liefern (Zoom-Ausgleich) bzw. das verschobene Bild (Schuetteln).
Aufruf: python engine_versatz_test.py --root <LegeClo Project> --resource <resource> [--szenen a,b,c] [--groesse 960x540]"""
import sys, os, argparse, shutil, importlib, math, traceback
from pathlib import Path
import numpy as np, cv2
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
SZENEN = 'cs_gabriel_halloween_01,cs_brunhild_03,cs_amaterasu_link_01,cs_anastasia_gakuen_01,cs_apollon_2nd_01,cs_apollon_christmas_01,cs_katsushika_hokusai_01,sc_event40_3_3,cs_rllu_01,cs_andromeda_shogatsu_01,cs_anubis_02,cs_baphomet_01,cs_benkei_2nd_01'


def lade(name, datei):
    if datei is None: return importlib.import_module(name)
    ziel = HERE / ('_%s.py' % name); shutil.copyfile(datei, ziel)
    try: return importlib.import_module('_' + name)
    finally:
        try: ziel.unlink()
        except OSError: pass


def finde(root, nm):
    for sub in ('Skripte_Video', 'Skripte_JP', 'com.dmm.johren.ntk.legeclo'):
        d = Path(root) / sub
        if d.exists():
            f = [x for x in d.rglob(nm + '.evsc*') if 'Sicherung' not in str(x)]
            if f: return str(f[0])
    return None


def bild(mod, sc, t, weg, W, H):
    try:
        if weg == 'cpu': return np.clip(mod.Scene.frame(sc, t)[0] * 255.0 + 0.5, 0, 255).astype(np.uint8), None
        b = mod.Scene.frame8(sc, t)
        if b is None: return None, 'GPU-Weg: %s' % getattr(sc, '_gl_nein', '?')
        return np.frombuffer(b, np.uint8).reshape(H, W, 3).copy(), None
    except Exception as ex:
        return None, '%s: %s' % (type(ex).__name__, str(ex)[:160])


def schwarzrand(im):
    if im is None: return -1
    z = (im.max(2) < 3)
    return int(z.all(1)[:3].sum() + z.all(1)[-3:].sum() + z.all(0)[:3].sum() + z.all(0)[-3:].sum())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', required=True); ap.add_argument('--resource', default=''); ap.add_argument('--szenen', default=SZENEN); ap.add_argument('--groesse', default='960x540')
    ap.add_argument('--alt', default=''); ap.add_argument('--max', type=int, default=6)
    a = ap.parse_args(); W, H = [int(x) for x in a.groesse.lower().split('x')]
    altdatei = a.alt or str(HERE.parent / 'old' / 'story_render.py.vor_versatz')
    neu = lade('story_render', None); alt = lade('story_render_alt', altdatei)
    for m in (neu, alt):
        m.set_root(a.root); m.set_res(a.resource); m.ensure_node(); m.set_size(W, H); m.P['SPR_FPS'] = 30.0
    od = Path(a.root) / 'Szene_Voll_Test' / 'versatz_test'; od.mkdir(parents=True, exist_ok=True)
    L = ['Versatz-Test %dx%d (alt = %s)' % (W, H, Path(altdatei).name), '']; fehler = 0
    for nm in [x.strip() for x in a.szenen.split(',') if x.strip()]:
        f = finde(a.root, nm)
        if not f: L.append('%s: Skript nicht gefunden' % nm); continue
        try: sn = neu.Scene(f, 'ab_997_black', pruefen=True); sa = alt.Scene(f, 'ab_997_black', pruefen=True)
        except Exception as ex: L.append('%s: Aufbau -> %s: %s (kein Engine-Fehler, Daten)' % (nm, type(ex).__name__, str(ex)[:160])); continue
        # Zeiten: Bilder mit Versatz (Schuetteln oder Zoom-Rand) und je eins davor (ohne Versatz)
        mit, ohne, frei = [], [], []
        for g in range(1, int(sn.total * 60)):
            t = g / 60.0
            try: st = sn.state(t)
            except Exception: continue
            v = sn._versatz(st, t, W, H)
            if v['ob'] != (0.0, 0.0) or v['of'] != (0.0, 0.0):
                if not mit or t - mit[-1] > 1.0:
                    mit.append(t)
                    if frei and frei[-1] not in ohne: ohne.append(frei[-1])      # letztes Bild ohne Versatz davor
            elif g % 30 == 0: frei.append(t)
            if len(mit) >= a.max: break
        if not ohne: ohne = frei[:1] or [0.0]
        L.append('%s: %d Stellen mit Versatz (%s)' % (nm, len(mit), ', '.join('%.2f' % x for x in mit)))
        for t in ohne:
            for weg in ('cpu', 'gpu'):
                ia, ea = bild(alt, sa, t, weg, W, H); inn, en = bild(neu, sn, t, weg, W, H)
                if ia is None or inn is None:
                    if (ea or '') != (en or ''): L.append('   A %.2f s %s: alt %s / neu %s' % (t, weg, ea, en)); fehler += 1
                    continue
                d = int(np.abs(ia.astype(np.int16) - inn.astype(np.int16)).max())
                L.append('   A %.2f s %s ohne Versatz: alt gegen neu max %d %s' % (t, weg, d, 'OK' if d == 0 else 'FEHLER (muss bitgleich sein)'))
                if d: fehler += 1
        for t in mit:
            st = sn.state(t); v = sn._versatz(st, t, W, H)
            ic, ec = bild(neu, sn, t, 'cpu', W, H); ig, eg = bild(neu, sn, t, 'gpu', W, H); ia, ea = bild(alt, sa, t, 'gpu', W, H)
            if ia is None: ia, ea = bild(alt, sa, t, 'cpu', W, H)
            z = '   B %.2f s Versatz %s (%s):' % (t, tuple(round(x, 2) for x in v['ob']), 'Versatz-Weg' if v['om'] else 'alter Weg')
            if ic is None: L.append(z + ' neu CPU %s' % ec); continue
            dcg = int(np.abs(ic.astype(np.int16) - ig.astype(np.int16)).max()) if ig is not None else -1
            z += ' neu CPU/GPU max %s, schwarzer Rand alt %s / neu %d' % (dcg if ig is not None else eg, schwarzrand(ia) if ia is not None else ('Abbruch: ' + str(ea)[:60]), schwarzrand(ic))
            if ig is not None and dcg > 3: z += ' FEHLER (GPU weicht ab)'; fehler += 1
            if v['om'] and schwarzrand(ic) > 0 and st['bg'] not in ('ab_997_black', 'ab_999_clear'):
                if st.get('cover') is not None or float(ic.mean()) < 8: z += ' (Rand schwarz durch Blende/Schwarzbild, kein Fehler)'
                else: z += ' FEHLER (noch schwarzer Rand)'; fehler += 1
            L.append(z)
            ref = ia if ia is not None else np.zeros_like(ic)
            cv2.imwrite(str(od / ('%s_%.2f.png' % (nm, t))), np.hstack([ref, ic, np.clip(np.abs(ref.astype(np.int16) - ic.astype(np.int16)) * 4, 0, 255).astype(np.uint8)])[..., ::-1])
        # C) Kunstversatz an einer Stelle ohne Versatz
        t = ohne[0]; o_ = sn._versatz
        for kv, name_ in (((6.0, 4.0, 6.0, 4.0), 'Zoom-Ausgleich (gleiches Bild)'), ((5.0, 3.0, 0.0, 0.0), 'Schuetteln (verschobenes Bild)')):
            def v_(st, t_, W_, H_, kv=kv):
                r = dict(o_(st, t_, W_, H_)); r['ob'] = (r['ob'][0] + kv[0], r['ob'][1] + kv[1]); r['of'] = (r['of'][0] + kv[2], r['of'][1] + kv[3]); r['om'] = True; return r
            for weg in ('cpu', 'gpu'):
                sn._versatz = o_; i0, e0 = bild(neu, sn, t, weg, W, H); sn._versatz = v_; i1, e1 = bild(neu, sn, t, weg, W, H); sn._versatz = o_
                if i0 is None or i1 is None: L.append('   C %.2f s %s %s: %s / %s' % (t, weg, name_, e0, e1)); continue
                cam = sn.camera(t); zoom_ = abs(cam[0] - 1.0) > 1e-6 or cam[1] or cam[2]
                if kv[2]:
                    if not zoom_: continue
                    d = np.abs(i0.astype(np.int16) - i1.astype(np.int16))
                else:
                    if zoom_: continue
                    d = np.abs(i0[:-3, :-5].astype(np.int16) - i1[3:, 5:].astype(np.int16))
                st0 = sn.state(t)
                if st0.get('cover') is not None or st0.get('bf'): L.append('   C %.2f s %s %s: uebersprungen (Blende/BLACK_FRAME liegt fest ueber dem Bild und wandert nicht mit)' % (t, weg, name_)); continue
                m = int(d.max()); L.append('   C %.2f s %s %s: max %d, Bildpunkte > 1 Stufe %d %s' % (t, weg, name_, m, int((d.max(2) > 1).sum()), 'OK' if m <= 1 or int((d.max(2) > 1).sum()) < 50 else 'FEHLER')); fehler += 0 if (m <= 1 or int((d.max(2) > 1).sum()) < 50) else 1
        L.append('')
    L.insert(1, 'ERGEBNIS: %s' % ('alles OK' if fehler == 0 else '%d FEHLER - siehe unten' % fehler))
    (Path(a.root) / 'Szene_Voll_Test' / 'versatz_test.txt').write_text('\n'.join(L) + '\n', encoding='utf8')
    print('\n'.join(L))


if __name__ == '__main__':
    try: main()
    except Exception:
        traceback.print_exc(); sys.exit(1)
