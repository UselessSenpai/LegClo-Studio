#!/usr/bin/env python3
"""Belegbericht fuer die Konzentrationslinien (PARTIKEL_LINIEN): liest die Werte direkt aus den Prefabs des Spiels. Nur Lesen.
Ausgabe: Unity-Version der Datei, Renderer-Werte (Modus, Laengen-/Geschwindigkeits-/Kamerafaktor, Pivot, Min/Max-Teilchengroesse),
Partikelsystem (Form, Skalierung, Geschwindigkeit, Groesse, Lebensdauer, Zufallsstart) und was davon das Skript story\\partikel_linien.py anwendet.
Aufruf : partikel_beleg.py [prefab-name ...]   (ohne Angabe: ae_shuutyuusen_white_all ae_shuutyuusen_black_all)
Ergebnis: Konsole + Berichte\\Partikel_Beleg.txt"""
__version__ = "0.1.0"
import json, sys
from pathlib import Path
import UnityPy

APP = Path(__file__).resolve().parent
HERE = APP.parent
DOKU = "https://docs.unity3d.com/2022.2/Documentation/Manual/PartSysRendererModule.html"


def rng(c):
    """Unity MinMaxCurve -> Text (Modus 0 konstant, 3 zwischen zwei Konstanten)"""
    m = c["minMaxState"]
    if m == 0:
        return f"konstant {c['scalar']}"
    if m == 3:
        return f"zufaellig zwischen {c['minScalar']} und {c['scalar']}"
    return f"Modus {m} (Kurve)"


def main():
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8-sig"))
    res = Path(cfg["resource"]) / "particleeffect" / "prefabs" / "adv"
    names = sys.argv[1:] or ["ae_shuutyuusen_white_all", "ae_shuutyuusen_black_all"]
    out = [f"Partikel_Beleg {__version__}", f"Quelle der Werte: Prefabs im Spielordner ({res})", ""]
    for n in names:
        p = res / (n if n.endswith(".prefab") else n + ".prefab")
        out.append(f"== {p.name}")
        if not p.is_file():
            out.append("   Datei fehlt lokal")
            out.append("")
            continue
        env = UnityPy.load(str(p))
        for o in env.objects:
            try:
                tn = o.type.name
            except Exception:
                continue
            if tn == "ParticleSystemRenderer":
                r = o.read_typetree()
                out.append(f"   Unity-Version der Datei: {o.assets_file.unity_version}")
                out.append(f"   Renderer: Modus {r['m_RenderMode']} (1 = Stretched Billboard), Laengenfaktor {r['m_LengthScale']}, Geschwindigkeitsfaktor {r['m_VelocityScale']}, Kamerafaktor {r['m_CameraVelocityScale']}")
                out.append(f"   Pivot {r['m_Pivot']}, Flip {r['m_Flip']}, MinParticleSize {r['m_MinParticleSize']}, MaxParticleSize {r['m_MaxParticleSize']}")
            elif tn == "ParticleSystem":
                d = o.read_typetree()
                S, I, E = d["ShapeModule"], d["InitialModule"], d["EmissionModule"]
                out.append(f"   Form {S['type']} (10 = Kreis), Radius {S['radius']['value']}, Skalierung ({S['m_Scale']['x']}, {S['m_Scale']['y']}, {S['m_Scale']['z']}), Drehung ({S['m_Rotation']['x']}, {S['m_Rotation']['y']}, {S['m_Rotation']['z']})")
                out.append(f"   Geschwindigkeit {rng(I['startSpeed'])}; Groesse {rng(I['startSize'])}; Lebensdauer {rng(I['startLifetime'])}")
                out.append(f"   Ausstoss {rng(E['rateOverTime'])} pro s, Salven {int(E['m_BurstCount'])}; Dauer {d['lengthInSec']} s")
                out.append(f"   autoRandomSeed = {d.get('autoRandomSeed')} (True: das Spiel wuerfelt bei jedem Abspielen neu)")
        out.append("")
    out += [
        "Handbuch (Unity 2022.2, naechste Fassung zu den Dateien): " + DOKU,
        "  Laengenfaktor: streckt proportional zur aktuellen Groesse entlang der Flugrichtung  -> Laenge = Groesse x Faktor (Geschwindigkeits-/Kamerafaktor 0).",
        "  Pivot: nur 'Vielfaches der Teilchengroesse', Vorzeichen/Richtung steht nicht im Handbuch  -> OFFEN.",
        "  MaxParticleSize: Handbuch 2019 sagt 'nur Billboard', Handbuch 2022.2 nennt den Wert auch fuer Stretched  -> OFFEN (Skript wendet ihn nicht an).",
        "  Zufall: autoRandomSeed = True -> es gibt keine feste 'richtige' Bildfolge; fester Startwert je Szene ist zulaessig.",
    ]
    txt = "\n".join(out)
    print(txt)
    ber = HERE / "Berichte"
    try:
        ber.mkdir(exist_ok=True)
        (ber / "Partikel_Beleg.txt").write_text(txt + "\n", encoding="utf-8")
        print(f"\nBericht: {ber / 'Partikel_Beleg.txt'}")
    except OSError as e:
        print(f"Bericht nicht geschrieben: {e}")


if __name__ == "__main__":
    main()
