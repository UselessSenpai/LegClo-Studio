#!/usr/bin/env python3
"""Skin-Paket der Spiel-Oberflaeche: schneidet die benoetigten Bedienelemente (Tasten, Rahmen, Haken, Balken, Schieber, Kopfzeile) aus dem UI-Atlas des Spiels
(resource\\ui\\atlas\\uicommonatlas.spriteatlas) und legt sie als kleine PNG-Dateien samt Dehn-Raendern in  programme\\skin\\  ab. Das Paket gehoert fest zum Programm - danach braucht die Oberflaeche kein
resource mehr. Nur zum Neu-Erzeugen: python skin_bauen.py <resource-Ordner> [Zielordner]. Unbekannte Sprite-Namen: Abbruch mit Meldung (nichts Halbes)."""
import json, sys
from pathlib import Path

# Ausgabename: (Sprite im Atlas, Hoehe in Pixel oder None = Originalgroesse)
ELEMENTE = {
    "btn_blau": ("CommonButtonAM", None), "btn_beige": ("CommonButtonBM", None), "btn_orange": ("CommonButtonCM", None), "btn_rot": ("CommonButtonDM", None), "btn_aus": ("CommonButtonBMN", None),
    "panel": ("CommonMainPlateB", None), "panel_a": ("CommonMainPlateA", None), "liste": ("CommonSubPlateA", None), "feld": ("CommonSubPlateF", 38),
    "tab_an": ("CommonTabOnA", None), "tab_aus": ("CommonTabOffA", None),
    "haken_rahmen": ("CommonSubPlateE", None), "haken": ("CommonIconCheckC", None),
    "balken_rahmen": ("CommonGaugeFrameMA", None), "balken_fuell": ("CommonGaugeAL", None), "balken_fuell2": ("CommonGaugeCL", None),
    "spur": ("CommonScrollBarPlateL", None), "griff": ("CommonScrollBarL", None), "regler": ("CommonSliderButton", None),
    "kopf_linie": ("CommonHeaderTitleLine", None), "kopf_kreis": ("CommonHeaderCircle", None), "schliessen": ("CommonButtonClose", None),
}


def bauen(resource, ziel):
    import UnityPy
    from PIL import Image, ImageDraw
    atlas = Path(resource) / "ui" / "atlas" / "uicommonatlas.spriteatlas"
    if not atlas.is_file():
        raise SystemExit("UI-Atlas fehlt: %s" % atlas)
    env = UnityPy.load(str(atlas)); sprites = {}
    for o in env.objects:
        if o.type.name == "Sprite":
            d = o.read(); sprites[d.m_Name] = d
    fehlt = [s for s, _h in ELEMENTE.values() if s not in sprites]
    if fehlt:
        raise SystemExit("Sprites nicht im Atlas gefunden: %s - nichts geschrieben" % ", ".join(fehlt))
    ziel = Path(ziel); ziel.mkdir(parents=True, exist_ok=True); meta = {}
    for name, (sp, h) in ELEMENTE.items():
        d = sprites[sp]; im = d.image.convert("RGBA"); b = d.m_Border; l, bo, r, t = (float(b.x), float(b.y), float(b.z), float(b.w))
        if h and h != im.height:
            f = h / im.height; im = im.resize((max(1, round(im.width * f)), h), Image.LANCZOS); l, bo, r, t = (round(v * f) for v in (l, bo, r, t))
        im.save(ziel / (name + ".png")); meta[name] = {"w": im.width, "h": im.height, "l": int(round(l)), "t": int(round(t)), "r": int(round(r)), "b": int(round(bo)), "sprite": sp}
    # kleine Pfeile fuer Auswahllisten / Zahlenfelder (eigene Zeichnung im Farbton der Spieltexte)
    for n, pts in (("pfeil_ab", [(2, 4), (12, 4), (7, 10)]), ("pfeil_auf", [(2, 10), (12, 10), (7, 4)])):
        im = Image.new("RGBA", (14, 14), (0, 0, 0, 0)); ImageDraw.Draw(im).polygon(pts, fill=(110, 80, 52, 255)); im.save(ziel / (n + ".png"))
        meta[n] = {"w": 14, "h": 14, "l": 0, "t": 0, "r": 0, "b": 0, "sprite": ""}
    (ziel / "skin.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    return len(meta)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    ziel = sys.argv[2] if len(sys.argv) > 2 else Path(__file__).resolve().parent / "skin"
    print("%d Elemente nach %s" % (bauen(sys.argv[1], ziel), ziel))
