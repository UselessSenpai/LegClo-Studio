#!/usr/bin/env python3
"""Liest Dateien direkt aus der Datenplatte (data.vdi) einer MuMu-Player-Instanz - ohne MuMu, ohne Android, nur lesen.
Die Instanz-Ordner von MuMu 12 enthalten data.vdi (VirtualBox-Platte, Android-Daten) und header_info.bin (Kopf + Blockliste dieser Platte).
Das Programm
  1. liest den VDI-Kopf (aus data.vdi, sonst aus header_info.bin) und die Blockliste,
  2. findet das Dateisystem (GPT/MBR oder direkt; ext4 wird gelesen, f2fs nur erkannt und gemeldet),
  3. listet bzw. kopiert den Spielordner  media/0/Android/data/com.dmm.johren.ntk.legeclo/files/resource.
Aufruf (Beispiele):
  mumu_extract.py "D:\\Download\\MuMuPlayerGlobal-15.0-1\\MuMuPlayerGlobal-15.0-1" --info
  mumu_extract.py INSTANZ --liste                       # Liste aller Dateien (Berichte\\MuMu_Liste.csv), nichts wird kopiert
  mumu_extract.py INSTANZ --ziel D:\\...\\MuMu_Extrakt   # alles kopieren
  mumu_extract.py INSTANZ --ziel ... --nur-neue D:\\...\\com.dmm.johren.ntk.legeclo\\files\\resource   # nur, was lokal fehlt oder andere Groesse hat
Nur Lesen: die Quelle wird nie veraendert, geschrieben wird nur in --ziel und Berichte."""
__version__ = "0.1.0"
import argparse, csv, os, struct, sys, time
from pathlib import Path

PKG = "com.dmm.johren.ntk.legeclo"
STANDARD_QUELLE = f"media/0/Android/data/{PKG}/files/resource"


# ---------------------------------------------------------------- VDI
class VDI:
    def __init__(self, ordner_oder_datei, log=print):
        p = Path(ordner_oder_datei)
        if p.is_dir():
            cand = [x for x in p.rglob("data.vdi")]
            if not cand:
                raise SystemExit(f"data.vdi nicht gefunden in {p}")
            p = cand[0]
        self.pfad = p
        self.f = open(p, "rb")
        kopf = None
        self.kopf_aus = "data.vdi"
        h = self.f.read(0x200 + 1024)
        if len(h) >= 0x44 and struct.unpack_from("<I", h, 0x40)[0] == 0xBEDA107F:
            kopf = self._kopf(self.f)
        else:
            hb = p.with_name("header_info.bin")
            if not hb.is_file():
                raise SystemExit("data.vdi hat keinen gueltigen VDI-Kopf und header_info.bin fehlt daneben")
            with open(hb, "rb") as fh:
                if struct.unpack_from("<I", fh.read(0x44), 0x40)[0] != 0xBEDA107F:
                    raise SystemExit("header_info.bin hat keinen gueltigen VDI-Kopf")
                fh.seek(0)
                kopf = self._kopf(fh)
                self.kopf_aus = "header_info.bin"
        (self.off_data, self.disk, self.bs, self.nblocks, self.nalloc, self.map) = kopf
        self.ist = p.stat().st_size
        self.soll = self.off_data + self.nalloc * self.bs
        log(f"VDI: Kopf aus {self.kopf_aus}; Platte {self.disk / 1e9:.1f} GB (virtuell), Blockgroesse {self.bs}, belegt {self.nalloc} Bloecke, Datei {self.ist} Byte (erwartet {self.soll})")
        if self.ist < self.soll:
            log("WARNUNG: data.vdi ist kleiner als erwartet - Teile fehlen, Lesen kann fehlschlagen")

    @staticmethod
    def _kopf(fh):
        fh.seek(0x44)
        ver, hs, typ, flags = struct.unpack("<IIII", fh.read(16))
        fh.seek(0x54 + 256)
        off_blocks, off_data, cyl, hd, sec, secsz, _u, disk, bs, extra, nblocks, nalloc = struct.unpack("<IIIIIIIQIIII", fh.read(52))
        fh.seek(off_blocks)
        bm = struct.unpack("<%dI" % nblocks, fh.read(4 * nblocks))
        return off_data, disk, bs, nblocks, nalloc, bm

    def read(self, off, n):
        out = bytearray()
        while n > 0:
            b, i = divmod(off, self.bs)
            if b >= self.nblocks:
                out += bytes(n); break
            m = self.map[b]
            if m >= 0xFFFFFFFE:                       # nicht belegt / Nullblock
                k = min(n, self.bs - i)
                out += bytes(k); off += k; n -= k; continue
            # aufeinanderfolgende Bloecke in der Datei zusammen lesen
            run = 1
            while b + run < self.nblocks and self.map[b + run] == m + run and (run * self.bs) < i + n:
                run += 1
            k = min(n, run * self.bs - i)
            self.f.seek(self.off_data + m * self.bs + i)
            d = self.f.read(k)
            if len(d) < k:
                d += bytes(k - len(d))
            out += d; off += k; n -= k
        return bytes(out)

    def beleg_starts(self):
        """Anfaenge aller belegten Bloecke (Byte-Offsets auf der virtuellen Platte)"""
        return [i * self.bs for i, m in enumerate(self.map) if m < 0xFFFFFFFE]


