#!/usr/bin/env python3
"""One-time extract of the game's story text box for text_window.py -> programme/story/text_window/ (made on 23 December 2026).
Needs: UnityPy, TypeTreeGeneratorAPI, scipy. Call: python text_window_extract.py <data.unity3d of the game app> <Dump/DummyDll> [<script folder> ...]
Sources: resources.assets prefab AdvUIView (GameObjects AdvWindow, NameBaseImage, NameText, MessageText, PageIamge, WindowFadeSlider), sprites ADVBackgroundWindow,
AdvNamePlate, ADVIconWindow; sharedassets0.assets TMP fonts and materials used there; line break rules of TextMesh Pro.
Characters that the finished font pictures do not contain are drawn by the game at run time from the fallback font's source font (dynamic TMP font). Here they are
calculated the same way (signed distance field, point size and padding of the fallback font) for all characters of the given scripts and the usual Japanese characters.
Kana and kanji: the global app only has a Chinese fallback font (SourceHanSansTW) for the message text, in which many Japanese characters are missing. The message font itself
(FOT-UDMarugo_LargePr6N-B) is in resources.assets as a complete Japanese font, so Japanese characters are taken from it."""
import io, json, sys
from pathlib import Path
import numpy as np
import UnityPy
from PIL import Image, ImageDraw, ImageFont
from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator

SRC = 16      # drawing scale for the distance calculation


