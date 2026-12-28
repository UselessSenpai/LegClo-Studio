"""Auswahlmenue (BRANCH_DISP) als Bild wie im Spiel: Knoepfe StoryChoiceButton1/2 des Prefabs AdvUIView mit Platte AdvChoicePlate und Text (TextMeshPro).
Alle Werte aus den Spieldaten (auswahl/layout.json, auswahl/font.json, Bilder dort; Quelle je Datei im Feld 'quelle', Auszug: choice_menu_extract.py):
- AdvCanvas-CanvasScaler 1280x720, ScaleWithScreenSize + Expand -> Massstab k = min(W/1280, H/720), Mitte = Bildmitte.
- Knopf 1 bei (0, +54), Knopf 2 bei (0, -55) Einheiten um die Mitte, je 720 x 72; Platte als 9-Teil-Bild (Sliced, Rand links/rechts 40 Einheiten bei 100 px/Einheit).
- Text: Schrift FOT-HummingStd-B (TMP-Schriftatlas, SDF), Groesse 24, Farbe 0,4 grau, mittig/mittig, kein Umbruch; Material 'Outline1':
  Umriss schwarz 0,1, Unterlage (UNDERLAY_ON) weiss, Ausdehnung 1 - Rechnung wie TMP_SDF.shader (Gesicht/Umriss/Unterlage, s. _sdf).
Nicht im Bild: Spielfenster/Bedienleiste (werden im Video nie gezeigt). Zeichen ohne Glyphe im Atlas (z. B. U+2019) haben in der Spieldatei keine Form
(Ersatzschrift dynamisch ohne Quelldatei) -> werden ausgelassen und gemeldet."""
import json
from pathlib import Path
import numpy as np, cv2

D = Path(__file__).resolve().parent / 'choice_menu'
_C = {}


def _daten():
    if not _C:
        _C['lay'] = json.loads((D / 'layout.json').read_text(encoding='utf-8'))
        f = json.loads((D / 'font.json').read_text(encoding='utf-8')); _C['font'] = f
        a = cv2.imread(str(D / 'font_atlas_a.png'), cv2.IMREAD_UNCHANGED)
        _C['atlas'] = (a.astype(np.float32) / 255.0)
        p = cv2.imread(str(D / 'AdvChoicePlate.png'), cv2.IMREAD_UNCHANGED)
        _C['platte'] = cv2.cvtColor(p, cv2.COLOR_BGRA2RGBA).astype(np.float32) / 255.0
        _C['missing'] = set()
    return _C


def _platte(w, h):
    """9-Teil-Bild (Sliced): Rand links/rechts unveraendert (in Bildpunkten skaliert), Mitte gestreckt -> vormultipliziertes RGBA h x w."""
    C = _daten(); P = C['platte']; L = C['lay']['platte']; ph, pw = P.shape[:2]
    pm = P.copy(); pm[..., :3] *= pm[..., 3:4]
    s = h / float(ph); rl = int(round(L['rand_links'] * s)); rr = int(round(L['rand_rechts'] * s)); bl, br = int(L['rand_links']), int(L['rand_rechts'])
    out = np.zeros((h, w, 4), np.float32)
    out[:, :rl] = cv2.resize(pm[:, :bl], (rl, h), interpolation=cv2.INTER_LINEAR)
    out[:, w - rr:] = cv2.resize(pm[:, pw - br:], (rr, h), interpolation=cv2.INTER_LINEAR)
    out[:, rl:w - rr] = cv2.resize(pm[:, bl:pw - br], (w - rl - rr, h), interpolation=cv2.INTER_LINEAR)
    return out


def _sdf(c, scale, M, farbe):
    """TMP_SDF.shader (Distance Field): c = Atlaswert, scale = Bildpunkte je SDF-Einheit. Rueckgabe vormultipliziertes RGBA."""
    weight = M['_WeightNormal'] / 4.0 + M['_FaceDilate'] * M['_ScaleRatioA'] * 0.5
    bias = (0.5 - weight) + 0.5 / scale
    sd = (bias - c) * scale
    outline = M['_OutlineWidth'] * M['_ScaleRatioA'] * scale; soft = M['_OutlineSoftness'] * M['_ScaleRatioA'] * scale
    face = np.array(M['_FaceColor'], np.float32) * np.array([farbe[0], farbe[1], farbe[2], farbe[3]], np.float32); oc = np.array(M['_OutlineColor'], np.float32)
    fa = 1.0 - np.clip((sd - outline * 0.5 + soft * 0.5) / (1.0 + soft), 0, 1)
    oa = np.clip(sd + outline * 0.5, 0, 1) * np.sqrt(min(1.0, outline))
    f_pm = np.concatenate([face[:3] * face[3], face[3:4]]); o_pm = np.concatenate([oc[:3] * oc[3], oc[3:4]])
    col = (f_pm[None, None, :] * (1 - oa[..., None]) + o_pm[None, None, :] * oa[..., None]) * fa[..., None]
    bs = scale / (1.0 + M['_UnderlaySoftness'] * M['_ScaleRatioC'] * scale)
    bb = (0.5 - weight) * bs - 0.5 - (M['_UnderlayDilate'] * M['_ScaleRatioC'] * 0.5 * bs)
    ua = np.clip(c * bs - bb, 0, 1); uc = np.array(M['_UnderlayColor'], np.float32); u_pm = np.concatenate([uc[:3] * uc[3], uc[3:4]]) * farbe[3]
    return col + u_pm[None, None, :] * ua[..., None] * (1 - col[..., 3:4])