# ---------------------------------------------------------------- Partitionen
def partitionen(v):
    """-> [(start_byte, laenge_byte oder None, beschreibung)]"""
    out = []
    s = v.read(0, 1024)
    if s[512:520] == b"EFI PART":
        lba, n, sz = struct.unpack_from("<QII", s, 512 + 0x48)
        tab = v.read(lba * 512, n * sz)
        for i in range(n):
            e = tab[i * sz:(i + 1) * sz]
            if len(e) < 56 or e[:16] == bytes(16):
                continue
            a, b = struct.unpack_from("<QQ", e, 32)
            name = e[56:128].decode("utf-16le", "ignore").rstrip("\x00")
            out.append((a * 512, (b - a + 1) * 512, f"GPT {i + 1}: {name}"))
    elif s[510:512] == b"\x55\xaa":
        for i in range(4):
            e = s[446 + 16 * i:462 + 16 * i]
            t = e[4]
            a, n = struct.unpack_from("<II", e, 8)
            if t and n:
                out.append((a * 512, n * 512, f"MBR {i + 1} (Typ {t:#x})"))
    return out


def fs_art(v, start):
    sb = v.read(start + 1024, 1024)
    if len(sb) >= 0x3A and struct.unpack_from("<H", sb, 0x38)[0] == 0xEF53:
        return "ext"
    if struct.unpack_from("<I", sb, 0)[0] == 0xF2F52010:
        return "f2fs"
    return None


def finde_dateisysteme(v, log=print):
    kand = []
    for st, ln, txt in partitionen(v):
        a = fs_art(v, st)
        kand.append((st, ln, txt, a))
    if not any(k[3] for k in kand):
        log("Keine Partitionstabelle mit Dateisystem gefunden - suche in den belegten Bloecken ...")
        for st in v.beleg_starts():
            a = fs_art(v, st)
            if a:
                kand.append((st, None, "gefunden bei Block-Anfang", a))
    return kand