def sdf_glyph(fonts, ch, size, pad, spread):
    """-> (metrics, 8 bit picture incl. padding): distance to the outline, 0.5 = edge, spread points = 0 or 1 (TMP: GradientScale = padding + 1)."""
    from scipy.ndimage import distance_transform_edt as edt
    f = fonts[SRC]; adv = f.getlength(ch) / SRC; mask, off = f.getmask2(ch, mode='L', anchor='ls'); bb = mask.getbbox()
    if bb is None: return dict(w=0, h=0, bx=0.0, by=0.0, adv=adv), None
    x0, y0, x1, y1 = bb[0] + off[0], bb[1] + off[1], bb[2] + off[0], bb[3] + off[1]; w = int(np.ceil((x1 - x0) / SRC)); h = int(np.ceil((y1 - y0) / SRC)); l, t = x0 / SRC, y0 / SRC      # like the game's atlas: the glyph starts exactly at the edge of its rectangle
    im = Image.new('L', ((w + 2 * pad) * SRC, (h + 2 * pad) * SRC)); ImageDraw.Draw(im).text((pad * SRC - x0, pad * SRC - y0), ch, font=f, fill=255, anchor='ls')
    m = np.asarray(im) > 127; d = np.where(m, edt(m) - 0.5, -(edt(~m) - 0.5)) / SRC
    d = d.reshape(h + 2 * pad, SRC, w + 2 * pad, SRC)[:, SRC // 2 - 1:SRC // 2 + 1, :, SRC // 2 - 1:SRC // 2 + 1].mean((1, 3))      # value at the middle of each point
    return dict(w=w, h=h, bx=l, by=-t, adv=adv), np.clip((0.5 + d / (2.0 * spread)) * 255 + 0.5, 0, 255).astype(np.uint8)


def main():
    data, dll = sys.argv[1], sys.argv[2]; scripts = sys.argv[3:]; out = Path(__file__).resolve().parent / 'text_window'; out.mkdir(exist_ok=True)
    env = UnityPy.load(data); ra = next(f for f in env.assets if f.name == 'resources.assets'); sa = next(f for f in env.assets if f.name == 'sharedassets0.assets')
    g = TypeTreeGenerator(ra.unity_version); g.load_local_dll_folder(dll); env.typetree_generator = g
    def comps(go): return [ra.objects[c['component']['m_PathID']] for c in ra.objects[go].read_typetree()['m_Component'] if c['component']['m_PathID'] in ra.objects]
    def rt(go): return next(o.read_typetree() for o in comps(go) if o.type.name == 'RectTransform')
    def beh(go, key): return next(t for t in (o.read_typetree() for o in comps(go) if o.type.name == 'MonoBehaviour') if key in t)
    root = next(i for i, o in ra.objects.items() if o.type.name == 'GameObject' and o.peek_name() == 'AdvUIView' and any(c.type.name == 'RectTransform' for c in comps(i)))
    go = {}
    def walk(i):
        go.setdefault(ra.objects[i].peek_name(), i)
        for c in rt(i)['m_Children']: walk(ra.objects[c['m_PathID']].read_typetree()['m_GameObject']['m_PathID'])
    walk(root); xy = lambda v: [v['x'], v['y']]; c4 = lambda c: [c['r'], c['g'], c['b'], c['a']]
    lay = dict(source=__doc__.split('Sources: ')[1].split('\nCharacters')[0].replace('\n', ' '), canvas=[1280, 720])
    def rect(i): r = rt(i); return dict(anchor_min=xy(r['m_AnchorMin']), anchor_max=xy(r['m_AnchorMax']), pos=xy(r['m_AnchoredPosition']), size=xy(r['m_SizeDelta']), pivot=xy(r['m_Pivot']))
    for key, name in (('window', 'AdvWindow'), ('plate', 'NameBaseImage'), ('page', 'PageIamge')):
        im = beh(go[name], 'm_Sprite'); sp = ra.objects[im['m_Sprite']['m_PathID']]; st = sp.read_typetree(); b = st['m_Border']
        sp.read().image.save(out / (st['m_Name'] + '.png')); lay[key] = dict(rect(go[name]), sprite=st['m_Name'], border=[b['x'], b['y'], b['z'], b['w']], colour=c4(im['m_Color']), sliced=im['m_Type'] == 1)
    s = beh(go['WindowFadeSlider'], 'm_MinValue'); lay['opacity'] = dict(min=s['m_MinValue'], max=s['m_MaxValue'], default=1.0, default_source='AdvContent.messageWindowAlpha, constructor 0x2C44C3C')
    ta = {}
    for o in list(ra.objects.values()) + list(sa.objects.values()):
        if o.type.name == 'TextAsset' and o.peek_name() in ('LineBreaking Leading Characters', 'LineBreaking Following Characters'): t = o.read().m_Script; ta[o.peek_name().split()[1].lower()] = t if isinstance(t, str) else bytes(t).decode('utf-8-sig')
    lay['line_break'] = ta
    seen = set()
    for f in scripts: seen |= set(Path(f).read_text(encoding='utf-8'))
    for a in range(0x21, 0x7F):      # usual Japanese characters: JIS X 0208
        for b in range(0x21, 0x7F):
            if a <= 0x74:      # level 1 and 2
                try: seen.add(bytes((a + 0x80, b + 0x80)).decode('euc_jp'))
                except UnicodeDecodeError: pass
    for key, name in (('name', 'NameText'), ('text', 'MessageText')):
        t = beh(go[name], 'm_fontSize'); mf = ra if t['m_sharedMaterial']['m_FileID'] == 0 else sa; m = mf.objects[t['m_sharedMaterial']['m_PathID']].read_typetree()
        fl = {x[0]: x[1] for x in m['m_SavedProperties']['m_Floats']}; co = {x[0]: x[1] for x in m['m_SavedProperties']['m_Colors']}; mg = t['m_margin']; ruby = beh(go[name], '_rubySize')
        lay[key] = dict(rect(go[name]), size_min=t['m_fontSizeMin'], size_max=t['m_fontSizeMax'], colour=c4(t['m_fontColor']), align=[t['m_HorizontalAlignment'], t['m_VerticalAlignment']], line_spacing=t['m_lineSpacing'],
                        margin=[mg['x'], mg['y'], mg['z'], mg['w']], ruby=dict(line_height=ruby['_lineHeight'], size=ruby['_rubySize'], voffset=ruby['_rubyVOffset']),
                        material=dict({k: fl[k] for k in ('_GradientScale', '_ScaleRatioA', '_ScaleRatioC', '_FaceDilate', '_WeightNormal', '_OutlineWidth', '_OutlineSoftness', '_Sharpness', '_UnderlayDilate', '_UnderlaySoftness')}, **{k: c4(co[k]) for k in ('_FaceColor', '_OutlineColor', '_UnderlayColor')}))
        fa = sa.objects[t['m_fontAsset']['m_PathID']].read_typetree(); fb = sa.objects[fa['m_FallbackFontAssetTable'][0]['m_PathID']].read_typetree()
        A = np.asarray(sa.objects[fa['m_AtlasTextures'][0]['m_PathID']].read().image.split()[-1]); AH, AW = A.shape; pad = fa['m_AtlasPadding']; gt = {x['m_Index']: x for x in fa['m_GlyphTable']}
        chars = {}; cells = []
        for c in fa['m_CharacterTable']:
            q = gt[c['m_GlyphIndex']]; r, mt = q['m_GlyphRect'], q['m_Metrics']
            chars[c['m_Unicode']] = [mt['m_HorizontalAdvance'], mt['m_HorizontalBearingX'], mt['m_HorizontalBearingY'], r['m_Width'], r['m_Height']]
            if r['m_Width'] and r['m_Height']:
                y1 = AH - r['m_Y'] + pad; y0 = y1 - r['m_Height'] - 2 * pad; x0 = r['m_X'] - pad; x1 = x0 + r['m_Width'] + 2 * pad
                cells.append((c['m_Unicode'], np.pad(A, pad)[y0 + pad:y1 + pad, x0 + pad:x1 + pad]))
        raw = bytes(sa.objects[fb['m_SourceFontFile']['m_PathID']].read_typetree()['m_FontData']); fs = fb['m_FaceInfo']['m_PointSize']; fonts = {SRC: ImageFont.truetype(io.BytesIO(raw), fs * SRC, layout_engine=ImageFont.Layout.BASIC)}
        from fontTools.ttLib import TTFont
        cmap = TTFont(io.BytesIO(raw), fontNumber=0).getBestCmap()
        own = next((q for o in ra.objects.values() if o.type.name == 'Font' for q in (o.read_typetree(),) if q['m_Name'] == fa['m_Name'].replace(' SDF', '') and len(q['m_FontData']) > 1000), None); ofonts = ocmap = None
        if own: oraw = bytes(own['m_FontData']); ocmap = TTFont(io.BytesIO(oraw), fontNumber=0).getBestCmap(); ofonts = {SRC: ImageFont.truetype(io.BytesIO(oraw), fs * SRC, layout_engine=ImageFont.Layout.BASIC)}
        jp = lambda u: 0x3041 <= u <= 0x30FF or 0x3400 <= u <= 0x9FFF or u in (0x3005, 0x3006, 0x3007)      # kana, kanji, repetition signs
        more = sorted(u for u in {ord(c) for c in seen} if u >= 32 and u not in chars and (u in cmap or ocmap and jp(u) and u in ocmap)); n_own = 0
        for u in more:
            japanese = bool(ocmap) and jp(u) and u in ocmap; n_own += japanese
            mt, pic = sdf_glyph(ofonts if japanese else fonts, chr(u), fs, fb['m_AtlasPadding'], fb['m_AtlasPadding'] + 1)
            chars[u] = [mt['adv'], mt['bx'], mt['by'], mt['w'], mt['h']]
            if pic is not None: cells.append((u, pic))
        cells.sort(key=lambda c: -c[1].shape[0]); W = 1024
        while sum(c[1].size for c in cells) > W * W * 0.93: W += 512
        x = y = row = 0; places = []
        for u, pic in cells:
            h, w = pic.shape
            if x + w > W: x = 0; y += row; row = 0
            places.append((u, x, y)); x += w; row = max(row, h)
        at = np.zeros((y + row, W), np.uint8)
        for (u, x, y), (_, pic) in zip(places, cells): at[y:y + pic.shape[0], x:x + pic.shape[1]] = pic; chars[u] += [x, y]
        Image.fromarray(at).save(out / ('font_%s.png' % key), optimize=False)
        fi = fa['m_FaceInfo']; json.dump(dict(font=fa['m_Name'], fallback=fb['m_Name'], point_size=fi['m_PointSize'], ascent=fi['m_AscentLine'], descent=fi['m_DescentLine'], line_height=fi['m_LineHeight'], padding=pad,
                       fields='advance, bearing x, bearing y, width, height, atlas x, atlas y (from the top, incl. padding)', chars={str(k): [round(v, 4) for v in q] for k, q in chars.items()}), open(out / ('font_%s.json' % key), 'w', encoding='utf-8'), separators=(',', ':'))
        print(key, fa['m_Name'], 'characters from the game', len(fa['m_CharacterTable']), '+ from the font itself (Japanese)', n_own, '+ from the fallback font', len(more) - n_own, 'atlas', at.shape)
    (out / 'layout.json').write_text(json.dumps(lay, ensure_ascii=False, indent=1), encoding='utf-8'); print('done:', out)


if __name__ == '__main__':
    main()
