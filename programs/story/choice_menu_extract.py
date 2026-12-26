#!/usr/bin/env python3
"""Einmaliger Auszug der Spieldaten fuer choice_menu_image.py (Auswahlmenue) nach programs/story/choice_menu/ (so erzeugt am 16.12.2026).
Braucht: UnityPy, TypeTreeGeneratorAPI (Typbaeume der Spielskripte aus Il2CppDumper-DummyDll).
Aufruf: python choice_menu_extract.py <legeclo-x_95/assets/bin/Data/data.unity3d> <Dump/DummyDll> [<Zielordner>]
Quellen: resources.assets Prefab AdvUIView (GO 5585 StoryChoiceButton1, 5804 StoryChoiceButton2, 5563 UIText), Sprite 4980 AdvChoicePlate;
sharedassets0.assets TMP_FontAsset 1104 (FOT-HummingStd-B Group1), Atlas-Textur 39, Material 4 (Outline1); CanvasScaler von AdvCanvas (1280x720, Expand)."""
import json, sys
from pathlib import Path
import UnityPy
from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator


def main():
    data, dll = sys.argv[1], sys.argv[2]; ziel = Path(sys.argv[3] if len(sys.argv) > 3 else Path(__file__).resolve().parent / 'choice_menu'); ziel.mkdir(parents=True, exist_ok=True)
    env = UnityPy.load(data); ra = [f for f in env.assets if getattr(f, 'name', '') == 'resources.assets'][0]; sa = [f for f in env.assets if getattr(f, 'name', '') == 'sharedassets0.assets'][0]
    g = TypeTreeGenerator(ra.unity_version); g.load_local_dll_folder(dll); env.typetree_generator = g
    def rt(go):
        for c in ra.objects[go].read_typetree()['m_Component']:
            o = ra.objects.get(c['component']['m_PathID'])
            if o is not None and o.type.name == 'RectTransform': return o.read_typetree()
    k1, k2, tx = rt(5585), rt(5804), rt(5563)
    sp = ra.objects[4980].read(); sp.image.save(ziel / 'AdvChoicePlate.png'); spt = ra.objects[4980].read_typetree()
    ui = None
    for c in ra.objects[5563].read_typetree()['m_Component']:
        o = ra.objects.get(c['component']['m_PathID'])
        if o is not None and o.type.name == 'MonoBehaviour':
            t = o.read_typetree()
            if 'm_fontSize' in t: ui = t
    mat = sa.objects[ui['m_sharedMaterial']['m_PathID']].read_typetree(); fl = {x[0]: x[1] for x in mat['m_SavedProperties']['m_Floats']}; co = {x[0]: x[1] for x in mat['m_SavedProperties']['m_Colors']}
    c4 = lambda c: [c['r'], c['g'], c['b'], c['a']]
    lay = dict(quelle=__doc__.split('Sources: ')[1].strip(), canvas=[1280, 720],
               knopf=[dict(pos=[k['m_AnchoredPosition']['x'], k['m_AnchoredPosition']['y']], groesse=[k['m_SizeDelta']['x'], k['m_SizeDelta']['y']]) for k in (k1, k2)],
               text_groesse=[tx['m_SizeDelta']['x'], tx['m_SizeDelta']['y']],
               platte=dict(rand_links=spt['m_Border']['x'], rand_rechts=spt['m_Border']['z'], rand_oben=spt['m_Border']['w'], rand_unten=spt['m_Border']['y'], px_je_einheit=spt['m_PixelsToUnits'], art='Sliced'),
               schrift=dict(groesse=ui['m_fontSize'], farbe=c4(ui['m_fontColor']), ausrichtung='Mitte/Mitte', umbruch=bool(ui['m_enableWordWrapping'])),
               material={**{k: fl[k] for k in ('_GradientScale', '_ScaleRatioA', '_ScaleRatioC', '_FaceDilate', '_WeightNormal', '_OutlineWidth', '_OutlineSoftness', '_Sharpness', '_UnderlayDilate', '_UnderlaySoftness', '_UnderlayOffsetX', '_UnderlayOffsetY')},
                         **{k: c4(co[k]) for k in ('_FaceColor', '_OutlineColor', '_UnderlayColor')}})
    (ziel / 'layout.json').write_text(json.dumps(lay, ensure_ascii=False, indent=1), encoding='utf-8')
    fa = sa.objects[ui['m_fontAsset']['m_PathID']].read_typetree(); tex = sa.objects[fa['m_AtlasTextures'][0]['m_PathID']].read()
    tex.image.split()[-1].save(ziel / 'font_atlas_a.png')
    json.dump(dict(quelle='sharedassets0.assets TMP_FontAsset %d, Atlas %d' % (ui['m_fontAsset']['m_PathID'], fa['m_AtlasTextures'][0]['m_PathID']), face=fa['m_FaceInfo'], padding=fa['m_AtlasPadding'], rendermode=fa['m_AtlasRenderMode'],
                   atlas=[tex.m_Width, tex.m_Height], zeichen={str(c['m_Unicode']): c['m_GlyphIndex'] for c in fa['m_CharacterTable']},
                   glyphen={str(x['m_Index']): dict(m=x['m_Metrics'], r=x['m_GlyphRect'], s=x['m_Scale']) for x in fa['m_GlyphTable']}), open(ziel / 'font.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print('done:', ziel)


if __name__ == '__main__':
    main()