# ---------------------------------------------------------------- ext4
class Ext:
    def __init__(self, v, start):
        self.v, self.s = v, start
        sb = v.read(start + 1024, 1024)
        self.sb = sb
        (self.inodes_count, self.blocks_lo, _r, _f, self.first_data) = struct.unpack_from("<IIIII", sb, 0)
        self.bs = 1024 << struct.unpack_from("<I", sb, 0x18)[0]
        self.bpg, _fpg, self.ipg = struct.unpack_from("<III", sb, 0x20)
        rev = struct.unpack_from("<I", sb, 0x4C)[0]
        self.isz = struct.unpack_from("<H", sb, 0x58)[0] if rev >= 1 else 128
        self.incompat = struct.unpack_from("<I", sb, 0x60)[0]
        self.desc = struct.unpack_from("<H", sb, 0xFE)[0] if self.incompat & 0x80 else 32
        if self.desc < 32:
            self.desc = 32
        self.bg_tab = None
        self.verschluesselt = bool(self.incompat & 0x10000)
        self.label = sb[0x78:0x88].split(b"\0")[0].decode("ascii", "ignore")

    def _gdt(self):
        if self.bg_tab is None:
            ngroups = (self.blocks_lo + self.bpg - 1) // self.bpg
            self.ngroups = ngroups
            gdt_block = self.first_data + 1 if self.bs == 1024 else 1
            self.bg_tab = self.v.read(self.s + gdt_block * self.bs, ngroups * self.desc)
        return self.bg_tab

    def inode(self, ino):
        g, i = divmod(ino - 1, self.ipg)
        t = self._gdt()
        d = t[g * self.desc:(g + 1) * self.desc]
        tbl = struct.unpack_from("<I", d, 8)[0]
        if self.desc >= 64:
            tbl |= struct.unpack_from("<I", d, 0x28)[0] << 32
        raw = self.v.read(self.s + tbl * self.bs + i * self.isz, self.isz)
        mode, = struct.unpack_from("<H", raw, 0)
        size_lo, = struct.unpack_from("<I", raw, 4)
        flags, = struct.unpack_from("<I", raw, 0x20)
        size_hi, = struct.unpack_from("<I", raw, 0x6C)
        return dict(mode=mode, size=size_lo | (size_hi << 32), flags=flags, iblock=raw[0x28:0x28 + 60])

    # --- Dateiinhalt: Liste (logischer Block, Anzahl, physischer Block)
    def _ext_node(self, data, out):
        magic, n, _mx, depth = struct.unpack_from("<HHHH", data, 0)
        if magic != 0xF30A:
            raise IOError("Extent-Kopf ungueltig")
        for k in range(n):
            e = data[12 + 12 * k:24 + 12 * k]
            if depth == 0:
                lb, ln, hi, lo = struct.unpack("<IHHI", e)
                if ln > 32768:
                    ln -= 32768                       # nicht initialisiert -> Nullen
                    out.append((lb, ln, None))
                else:
                    out.append((lb, ln, (hi << 32) | lo))
            else:
                lb, lo, hi, _u = struct.unpack("<IIHH", e)
                self._ext_node(self.v.read(self.s + ((hi << 32) | lo) * self.bs, self.bs), out)

    def _blockmap(self, ib):
        ptr = struct.unpack("<15I", ib)
        out = []

        def add(lb, pb):
            if pb == 0:
                return
            if out and out[-1][2] is not None and out[-1][0] + out[-1][1] == lb and out[-1][2] + out[-1][1] == pb:
                out[-1] = (out[-1][0], out[-1][1] + 1, out[-1][2])
            else:
                out.append((lb, 1, pb))
        per = self.bs // 4

        def ind(pb, lvl, base):
            if pb == 0:
                return
            arr = struct.unpack("<%dI" % per, self.v.read(self.s + pb * self.bs, self.bs))
            for j, q in enumerate(arr):
                if lvl == 1:
                    add(base + j, q)
                else:
                    ind(q, lvl - 1, base + j * (per ** (lvl - 1)))
        for j in range(12):
            add(j, ptr[j])
        ind(ptr[12], 1, 12)
        ind(ptr[13], 2, 12 + per)
        ind(ptr[14], 3, 12 + per + per * per)
        return out

    def runs(self, ino):
        if ino["flags"] & 0x10000000:
            raise IOError("Inline-Daten werden nicht unterstuetzt")
        out = []
        if ino["flags"] & 0x80000:
            self._ext_node(ino["iblock"], out)
        else:
            out = self._blockmap(ino["iblock"])
        out.sort(key=lambda r: r[0])
        return out

    def lies(self, ino, chunk=8 << 20):
        """Generator ueber den Dateiinhalt (Bytes)"""
        size, bs = ino["size"], self.bs
        pos = 0                                       # Byte-Position in der Datei
        for lb, ln, pb in self.runs(ino):
            if pos >= size:
                break
            a = lb * bs
            if a > pos:                               # Loch
                k = min(a, size) - pos
                while k > 0:
                    z = min(k, chunk); yield bytes(z); k -= z; pos += z
            if pos >= size:
                break
            nbytes = min(ln * bs, size - pos) if a <= pos else 0
            if a < pos:                               # ueberlappende Extents (sollte nicht vorkommen)
                continue
            off = 0
            while off < nbytes:
                z = min(chunk, nbytes - off)
                yield bytes(z) if pb is None else self.v.read(self.s + pb * bs + off, z)
                off += z
            pos += nbytes
        while pos < size:
            z = min(chunk, size - pos); yield bytes(z); pos += z

    def lese_alles(self, ino):
        return b"".join(self.lies(ino))

    def verzeichnis(self, ino):
        d = self.lese_alles(ino)
        out = []
        p = 0
        while p + 8 <= len(d):
            i, rl, nl, ft = struct.unpack_from("<IHBB", d, p)
            if rl < 8 or p + rl > len(d):
                break
            if i and nl:
                out.append((d[p + 8:p + 8 + nl].decode("utf-8", "surrogateescape"), i, ft))
            p += rl
        return out

    def suche(self, pfad):
        n = 2
        ino = self.inode(2)
        for teil in [t for t in pfad.split("/") if t]:
            if (ino["mode"] & 0xF000) != 0x4000:
                return None, None
            for nm, i, ft in self.verzeichnis(ino):
                if nm == teil:
                    n = i; ino = self.inode(i); break
            else:
                return None, None
        return n, ino

    def baum(self, ino, prefix=""):
        """Generator (relativer Pfad, inode-dict) aller regulaeren Dateien unterhalb von ino"""
        for nm, i, ft in sorted(self.verzeichnis(ino)):
            if nm in (".", ".."):
                continue
            x = self.inode(i)
            t = x["mode"] & 0xF000
            if t == 0x4000:
                yield from self.baum(x, prefix + nm + "/")
            elif t == 0x8000:
                yield prefix + nm, x