def _text(buf, text, cx, cy, k):
    """Eine Zeile mittig auf (cx, cy) Bildpunkte (y nach unten) in buf (vormultipliziert) mischen."""
    C = _daten(); F = C['font']; Lt = C['lay']['schrift']; M = C['lay']['material']; A = C['atlas']; AH, AW = A.shape
    pt = float(F['face']['m_PointSize']); s = Lt['groesse'] / pt * k; pad = float(F['padding'])
    asc, desc = F['face']['m_AscentLine'], F['face']['m_DescentLine']
    gl = []
    for ch in text:
        gi = F['zeichen'].get(str(ord(ch)))
        if gi is None: C['missing'].add(ch); continue
        gl.append(F['glyphen'][str(gi)])
    breite = sum(g['m']['m_HorizontalAdvance'] for g in gl) * s
    x = cx - breite / 2.0; base = cy + (asc + desc) / 2.0 * s      # Mitte/Mitte: Mitte zwischen Ober- und Unterlaenge auf die Knopfmitte
    scale = M['_GradientScale'] * (M['_Sharpness'] + 1) * s      # Bildpunkte je Atlas-Texel x GradientScale
    for g in gl:
        r = g['r']; mt = g['m']
        if r['m_Width'] > 0 and r['m_Height'] > 0:
            qx0 = x + (mt['m_HorizontalBearingX'] - pad) * s; qy0 = base - (mt['m_HorizontalBearingY'] + pad) * s
            qw = (r['m_Width'] + 2 * pad) * s; qh = (r['m_Height'] + 2 * pad) * s
            u0 = r['m_X'] - pad; v0 = AH - (r['m_Y'] + r['m_Height']) - pad      # Atlas: Unity-Rechteck von unten, Bild von oben
            ix0, iy0 = int(np.floor(qx0)), int(np.floor(qy0)); ix1, iy1 = int(np.ceil(qx0 + qw)), int(np.ceil(qy0 + qh))
            ix0c, iy0c = max(ix0, 0), max(iy0, 0); ix1c, iy1c = min(ix1, buf.shape[1]), min(iy1, buf.shape[0])
            if ix1c > ix0c and iy1c > iy0c:
                xs = (np.arange(ix0c, ix1c, dtype=np.float32) + 0.5 - qx0) / s + u0 - 0.5; ys = (np.arange(iy0c, iy1c, dtype=np.float32) + 0.5 - qy0) / s + v0 - 0.5
                mx, my = np.meshgrid(xs, ys)
                c = cv2.remap(A, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)
                inn = (mx >= u0 - 0.5) & (mx <= u0 + r['m_Width'] + 2 * pad - 0.5) & (my >= v0 - 0.5) & (my <= v0 + r['m_Height'] + 2 * pad - 0.5)
                g_ = _sdf(c, scale, M, Lt['farbe']) * inn[..., None]
                bb = buf[iy0c:iy1c, ix0c:ix1c]; buf[iy0c:iy1c, ix0c:ix1c] = g_ + bb * (1 - g_[..., 3:4])
        x += mt['m_HorizontalAdvance'] * s


def bild(texte, W, H):
    """Vormultipliziertes RGBA (H x W x 4, float32, oberste Zeile zuerst) mit den Knoepfen des Auswahlmenues."""
    C = _daten(); L = C['lay']; cw, chh = L['canvas']; k = min(W / float(cw), H / float(chh))
    out = np.zeros((H, W, 4), np.float32)
    for i, tx in enumerate(texte[:len(L['knopf'])]):
        kb = L['knopf'][i]; cx = W / 2.0 + kb['pos'][0] * k; cy = H / 2.0 - kb['pos'][1] * k
        bw, bh = kb['groesse'][0] * k, kb['groesse'][1] * k
        x0, y0 = int(round(cx - bw / 2)), int(round(cy - bh / 2)); w, h = int(round(bw)), int(round(bh))
        pl = _platte(w, h); xa, ya = max(x0, 0), max(y0, 0); xb, yb = min(x0 + w, W), min(y0 + h, H)
        if xb > xa and yb > ya:
            src = pl[ya - y0:yb - y0, xa - x0:xb - x0]; dst = out[ya:yb, xa:xb]; out[ya:yb, xa:xb] = src + dst * (1 - src[..., 3:4])
        _text(out, tx, cx, cy, k)
    return out


def check_text(text):
    """(fits on the button between its two edges, letters the font does not have) - for LegeClo Translate; the game neither breaks nor shrinks a choice."""
    C = _daten(); F = C['font']; g = [F['zeichen'].get(str(ord(c))) for c in text]; L = C['lay']; b = L['platte']; s = L['schrift']['groesse'] / float(F['face']['m_PointSize'])
    wide = sum(F['glyphen'][str(i)]['m']['m_HorizontalAdvance'] for i in g if i is not None) * s
    return wide <= L['knopf'][0]['groesse'][0] - b['rand_links'] - b['rand_rechts'], ''.join(sorted({c for c, i in zip(text, g) if i is None}))


def fehlende_zeichen():
    return sorted(_daten()['missing'])
