#!/usr/bin/env python3
"""
Rundlauf: arbeitet die Quellen NACHEINANDER ab (nie gleichzeitig) und wiederholt das alle N Minuten:
  1. Import-Ordner (extra_source)        - ergaenzen, einsortieren, exportieren; danach ist der Import wieder aus
  2. Kabel (USB-Handy)                   - alles holen, einsortieren, exportieren; danach wird das Geraet nicht mehr angefasst
  3. IP (adb_serial mit ':', z. B. BlueStacks 127.0.0.1:6610) - verbinden, alles holen/einsortieren/exportieren, danach trennen
  4. Umwandeln: was im Spielordner liegt, aber noch nicht nach Export umgewandelt ist, wird nachgeholt (Studio muss es dann nicht erst beim Produzieren holen).
Jeder Schritt ist erst zu Ende, wenn NICHTS mehr offen ist (Import: wiederholt bis "Nichts zu ergaenzen"; Sync: Einmal-Durchlauf bis alles geholt, einsortiert und exportiert ist).
Erst wenn alle drei Quellen durch sind, endet der Rundlauf und das Studio prueft die Bibliothek auf neue Dateien (waehrenddessen steht cycle_busy.flag: keine Bibliothekspruefung, keine Produktion).
Nur Quellen, die vorhanden und erreichbar sind, werden bearbeitet; die anderen werden uebersprungen. ADB ueber das Internet wird NICHT abgefragt.
Beenden: Datei cycle_stop.flag (vom Studio geschrieben) oder Strg+C. Sofort loslegen: Datei cycle_now.flag.
"""
__version__ = "6.3.0"      # Programmversion, bei JEDER Änderung erhöhen (siehe Aenderungen.txt)
import subprocess, sys, time
from datetime import datetime
from pathlib import Path

import studio_core as core
import live_sync as LS

HERE = core.HERE
STOP = HERE / "cycle_stop.flag"
NOW = HERE / "cycle_now.flag"
BUSY = HERE / "sync_busy.flag"
CYC = HERE / "cycle_busy.flag"      # steht, solange ein Rundlauf arbeitet (Studio: keine Bibliothekspruefung/Produktion)
MAX_PASSES = 4                      # Import: hoechstens so oft wiederholen, bis nichts mehr zu ergaenzen ist
MAX_MIN = 240                      # ein einzelner Schritt wird nach 4 Stunden abgebrochen (haengt?)


def log(s):
    print(f"[{datetime.now():%H:%M:%S}] {s}", flush=True)


def stopping():
    return STOP.exists()


def kill_tree(proc):
    try:
        if sys.platform.startswith("win"):
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=30)
        else:
            proc.terminate()
    except Exception:  # noqa: BLE001
        try:
            proc.terminate()
        except Exception:  # noqa: BLE001
            pass


def touch_cycle():
    try:
        CYC.write_text(str(time.time()), encoding="utf-8")
    except OSError:
        pass