# ---------------------------------------------------------------- Programm
def main():
    ap = argparse.ArgumentParser(description="Dateien aus data.vdi einer MuMu-Instanz lesen (nur lesen)")
    ap.add_argument("instanz", help="Instanz-Ordner (mit data.vdi) oder die data.vdi selbst")
    ap.add_argument("--info", action="store_true", help="Platte, Partitionen, Dateisystem und Ordner anzeigen")
    ap.add_argument("--liste", action="store_true", help="alle Dateien des Quellordners auflisten (Berichte\\MuMu_Liste.csv)")
    ap.add_argument("--ziel", help="Zielordner: Dateien dorthin kopieren")
    ap.add_argument("--quelle", default=STANDARD_QUELLE, help="Ordner auf der Datenplatte (Standard: %(default)s)")
    ap.add_argument("--nur-neue", dest="lokal", help="nur Dateien, die im lokalen resource-Ordner fehlen oder eine andere Groesse haben")
    ap.add_argument("--partition", type=int, default=0, help="Nummer des Dateisystems aus --info (Standard: erstes ext4 mit Quellordner)")
    a = ap.parse_args()
    v = VDI(a.instanz)
    fs = [k for k in finde_dateisysteme(v) if k[3]]
    print(f"Dateisysteme: {len(fs)}")
    for n, (st, ln, txt, art) in enumerate(fs, 1):
        print(f"  [{n}] {txt}  Start {st}  Laenge {ln}  Typ {art}")
    if not fs:
        sys.exit("Kein bekanntes Dateisystem gefunden.")
    ext = None
    for n, (st, ln, txt, art) in enumerate(fs, 1):
        if a.partition and n != a.partition:
            continue
        if art != "ext":
            print(f"  [{n}] ist {art}: dieses Programm liest nur ext2/3/4 - bitte melden, dann wird f2fs ergaenzt")
            continue
        e = Ext(v, st)
        print(f"  [{n}] ext: Blockgroesse {e.bs}, Inodes/Gruppe {e.ipg}, Inode-Groesse {e.isz}, Beschriftung '{e.label}'" + (", VERSCHLUESSELT (Dateinamen nicht lesbar)" if e.verschluesselt else ""))
        n_, ino = e.suche(a.quelle)
        if ino is not None:
            ext, quelle_ino = e, ino
            print(f"  -> Quellordner '{a.quelle}' gefunden (Inode {n_})")
            break
        if a.info:
            wurzel = [x[0] for x in e.verzeichnis(e.inode(2))]
            print(f"     Wurzel: {wurzel[:40]}")
            for sub in ("media", "media/0", "media/0/Android", "media/0/Android/data", "data", "app"):
                _, i2 = e.suche(sub)
                if i2 is not None and (i2['mode'] & 0xF000) == 0x4000:
                    print(f"     {sub}: {[x[0] for x in e.verzeichnis(i2)][:30]}")
    if ext is None:
        sys.exit(f"Quellordner '{a.quelle}' in keinem ext-Dateisystem gefunden (mit --info siehst du, was vorhanden ist).")
    if not (a.liste or a.ziel):
        return
    lokal = Path(a.lokal) if a.lokal else None
    ziel = Path(a.ziel) if a.ziel else None
    here = Path(__file__).resolve().parent.parent
    ber = here / "Berichte"
    rows = []
    n = kopiert = uebersprungen = 0
    byt = 0
    t0 = time.time()
    for rel, ino in ext.baum(quelle_ino):
        n += 1
        size = ino["size"]
        if lokal is not None:
            lp = lokal / rel
            if lp.is_file() and lp.stat().st_size == size:
                uebersprungen += 1
                rows.append([rel, size, "lokal vorhanden (gleiche Groesse)"])
                continue
        if ziel is None:
            rows.append([rel, size, "liste"])
            continue
        dst = ziel / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_name(dst.name + ".teil")
        try:
            with open(tmp, "wb") as fh:
                for c in ext.lies(ino):
                    fh.write(c)
            if tmp.stat().st_size != size:
                raise IOError(f"Groesse {tmp.stat().st_size} statt {size}")
            os.replace(tmp, dst)
            kopiert += 1; byt += size
            rows.append([rel, size, "kopiert"])
        except Exception as ex:  # noqa: BLE001
            rows.append([rel, size, f"FEHLER {type(ex).__name__}: {ex}"])
            print(f"FEHLER {rel}: {ex}")
        if kopiert % 500 == 0 and kopiert:
            print(f"  {kopiert} Dateien, {byt / 1e9:.2f} GB, {time.time() - t0:.0f} s")
    print(f"Fertig: {n} Dateien im Quellordner, {kopiert} kopiert ({byt / 1e9:.2f} GB), {uebersprungen} uebersprungen (lokal vorhanden), {sum(1 for r in rows if str(r[2]).startswith('FEHLER'))} Fehler")
    try:
        ber.mkdir(exist_ok=True)
        with open(ber / "MuMu_Liste.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Datei", "Groesse", "Status"])
            w.writerows(rows)
        print(f"Liste: {ber / 'MuMu_Liste.csv'}")
    except OSError as ex:
        print(f"Liste nicht geschrieben: {ex}")


if __name__ == "__main__":
    main()
