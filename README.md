# LegeClo Studio 6.4.0-test

Eigenes Windows-Programm (Python, Qt/PySide6) zum Sichern und Wiedergeben der Story-Szenen des eingestellten Spiels **legend clover X**.
Das Studio liest die Spieldateien (Ordner `resource` des Spiels), wandelt sie selbst um und zeichnet die Szenen mit einer eigenen Engine nach.
Gezeichnet wird so, wie das Spiel es tut: Hintergründe, Spine-Figuren, Effekte, Blenden, Kamera, Ton, Stimmen und Untertitel.

## Grundregeln der Engine

- **Nur Werte aus den Spieldaten.** Jeder Wert, den der Renderer nutzt, ist mit Quelle belegt, aus Spieldaten oder dem Spielcode (`programme/story/belege.py`). Messungen und Schätzungen kommen nie als feste Werte in die Produktion.
- **Abbruch statt Schätzung.** Fehlt ein Beleg oder eine Datei, entsteht kein Clip. Das Ablaufprotokoll nennt dann den Grund.
- **Befehlsregister.** Jeder Skriptbefehl ist in `programme/story/befehle.py` eingetragen. Unbekannte Befehle sperren die Szene, nichts wird still übersprungen.
- **Nichts vom Spielserver.** Alles kommt aus den lokalen Spieldateien.

## Starten

Voraussetzung: Windows mit Python 3. Die Start-Dateien richten `uv` selbst ein. Alle Pakete laufen danach offline aus dem Cache.

| Datei | Zweck |
|---|---|
| `Start_Studio.bat` | Ganzes Studio: Bibliothek, Umwandlung, Story-Renderer, Bot-Steuerung |
| `Start_Watch_Render.bat` | Schlanke Fassung: Szene wählen und in Echtzeit ansehen; mit Haken „Clips speichern“ entsteht das Video parallel im Hintergrund |

Einstellungen (Pfad zum `resource`-Ordner, Ausgabe, Auflösung, Bildrate, Lautstärken) stehen in `config.json` bzw. in den Programmen.

## Ordner

| Ordner | Inhalt |
|---|---|
| `programme/` | Studio, Watch, Umwandlung (`game_extract.py`, `fileinfo.py`), Ton (`scene_audio.py`), Player |
| `programme/story/` | Story-Engine: Skript lesen (`evsc.py`, `skript_vm.py`), Zeitleiste und Zeichnen (`story_render.py`, `raster_gl.py`), Bau (`story_build.py`), Belege, Prüfungen |
| `programme/tools/` | mitgelieferte Werkzeuge (node für die Spine-Posen, vgmstream für den Ton) |
| `programme/old/` | Sicherung jeder Datei vor jeder Änderung (`<datei>.vor_<grund>`) |
| `Werkzeuge/` | Start-Dateien für Tests und Prüfungen; jede schreibt einen Bericht nach `Berichte/` |
| `Berichte/` | Ergebnisse der Prüfungen und Tests |
| `Daten/` | Arbeitsdaten des Studios (Bot, Prüflisten, Vorlagen) |

## Engine im Überblick

1. **Skript** (`.evsc` aus `resource/adv/scenario`): Befehle aus dem japanischen Skript, Text aus dem englischen (`evsc.py`). Sprünge, Bedingungen und Auswahlmenüs führt die Skript-VM aus (`skript_vm.py`, Belege aus dem Spielcode).
2. **Zeitleiste** (`story_render.compile_script`): Jeder Befehl wartet so lange wie im Spiel, Stimmenlängen kommen aus den ACB-Dateien.
3. **Ablaufplan + Vorprüfung** (`story_plan.py`, `engine_blocker_scan.py`): Alles Nötige ist mit Datei-Beleg da, sonst Abbruch vor dem Rendern.
4. **Zeichnen**: GPU-Weg (`Scene.frame8`, OpenGL über moderngl) mit CPU-Notlösung (`Scene.frame`). Spine-Posen kommen aus einem dauerhaften node-Prozess (`spine_pose.bundle.js`).
5. **Ton**: Stimmen, Musik (Schleifen laut ACB/HCA) und Effekttöne werden gemischt (`scene_audio.py`). Untertitel kommen als `.ass`/`.srt` oder werden eingebrannt.
6. **Video**: Ruhige Abschnitte gehen schnell über ffmpeg, der Rest wird Bild für Bild über die GPU gezeichnet. Kodiert wird mit x264, NVENC ist optional.

### Echtzeit-Wiedergabe (Watch)

Watch zeichnet die Szene wie das Spiel direkt ins Fenster (`programme/echtzeit_player.py`), etwa 60 Bilder/s bei 1080p. Vorher werden nur Ton und Untertitel vorbereitet.
Bei Auswahlmenüs wählt man selbst, danach läuft der gewählte Zweig weiter.
Im gespeicherten Video wird das Menü wie im Spiel eingeblendet (Grafik und Schrift aus den Spieldaten, `auswahl_bild.py`). Es bleibt 3 s stehen, dann wird die erste Option genommen.

## Arbeitsweise bei Änderungen

- Vor jeder Änderung die Datei nach `programme/old/<datei>.vor_<grund>` sichern.
- Jede Änderung oben in `Aenderungen.txt` eintragen (Datum, Uhrzeit, was, warum, Beleg).
- Rendern wird nur geändert, wenn es gegen den bisherigen Stand nachgewiesen bild- und tongleich ist (z. B. `Werkzeuge/Engine_Gleich_*.bat`). Sonst kommt die Änderung als „Bereit, ungetestet“ mit Standard aus.
- `Stumme_Cues.json` wird nie automatisch geschrieben.

## Wichtige Prüfwerkzeuge (Auswahl)

| Werkzeug | Prüft |
|---|---|
| `Engine_Clips_Pruefen.bat` | alle Szenen komplett (fortsetzbar), Ergebnis `engine_fehler.txt` |
| `Engine_Blocker_Pruefen.bat` | welche Szenen woran scheitern |
| `Engine_Gleich_*.bat` | neuer gegen alten Render-Weg, Bild für Bild |
| `Echtzeit_Test.bat` | Echtzeit-Wiedergabe: Bilder/s, ausgelassene Bilder, Wartezeit |
| `VM_Pruefen.bat`, `Wahl_Test.bat` | Skript-VM und Auswahlmenüs |
| `Stand_Pruefen.bat`, `Main_Story_Pruefen.bat` | Sprachstand (EN/JP) der Skripte |

## Hinweise

- Die Spieldaten selbst (Ordner `resource`, APK) sind nicht im Repository. Das Studio braucht sie lokal.
- Version: Studio `6.4.0-test` (Testversion). Die einzelnen Programme tragen eigene `__version__`-Nummern.
