# Shuriken-Partikel (ae_sunaarashi_all 48, ae_yuki_all 14, ae_fubuki_all 6) - Befunde 14.12.
Stand: NOCH NICHT umgesetzt (bleibt Abbruch). Hier steht, was aus libunity.so (Unity 2022.3.62f2, arm64) des Spiels schon BELEGT ist.

## Prefab-Daten (aus den Spieldateien, UnityPy)
- Alle 5 Prefabs (sunaarashi, yuki, yuki2, yuki3, fubuki): looping + prewarm + autoRandomSeed, Shape 4 (Kegel) mit Skalierung, randomDirectionAmount/randomPositionAmount 0.5, Gravitation, NoiseModule (quality 2 = 3D, octaves 1, damping an, positionAmount 1, remap aus), Renderer-Modus 0 (Billboard) bzw. 1 (fubuki), m_MaxParticleSize 0.5, Material je ein Bundle. sunaarashi/fubuki haben je 2 Systeme, yuki ein System + VelocityModule.
- Ablauf: Noise-Parameter z.B. sunaarashi System 1: Frequenz 0.5, Strength 1, Scroll 1.0; System 2 (kleine Partikel): Frequenz 0.12, Strength 1.04, Scroll -0.08.

## Noise-Modul = Curl-Noise (belegt)
- Perlin-Permutationstabelle (Standard, 256 Werte als int32, doppelt) bei libunity.so Offset 0x18d118 / 0x18d518; benutzt von 0xcecf5c (Rauschkern, 4 Partikel gleichzeitig, NEON) und 0xcf0d60.
- Rauschkern 0xcecf5c (x0 = 3 float4 Position x/y/z, x1 = float4 Frequenz, x8 = Ausgabe 2 float4) mit unicorn-Emulation des echten Codes geprueft: Ausgabe = Frequenz * (dN/dx, dN/dy) des VERBESSERTEN PERLIN-RAUSCHENS (Ken Perlin 2002: Qintic-Fade 6t^5-15t^4+10t^3, 16er Gradiententabelle h&15 = (1,1,0),(-1,1,0),(1,-1,0),(-1,-1,0),(1,0,1),(-1,0,1),(1,0,-1),(-1,0,-1),(0,1,1),(0,-1,1),(0,1,-1),(0,-1,-1),(1,1,0),(-1,1,0),(0,-1,1),(0,-1,-1)), Eingang = Position * Frequenz, Ableitung nach Weltposition (Kettenregel). 1200 Zufallspunkte: max. relative Abweichung 6.5e-5 (float32). Pruefskript: pn2.py + emu.py.
- Das Noise-Modul-Job (0xcf5bc0, Varianten 0xcf65c0 / 0xcf71e4 / 0xcf7a28; Parameter x26 = Modul-Einstellungen: +0x70 Frequenz (min 1e-6), +0x75 Damping, +0x78 Oktaven, +0x108 Remap an, +0x13c Rotationsbetrag, +0x170 Zufalls-Skala) ruft den Kern je Oktave dreimal (3 Potentialfelder, je 2 Ableitungen) und bildet daraus die ROTATION (Curl) = divergenzfreies Strömungsfeld (fsub-Paare, danach durch Amplitudensumme geteilt). Danach: je Achse mal Strength-Kurve (Auswertung 0xcec418) mal Damping-Faktor (Damping an: 1/Frequenz, aus: 1) ; ohne Remap zusaetzlich mal 2*Frequenz (Rechenweg 0xcf62f4); mit Remap (+0x108) wird der Vektor +0.5, auf 0..1 begrenzt und durch die Remap-Kurven geschickt. Ergebnis mal positionAmount-Kurve (Aufruf 0xcf63bc) wird auf die Positions-Zuwaechse (Felder [x29+0xc0/0xe0/0x100]) ADDIERT (nicht integriert); Rotations-/Groessenbetrag analog in andere Felder.
- Zufallszahlen im Job sind Unity-Xorshift (Startwerte 1812433253-Kette) und dienen nur dem Zufallsanteil der Min-Max-Kurven (hier alle Kurven konstant -> kein Einfluss). Das Rauschfeld selbst ist ein globales Feld (Position + Scroll), kein Zufall je Partikel.