def run_step(name, cmd, done_text=None, max_min=MAX_MIN):
    """Kommando laufen lassen, Ausgabe durchreichen. Rueckgabe: (Ende ohne Fehlercode, done_text kam in der Ausgabe vor).
    Bricht bei Stop-Datei / Zeitlimit ab."""
    log(f"--- {name}: start")
    seen = {"done": False}
    p = subprocess.Popen(cmd, cwd=str(HERE), env=core.proc_env(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    import threading

    def pump():
        for line in p.stdout:
            print(line.rstrip(), flush=True)
            if done_text and done_text in line:
                seen["done"] = True
    t = threading.Thread(target=pump, daemon=True)
    t.start()
    t0 = time.time()
    while p.poll() is None:
        if stopping():
            log(f"--- {name}: wird abgebrochen (Stop)")
            kill_tree(p)
            break
        if time.time() - t0 > max_min * 60:
            log(f"--- {name}: nach {max_min} Minuten abgebrochen (haengt?)")
            kill_tree(p)
            break
        touch_cycle()
        time.sleep(0.5)
    p.wait()
    t.join(timeout=5)
    try:
        BUSY.unlink()                  # Sperre immer freigeben, auch nach Abbruch
    except OSError:
        pass
    ok = p.returncode == 0 and not stopping()
    log(f"--- {name}: " + ("fertig" if ok else f"beendet (Code {p.returncode})"))
    return ok, seen["done"]


def adb(*args, serial=None, timeout=30):
    cmd = [core.find_adb()] + (["-s", serial] if serial else []) + list(args)
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(cmd, 1, "", str(e))


def devices():
    r = adb("devices")
    return [l.split()[0] for l in r.stdout.splitlines()[1:] if l.strip().endswith("device")]


def readable(serial):
    r = adb("shell", "ls", LS.PHONE_DIR, serial=serial, timeout=60)
    return r.returncode == 0 and bool(r.stdout.strip())


def usb_serials(cfg):
    """Kabel-Geraete: Seriennummer ohne ':' und kein Emulator. Steht in adb_serial eine solche Nummer, gilt nur diese."""
    want = (cfg.get("adb_serial") or "").strip()
    devs = [d for d in devices() if ":" not in d and not d.startswith("emulator-")]
    if want and ":" not in want:
        return [d for d in devs if d == want]
    return devs


def ip_serial(cfg):
    s = (cfg.get("adb_serial") or "").strip()
    return s if ":" in s else ""


def sync_cmd(cfg, serial):
    return core.cmd_sync(dict(cfg, adb_serial=serial)) + ["--once", "--interval", "3"]


def sync_step(name, cmd):
    ok, done = run_step(name, cmd, "nichts mehr offen")
    if ok and done:
        log(f"{name}: abgeschlossen - alles geholt, einsortiert und exportiert")
    elif not stopping():
        log(f"{name}: NICHT vollstaendig abgeschlossen (Fehler/Abbruch) - beim naechsten Rundlauf erneut")
    return ok and done


CONVERT_MAX_MIN = 720              # Umwandeln des Altbestands kann lange dauern
state = {"convert_needed": True}   # beim ersten Rundlauf nach dem Start den Altbestand nachholen; spaeter nur, wenn ein Schritt nicht sauber fertig wurde


def one_cycle(cfg):
    ok_all = _sources(cfg)
    if stopping():
        return
    # 3b. JP-Ordner: was in resource FEHLT und es im JP-Ordner gibt (JP-Regel: Bilder/Videos/Stimmen/Ablauf), von dort auffuellen (schnell: nur Fehlendes, keine MD5-Pruefung).
    # Danach muss das Neue nach Export umgewandelt werden.
    ok_jp, neu_jp = run_step("JP-Ordner: Fehlendes auffuellen", [sys.executable, "-u", str(core.APP / "resource_abgleich.py"), "--anwenden", "--nur-fehlende"], "Anwenden:")
    if neu_jp:
        state["convert_needed"] = True
    if stopping():
        return
    # 4. Umwandeln: alles, was im Spielordner liegt, aber noch nicht nach Export umgewandelt ist (fertige Dateien werden uebersprungen).
    # Frisch geholte Dateien wandelt jeder Schritt selbst sofort um; das hier holt den Altbestand und Fehlschlaege nach. Ein Durchlauf ueber
    # den ganzen Spielordner ist aufwendig - darum nur beim ersten Rundlauf und nach einem Rundlauf mit unvollstaendigem Schritt.
    if state["convert_needed"] or not ok_all:
        ok, _ = run_step("Fehlendes umwandeln (Spielordner -> Export)", core.cmd_convert_all(cfg), max_min=CONVERT_MAX_MIN)
        state["convert_needed"] = not ok
        if ok:
            log("Umwandeln: abgeschlossen - alles aus dem Spielordner ist umgewandelt")
        print("@@CYCLE recheck", flush=True)               # Studio: Bibliothek danach neu pruefen (Status 'Anfang noch nicht ausgepackt' etc. aktualisieren)
    else:
        log("Umwandeln: nichts nachzuholen (alle Schritte sauber fertig)")


def _sources(cfg):
    """Import-Ordner, Kabel, IP nacheinander. True = alle erreichbaren Quellen sauber abgeschlossen."""
    ok_all = True
    # 1. Import-Ordner
    src = (cfg.get("extra_source") or "").strip()
    if src and Path(src).is_dir():
        # Der Import ist wiederholbar (ergaenzt nur Fehlendes). Erst wenn ein Durchlauf "Nichts zu ergaenzen." meldet, ist wirklich alles
        # kopiert, einsortiert und exportiert - sonst noch einmal (hoechstens MAX_PASSES).
        for n in range(1, MAX_PASSES + 1):
            ok, done = run_step(f"Import-Ordner (Durchgang {n})", core.cmd_import(cfg), "Nichts zu ergaenzen")
            if stopping():
                return False
            if done:
                log("Import-Ordner: abgeschlossen - nichts mehr zu ergaenzen")
                break
            if not ok:
                log("Import-Ordner: Durchgang mit Fehler beendet - wird wiederholt" if n < MAX_PASSES else "Import-Ordner: Fehler")
        else:
            ok_all = False
            log(f"Import-Ordner: nach {MAX_PASSES} Durchgaengen noch nicht alles ergaenzt (uebersprungene Dateien?) - weiter mit den Handys, beim naechsten Rundlauf erneut")
    elif src:
        log(f"Import-Ordner nicht erreichbar, uebersprungen: {src}")
    if stopping():
        return False
    # 2. Kabel
    if core.find_adb():
        usb = usb_serials(cfg)
        for ser in usb:
            if stopping():
                return False
            if readable(ser):
                ok_all = sync_step(f"Kabel {ser}", sync_cmd(cfg, ser)) and ok_all
            else:
                log(f"Kabel {ser}: Spiel-Ordner nicht lesbar (Handy gesperrt? Spiel nie gestartet?), uebersprungen")
        if not usb:
            log("Kabel: kein Handy per USB erreichbar, uebersprungen")
        if stopping():
            return False
        # 3. IP (BlueStacks / Netzwerk-ADB mit festem Eintrag)
        ip = ip_serial(cfg)
        if ip:
            adb("connect", ip, timeout=20)
            if ip in devices() and readable(ip):
                try:
                    ok_all = sync_step(f"IP {ip}", sync_cmd(cfg, ip)) and ok_all
                finally:
                    adb("disconnect", ip, timeout=20)
                    log(f"IP {ip}: getrennt")
            else:
                log(f"IP {ip}: nicht erreichbar, uebersprungen")
                adb("disconnect", ip, timeout=20)
        else:
            log("IP: kein Eintrag mit Port in den Einstellungen (adb_serial), uebersprungen")
    else:
        log("adb nicht gefunden - Kabel und IP uebersprungen")
    return ok_all


def main():
    try:
        STOP.unlink()
    except OSError:
        pass
    log(f"Rundlauf gestartet (Import -> Kabel -> IP, jeweils nacheinander) - Version {__version__}")
    try:
        while not stopping():
            cfg = core.load_config()
            mins = max(1, int(cfg.get("cycle_minutes") or 5))
            t0 = time.time()
            touch_cycle()
            print("@@CYCLE start", flush=True)
            try:
                one_cycle(cfg)
            finally:
                try:
                    CYC.unlink()                              # Rundlauf-Sperre weg: das Studio darf jetzt die Bibliothek pruefen und produzieren
                except OSError:
                    pass
                print("@@CYCLE done", flush=True)
            if stopping():
                break
            log(f"Rundlauf fertig - alle Quellen geprueft ({time.time() - t0:.0f} s) - naechster in {mins} Minuten")
            print("@@P 100 Pause bis zum naechsten Rundlauf", flush=True)
            end = time.time() + mins * 60
            while time.time() < end and not stopping():
                if NOW.exists():
                    try:
                        NOW.unlink()
                    except OSError:
                        pass
                    log("Rundlauf sofort angefordert")
                    break
                time.sleep(1)
    except KeyboardInterrupt:
        pass
    log("Rundlauf beendet.")
    for f in (CYC, STOP):
        try:
            f.unlink()
        except OSError:
            pass
    try:
        STOP.unlink()
    except OSError:
        pass


if __name__ == "__main__":
    main()
