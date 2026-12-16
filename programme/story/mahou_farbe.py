"""Zauber-Effekte (AdvEffectType._spineMahouEffectType, Effekte ae_mahou_hatsudou_<Farbe>): Skelett, Farbe und Mischung kommen aus dem Spielcode, nichts ist geschaetzt.

Kette im Spiel (libil2cpp, Adresse = RVA):
  AdvBehaviourEffectAnimationManager.EffectTypeCaseSpine (0x2bbef4c): ist der Effekt ein Zauber-Effekt (IsSpineMahouEffect), wird NICHT das Skelett des Effektnamens gespielt,
      sondern das Literal "ae_mahou_hatsudou_blue" (es gibt kein ae_mahou_hatsudou_red/green/black/white als Datei). Danach (IsMahouEffectMaterialColor):
      ShaderController.SkillBackgroundSelectArmyColor(Material, Farbname) und ShaderController.MahouColorSelector(Material, Farbname, true) auf dem sharedMaterial des Meshes.
  SkillBackgroundSelectArmyColor (0x2368d60): _Hue = armyHue[Farbname]; armyHue wird im ShaderController-Konstruktor (0x2367e3c) gefuellt:
      ADVMagicRed 168, ADVMagicGreen 292, ADVMagicBlue 360, ADVMagicBlack 0, ADVMagicWhite 0.
  MahouColorSelector (0x2368e8c): setzt _Saturation / _Brightness / _BlendSrc je Farbe (Red/Green 100/50/1, Blue 50/50/1, Black 0/0/5, White 0/50/1), dazu _BlendDst = 10, _BlendASrc = 0 (RenderTexture = true), _BlendADst = 10.
Shader des Materials: Techcross/Effect/ColorConvert, Schluesselwort _CONVERTTYPE_HSV (Fragmentprogramm aus der Spieldatei zerlegt, DXBC):
  c = Textur * Eckpunktfarbe; h = Drehung von c um die Achse (1,1,1)/sqrt(3) um Hue Grad; x = (h - 0,5) * 2 * Kontrast + (2 * Helligkeit - 1) + 0,5;
  L = dot(x, (0,39 0,59 0,11)); rgb = L + 2 * Saettigung * (x - L), auf 0..1 begrenzt; alpha unveraendert (Saettigung, Helligkeit, Kontrast = Wert / 100).
Das Material (aus dem Spine-Buendel) liefert Kontrast 50 und Weiss als _Color; das Spiel aendert beides nicht.
Mischung im Spiel: Farbe (_BlendSrc, 10), Alpha (0, 10) - gleich der Mischung der Spine-RenderTexture-Effekte (Shader Spine/Skeleton Tint RenderTexture), die der Renderer schon so zeichnet
(Quelle 1 = vormultipliziert; Schwarz: SrcAlpha, dort ist rgb = 0, also gleiches Ergebnis).
Spine-Unity mischt Slots nur dann additiv/multiplikativ, wenn das SkeletonData-Asset Blend-Mode-Materialien hat - hier nicht (requiresBlendModeMaterials 0, Listen leer),
alle Slots werden also mit dem einen Material normal gezeichnet (Slot-Mischmodus entfaellt)."""
import math
import numpy as np

SKELETT = 'ae_mahou_hatsudou_blue'
FARBEN = {      # Materialname (AdvEffectTypeList._spineMahouEffectTypeMaterialColor) -> (Hue, Saettigung, Helligkeit) laut Spielcode
    'ADVMagicRed': (168.0, 100.0, 50.0),
    'ADVMagicGreen': (292.0, 100.0, 50.0),
    'ADVMagicBlue': (360.0, 50.0, 50.0),
    'ADVMagicBlack': (0.0, 0.0, 0.0),
    'ADVMagicWhite': (0.0, 0.0, 50.0),
}
KONTRAST = 50.0
_K = 1.0 / math.sqrt(3.0)