## Noch NICHT belegt (Reihenfolge der Arbeit)
1. Noch zu lesen: Scroll-Versatz (x0+0x30..0x38, mal 100) - wie er aus scrollSpeed und Zeit entsteht, Oktaven-Schleife (Amplitude *octaveMultiplier, Frequenz *octaveScale), Wo die Positions-Zuwaechse spaeter auf die Partikel wirken, Quality 0/1 (nur 3D=2 gebraucht).
2. Kegel-Form mit Skalierung, randomDirectionAmount/randomPositionAmount, radiusThickness (Typ 4); Gravitation (gravityModifier), Size-Modul, Farbverlauf, Velocity-Modul (yuki).
3. Billboard-Groesse: m_MaxParticleSize 0.5 (Bruchteil der Ansicht) bei Startgroessen 20-30 Einheiten wirkt hier stark; Rechenweg aus libunity.so noch nicht gelesen. Sortierung, Material/Shader/Blend je Effekt.
4. Prewarm (Dauer 0.5/1.5/5 s, Schleife): Anfangszustand = Zustand nach einem vollen Durchlauf - Rechenweg noch nicht gelesen. Zufall (autoRandomSeed) ist beim Spiel je Start neu -> jede Folge gueltig.
Werkzeug: emu.py (unicorn-Emulation von libunity.so), pn2.py (Pruefung), fA.txt (Disassembly Noise-Job), fN.txt (Disassembly Rauschkern) liegen in Engine_Test\Shuriken_Noise\ (Pfad zu libunity.so in lu.py anpassen: legeclo-x_95\lib\arm64-v8a\libunity.so).

## Nachtrag 14.12. – Noise-Modul vollstaendig als Rechenmodell (aus libunity.so, Unity 2022.3.62f2 arm64)
BELEGT (Emulation des echten Maschinencodes, Job 0xcf5ba8, gegen Python-Nachbau `noise_mod.py`, 12 Testpunkte,
Oktaven 1-3, Frequenz 0.12-1.3, Daempfung an/aus, Scroll -0.3..2.1: Abweichung <= 2e-4 absolut = Float-Genauigkeit):
- Modul = Curl-Rauschen aus 3 verbesserten Perlin-Feldern: Potentiale bei (Z,Y,X+S), (X+100,Z,Y+S), (Y,X+100,Z+S);
  Rotation = (a3-b2, a1-b3, a2-b1), je Oktave gewichtet mit amp^k (amp = Oktaven-Multiplikator), Frequenz * scale^k,
  geteilt durch die Amplitudensumme.
- Eingang X,Y,Z = Teilchenposition + 100 * Zufallsvektor (xorshift, Seed = Systemseed) -> Rauschfeld nur verschoben, statistisch egal.
- Daempfung (damping=an): Ergebnis * 1/Frequenz. Ohne Remap: Ergebnis * 2*Frequenz steckt im Kern (f * dN).
- Wirkung: Ergebnis * Strength(x,y,z) * PositionAmount wird auf die Positionsaenderung des Frames ADDIERT.
- SCROLL (Code bei 0xcedc88): S += dt * ScrollSpeed(Kurve bei t/Dauer) pro Frame -> bei konstanter Geschwindigkeit S = v*t. Entspricht Prefab-Werten (sys1 1.0, sys2 -0.08).
- Strength-Kurven laufen ueber MinMaxCurve-Auswerter 0xcec418 (in Emulation als Konstante 1 gesetzt, da die Prefab-Konstanten direkt gelten).
Dateien: Engine_Test\Shuriken_Noise\noise_mod.py (Modell), emuA.py (Emulationstest).
NOCH OFFEN fuer Shuriken: Kegelform (Shape type 4), Schwerkraft, Billboard-Maximalgroesse (m_MaxParticleSize 0.5 vs Groesse 20-30), Prewarm. Szenen brechen weiter ab.

