#!/usr/bin/env python3
"""
StoryBot - klickt im Story-Bereich von Legend Clover X automatisch durch alle Charakter-Szenen,
damit das Spiel die Videos/Standbilder auf das Handy laedt.

Ablauf je Charakter:  SECRET1 -> "From Reward Scene" -> Ladebildschirm abwarten ->
                      SKIP -> Ladebildschirm abwarten -> zurueck zur Episoden-Ansicht
                      -> SECRET2 genauso -> Pfeil rechts zum naechsten Charakter.
Stopp, sobald wieder der erste Charakter erreicht ist.

Steuerung per ADB (USB-Debugging). Kein Root, nichts auf dem Handy zu installieren.

Beispiele:
  python story_bot.py --watch              # nur anzeigen, was erkannt wird (klickt nichts)
  python story_bot.py --limit 1            # Test: nur 1 Charakter
  python story_bot.py --mode main          # alle Main-Charaktere (Start: Episoden- oder Listenansicht)
  python story_bot.py --mode both          # Main, danach Support (Start in der Charakter-Liste)
"""
__version__ = "6.2.15-test"      # Programmversion, bei JEDER Änderung erhöhen (siehe Aenderungen.txt)
import sys as _s0, pathlib as _p0
_s0.path.insert(0, str(_p0.Path(__file__).resolve().parent))
import utf8fix  # noqa
import argparse
import shutil
import struct
import subprocess
import sys
import time as _rt                      # echte Uhr (Protokoll bot_chars.json)
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); import paths      # 17.12.: Tools/GameData of the install folder

import cv2
import numpy as np

APP = Path(__file__).resolve().parent        # Ordner "programme" (hier liegen die Programme)
HERE = APP.parent                                 # Studio-Ordner (Einstellungen, Merker, Logs, Vorlagen, tools)
DAT = HERE / "Daten"; DAT.mkdir(exist_ok=True)          # Daten des Studios (Merker, Bot-Listen, Handy-Kopie)
def _d(n):
    """Daten\\<n>; liegt sie nur noch am alten Platz (Hauptordner), wird die benutzt (bis aufraeumen.py sie verschoben hat)."""
    return HERE / n if (not (DAT / n).exists() and (HERE / n).exists()) else DAT / n
TPL_DIR = _d("templates")
DEBUG_DIR = _d("debug")
LOG_FILE = _d("bot_log.txt")
BASE_W, BASE_H = 2424, 1080          # Aufloesung, in der die Vorlagen aufgenommen wurden (Pixel 9a)

# feste Positionen (in Basis-Aufloesung)
POS = {
    "tab_main": (1675, 178), "tab_support": (1838, 178), "first_card": (1690, 370),
    "charstory_btn": (957, 883), "back": (242, 40), "arrow_right": (1159, 524),
    "row_x": (1800, 0), "reward_btn": (1369, 722), "start_btn": (1054, 722), "skip": (2296, 45), "center": (1200, 540),
}
# Verankerung der festen Positionen bei anderen Bildschirmformaten (wie in der Handy-App): L = linker Rand, R = rechter Rand, M = Mitte.
# Intern rechnet der Bot in "Basispunkten" = Bildpixel / Massstab k (k = UI-Hoehe / 1080); Zeichnung wird senkrecht mittig ausgerichtet.
ANCHOR = {"tab_main": "R", "tab_support": "R", "first_card": "R", "charstory_btn": "L", "back": "L", "arrow_right": "L",
          "row_x": "R", "reward_btn": "M", "start_btn": "M", "skip": "R", "center": "M"}
# Episoden-Ansicht (Basis-Aufloesung 2424x1080), gemessen am Referenzbild: SECRET1-Mitte y=402, SECRET2-Mitte y=510 -> Zeilenabstand 108;
# rosa Zeile: Anteil rosa Pixel im Band (x 1500-2150, +-10 px) 0.23-0.27 (Text/Symbole nehmen den Rest), ohne Zeile <= 0.01 -> Schwelle 0.10
ROW_PITCH = 108
PINK_MIN = 0.10
THR = {"loading_text": 0.70, "scene_skip": 0.50, "dialog_reward": 0.72, "episode_secret1": 0.70,
       "episode_secret2": 0.70, "episode_episode": 0.70, "episode_tab": 0.70, "list_charstory_btn": 0.72, "episode_arrow_right": 0.42}


PID_FILE = HERE / "bot.pid"
STOP_FLAG = HERE / "bot_stop.flag"          # Datei anlegen = Bot beendet sich sauber (auch wenn das Studio ihn nicht mehr kennt)

PAUSE_FLAG = HERE / "bot_pause.flag"        # Datei vorhanden = Bot wartet (Pause-Knopf im Studio); loeschen = er macht genau dort weiter


class _Clock:
    """Uhr des Bots: sleep() prueft die Pause-Datei; time() laeuft waehrend der Pause nicht weiter, damit Wartezeiten
    (z. B. 120 s Szene ansehen) nach dem Weiter-Druck dort fortgesetzt werden, wo sie standen."""

    def __init__(self):
        self.paused_total = 0.0

    def time(self):
        return _rt.time() - self.paused_total

    def sleep(self, s):
        _rt.sleep(s)
        self.check()

    def check(self):
        if not PAUSE_FLAG.exists():
            return
        t0 = _rt.time()
        print(f"[{datetime.now():%H:%M:%S}] Pausiert - 'Weiter' im Studio druecken.", flush=True)
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(f"[{datetime.now():%H:%M:%S}] Pausiert\n")
        except OSError:
            pass
        while PAUSE_FLAG.exists() and not STOP_FLAG.exists():
            _rt.sleep(0.5)
        self.paused_total += _rt.time() - t0
        print(f"[{datetime.now():%H:%M:%S}] Weiter nach {_rt.time() - t0:.0f} s Pause.", flush=True)
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(f"[{datetime.now():%H:%M:%S}] Weiter nach {_rt.time() - t0:.0f} s Pause\n")
        except OSError:
            pass

    def __getattr__(self, n):
        return getattr(_rt, n)


time = _Clock()


def pid_alive(pid):
    if sys.platform != "win32":
        try:
            import os
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    import ctypes
    h = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))      # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    code = ctypes.c_ulong()
    ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
    ctypes.windll.kernel32.CloseHandle(h)
    return code.value == 259


def single_instance():
    """Nur ein Bot gleichzeitig: einen noch laufenden alten Bot-Prozess beenden, dann eigene PID eintragen."""
    import atexit
    import os
    try:
        old = int(PID_FILE.read_text().strip())
        if old != os.getpid() and pid_alive(old):
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/PID", str(old), "/T", "/F"], capture_output=True)
            else:
                os.kill(old, 15)
            time.sleep(1)
    except (OSError, ValueError):
        pass
    try:
        STOP_FLAG.unlink()
    except OSError:
        pass
    PID_FILE.write_text(str(os.getpid()))

    def _rm():
        try:
            if PID_FILE.read_text().strip() == str(os.getpid()):
                PID_FILE.unlink()
        except OSError:
            pass
    atexit.register(_rm)


def log(msg):
    if STOP_FLAG.exists():
        try:
            STOP_FLAG.unlink()
        except OSError:
            pass
        print("Stopp-Datei gefunden - Bot beendet sich.", flush=True)
        sys.exit(0)
    line = f"[{datetime.now():%H:%M:%S}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


# ------------------------------------------------------------------ ADB
def find_adb():
    p = shutil.which("adb")
    if p:
        return p
    local = paths.TOOLS / "adb" / "platform-tools" / "adb.exe"      # 17.12.: Tools of the install folder
    if local.exists():
        return str(local)
    log("adb nicht gefunden - lade Google platform-tools (einmalig) ...")
    (paths.TOOLS / "adb").mkdir(parents=True, exist_ok=True)
    z = paths.TOOLS / "adb" / "pt.zip"
    urllib.request.urlretrieve("https://dl.google.com/android/repository/platform-tools-latest-windows.zip", z)
    with zipfile.ZipFile(z) as zf:
        zf.extractall(paths.TOOLS / "adb")
    z.unlink(missing_ok=True)
    return str(local)


def decode_raw(b):
    """Rohes screencap (Header 12/16 Byte + RGBA8888) -> BGR-Bild oder None."""
    if len(b) < 16:
        return None
    w, h, fmt = struct.unpack("<III", b[:12])
    if not (100 < w < 10000 and 100 < h < 10000) or fmt != 1:
        return None
    head = len(b) - w * h * 4
    if head not in (12, 16, 20):
        return None
    arr = np.frombuffer(b, np.uint8, count=w * h * 4, offset=head).reshape(h, w, 4)
    return cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR)