def params(mat):
    hue, sat, hell = FARBEN[mat]
    th = math.radians(hue); co, si = math.cos(th), math.sin(th)
    k = np.array([_K, _K, _K], np.float64)
    kx = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]], np.float64)      # k x c = kx @ c
    M = co * np.eye(3) + si * kx + (1 - co) * np.outer(k, k)      # Rodrigues: c*cos + (k x c)*sin + k (k.c) (1 - cos)
    cn, b = KONTRAST / 100.0, hell / 100.0
    return dict(M=M.astype(np.float32), a=np.float32(2 * cn), b=np.float32(-cn + 2 * b - 0.5), s=np.float32(2 * sat / 100.0))


def wandeln(rgb, p):
    """rgb (..., 3) float32 (Textur * Eckpunktfarbe, vormultipliziert) -> Farbe nach dem ColorConvert-HSV-Programm."""
    h = np.einsum('ij,...j->...i', p['M'], rgb)
    x = p['a'] * h + p['b']
    L = (x * np.array([0.39, 0.59, 0.11], np.float32)).sum(-1, keepdims=True)
    return np.clip(L + p['s'] * (x - L), 0.0, 1.0).astype(np.float32)


_OK = {}
def pruefen(resource, mat):
    """Belegt-Pruefung gegen die Spieldatei: Material = ColorConvert + HSV, Kontrast 50, Farbe weiss, keine Blend-Mode-Materialien. Sonst Abbruch (kein Clip)."""
    from pathlib import Path
    if mat not in FARBEN: raise RuntimeError('Zauber-Material %s unbekannt' % mat)
    if 'x' in _OK: return
    p = Path(resource) / 'effectspine/adventure' / SKELETT / (SKELETT + '_skeletondata.asset')
    if not p.exists(): raise RuntimeError('Spine-Buendel %s fehlt' % p)
    import UnityPy
    env = UnityPy.load(str(p)); mats = []; shaders = {}; sd = None
    for o in env.objects:
        t = o.type.name
        if t == 'Material': mats.append(o.read())
        elif t == 'Shader':
            try: txt = o.read().export()
            except Exception: txt = ''
            shaders[o.path_id] = txt
        elif t == 'MonoBehaviour':
            try: tt = o.read_typetree()
            except Exception: continue
            if 'blendModeMaterials' in tt: sd = tt
    if len(mats) != 1 or sd is None: raise RuntimeError('Spine-Buendel %s: Material/SkeletonData nicht eindeutig' % p.name)
    m = mats[0]
    if 'Techcross/Effect/ColorConvert' not in shaders.get(m.m_Shader.m_PathID, ''): raise RuntimeError('Zauber-Material nutzt nicht den Shader Techcross/Effect/ColorConvert')
    kw = set()
    for a_ in ('m_ShaderKeywords', 'm_ValidKeywords'):      # je nach Unity-Version das eine oder das andere Feld
        v_ = getattr(m, a_, None)
        if isinstance(v_, str): kw |= set(v_.split())
        elif v_: kw |= set(v_)
    if '_CONVERTTYPE_HSV' not in kw or '_MOVETYPE_NONE' not in kw: raise RuntimeError('Zauber-Material: Schluesselwoerter %s weichen ab' % sorted(kw))
    fl = dict(m.m_SavedProperties.m_Floats); co = dict(m.m_SavedProperties.m_Colors)
    c = co.get('_Color')
    if float(fl.get('_Contrast', -1)) != KONTRAST or c is None or (c.r, c.g, c.b, c.a) != (1.0, 1.0, 1.0, 1.0): raise RuntimeError('Zauber-Material: Kontrast/Farbe weichen ab')
    bm = sd['blendModeMaterials']
    if bm.get('requiresBlendModeMaterials') or bm.get('applyAdditiveMaterial') or bm.get('additiveMaterials') or bm.get('multiplyMaterials') or bm.get('screenMaterials'):
        raise RuntimeError('Zauber-Skelett hat Blend-Mode-Materialien - Slot-Mischung nicht belegt')
    _OK['x'] = True
