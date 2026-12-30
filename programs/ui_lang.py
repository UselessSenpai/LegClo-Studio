"""UI language for the new apps (Watch, real-time player): English is the default and the source language of every string.
T("English text") returns the text in the selected language; missing translations fall back to English.
Language is stored per app in QSettings ("lang"); set_lang() is called once at start-up."""
__version__ = "0.1.2"
LANGS = [("en", "English"), ("de", "Deutsch")]
_lang = "en"

DE = {
    "Pick a scene - watch - save": "Szene waehlen - ansehen - speichern",
    "Search scene ...": "Szene suchen ...", "Search name ...": "Name suchen ...", "Clear": "Leeren", "Mute": "Stumm", "Volume: %d %%": "Lautstaerke: %d %%", "Play all": "Alles abspielen", "Scene %s": "Szene %s", "Episode %d": "Folge %d", "Opening": "Auftakt", "battle": "Kampf", "Part %d / %d": "Teil %d / %d", "Previous part": "Voriger Teil", "Next part": "Naechster Teil", "Close": "Schliessen", "ON": "AN", "OFF": "AUS",
    "Source folder (resource)": "Quellpfad (resource)",
    "Output folder": "Ausgabeordner",
    "Save clips  (off = watch only, delete afterwards)": "Clips speichern  (aus = nur ansehen, danach loeschen)",
    "Size": "Groesse", "Frames/s": "Bilder/s", "Quality": "Qualität", "Subtitles": "Untertitel", "Player name": "Spielername",
    "Music": "Musik", "Voice": "Stimme", "Effects": "Effekte", "Language (after restart)": "Sprache (nach Neustart)",
    "Start": "Starten", "Cancel": "Abbrechen", "Watch": "Ansehen",
    "Skin package (programs\\skin) missing - plain interface": "Skin-Paket (programs\\skin) fehlt - schlichte Oberflaeche",
    "Choose folder": "Ordner waehlen",
    "%d scenes": "%d Szenen",
    "Source folder is not a resource folder with adv\\scenario": "Quellpfad zeigt auf keinen resource-Ordner mit adv\\scenario",
    "Enter the source folder and select at least one scene": "Quellpfad eintragen und mindestens eine Szene waehlen",
    "Please set an output folder to save clips": "Zum Speichern bitte einen Ausgabeordner angeben",
    "%s: preparing ...": "%s: wird vorbereitet ...",
    "%s: cannot play (code %s) - see log": "%s: kein Abspielen (Code %s) - Meldung im Protokoll",
    "Real-time player not available (%s) - start Start_Watch_Render.bat with PySide6-Addons": "Echtzeit-Player nicht verfuegbar (%s) - Start_Watch_Render.bat mit PySide6-Addons starten",
    "Player not available (%s) - start Start_Watch_Render.bat with PySide6-Addons": "Player nicht verfuegbar (%s) - Start_Watch_Render.bat mit PySide6-Addons starten",
    "%s: real time": "%s: Echtzeit",
    "%s (LIVE - still rendering)": "%s (LIVE - wird noch gerechnet)",
    "%s: live playback": "%s: Live-Wiedergabe",
    "%s done": "%s fertig",
    "Saved: %s": "Gespeichert: %s",
    "%s: no clip (code %s) - see log": "%s: kein Clip (Code %s) - Meldung im Protokoll",
    "%s is not saved (check 'Save clips' + Start)": "%s ist nicht gespeichert (Haken 'Clips speichern' + Starten)",
    "== %s: preparing real-time playback ==": "== %s: Echtzeit vorbereiten ==",
    "%s: choice menu - preparing %d variants": "%s: Auswahlmenue - %d Varianten werden vorbereitet",
    "file next to the video (.ass)": "Datei daneben (.ass)", "burn into the picture": "ins Bild einbrennen", "embed into the video": "ins Video einbetten",
    "file next to the video (.srt)": "Datei daneben (.srt)", "none": "keine",
    # real-time player
    "Character Story": "Charakter-Story", "Main Story": "Hauptstory", "Sub Story": "Nebenstory", "Event": "Event", "Other": "Sonstige",
    "Auto play  (after the selected scene, continue with the next scenes of this tab)": "Automatisch weiter  (nach der gewaehlten Szene die naechsten Szenen dieses Tabs)",
    "%s (real time)": "%s (Echtzeit)", "Preparing scene ...": "Szene wird vorbereitet ...", "Pause": "Pause", "Play": "Abspielen",
    "Fullscreen": "Vollbild", "Window": "Fenster", "Text box": "Textbox", "Opacity of the text box": "Deckkraft der Textbox", "Choice ...": "Auswahl ...", "No picture: ": "Kein Bild: ",
    "Real time - engine %.1f ms per frame": "Echtzeit - Engine %.1f ms je Bild", "Frame at %.2f s: %s: %s": "Bild bei %.2f s: %s: %s",
    "Off": "Aus", "While watching": "Beim Ansehen", "Only save": "Nur Datei", "== %s: saving video ==": "== %s: Video wird gespeichert ==", "Saving %s: %d %%": "%s wird gespeichert: %d %%",
    "Picture size": "Bildgröße",
    "Your name": "Dein Name",
    "Auto play (next video)": "Automatisch weiter",
    "Language": "Sprache", "Import folder": "Spielordner", "your game data; it is only read": "deine Spieldaten; sie werden nur gelesen", "what the characters call you, from the next scene on": "so nennen dich die Figuren, ab der nächsten Szene", "Auto fits it to your computer; smaller is easier for weak ones": "Auto passt sie an deinen Computer an; kleiner hilft schwachen", "the next episode starts by itself": "die nächste Folge startet ohne Klick", "nothing, while you watch, or only saving without playing": "gar nicht, neben dem Ansehen, oder nur die Datei ohne Abspielen", "Watching": "Nebenbei", "larger files look better; lossless is very large": "größere Dateien sehen besser aus; verlustfrei ist sehr groß", "small": "klein", "medium": "mittel", "large": "groß", "lossless": "exakt", "saved videos go there": "dort landen gespeicherte Videos", "Open folder": "Ordner öffnen", "General": "Allgemein", "Playback": "Wiedergabe", "Saving": "Speichern", "Export folder": "Export-Ordner", "Save video": "Video speichern", "Browse": "Wählen", "Options": "Optionen", "of the buttons and menus, after a restart": "der Knöpfe und Menüs, nach einem Neustart",
    "%d waiting": "%d warten", "click to stop": "Klick zum Abbrechen", "Already being saved": "Wird schon gespeichert", "Videos saved: %d": "Gespeicherte Videos: %d",
    "%d not possible, see log": "%d nicht moeglich, siehe Protokoll", "%s: saving stopped": "%s: Speichern abgebrochen",
}
TABLES = {"de": DE}


def set_lang(l):
    global _lang
    _lang = l if l in dict(LANGS) else "en"


def lang():
    return _lang


OWN = {}      # English text of the program -> text of a translator (LegeClo Translate, "Menu texts"); only for English, set at the start


def set_own(d): OWN.clear(); OWN.update(d)


def T(s):
    if _lang == "en" and s in OWN: return OWN[s]
    """English source text -> selected language (falls back to English)."""
    if _lang == "en": return s
    return TABLES.get(_lang, {}).get(s, s)