class Phone:
    def __init__(self, serial=None):
        self.raw_ok = None
        if serial and ":" in serial:                      # Emulator (BlueStacks): erst verbinden
            subprocess.run([find_adb(), "connect", serial], capture_output=True)
        self.adb = [find_adb()] + (["-s", serial] if serial else [])
        out = subprocess.run(self.adb + ["devices"], capture_output=True, text=True).stdout
        devs = [l for l in out.splitlines()[1:] if l.strip().endswith("device")]
        if not devs:
            sys.exit("Kein Handy gefunden. USB-Debugging einschalten, Kabel verbinden, am Handy 'Zulassen' tippen.\n"
                     + out)
        if len(devs) > 1 and not serial:
            sys.exit("Mehrere Geraete gefunden - mit --serial <Nr> eines waehlen:\n" + out)
        img = None
        for versuch in range(1, 5):                       # kurz nach dem Start/Neuverbinden liefert adb manchmal noch nichts
            try:
                img = self.shot()
                break
            except RuntimeError as e:
                log(f"  Versuch {versuch}/4: {e}")
                if versuch == 4:
                    sys.exit("Kein Screenshot vom Geraet - Bot beendet. Bitte pruefen: Bildschirm an/entsperrt? Emulator fertig gestartet? Ggf. 'adb kill-server' und neu starten.")
                if serial and ":" in serial:
                    subprocess.run([find_adb(), "connect", serial], capture_output=True)
                self.raw_ok = None
                time.sleep(3)
        self.h, self.w = img.shape[:2]
        self.s = self.h / BASE_H                    # Massstab k = UI-Hoehe / 1080 (wird danach per Vorlagen genauer bestimmt, siehe calibrate_scale)
        log(f"Handy verbunden, Bildschirm {self.w}x{self.h}, Skalierung {self.s:.3f}")

    def set_scale(self, k):
        self.s = k

    def dx(self, anchor):
        """Verschiebung (in Basispunkten) fuer rechts (R) bzw. mittig (M) verankerte Positionen auf breiteren/schmaleren Bildschirmen."""
        e = self.w / self.s - BASE_W
        return e if anchor == "R" else (e / 2 if anchor == "M" else 0.0)

    def dy(self):
        return (self.h / self.s - BASE_H) / 2

    def pos(self, name):
        x, y = POS[name]
        return (x + self.dx(ANCHOR.get(name, "L")), y + self.dy())

    def shot(self):
        # schnell: Rohdaten ohne PNG-Kompression; Fallback auf PNG, falls das Format nicht passt
        if self.raw_ok is not False:
            b = subprocess.run(self.adb + ["exec-out", "screencap"], capture_output=True).stdout
            img = decode_raw(b)
            if img is not None:
                self.raw_ok = True
                return img
            if self.raw_ok is None:
                self.raw_ok = False
                log("Roh-Screenshot nicht nutzbar - verwende PNG (etwas langsamer)")
        r = subprocess.run(self.adb + ["exec-out", "screencap", "-p"], capture_output=True)
        img = None
        if r.stdout:                                       # leere Ausgabe: cv2.imdecode wirft sonst einen Assertion-Fehler statt None
            try:
                img = cv2.imdecode(np.frombuffer(r.stdout, np.uint8), cv2.IMREAD_COLOR)
            except cv2.error:
                img = None
        if img is None:
            err = (r.stderr or b"").decode("utf-8", "replace").strip()[:300]
            raise RuntimeError("Screenshot fehlgeschlagen (leere Ausgabe von adb" + (f": {err}" if err else "") + "). Gerät gesperrt/Bildschirm aus, Emulator noch nicht fertig gestartet oder adb-Verbindung hängt.")
        return img

    def tap(self, x, y):
        subprocess.run(self.adb + ["shell", "input", "tap", str(int(x * self.s)), str(int(y * self.s))])

    def tap_pos(self, name):
        self.tap(*self.pos(name))

    def sh(self, *args):
        return subprocess.run(self.adb + ["shell", *args], capture_output=True, text=True).stdout.strip()

    def collapse_shade(self):
        """Benachrichtigungsleiste einklappen, falls sie ueber dem Spiel liegt."""
        self.sh("cmd", "statusbar", "collapse")

    def quiet_on(self):
        """Waehrend des Laufs: Bildschirm anlassen (am USB) und Nicht stoeren, damit keine Meldungen ueber SKIP & Co. liegen."""
        self.prev_zen = self.sh("settings", "get", "global", "zen_mode")
        self.sh("svc", "power", "stayon", "usb")
        self.sh("cmd", "notification", "set_dnd", "priority")
        self.sh("input", "keyevent", "KEYCODE_WAKEUP")

    def quiet_off(self):
        self.sh("svc", "power", "stayon", "false")
        if getattr(self, "prev_zen", "0") in ("", "0", "null"):
            self.sh("cmd", "notification", "set_dnd", "off")


# ------------------------------------------------------------------ Massstab
def calibrate_scale(img, k0):
    """Massstab k (UI-Hoehe / 1080) per Vorlagenvergleich bestimmen: zuerst Hoehe/1080 und Breite/2424, bei Bedarf alle Massstaebe 0.40-2.3
    (Schritt 4 %, nahe k0 zuerst). -> (k, Score) oder (k0, 0.0), wenn keine Vorlage sicher (>= 0.70) trifft."""
    names = [n for n in ("episode_secret1", "episode_tab", "list_charstory_btn") if (TPL_DIR / f"{n}.png").exists()]
    raw = {n: cv2.cvtColor(cv2.imread(str(TPL_DIR / f"{n}.png")), cv2.COLOR_BGR2GRAY) for n in names}
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    H, W = g.shape[:2]
    k1 = W / BASE_W
    first = [k0] + ([k1] if abs(k1 - k0) > 0.02 else [])
    sweep = sorted((0.40 * 1.04 ** i for i in range(int(np.log(2.3 / 0.40) / np.log(1.04)) + 1)), key=lambda f: abs(np.log(f / k0)))

    def score(name, k):
        t = raw[name]
        th, tw = max(1, int(round(t.shape[0] * k))), max(1, int(round(t.shape[1] * k)))
        if th < 12 or th > H or tw > W:
            return -1.0
        tt = cv2.resize(t, (tw, th), interpolation=cv2.INTER_AREA)
        return float(cv2.minMaxLoc(cv2.matchTemplate(g, tt, cv2.TM_CCOEFF_NORMED))[1])

    best = (k0, -1.0)
    for name in names:
        bk, bs = k0, -1.0
        for i, k in enumerate(first + sweep):
            if i == len(first) and bs >= 0.70:                            # Hoehe/1080 bzw. Breite/2424 passen schon: kein Durchsuchen
                break
            sc = score(name, k)
            if sc > bs:
                bk, bs = k, sc
            if sc >= 0.92:
                break
        if bs >= 0.70:                                                    # fein nachstellen
            c = bk
            for d in (-0.03, -0.02, -0.01, 0.01, 0.02, 0.03):
                sc = score(name, c * (1 + d))
                if sc > bs:
                    bk, bs = c * (1 + d), sc
        if bs > best[1]:
            best = (bk, bs)
        if bs >= 0.85:
            break
    return (best[0], best[1]) if best[1] >= 0.70 else (k0, 0.0)


