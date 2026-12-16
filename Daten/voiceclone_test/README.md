# Voice-Clone-Test (Littley)

Ziel: Pruefen, wie gut eine englische Zeile mit der geklonten Stimme einer Spielfigur klingt.

- Zeile: `voice_tuto1_littley_0006_01` (Original japanisch, 10,4 s): `original_littley_0006_ja.wav`
- Text: englische Uebersetzung aus deinem Skript: `text_en.txt`
- Referenz: Littleys Zeilen 0002, 0003, 0004, 0010 aus den Spieldateien: `refs/`
- Modell: Coqui XTTS-v2 (mehrsprachig, klont aus ca. 6-30 s Referenz)

## Start
1. Ordner `voiceclone_test` oeffnen, dort eine Eingabeaufforderung.
2. `uv run run.py` (beim ersten Mal werden Pakete und ca. 2 GB Modell geladen; Lizenzfrage selbst mit y bestaetigen, nur nicht-kommerzielle Nutzung).
3. Ergebnis: `out/littley_0006_en_clone.wav`. Mit GPU ca. Sekunden, mit CPU einige Minuten.

## Hinweise
- Alles ausser den Referenzaufnahmen ist synthetisch und gehoert nicht zu den Spieldaten; getrenntes, optionales Feature.
- Noch nicht in der Sandbox getestet (kein Modell-Download dort moeglich): bitte Fehlermeldungen/Ergebnis zurueckmelden.
- Naechste Schritte bei guter Qualitaet: Tempo an die Original-Zeilenlaenge anpassen, Studio-Anbindung.