## Nachtrag 14.12. (2) - Billboard-Groessenbegrenzung und Rest
- m_MaxParticleSize (Renderer-Objekt +0x1d0, Min +0x1cc; libunity kopiert beide in eine Momentaufnahme, Verbrauchsstelle im Billboard-Erzeuger NICHT gefunden): Unity-Quelltext (UnityCsReference, RendererModuleUI.cs): "How large is a particle allowed to be on screen at most? 1 is entire viewport. 0.5 is half viewport." Gilt nur im Modus Billboard (Handbuch). -> Teilchenbreite <= 0,5 x Viewport. Die Bezugsgroesse (Hoehe) und die Gleichsetzung Groesse = Vollbreite sind NICHT in libunity belegt.
- Prefab-Daten: je Prefab mehrere Teilsysteme mit eigenem Transform (z.B. sunaarashi: Pos (8,3|0|1,24) Rot (x .707, z -.707), Pos (4,9|0|13,7)); alle looping + prewarm (yuki2/3 ohne Prewarm), Simulationsraum lokal (moveWithTransform 0), Renderer-Modus 0 (fubuki: gestreckt 1), Teilsysteme teils mit Size-Modul.
- Effektkamera: ortho Groesse 5, Ziel 1920x1080 (siehe PARTIKEL_LINIEN); Klippebenen / Kamerapose fuer die z-Lagen unbekannt.
- Entscheidung: Abbruch bleibt; es fehlen mehrere nicht aus den Spieldaten belegte Glieder (Kegelform, Kamera-Klipp, Klemm-Bezug, Texturausrichtung). Aufgeschoben, nicht verworfen.

## Nachtrag 14.12. (3) - Renderer gebaut (partikel_shuriken.py)
- Integration: Noise -> animierte Geschwindigkeit, pos += (v + animiert)*dt (0xb90304). Form-Nachbearbeitung 0xd04a70 (Zufallsrichtung/-position, Matrix R*S). Vorlauf: 0xb93a78 = groesste Startlebensdauer (bei Schleife), aufgerufen beim Abspielen (0xb8c88c).
- Kameras RenderCamera0-7: ortho 5, near 0, far 1000, Hintergrund (0,0,0,1), Culling alles; Lage (10000,0,-15) unter RenderTextureNode (0,0,85) -> Effekt-z >= -15 sichtbar.
- Mischung (Shader-Zustand aus den Spieldaten): Particles/Standard Unlit: Pass mit _SrcBlend/_DstBlend (5/10), srcBlendAlpha = srcBlend, colMask 14 (R|G|B; Unity A=1,B=2,G=4,R=8) -> Render-Textur-Alpha unveraendert (1); Techcross/Default: _BlendSrc/_BlendDst 5/10 fuer Farbe UND Alpha, _ColorMask 15. Render-Textur: Alpha = Durchlaessigkeit, Bild = Hintergrund*Alpha_RT + RGB_RT.
- Folge: Standard-Unlit-Teilchen (Sand, Schnee) wirken nur ADDITIV auf den Hintergrund (RGB_RT wird dazugezaehlt, Hintergrund bleibt voll).
- OFFEN: m_MaxParticleSize-Bezug (Sandsturm: 20-30 Einheiten gross, Alpha <= 0,065 -> geklemmt auf 5 Einheiten fast unsichtbar, ungeklemmt bildfuellend), Zeichenreihenfolge, Wurzel-Lage, Kegel/Quader (Doku). Abtastung ueber libunity: Verbraucher des Renderer-Schnappschusses (min +4 / max +8) per Mustersuche nicht gefunden.
- Entdeckt: Konzentrationslinien (schwarz) nutzen Mobile/Particles/Alpha Blended mit srcBlendAlpha = srcBlend -> Alpha der Render-Textur = a*a + alpha*(1-a), nicht Produkt (1-a). partikel_linien.py rechnet das Produkt. PRUEFEN (Aufgabe offen).