# ------------------------------------------------------------------ Erkennung
class Vision:
    def __init__(self, scale, w=None, h=None):
        self.w = w or int(round(BASE_W * scale))
        self.h = h or int(round(BASE_H * scale))
        self.t = {}
        self.x = {}                                # Zusatzvorlagen (x_*.png), nicht Teil der Zustandserkennung
        for p in TPL_DIR.glob("*.png"):
            g = cv2.cvtColor(cv2.imread(str(p)), cv2.COLOR_BGR2GRAY)
            if p.stem.startswith("x_"):
                self.x[p.stem] = g
                continue
            if abs(scale - 1) > 0.01:
                g = cv2.resize(g, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            self.t[p.stem] = g
        self.s = scale

    def dx(self, anchor="R"):
        e = self.w / self.s - BASE_W
        return e if anchor == "R" else (e / 2 if anchor == "M" else 0.0)

    def dy(self):
        return (self.h / self.s - BASE_H) / 2

    def find(self, gray, name):
        """(score, (cx, cy) in Basis-Aufloesung)"""
        t = self.t[name]
        res = cv2.matchTemplate(gray, t, cv2.TM_CCOEFF_NORMED)
        _, mx, _, loc = cv2.minMaxLoc(res)
        th, tw = t.shape
        return mx, ((loc[0] + tw / 2) / self.s, (loc[1] + th / 2) / self.s)

    ARROW_ROI = (900, 420, 1450, 640)           # Suchbereich des rechten goldenen Pfeils (Basis-Aufloesung), Episoden-Ansicht mit Liste rechts

    def find_arrow(self, gray):
        """Rechter goldener Pfeil NUR im Suchbereich (Vorlage) -> (Score, (cx, cy) in Basis-Aufloesung). Der Pfeil liegt vor wechselndem
        Hintergrund (Charakterbild), der Score schwankt (0.45-0.8); ausserhalb des Bereichs gab es Zufallstreffer."""
        t = self.t["episode_arrow_right"]
        ax0, ay0, ax1, ay1 = self.ARROW_ROI
        d = self.dy()
        x0, y0, x1, y1 = (max(0, int(v * self.s)) for v in (ax0 - 100, ay0 + d - 40, ax1 + 100, ay1 + d + 40))
        roi = gray[y0:y1, x0:x1]
        if roi.shape[0] < t.shape[0] or roi.shape[1] < t.shape[1]:
            return 0.0, (0.0, 0.0)
        _, mx, _, loc = cv2.minMaxLoc(cv2.matchTemplate(roi, t, cv2.TM_CCOEFF_NORMED))
        th, tw = t.shape
        return mx, ((x0 + loc[0] + tw / 2) / self.s, (y0 + loc[1] + th / 2) / self.s)

    def find_diamond_arrow(self, img, dbg=False):
        """Pfeil ueber seine FORM: weisser Chevron '>' mit 1-2 kleinen weissen Diamanten links davon (Bewegungsspur) und orangem Hof.
        Unabhaengig von Vorlage, Bildschirmformat und Position (Tablet-16:9 Basis-x ~930, Handy ~1165-1430). Der linke Pfeil faellt durch die Richtungspruefung heraus.
        -> (Score, (cx, cy) in Basis-Aufloesung); Treffer ab Score >= 0.5 (Diamant gefunden), sonst (0, (0, 0))."""
        h, w = img.shape[:2]; s = self.s
        y0,y1=int(h*0.30),int(h*0.72)           # Band um die Pfeilhoehe (Basis ~520 +-)
        x0,x1=int(w*0.20),int(w*0.80)
        roi=img[y0:y1,x0:x1]
        hsv=cv2.cvtColor(roi,cv2.COLOR_BGR2HSV)
        H,S,V=hsv[:,:,0],hsv[:,:,1],hsv[:,:,2]
        white=((S<=70)&(V>=228)).astype(np.uint8)
        glow=((H>=6)&(H<=24)&(S>=110)&(V>=225)).astype(np.uint8)
        n,lab,st,cen=cv2.connectedComponentsWithStats(white,connectivity=8)
        best = (0.0, (0.0, 0.0))
        for i in range(1,n):
            x,y,cw,ch,area=st[i]
            bw,bh=cw/s,ch/s
            if not (18<=bw<=62 and 40<=bh<=90): continue
            fill=area/float(cw*ch)
            if fill>0.55 or fill<0.12: continue
            m=(lab[y:y+ch,x:x+cw]==i)
            q=max(2,ch//4)
            def cx_(rows):
                ys,xs=np.nonzero(rows); return xs.mean() if len(xs) else None
            top,mid,bot=cx_(m[:q]),cx_(m[ch//2-q//2:ch//2+q//2+1]),cx_(m[ch-q:])
            if None in (top,mid,bot): continue
            if not (mid-top>=0.18*cw and mid-bot>=0.18*cw): continue   # Spitze rechts: oben/unten weiter links als die Mitte
            # Glow-Anteil im erweiterten Rahmen
            pad=int(14*s)
            gx0,gy0=max(0,x-pad),max(0,y-pad); gx1,gy1=min(glow.shape[1],x+cw+pad),min(glow.shape[0],y+ch+pad)
            gl=glow[gy0:gy1,gx0:gx1].mean()
            if gl<0.05: continue
            # Diamant links: kleine weisse Komponente, Mitte auf Hoehe, 8..80 Basis-px links
            cy=y+ch/2; dia=0
            for j in range(1,n):
                if j==i: continue
                xj,yj,wj,hj,aj=st[j]
                bwj,bhj=wj/s,hj/s
                if 7<=bwj<=34 and 7<=bhj<=34 and abs(bwj-bhj)<=0.45*max(bwj,bhj) and aj/float(wj*hj)>0.35:
                    gap=(x-(xj+wj))/s
                    if -4<=gap<=75 and abs((yj+hj/2)-cy)<=14*s: dia+=1
            sc=(0.5 if dia else 0.0)+min(gl,0.5)+(0.25 if dia>=2 else 0)
            if sc>best[0]:
                best = (float(sc), (float((x0 + x + cw * 0.55) / s), float((y0 + cy) / s)))
        return best

    GLOW_ROI = (780, 410, 1390, 640)            # Suchbereich fuer den leuchtenden Pfeil (Basis-Aufloesung)

    def find_arrow_glow(self, img):
        """Gelber Pfeil ueber seine FARBE: orangegelber Hof (HSV-Farbton 8-22, Saettigung >= 140, Helligkeit >= 235) mit weissem Kern.
        Unabhaengig von Vorlage und Hintergrund; die Waagerechte des Pfeils wandert je Charakter (Basis ca. 1165-1265), die Hoehe nicht.
        -> (Score 0..1, (cx, cy) in Basis-Aufloesung); Score 0 = nichts gefunden."""
        s = self.s
        gx0, gy0, gx1, gy1 = self.GLOW_ROI
        d = self.dy()
        x0, y0, x1, y1 = (max(0, int(v * s)) for v in (gx0, gy0 + d, gx1, gy1 + d))
        roi = img[y0:y1, x0:x1]
        if roi.shape[0] < 10 or roi.shape[1] < 10:
            return 0.0, (0.0, 0.0)
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        h, sat, val = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
        glow = ((h >= 8) & (h <= 22) & (sat >= 140) & (val >= 235)).astype(np.uint8)
        white = ((sat <= 60) & (val >= 235)).astype(np.uint8)
        bs = max(2, int(round(6 * s)))                                  # Hof auf Bloecke von ~6 Basis-Pixeln zusammenfassen
        bh, bw = (glow.shape[0] + bs - 1) // bs, (glow.shape[1] + bs - 1) // bs
        pad = np.zeros((bh * bs, bw * bs), np.uint8)
        pad[:glow.shape[0], :glow.shape[1]] = glow
        cnt = pad.reshape(bh, bs, bw, bs).sum(axis=(1, 3))
        cell = (cnt >= 2).astype(np.uint8)
        n, lab, st, _ = cv2.connectedComponentsWithStats(cell, connectivity=8)
        best = (0.0, (0.0, 0.0))
        for i in range(1, n):
            cx0, cy0, cw, ch = (int(v) for v in st[i, :4])
            wid, hei = cw * bs / s, ch * bs / s
            if wid < 45 or wid > 125 or hei < 50 or hei > 125:
                continue
            area = int(cnt[lab == i].sum())
            if area < 400 * s * s:
                continue
            wx0, wy0 = cx0 * bs, cy0 * bs
            wx1, wy1 = min(glow.shape[1], (cx0 + cw) * bs), min(glow.shape[0], (cy0 + ch) * bs)
            wc = int(white[wy0:wy1, wx0:wx1].sum())
            if wc < 120 * s * s:                                        # weisser Kern (Pfeilspitze) muss da sein
                continue
            score = min(1.0, wc / (400 * s * s)) * 0.5 + min(1.0, area / (1200 * s * s)) * 0.5
            if score > best[0]:
                best = (score, ((x0 + (wx0 + wx1) / 2.0) / s, (y0 + (wy0 + wy1) / 2.0) / s))
        return best

    def skip_score(self, gray):
        """SKIP-Button nur im Bereich oben rechts suchen. Der Button ist halbtransparent, der Wert schwankt je nach
        Szenenhintergrund (0.66-1.0); andere Bildschirme liegen bei <= 0.4 -> Schwelle 0.50."""
        h, w = gray.shape[:2]
        roi = gray[0:int(170 * self.s), max(w - int(580 * self.s), 0):]
        t = self.t["scene_skip"]
        if roi.shape[0] < t.shape[0] or roi.shape[1] < t.shape[1]:
            return 0.0
        return float(cv2.minMaxLoc(cv2.matchTemplate(roi, t, cv2.TM_CCOEFF_NORMED))[1])

    def find_multi(self, img, name, thr=0.62):
        """Zusatzvorlage ueber mehrere Massstaebe in der unteren Bildhaelfte suchen -> (cx, cy) in Basis-Aufloesung oder None."""
        t0 = self.x.get(name)
        if t0 is None:
            return None
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        h = g.shape[0]
        y0 = h // 2
        roi = g[y0:, :]
        best = (0.0, None)
        for f in (0.7, 0.8, 0.9, 1.0, 1.1, 1.25, 1.4):
            k = self.s * f
            t = cv2.resize(t0, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
            if roi.shape[0] < t.shape[0] or roi.shape[1] < t.shape[1]:
                continue
            _, mx, _, loc = cv2.minMaxLoc(cv2.matchTemplate(roi, t, cv2.TM_CCOEFF_NORMED))
            if mx > best[0]:
                th, tw = t.shape
                best = (mx, ((loc[0] + tw / 2) / self.s, (loc[1] + y0 + th / 2) / self.s))
        return best[1] if best[0] >= thr else None

    def find_ok_button(self, img):
        """Einzelner blauer OK-Button mittig in einem cremefarbenen Fenster (Belohnungsfenster 'Obtained reward').
        -> (cx, cy) in Bildpunkten oder None. Zwei-Knopf-Fenster (Abbrechen | OK) sind nicht mittig und werden nicht erkannt;
        Titelbildschirm (blaues GAME START ohne Fenster) scheitert an der cremefarbenen Umgebung links/rechts."""
        f = 0.5
        sm = cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
        hsv = cv2.cvtColor(sm, cv2.COLOR_BGR2HSV)
        sw, sh_ = sm.shape[1], sm.shape[0]
        m = cv2.inRange(hsv, (95, 100, 110), (125, 255, 255))
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        n, lab, st, cen = cv2.connectedComponentsWithStats(m, 8)
        cream = (hsv[..., 1] < 75) & (hsv[..., 2] > 165)
        best = None
        for i in range(1, n):
            x, y, bw, bh, area = st[i]
            if not 0.05 * sw <= bw <= 0.30 * sw:
                continue
            if not 2.0 <= bw / max(bh, 1) <= 5.0:
                continue
            if area < 0.55 * bw * bh:
                continue
            if abs(x + bw / 2 - sw / 2) > 0.03 * sw:
                continue
            if not 0.35 * sh_ < y + bh / 2 < 0.92 * sh_:
                continue
            roi = sm[y:y + bh, x:x + bw]
            if np.mean(roi.min(axis=2) > 175) < 0.01:           # weisser Text "OK"
                continue
            g = max(4, int(0.15 * bw))
            def frac(xa, xb, ya, yb):
                r = cream[max(ya, 0):yb, max(xa, 0):xb]
                return float(r.mean()) if r.size else 0.0
            links = frac(x - int(0.6 * bw), x - g, y, y + bh)
            rechts = frac(x + bw + g, x + bw + int(0.6 * bw), y, y + bh)
            oben = frac(x, x + bw, y - int(2.5 * bh), y - g)
            if min(links, rechts, oben) < 0.5:
                continue
            if best is None or area > best[0]:
                best = (area, ((x + bw / 2) / f, (y + bh / 2) / f))
        return best[1] if best else None

    def state(self, img):
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        sm = g[::8, ::8]
        if float(sm.std()) < 4:                    # einfarbig (schwarz ODER grau, z. B. Wert 51): Ladepause/Uebergang
            return "BLACK", {}
        if float(sm.mean()) < 45:                  # sehr dunkel: Ein-/Ausblendung der Szene
            if self.skip_score(g) > THR["scene_skip"]:
                return "SCENE", {}
            return "BLACK", {}
        sc = {n: self.find(g, n)[0] for n in self.t if n != "scene_skip"}
        sc["scene_skip"] = self.skip_score(g)
        if sc["loading_text"] > THR["loading_text"]:
            return "LOADING", sc
        gem = self.find_ok_button(img)
        if gem:                                    # Belohnungsfenster (z. B. Edelsteine): einzelner OK-Button in der Mitte
            self.gem_pos = (gem[0] / self.s, gem[1] / self.s)
            return "GEM", sc
        if sc["dialog_reward"] > THR["dialog_reward"]:
            return "DIALOG", sc
        if sc["scene_skip"] > THR["scene_skip"]:
            return "SCENE", sc
        if sc["episode_secret1"] > THR["episode_secret1"] or sc["episode_secret2"] > THR["episode_secret2"] \
                or sc["episode_tab"] > THR["episode_tab"]:
            return "EPISODE", sc
        if sc["list_charstory_btn"] > THR["list_charstory_btn"]:
            return "LIST", sc
        return "UNKNOWN", sc

    def signature(self, img):
        """kleines Graubild vom Charakterbereich (links) zum Wiedererkennen des Charakters"""
        h, w = img.shape[:2]
        reg = img[int(h * 0.14):int(h * 0.88), 0:int(w * 0.57)]
        return cv2.resize(cv2.cvtColor(reg, cv2.COLOR_BGR2GRAY), (96, 54), interpolation=cv2.INTER_AREA).astype(np.float32)

    def panel_sig(self, img):
        """Signatur vom RECHTEN Textfeld (Basis x 1400-2050 rechts verankert, y 230-920 mittig): ruhig, ohne Hintergrundanimation und
        ohne Figur/Pfeil -> wechselt nur, wenn wirklich ein anderer Charakter angezeigt wird (wie Handy-App 1.0.22)."""
        h, w = img.shape[:2]
        e = self.dx("R")
        d = self.dy()
        x0, x1 = max(0, int((1400 + e) * self.s)), min(w, int((2050 + e) * self.s))
        y0, y1 = max(0, int((230 + d) * self.s)), min(h, int((920 + d) * self.s))
        if x1 - x0 < 20 or y1 - y0 < 20:
            return self.signature(img)
        reg = img[y0:y1, x0:x1]
        return cv2.resize(cv2.cvtColor(reg, cv2.COLOR_BGR2GRAY), (130, 138), interpolation=cv2.INTER_AREA).astype(np.float32)

    @staticmethod
    def same(a, b, tol=9.0):
        return float(np.mean(np.abs(a - b))) < tol


# ------------------------------------------------------------------ Bot
class Bot:
    def __init__(self, phone, vis, watch=False):
        self.p, self.v, self.watch = phone, vis, watch
        self.unknown_saved = 0

    gem_n = 0                                      # Anzahl weggeklickter Belohnungsfenster
    gem_saved = 0

    def now(self):
        img = self.p.shot()
        st, sc = self.v.state(img)
        tries = 0
        while st == "GEM" and not self.watch and tries < 4:      # Belohnungsfenster mit OK schliessen, bevor etwas anderes passiert
            if self.gem_saved < 3:                               # die ersten Treffer zur Kontrolle speichern
                DEBUG_DIR.mkdir(exist_ok=True)
                cv2.imwrite(str(DEBUG_DIR / f"{datetime.now():%H%M%S}_gem.png"), img)
                self.gem_saved += 1
            self.p.tap(*self.v.gem_pos)
            self.gem_n += 1
            tries += 1
            log(f"  Belohnungsfenster erkannt - OK gedrueckt ({self.gem_n}. insgesamt)")
            time.sleep(0.8)
            img = self.p.shot()
            st, sc = self.v.state(img)
        return img, st, sc

    def clear_popups(self, wait=0.8):
        """Kurz abwarten, ob nach einer Szene noch ein Belohnungsfenster erscheint, und es schliessen."""
        t_end = time.time() + wait
        while time.time() < t_end:
            n0 = self.gem_n
            self.now()
            if self.gem_n != n0:
                t_end = time.time() + wait         # evtl. folgt ein weiteres Fenster

    def save_debug(self, img, tag):
        DEBUG_DIR.mkdir(exist_ok=True)
        self.unknown_saved += 1
        fn = DEBUG_DIR / f"{datetime.now():%H%M%S}_{tag}.png"
        cv2.imwrite(str(fn), img)
        log(f"  Unbekannter Bildschirm gespeichert: {fn.name}")

    def wait_state(self, wanted, timeout, poll=0.1, tag="wait"):
        t0 = time.time()
        last_unknown = 0
        last_collapse = 0
        while time.time() - t0 < timeout:
            img, st, _ = self.now()
            if st in wanted:
                return st, img
            if st == "UNKNOWN":
                if time.time() - last_collapse > 4:      # evtl. liegt die Benachrichtigungsleiste darueber
                    self.p.collapse_shade()
                    last_collapse = time.time()
                if time.time() - last_unknown > 10 and self.unknown_saved < 15:
                    self.save_debug(img, tag)
                    last_unknown = time.time()
            time.sleep(poll)
        return None, None

    def run_scene(self, label):
        """Szene ist gestartet: Laden abwarten, SKIP druecken, bis zur Episoden-Ansicht zurueck."""
        t0 = time.time()
        skipped = 0
        last_tap = 0
        unknown_since = None
        last_scene_tap = 0
        scene_t0 = None                            # Beginn der laufenden Szene (fuer --scene-seconds)
        seen0 = None
        ffw_done, last_ffw = (not getattr(self, "use_ffw", False)), 0   # FFW nur mit --ffw (sonst laedt das Spiel die Szene nicht vollstaendig)
        watch = float(getattr(self, "scene_seconds", 0) or 0)
        while time.time() - t0 < 240 + watch:
            img, st, _ = self.now()
            if st in ("LOADING", "BLACK"):
                unknown_since = None
            elif st == "SCENE":
                unknown_since = None
                seen0 = seen0 or time.time()
                visible = float(img[::8, ::8].mean()) > 45 or time.time() - seen0 > 25   # nicht mehr in der Ein-/Ausblendung
                if scene_t0 is None and visible:
                    scene_t0 = time.time()
                    if watch:
                        log(f"  {label}: Szene laeuft - schaue {watch:.0f} s zu, dann SKIP")
                if watch and scene_t0 is not None and not ffw_done and time.time() - last_ffw > 1.5:
                    last_ffw = time.time()
                    pos = self.v.find_multi(img, "x_ffw")
                    if pos:
                        self.p.tap(*pos)
                        ffw_done = True
                        log(f"  {label}: FFW (>>) gedrueckt")
                if watch and (scene_t0 is None or time.time() - scene_t0 < watch):
                    if getattr(self, "tap_scene", False) and scene_t0 is not None and time.time() - last_scene_tap >= 1.0:
                        last_scene_tap = time.time()
                        self.p.tap_pos("center")                 # einmal pro Sekunde tippen: Szene laedt/laeuft schneller
                    time.sleep(0.3)
                    continue
                if time.time() - last_tap > 1.5:
                    self.p.tap_pos("skip")
                    skipped += 1
                    last_tap = time.time()
                    log(f"  {label}: SKIP gedrueckt ({skipped}x)")
                    if skipped > 6:
                        log("  SKIP wirkt nicht - breche diese Szene ab")
                        return False
            elif st == "EPISODE":
                if skipped or time.time() - t0 > 20:
                    return True
            elif st == "DIALOG":
                self.p.tap_pos("reward_btn")
                time.sleep(0.4)
            else:                                  # UNKNOWN / LIST
                unknown_since = unknown_since or time.time()
                if time.time() - unknown_since > 4:
                    if self.unknown_saved < 15:
                        self.save_debug(img, f"scene_{label}")
                    # Szene laeuft vermutlich, SKIP nur nicht erkannt (Kontrast): Button an fester Position druecken
                    self.p.tap_pos("skip")
                    skipped += 1
                    log(f"  {label}: SKIP blind gedrueckt ({skipped}x)")
                    if skipped > 8:
                        log("  SKIP wirkt nicht - breche diese Szene ab")
                        return False
                    unknown_since = time.time()
            time.sleep(0.1)
        log(f"  {label}: Zeitlimit")
        return False

    # ---- Namenserkennung (nur mit --targets)
    NAME_BOX = (820, 745, 1250, 840)           # Basis-Aufloesung: Name steht unter den Sternen der Figur

    def get_ocr(self):
        """Texterkennung laden; nutzt rapidocr (neu, Python 3.13 tauglich) oder rapidocr_onnxruntime (aelter)."""
        if getattr(self, "_ocr", None) is not None:
            return self._ocr or None

        def load():
            try:
                from rapidocr import RapidOCR as R
                return ("new", R())
            except Exception:  # noqa: BLE001
                pass
            try:
                from rapidocr_onnxruntime import RapidOCR as R
                return ("old", R())
            except Exception:  # noqa: BLE001
                return None

        eng = load()
        if eng is None:
            for pk in (["rapidocr", "onnxruntime"], ["rapidocr-onnxruntime"]):
                log("Installiere Texterkennung (einmalig): " + " ".join(pk))
                for extra in ([], ["--user"]):          # im venv ohne --user, sonst mit
                    r = subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", *extra, *pk],
                                       capture_output=True, text=True)
                    tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
                    for l in tail:
                        log("  pip: " + l[:160])
                    if r.returncode == 0:
                        break
                eng = load()
                if eng:
                    break
        if eng is None:
            log(f"Texterkennung nicht verfuegbar (Python {sys.version.split()[0]}) - besuche alle Charaktere")
            self._ocr = False
            return None
        self._ocr = eng
        return eng

    # ---- Text-Suche per OCR (Knoepfe/Reiter finden, ohne Vorlagen und unabhaengig von der Aufloesung)
    def ocr_items(self, img):
        """Liste (Text, cx, cy) in Basis-Aufloesung; leer, wenn keine Texterkennung verfuegbar."""
        eng = self.get_ocr()
        if not eng:
            return []
        kind, ocr = eng
        out = []
        try:
            if kind == "new":
                r = ocr(img)
                txts = list(getattr(r, "txts", None) or [])
                boxes = getattr(r, "boxes", None)
                boxes = [] if boxes is None else list(boxes)
                pairs = zip(txts, boxes)
            else:
                res = ocr(img)[0] or []
                pairs = ((x[1], x[0]) for x in res)
            for t, b in pairs:
                b = np.array(b, dtype=float)
                out.append((str(t), float(b[:, 0].mean()) / self.p.s, float(b[:, 1].mean()) / self.p.s))
        except Exception as e:  # noqa: BLE001
            log(f"  Texterkennung-Fehler: {e}")
        return out

    @staticmethod
    def _norm(t):
        import re
        return re.sub(r"[^a-z]", "", t.lower())

    def find_label(self, items, word, ymin=0.0, ymax=1.0, case=None):
        """Position (Basis-Aufloesung) des Textes 'word' (ganze Zeile) im Bereich ymin..ymax (Anteil der Bildhoehe)."""
        hh = self.p.h / self.p.s
        c = [(t, x, y) for t, x, y in items if self._norm(t) == word and ymin * hh <= y <= ymax * hh]
        if not c:
            return None
        if case:
            for t, x, y in c:
                if t.strip() == case:
                    return (x, y)
        t, x, y = sorted(c, key=lambda q: q[2])[0]
        return (x, y)

    def secrets_locked(self, img):
        """Gesperrte SECRET-Zeilen zeigen rechts 'Affection Lv. N ...' (bzw. '... or higher')."""
        import re
        W = self.p.w / self.p.s
        for t, x, y in self.ocr_items(img):
            tl = t.lower()
            if x > 0.5 * W and ("higher" in tl or re.search(r"affection\s*lv\.?\s*\d", tl)):
                return True
        return False

    boost_tried = False

    def boost_affection(self):
        """SECRET gesperrt: Reiter Gift -> Max -> Send -> Pop-up OK -> zurueck zum Reiter Episode."""
        if self.boost_tried:
            log("  SECRET weiter gesperrt (Zuneigung wurde schon erhoeht) - weiter")
            return False
        self.boost_tried = True
        if not self.get_ocr():
            log("  SECRET gesperrt, aber ohne Texterkennung kann der Bot den Gift-Reiter nicht bedienen - weiter")
            return False
        log("  SECRET gesperrt - erhoehe Zuneigung ueber Gift (Max, Send)")
        img = self.p.shot()
        pos = self.find_label(self.ocr_items(img), "gift", 0.0, 0.40, case="Gift")
        if not pos:
            log("  Gift-Reiter nicht gefunden - siehe debug\\gift_fehlt.png")
            DEBUG_DIR.mkdir(exist_ok=True)
            cv2.imwrite(str(DEBUG_DIR / "gift_fehlt.png"), img)
            return False
        self.p.tap(*pos)
        time.sleep(1.3)
        img = self.p.shot()
        items = self.ocr_items(img)
        pos = self.find_label(items, "max", 0.45, 1.0)
        if pos:
            self.p.tap(*pos)
            log("  Gift: Max gedrueckt")
            time.sleep(1.0)
            img = self.p.shot()
            items = self.ocr_items(img)
        else:
            log("  Gift: Max nicht gefunden (Stufenlimit evtl. schon erreicht)")
        pos = self.find_label(items, "send", 0.45, 1.0)
        if pos:
            self.p.tap(*pos)
            log("  Gift: Send gedrueckt")
            # Pop-up 'Affection Lv Up!' mit OK schliessen (der OK-Button wird in now() ebenfalls automatisch erkannt)
            t0 = time.time()
            closed = False
            while time.time() - t0 < 8 and not closed:
                time.sleep(0.8)
                img = self.p.shot()
                ok = self.v.find_ok_button(img)
                if ok:
                    self.p.tap(ok[0] / self.p.s, ok[1] / self.p.s)
                    closed = True
                elif time.time() - t0 > 2.5:
                    pos = self.find_label(self.ocr_items(img), "ok", 0.3, 1.0)
                    if pos:
                        self.p.tap(*pos)
                        closed = True
            log("  Gift: Pop-up mit OK geschlossen" if closed else "  Gift: kein Pop-up erschienen")
            time.sleep(1.0)
        else:
            log("  Gift: Send nicht gefunden")
        # zurueck zum Reiter Episode
        for versuch in range(3):
            img = self.p.shot()
            pos = self.find_label(self.ocr_items(img), "episode", 0.0, 0.40, case="Episode")
            if pos:
                self.p.tap(*pos)
            st, _ = self.wait_state({"EPISODE"}, 6, tag="back_episode")
            if st == "EPISODE":
                log("  Zurueck im Reiter Episode - weiter mit der Szene")
                return True
        log("  Reiter Episode nicht erreicht - siehe Ordner debug")
        return False

    def try_unlock(self, img):
        """Gesperrte SECRET-Zeile? Dann Zuneigung erhoehen. True = es wurde etwas geaendert, SECRET nochmal versuchen."""
        if self.boost_tried or not self.secrets_locked(img):
            return False
        return self.boost_affection()

    def read_name(self, img):
        eng = self.get_ocr()
        if not eng:
            return ""
        s = self.p.s
        x0, y0, x1, y1 = self.NAME_BOX
        d = self.v.dy()
        crop = img[max(0, int((y0 + d) * s)):int((y1 + d) * s), int(x0 * s):int(x1 * s)]
        try:
            kind, ocr = eng
            if kind == "new":
                r = ocr(crop)
                txt = " ".join(getattr(r, "txts", None) or [])
            else:
                txt = " ".join(x[1] for x in (ocr(crop)[0] or []))
        except Exception as e:  # noqa: BLE001
            log(f"  Texterkennung-Fehler: {e}")
            return ""
        import re
        return re.sub(r"[^a-z]", "", txt.lower())

    def still_missing(self, cids):
        """Frische Pruefung (ohne Zwischenspeicher) der Skripte cs_<id>_02/_03 der passenden Ziele.
        Rueckgabe: (True/False/None, Text). True = es fehlt noch etwas, False = alles da, None = nicht pruefbar (dann besuchen)."""
        try:
            import json as _j
            cfg = _j.loads((HERE / "config.json").read_text(encoding="utf-8"))
            export = Path(cfg["export"]); resource = cfg.get("resource") or None
            sp = str(APP / "story")
            if sp not in sys.path:
                sys.path.insert(0, sp)
            import story_need as _sn
            _sn._cache.clear()
            fehlt = {}
            gefunden = 0
            for c in cids:
                for ss in ("02", "03"):
                    stem = f"cs_{c}_{ss}"
                    if not (export / "Text/adv/scenario" / (stem + ".evsc")).exists():
                        continue
                    gefunden += 1
                    m = _sn.missing(export, stem, resource)
                    if m:
                        fehlt[stem] = m
            if not gefunden:
                return None, "keine Skripte gefunden"
            if fehlt:
                return True, "; ".join(f"{k}: {', '.join(v[:3])}{' ...' if len(v) > 3 else ''}" for k, v in list(fehlt.items())[:3])
            return False, f"{gefunden} Skript(e) vollstaendig"
        except Exception as e:  # noqa: BLE001
            return None, f"Pruefung nicht moeglich ({type(e).__name__}: {e})"

    def wanted(self, n):
        """True, wenn der gelesene Name zu einem gesuchten Charakter passt (oder nicht sicher lesbar -> besuchen)."""
        if not getattr(self, "targets", None) or len(n) < 3:
            return True
        from difflib import SequenceMatcher
        self.last_match = []
        for t in self.targets:
            if t.startswith(n) or n.startswith(t) or (len(n) >= 4 and (n in t or t in n)) or SequenceMatcher(None, n, t[:len(n) + 2]).ratio() >= 0.8:
                for c_ in getattr(self, "target_ids", {}).get(t, ()):
                    if c_ not in self.last_match:
                        self.last_match.append(c_)
                return True
        return False

    def record_char(self, tab, idx, t0, t1, ok, sig, nm=""):
        """Protokoll je Charakter (Tab, Nr., Start/Ende als Unix-Zeit, Bildsignatur) -> bot_chars.json.
        Daraus ordnet das Studio spaeter anhand der Download-Zeiten auf dem Handy die Namen zu."""
        import json
        f = _d("bot_chars.json")
        try:
            data = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
        except Exception:  # noqa: BLE001
            data = []
        data.append({"tab": tab, "n": idx, "t0": round(t0, 1), "t1": round(t1, 1), "ok": ok, "name": nm})
        f.write_text(json.dumps(data), encoding="utf-8")

    def recover(self):
        """Nach einer fehlgeschlagenen Szene zurueck zur Episoden-Ansicht (Zurueck-Taste / Zurueck-Button)."""
        for i in range(5):
            _, st, _ = self.now()
            if st == "EPISODE":
                return True
            if st == "DIALOG":
                self.p.sh("input", "keyevent", "KEYCODE_BACK")
            elif st == "SCENE":
                self.p.tap_pos("skip")
            elif st in ("LOADING", "BLACK"):
                pass
            else:
                self.p.sh("input", "keyevent", "KEYCODE_BACK")
            st, _ = self.wait_state({"EPISODE"}, 6, tag="recover")
            if st == "EPISODE":
                return True
        return False

    def pink_fraction(self, img, cy):
        """Anteil rosa Pixel (R hoch, R-G 40..110, B ~ G) im Band um die Zeilenmitte cy (Basis-Aufloesung)."""
        s = self.p.s
        y0, y1 = int((cy - 10) * s), int((cy + 11) * s)
        e = self.v.dx("R")
        x0, x1 = int((1500 + e) * s), min(img.shape[1], int((2150 + e) * s))
        if y0 < 0 or y1 > img.shape[0]:
            return 0.0
        band = img[y0:y1, x0:x1].astype(int)
        B, G, R = band[..., 0], band[..., 1], band[..., 2]
        return float(((R > 225) & (R - G > 40) & (R - G < 110) & (abs(B - G) < 40)).mean())

    def secret(self, which):
        img, st, sc = self.now()
        if st != "EPISODE":
            st, img = self.wait_state({"EPISODE"}, 30, tag="to_episode")
            if st is None:
                return False
            _, _, sc = self.now()
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        score, (cx, cy) = self.v.find(g, f"episode_{which}")
        if which == "secret2" and score >= THR["episode_secret2"] and "episode_secret1" in self.v.t:
            # Manche (seltene) Charaktere haben nur EINE Secret-Szene: die Vorlage SECRET2 trifft dann die SECRET1-Zeile (Beschriftungen aehneln sich).
            # Messung statt Vorlage: unter SECRET1 muss im Zeilenabstand ein rosa Feld folgen, sonst gibt es keine zweite Szene.
            sc1, (_, cy1) = self.v.find(g, "episode_secret1")
            if sc1 >= THR["episode_secret1"]:
                frac = self.pink_fraction(img, cy1 + ROW_PITCH)
                if frac < PINK_MIN:
                    log(f"  SECRET2 nicht vorhanden - unter SECRET1 kein rosa Feld (Anteil {frac:.2f}): der Charakter hat nur SECRET1")
                    return True
                cy = cy1 + ROW_PITCH                       # Zeile 2 sitzt im Zeilenabstand unter Zeile 1
        if score < THR[f"episode_{which}"]:
            if self.try_unlock(img):
                return self.secret(which)
            log(f"  {which.upper()} nicht vorhanden (Score {score:.2f})")
            return True
        self.p.tap(self.p.pos("row_x")[0], cy)
        st, _ = self.wait_state({"DIALOG"}, 6, tag=f"dlg_{which}")
        if st != "DIALOG":
            if self.try_unlock(self.p.shot()):
                return self.secret(which)
            log(f"  {which.upper()}: kein Dialog (gesperrt?) - weiter")
            return True
        if getattr(self, "from_start", False):
            self.p.tap_pos("start_btn")
            log(f"  {which.upper()}: 'From Beginning' gewaehlt")
        else:
            self.p.tap_pos("reward_btn")
            log(f"  {which.upper()}: 'From Reward Scene' gewaehlt")
        return self.run_scene(which.upper())

    def episode_scene(self):
        """Gelbe EPISODE-Zeile (ueber SECRET1): startet die Szene direkt, ohne Dialog."""
        img, st, sc = self.now()
        if st != "EPISODE":
            st, img = self.wait_state({"EPISODE"}, 30, tag="to_episode")
            if st is None:
                return False
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        if "episode_episode" not in self.v.t:
            log("  EPISODE: Vorlage templates\\episode_episode.png fehlt - uebersprungen")
            return True
        score, (cx, cy) = self.v.find(g, "episode_episode")
        if score < THR["episode_episode"]:
            log(f"  EPISODE nicht vorhanden (Score {score:.2f})")
            return True
        self.p.tap(self.p.pos("row_x")[0], cy)
        log("  EPISODE: gestartet")
        return self.run_scene("EPISODE")

    def next_character(self):
        img, st, _ = self.now()
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        score, (cx, cy) = self.v.find_arrow(g)
        gscore, (gx, gy) = self.v.find_arrow_glow(img)
        dscore, (dx_, dy_) = self.v.find_diamond_arrow(img)
        if dscore >= 0.5:
            self.p.tap(dx_, dy_)
        elif gscore >= 0.5:
            self.p.tap(gx, gy)
        elif score >= THR["episode_arrow_right"]:
            self.p.tap(cx, cy)
        else:
            self.p.tap_pos("arrow_right")
        time.sleep(1.0)

    def advance(self):
        """Pfeil nach rechts druecken und PRUEFEN, ob wirklich ein anderer Charakter erscheint (Name per OCR und/oder Bild).
        Anzeige-Animationen (BlueStacks) werden ueber das Bildrauschen herausgerechnet. Trifft der Pfeil nicht, wird mit anderen
        Positionen weiter versucht. -> (bewegt, Bild, Signatur)"""
        img0 = self.p.shot()
        prev_sig = self.v.panel_sig(img0)
        noise = 0.0                                                # Bildrauschen: kleinster Abstand zweier Aufnahmen kurz nacheinander (bis 5 Versuche)
        noise_best = None
        for n in range(5):
            time.sleep(0.3)
            im = self.p.shot()
            d_ = float(np.mean(np.abs(self.v.panel_sig(im) - prev_sig)))
            noise_best = d_ if noise_best is None else min(noise_best, d_)
            img0 = im
            if noise_best < 3.0:
                break
        noise = noise_best or 0.0
        prev_sig = self.v.panel_sig(img0)
        thr = min(7.0, max(3.0, 3.0 * noise + 2.0))
        prev_name = self.read_name(img0)
        g = cv2.cvtColor(img0, cv2.COLOR_BGR2GRAY)
        score, (cx, cy) = self.v.find_arrow(g)
        gscore, (gx, gy) = self.v.find_arrow_glow(img0)
        cands = []
        if gscore >= 0.5:                                          # Farbe: Hof + weisser Kern
            cands.append((gx, gy, "Farbe"))
        if score >= THR["episode_arrow_right"]:
            cands.append((cx, cy, "Vorlage"))
        bx, by = self.p.pos("arrow_right")
        if getattr(self, "arrow_pos", None):                       # zuletzt erfolgreiche Position (haengt vom Bildschirmformat ab)
            cands.append((self.arrow_pos[0], self.arrow_pos[1], "letzte Position"))
        cands.append((bx, by, "feste Position"))
        for sx in (1239, 1199, 1279, 1119, 1079, 1039, 999, 959, 919, 879):   # Hoehe stabil, Waagerechte wandert mit Charakter und Bildschirmformat (Handy ~1165-1430, Tablet ~930)
            cands.append((sx, by, "versetzt"))
        img, sig = img0, prev_sig
        tried, ci = [], 0
        near = lambda x, y: any(abs(t[0] - x) <= 14 and abs(t[1] - y) <= 14 for t in tried)
        for i in range(12):
            # Formsuche (Chevron + Diamant) auf dem AKTUELLEN Bild: zuerst und bei jedem weiteren Versuch erneut (der Pfeil pulsiert/wandert)
            dscore, (dx_, dy_) = self.v.find_diamond_arrow(img)
            if dscore >= 0.5 and not near(dx_, dy_):
                x, y, why = dx_, dy_, "Form (Diamant)"
            else:
                while ci < len(cands) and near(cands[ci][0], cands[ci][1]):
                    ci += 1
                if ci >= len(cands):
                    break
                x, y, why = cands[ci]
                ci += 1
            tried.append((x, y))
            self.p.tap(x, y)
            time.sleep(1.0)
            self.wait_state({"EPISODE"}, 12, tag="after_arrow")
            time.sleep(0.4)
            img = self.p.shot()
            sig = self.v.panel_sig(img)
            nm = self.read_name(img) if prev_name else ""
            dist = float(np.mean(np.abs(sig - prev_sig)))
            moved = bool(nm and nm != prev_name) or dist > thr
            if moved:
                if i:
                    log(f"  Pfeil getroffen beim Versuch {i + 1} ({why}, {x:.0f}/{y:.0f})")
                self.arrow_pos = (x, y)
                return True, img, sig
            log(f"  Pfeil ({why}, {x:.0f}/{y:.0f}) hat den Charakter nicht gewechselt (Bildabstand {dist:.1f}, Schwelle {thr:.1f}"
                + (f", Name '{nm}'" if nm else "") + ") - neuer Versuch")
            if getattr(self, "arrow_saved", 0) < 4:
                self.arrow_saved = getattr(self, "arrow_saved", 0) + 1
                m = img.copy()
                cv2.circle(m, (int(x * self.p.s), int(y * self.p.s)), 28, (0, 0, 255), 4)
                DEBUG_DIR.mkdir(exist_ok=True)
                cv2.imwrite(str(DEBUG_DIR / f"{datetime.now():%H%M%S}_pfeil.png"), m)
        return False, img, sig

    def open_first_character(self, tab):
        st, img = self.wait_state({"LIST", "EPISODE"}, 20, tag="to_list")
        if st == "EPISODE":
            self.p.tap_pos("back")
            st, img = self.wait_state({"LIST"}, 15, tag="back_to_list")
        if st != "LIST":
            sys.exit("Charakter-Liste nicht gefunden. Bitte im Story-Bereich (Char Story) starten.")
        self.p.tap_pos("tab_support" if tab == "support" else "tab_main")
        time.sleep(1.5)
        self.p.tap_pos("first_card")
        time.sleep(1.5)
        self.p.tap_pos("charstory_btn")
        st, _ = self.wait_state({"EPISODE"}, 20, tag="to_episode")
        if st is None:
            sys.exit("Episoden-Ansicht nicht erreicht.")

    def loop(self, name, limit, skip=0):
        st, img = self.wait_state({"EPISODE", "LIST"}, 25, tag="start")
        if st is None:
            sys.exit("Weder Charakter-Liste noch Episoden-Ansicht erkannt (siehe Ordner debug). "
                     "Bitte im Spiel unter Story > Char Story starten.")
        if st == "LIST":                       # aktuell gewaehlten Charakter oeffnen
            g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            _, (cx, cy) = self.v.find(g, "list_charstory_btn")
            self.p.tap(cx, cy)
            st, img = self.wait_state({"EPISODE"}, 20, tag="open_char")
            if st is None:
                sys.exit("Episoden-Ansicht nach Tippen auf 'Character Story' nicht erreicht.")
        time.sleep(1.0)
        img = self.p.shot()
        first = self.v.panel_sig(img)
        sigs = [first]            # Signaturen aller bisher besuchten Charaktere (zum Erkennen des Rundlaufs)
        count = 0
        fails = 0                 # aufeinanderfolgende Fehlschlaege (Szene nicht ladbar o. ae.)
        stuck = 0                 # Pfeil bewegt nichts mehr (Liste zu Ende / nur ein Charakter)
        if skip:
            log(f"Ueberspringe die ersten {skip} Charaktere ...")
            for _ in range(skip):
                self.next_character()
                count += 1
            self.wait_state({"EPISODE"}, 15, tag="after_skip")
            time.sleep(0.5)
        while True:
            count += 1
            log(f"== {name}: Charakter {count} ==")
            t_char0 = _rt.time()
            ok = True
            nm = ""
            visit = True
            self.boost_tried = False
            if getattr(self, "targets", None) or getattr(self, "_ocr", None):
                nm = self.read_name(self.p.shot())
                for _try in range(3):                    # leer/zu kurz (Einblendung, Sprechblase nach Fehltipp): bis zu 3x nach 2 s nochmal lesen
                    if len(nm) >= 3:
                        break
                    time.sleep(2.0)
                    nm2 = self.read_name(self.p.shot())
                    if len(nm2) > len(nm):
                        nm = nm2
                    if len(nm) < 3:                      # Name nicht lesbar: Bild zur Diagnose speichern (z. B. Sprechblase/Textfeld nach Fehltipp)
                        try:
                            DEBUG_DIR.mkdir(exist_ok=True)
                            im_ = self.p.shot()
                            cv2.imwrite(str(DEBUG_DIR / f"{datetime.now():%H%M%S}_name_leer.png"), im_)
                            log("  Name nicht lesbar - Bild: debug\\*_name_leer.png")
                        except Exception as e_:  # noqa: BLE001
                            log(f"  Name nicht lesbar (Bild nicht gespeichert: {e_})")
                if getattr(self, "targets", None):
                    visit = self.wanted(nm)
                    if visit and getattr(self, "last_match", None) and getattr(self, "recheck", True):
                        miss_, why_ = self.still_missing(list(self.last_match))
                        log(f"  Pruefung vor dem Besuch: {why_}")
                        if miss_ is False:
                            # nur ueberspringen, wenn die Charaktere nur wegen Skript-Szenen auf der Liste stehen (nicht wegen roter/H-Szenen)
                            try:
                                ot_ = {x.strip() for x in (_d("bot_targets_voll.txt")).read_text(encoding="utf-8").splitlines() if x.strip()}
                            except OSError:
                                ot_ = None
                            if ot_ is not None and not (set(self.last_match) & ot_):
                                visit = False
                            else:
                                log("  (steht wegen roter/H-Szenen auf der Liste oder Liste fehlt - wird trotzdem besucht)")
                    log(f"  Name erkannt: '{nm}' -> " + (("besuchen (passt zu: " + ", ".join(getattr(self, "last_match", [])[:6]) + ")") if visit else "uebersprungen (nichts zu holen)"))
                else:
                    log(f"  Name erkannt: '{nm}'")
            for which in (self.parts if visit else ()):
                if not (self.episode_scene() if which == "episode" else self.secret(which)):
                    ok = False
                    log(f"  {which.upper()} fehlgeschlagen - versuche zurueck zur Episoden-Ansicht")
                    if not self.recover():
                        log("  Abbruch: Bildschirm nicht erkannt. Siehe Ordner debug.")
                        return count
                else:
                    self.clear_popups()                  # Belohnungsfenster (Edelsteine) nach der Szene mit OK schliessen
            self.record_char(name, count, t_char0, _rt.time(), ok, sigs[-1], nm)
            fails = 0 if ok else fails + 1
            if fails >= 4:
                log("  4 Charaktere hintereinander mit Fehlern - Abbruch.")
                return count
            if limit and count >= limit:
                log("Limit erreicht.")
                return count
            moved, img, sig = self.advance()
            if not moved:
                log(f"Pfeil bewegt nichts mehr (Ende der Liste oder Pfeil nicht getroffen, siehe debug\\*_pfeil.png) - {name} fertig ({count} Charaktere).")
                return count
            if self.v.same(first, sig, 3.5):
                log(f"Wieder beim ersten Charakter - {name} fertig ({count} Charaktere).")
                return count
            if True:
                stuck = 0
                # Rundlauf auch erkennen, wenn der Start nicht der erste Charakter war: schon besuchter Charakter,
                # bei dem auch der naechste uebereinstimmt
                hit = next((j for j in range(len(sigs) - 1) if self.v.same(sigs[j], sig, 3.5)), None)
                if hit is not None and hit + 1 < len(sigs):
                    self.next_character()
                    self.wait_state({"EPISODE"}, 15, tag="confirm_wrap")
                    time.sleep(0.4)
                    if self.v.same(sigs[hit + 1], self.v.panel_sig(self.p.shot()), 3.5):
                        log(f"Bereits besuchte Charaktere wiedererkannt - {name} fertig ({count} Charaktere).")
                        return count
                    img = self.p.shot()
                    sig = self.v.panel_sig(img)
            sigs.append(sig)
            if count >= 700:
                return count


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--mode", choices=["current", "main", "support", "both"], default="current",
                    help="current = ab der aktuellen Episoden-Ansicht; main/support/both = ab der Charakter-Liste")
    ap.add_argument("--limit", type=int, default=0, help="nur N Charaktere pro Durchlauf (Test)")
    ap.add_argument("--watch", action="store_true", help="nur Zustand anzeigen, nichts klicken")
    ap.add_argument("--skip", type=int, default=0, help="die ersten N Charaktere ueberspringen (zum Weitermachen nach Abbruch)")
    ap.add_argument("--skip-main", type=int, default=None, help="Main: erste N Charaktere ueberspringen")
    ap.add_argument("--skip-support", type=int, default=None, help="Support: erste N Charaktere ueberspringen")
    ap.add_argument("--ffw", action="store_true", help="im Langsam-Modus einmal >> (FFW) druecken (Standard: aus)")
    ap.add_argument("--scene-seconds", type=float, default=0,
                    help="Langsam-Modus: jede Szene so viele Sekunden laufen lassen, bevor SKIP gedrueckt wird (0 = sofort)")
    ap.add_argument("--tap-scene", action="store_true", help="Langsam-Modus: waehrend die Szene laeuft einmal pro Sekunde auf den Bildschirm tippen")
    ap.add_argument("--targets", default=None,
                    help="Datei mit gesuchten Charakteren (ein Name je Zeile, z. B. 'saji'); andere werden per Pfeil uebersprungen")
    ap.add_argument("--parts", default="secret1,secret2",
                    help="welche Zeilen je Charakter abgespielt werden: episode, secret1, secret2 (Komma, Reihenfolge von oben nach unten)")
    ap.add_argument("--from", dest="from_", choices=["reward", "beginning"], default="reward",
                    help="SECRET1/2: 'From Reward Scene' (nur die H-Szene, Standard) oder 'From Beginning' (komplette Szene von Anfang an)")
    ap.add_argument("--serial", default=None)
    a = ap.parse_args()
    try:
        PAUSE_FLAG.unlink()                  # alte Pause-Datei vom letzten Lauf wegraeumen
    except OSError:
        pass
    single_instance()

    phone = Phone(a.serial)
    try:
        k, sc = calibrate_scale(phone.shot(), phone.s)
    except Exception as e:  # noqa: BLE001
        k, sc = phone.s, 0.0
        log(f"Massstab-Bestimmung fehlgeschlagen ({e}) - verwende Hoehe/1080")
    if sc > 0:
        log(f"Massstab {k:.3f} (Vorlagenvergleich {sc:.2f})")
    else:
        log(f"Massstab nicht sicher bestimmt - verwende Hoehe/1080 = {k:.3f} (am besten in der Episodenansicht oder Charakterliste starten)")
    phone.set_scale(k)
    vis = Vision(k, phone.w, phone.h)
    bot = Bot(phone, vis, watch=a.watch)
    bot.parts = [p.strip() for p in a.parts.split(',') if p.strip() in ('episode', 'secret1', 'secret2')] or ['secret1', 'secret2']
    bot.from_start = (a.from_ == 'beginning')
    bot.scene_seconds = a.scene_seconds
    bot.use_ffw = a.ffw
    bot.tap_scene = a.tap_scene
    if a.targets:
        import re
        tf = Path(a.targets)
        names = set(); ids = {}
        for l in (tf.read_text(encoding="utf-8").splitlines() if tf.exists() else []):
            cid_ = l.split("|")[0].strip()
            for part in l.split("|"):                  # Kennung|Anzeigename|Anzeigename ... (englische Namen aus den Skripten)
                p_ = re.sub(r"[^a-z]", "", part.lower())
                if p_:
                    names.add(p_); ids.setdefault(p_, set()).add(cid_)
                for w in [x for x in re.findall(r"[a-z]{4,}", part.lower()) if x not in ("master",)]:   # auch einzelne Woerter ("Master Carolina" -> "carolina")
                    names.add(w); ids.setdefault(w, set()).add(cid_)
        names = sorted(names)
        if not names:
            log("Zielliste leer - es fehlt nichts, was der Bot holen koennte. Ende.")
            return
        bot.targets = names
        bot.target_ids = ids
        log(f"Zielliste: {len(names)} Charaktere (Name wird per Texterkennung gelesen)")
    if a.watch:
        log("Beobachtungsmodus (Strg+C zum Beenden)")
        while True:
            img, st, sc = bot.now()
            log(f"{st:8s} " + " ".join(f"{k.split('_',1)[-1]}={v:.2f}" for k, v in sc.items()))
            time.sleep(1)
    log(f"Modus: {a.mode}" + (" (nur Support - Main wird NICHT besucht)" if a.mode == "support" else "")
        + (" (nur Main)" if a.mode == "main" else "") + (", Langsam-Modus %.0f s" % a.scene_seconds if a.scene_seconds else ""))
    phone.quiet_on()
    try:
        if a.mode == "current":
            bot.loop("aktuell", a.limit, a.skip)
        else:
            tabs = ["main", "support"] if a.mode == "both" else [a.mode]
            for tab in tabs:
                bot.open_first_character(tab)
                sk = a.skip_main if tab == "main" else a.skip_support
                if sk is None:
                    sk = a.skip if tab == tabs[0] else 0
                bot.loop(tab, a.limit, sk)
        log("FERTIG. Jetzt den Ordner 'resource' vom Handy neu auf den PC kopieren.")
    except KeyboardInterrupt:
        log("Mit Strg+C gestoppt.")
    finally:
        phone.quiet_off()


if __name__ == "__main__":
    main()
