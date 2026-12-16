"""Raeumt den Studio-Ordner auf: verschiebt ueberholte/doppelte Programme nach programme\\old\\ (mit Praefix old_).
Loescht NIE etwas. Laeuft bei jedem Start, ist wiederholbar (idempotent). Nur Standardbibliothek (Python 3.8+)."""
__version__ = "6.1.0"      # Programmversion, bei JEDER Änderung erhöhen (siehe Aenderungen.txt)
import shutil
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parent          # ...\LegeClo-Studio\programme
HERE = APP.parent                              # ...\LegeClo-Studio
OLD = APP / "old"

# Funktionen sind ins Studio integriert bzw. ersetzt -> nicht mehr gebraucht
SUPERSEDED = [
    "studio.py", "Start_Studio_tk.bat",
    "Sync_Cues.py", "Sync_Cues.bat", "Sync_Nachholen.py", "Sync_Nachholen.bat",
    "Sync_Umwandeln.py", "Sync_Umwandeln.bat", "Sync_Diagnose.py", "Sync_Diagnose.bat", "Sync_Diagnose.txt",
    "Szenen_Voll_Alle.py", "Szenen_Voll_Alle.bat", "Skript_Pruefung.py", "Skript_Pruefung.bat",
]
# Programme, die jetzt in programme\ liegen: alte Kopien im Hauptordner sind doppelt
MOVED = ["acbcues.py", "climax_videos.py", "game_extract.py", "i18n.py", "import_source.py", "live_sync.py",
         "logtr.py", "scene_audio.py", "story_bot.py", "studio_core.py", "studio_qt.py", "Jeanne.ico", "version.py"]


def move_old(src, log):
    OLD.mkdir(exist_ok=True)
    dst = OLD / ("old_" + src.name)
    if dst.exists():
        dst = OLD / ("old_%s_%s%s" % (src.stem, time.strftime("%Y%m%d-%H%M%S"), src.suffix))
    shutil.move(str(src), str(dst))
    log.append("%s -> programme\\old\\%s" % (src.name, dst.name))

# Ordnung im Hauptordner: Berichte -> Berichte\, Daten des Studios -> Daten\, Hilfs-Bats -> Werkzeuge\ (alte Bats nach programme\old)
BERICHTE = ["Adv_Export_Vergleich.txt", "Adv_Nachbessern_Bericht.txt", "Adv_Text_Englisch_Bericht.txt", "Adv_Text_Export_Bericht.txt",
            "Adv_Umwandlung_Bericht.txt", "Adv_Vergleich.txt", "Aufraeumen.txt", "Duplikate_Bericht.txt", "Fehlende_Englische_Texte.txt",
            "Global_Quellen.csv", "Global_Quellen_Bericht.txt", "Handy_Text_Bericht.txt", "import_pruefung.txt", "import_unzugeordnet.txt",
            "sync_unzugeordnet.txt", "Orange_Liste.txt", "produktion_fehler.txt", "Pruefbericht.txt", "Resource_Unbekannt.txt", "Skel_Scale.txt",
            "Sperren.txt", "Verschiebe_Protokoll.txt", "Vollstaendig.txt", "Vergleich_Global_Japan_Fehlende_EN.csv", "Szenen_Vergleich.txt",
            "unfinished.txt"]
DATEN = ["studio_state.json", "szenen_namen.txt", "bot_aliases.json", "bot_chars.json", "bot_log.txt", "bot_targets.txt", "bot_targets_voll.txt",
         "Handy_Text", "templates", "debug", "voiceclone_test"]
HILFS_BATS = ["Adv_Export_Pruefen.bat", "Adv_Nachbessern.bat", "Adv_Neu_Aus_Import.bat", "Adv_Text_Englisch_Zaehlen.bat", "Adv_Text_Englisch_Zurueck.bat",
              "Adv_Text_Export.bat", "Adv_Text_Export_Zaehlen.bat", "Adv_Vergleichen.bat", "Duplikate_Aufraeumen.bat", "Effekte_Pruefen.bat",
              "Global_Quellen.bat", "Handy_Text_Pruefen.bat", "Import_Pruefen.bat", "Orange_Liste.bat", "Pruefbericht.bat", "Ruckel_Pruefen.bat",
              "Skel_Scale.bat", "Sperren_Pruefen.bat", "Spine_Test_Kopieren_3.bat", "Szenen_Vergleich.bat", "Video_Kuerzen.bat",
              "Vollstaendigkeit_Pruefen.bat"]


def ordnen(log):
    """Verschiebt nur, wenn das Ziel noch nicht existiert (nichts wird ueberschrieben oder geloescht); Fehler (Datei in Benutzung) -> bleibt liegen, wird beim naechsten Start erneut versucht."""
    for ordner, namen in (("Berichte", BERICHTE), ("Daten", DATEN)):
        for n in namen:
            src = HERE / n
            if not src.exists():
                continue
            dst_dir = HERE / ordner
            dst = dst_dir / n
            if dst.exists():
                print("Hinweis: %s liegt im Hauptordner und in %s\\ - nichts verschoben, bitte von Hand pruefen" % (n, ordner))
                continue
            try:
                dst_dir.mkdir(exist_ok=True)
                shutil.move(str(src), str(dst))
                log.append("%s -> %s\\%s" % (n, ordner, n))
            except OSError as e:
                log.append("%s NICHT verschoben (%s) - bleibt liegen, naechster Start versucht es erneut" % (n, e))
    for n in HILFS_BATS:
        src = HERE / n
        if src.is_file() and (HERE / "Werkzeuge" / n).is_file():
            move_old(src, log)


def main():
    log = []
    ordnen(log)
    for n in SUPERSEDED:
        p = HERE / n
        if p.is_file():
            move_old(p, log)
    for n in MOVED:
        p = HERE / n
        if p.is_file() and (APP / n).is_file():
            move_old(p, log)
    # verwaiste __pycache__ im Hauptordner ist harmlos, bleibt unangetastet
    if log:
        (HERE / "Berichte").mkdir(exist_ok=True)
        with open(HERE / "Berichte" / "Aufraeumen.txt", "a", encoding="utf-8") as f:
            f.write("== %s ==\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
            f.write("\n".join(log) + "\n")
        print("Aufgeraeumt: %d Datei(en) verschoben (siehe Berichte\\Aufraeumen.txt)" % len(log))
    return 0


if __name__ == "__main__":
    sys.exit(main())
