"""Liest aus einer .acb(.bytes) die Cue-Namen und ordnet jeder Cue-Nummer (z. B. voice_s3_idaten_0031_01 -> 31) die Nummer der WAV-Datei zu (vgmstream: Subsong-Reihenfolge).
Wichtig bei Szenen, in denen eine Cue-Nummer ausgelassen wird: dann ist WAV-Nummer != Cue-Nummer."""
__version__ = "6.0.1"      # Programmversion, bei JEDER Änderung erhöhen (siehe Aenderungen.txt)
import json, re, struct
from pathlib import Path

CUE = re.compile(r"_(\d{4})_\d\d$")

def utf(d,off=0):
    assert d[off:off+4]==b'@UTF',d[off:off+4]
    size,=struct.unpack_from('>I',d,off+4)
    base=off+8
    (ver,rows_off,str_off,data_off,name_off,ncols,rowsize,nrows)=struct.unpack_from('>HHIIIHHI',d,base)
    strs=base+str_off; data=base+data_off
    def S(o):
        e=d.index(b'\0',strs+o); return d[strs+o:e].decode('utf8','replace')
    p=base+24; cols=[]
    for _ in range(ncols):
        f=d[p]; t=f&0x0f; st=f>>4; p+=1
        nm=S(struct.unpack_from('>I',d,p)[0]); p+=4
        const=None
        if st==3:
            if t in (0,1): const=d[p]; p+=1
            elif t in (2,3): const=struct.unpack_from('>H',d,p)[0]; p+=2
            elif t in (4,5): const=struct.unpack_from('>I',d,p)[0]; p+=4
            elif t==6: const=struct.unpack_from('>f',d,p)[0]; p+=4
            elif t==10: const=S(struct.unpack_from('>I',d,p)[0]); p+=4
            elif t==11: const=('data',)+struct.unpack_from('>II',d,p); p+=8
            elif t in (8,9): const=struct.unpack_from('>Q',d,p)[0]; p+=8
        cols.append((nm,t,st,const))
    rows=[]
    for r in range(nrows):
        q=base+rows_off+r*rowsize; row={}
        for nm,t,st,const in cols:
            if st==1: row[nm]=0; continue
            if st==3: row[nm]=const; continue
            if t in(0,1): v=d[q]; q+=1
            elif t in(2,3): v=struct.unpack_from('>H',d,q)[0]; q+=2
            elif t in(4,5): v=struct.unpack_from('>I',d,q)[0]; q+=4
            elif t==6: v=struct.unpack_from('>f',d,q)[0]; q+=4
            elif t==10: v=S(struct.unpack_from('>I',d,q)[0]); q+=4
            elif t==11:
                o,s=struct.unpack_from('>II',d,q); q+=8; v=d[data+o:data+o+s]
            elif t in(8,9): v=struct.unpack_from('>Q',d,q)[0]; q+=8
            else: v=None
            row[nm]=v
        rows.append(row)
    return rows


def acb_bytes(path):
    d = Path(path).read_bytes()
    if d[:4] == b"@UTF":
        return d
    import UnityPy
    env = UnityPy.load(str(path))
    for o in env.objects:
        if o.type.name == "TextAsset":
            raw = o.get_raw_data()
            i = raw.find(b"@UTF")
            if i >= 0:
                return raw[i:]
    return None



def wave_loops(path):
    """Schleifen-Kennung der ersten Wellenform einer .acb(.bytes) (WaveformTable.LoopFlag): 2 = Schleife (Musik, Dauerton bis SE_STOP), 1 = einmal abspielen.
    True/False, None wenn die Datei fehlt oder nicht lesbar ist (dann darf nichts geschaetzt werden)."""
    try:
        d = acb_bytes(path)
        if not d: return None
        wf = utf(utf(d)[0]["WaveformTable"])
        return None if not wf else (int(wf[0]["LoopFlag"]) == 2)
    except Exception:
        return None

def cue_map(path):
    """-> {cue_nummer: wav_nummer} oder None, wenn die Datei nicht lesbar ist"""
    d = acb_bytes(path)
    if not d:
        return None
    top = utf(d)[0]
    cn = top.get("CueNameTable")
    wf = top.get("WaveformTable")
    if not isinstance(cn, (bytes, bytearray)) or not isinstance(wf, (bytes, bytearray)):
        return None
    names = utf(bytes(cn))
    nwav = len(utf(bytes(wf)))
    names = sorted(names, key=lambda r: r["CueIndex"])
    out = {}
    for r in names:
        m = CUE.search(r["CueName"])
        if m:
            out.setdefault(int(m.group(1)), r["CueIndex"] + 1)
    if not out or max(out.values()) > nwav:
        return None
    return out


def name_map(path):
    """-> {cue_name: wav_nummer} fuer ALLE Cue-Namen (auch chc_<figur>_0001 ohne _01-Endung); None, wenn nicht lesbar"""
    d = acb_bytes(path)
    if not d:
        return None
    top = utf(d)[0]
    cn = top.get("CueNameTable")
    if not isinstance(cn, (bytes, bytearray)):
        return None
    names = utf(bytes(cn))
    try:
        real = _wav_by_cue(top)
        if real and _lengths_ok(top, real) and not _lengths_ok(top, {i: i + 1 for i in real}):
            return {r["CueName"]: real.get(r["CueIndex"], r["CueIndex"] + 1) for r in names}      # nur wenn die Laengen passen UND die alte Annahme (WAV = Cue+1) nicht passt
    except Exception:
        pass
    return {r["CueName"]: r["CueIndex"] + 1 for r in names}


def _lengths_ok(top, m):
    """Pruefung: Laenge der Cue (CueTable.Length, ms) = Laenge der zugeordneten Waveform (NumSamples/SamplingRate) fuer alle Cues."""
    cue = utf(bytes(top["CueTable"])); wf = utf(bytes(top["WaveformTable"]))
    by_id = {}
    for r in wf:
        sid = r.get("StreamAwbId", 65535)
        by_id[(sid if r.get("Streaming") and sid != 65535 else r["MemoryAwbId"]) + 1] = r["NumSamples"] / float(r["SamplingRate"] or 44100) * 1000.0
    for ci, r in enumerate(cue):
        if m.get(ci) not in by_id or abs(by_id[m[ci]] - r["Length"]) > 25: return False
    return True


def _wav_by_cue(top):
    """{CueIndex: WAV-Nummer} ueber die echte Kette CueTable -> Sequence -> Track -> Synth -> Waveform (MemoryAwbId bzw. StreamAwbId).
    Die WAV-Nummer ist NICHT immer CueIndex+1 (gemessen sc_main1_1: ab Cue 43 verschoben - falsche Stimmen)."""
    def tb(n):
        v = top.get(n)
        return utf(bytes(v)) if isinstance(v, (bytes, bytearray)) and len(v) else []
    cue, seq, trk, syn, wf = tb("CueTable"), tb("SequenceTable"), tb("TrackTable"), tb("SynthTable"), tb("WaveformTable")
    if not cue or not wf:
        return None
    def wf_id(i):
        r = wf[i]; sid = r.get("StreamAwbId", 65535)
        return (sid if r.get("Streaming") and sid != 65535 else r["MemoryAwbId"]) + 1
    def syn_wf(i):
        ri = syn[i]["ReferenceItems"]; return struct.unpack(">HH", bytes(ri)[:4])[1]
    out = {}
    for ci, r in enumerate(cue):
        t_, ref = r["ReferenceType"], r["ReferenceIndex"]
        if t_ == 1: w = ref
        elif t_ == 2: w = syn_wf(ref)
        elif t_ == 3:
            ti = struct.unpack(">H", bytes(seq[ref]["TrackIndex"])[:2])[0]
            w = syn_wf(trk[ti]["EventIndex"])
        else: return None
        out[ci] = wf_id(w)
    return out


def write_cues(acb_path, out_dir):
    """Schreibt <stem>.cues.json neben die WAV-Dateien (stem wie bei game_extract: ohne .acb.bytes)."""
    m = cue_map(acb_path)
    if m is None:
        return False
    stem = Path(acb_path).name.split(".")[0]
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    (Path(out_dir) / f"{stem}.cues.json").write_text(json.dumps({str(k): v for k, v in sorted(m.items())}), encoding="utf-8")
    return True


def sync_all(resource, export, force=False):
    """Schreibt fuer alle Sprach-ACBs im resource-Ordner die Cue-Zuordnung (nur fuer neue oder geaenderte).
    Rueckgabe: (Anzahl neu geschrieben, Liste der Namen mit verschobenen Cue-Nummern)."""
    res = Path(resource) / "sound" / "native" / "adv"
    out = Path(export) / "Sound" / "sound" / "native" / "adv"
    n, shifted = 0, []
    for p in res.glob("cs_*.acb.bytes"):
        stem = p.name.split(".")[0]
        tgt = out / f"{stem}.cues.json"
        try:
            if not force and tgt.exists() and tgt.stat().st_mtime >= p.stat().st_mtime:
                continue
        except OSError:
            continue
        m = cue_map(p)
        if m is None:
            continue
        if write_cues(p, out):
            n += 1
            if any(k != v for k, v in m.items()):
                shifted.append(stem)
    return n, shifted

def hca_loop(path):
    """Schleifenpunkte der ersten Wellenform einer .acb(.bytes), gelesen aus dem HCA-Kopf der Wellenform (Chunk 'loop' + 'fmt'), in Samples der decodierten WAV (wie vgmstream/CRI):
    start = Schleifenstart-Frame*1024 + Vorlauf - Encoder-Delay, ende = (Schleifenende-Frame+1)*1024 - Nachlauf - Encoder-Delay.
    -> dict(start, end, total) wenn der Kopf einen loop-Chunk hat; dict(start=0, end=total, total) ohne loop-Chunk (ganze Wellenform); dict(loop=False, total) bei LoopFlag != 2 (einmal abspielen); None, wenn nicht lesbar / kein HCA.
    Die exportierte WAV (vgmstream: Einleitung + 2 Schleifen + 10 s Ausblenden) ist LAENGER als die Wellenform; nur die ersten 'end' Samples sind das Original.
    Die Schleife springt am Ende nach 'start' zurueck (nicht nach 0): Einleitung nur beim ersten Durchlauf."""
    try:
        d = acb_bytes(path)
        if not d: return None
        top = utf(d)[0]; wf = utf(top["WaveformTable"])
        if not wf or int(wf[0]["EncodeType"]) not in (2, 6): return None
        nsmp = int(wf[0]["NumSamples"]); ins = 0; app = 0; frm = 0; loop = None
        try:       # HCA-Kopf der Wellenform (Chunk fmt/loop); er ist die Quelle der Decoder-Laenge - NumSamples der ACB-Tabelle kann davon abweichen (z.B. se_scene_0070_01: ACB 181928, HCA 88 Frames = 89524 Samples = exportierte WAV)
            aw = bytes(top["AwbFile"]); n = struct.unpack_from("<I", aw, 8)[0]; al = struct.unpack_from("<I", aw, 12)[0]; osz = aw[5]
            wid = int(wf[0]["MemoryAwbId"]); ids = [struct.unpack_from("<H", aw, 16 + 2 * i)[0] for i in range(n)]
            k = ids.index(wid); o0 = struct.unpack_from("<I" if osz == 4 else "<H", aw, 16 + 2 * n + osz * k)[0]
            a = (o0 + al - 1) // al * al
            if struct.unpack_from(">I", aw, a)[0] & 0x7f7f7f7f != 0x48434100: raise ValueError("kein HCA")
            hs = struct.unpack_from(">H", aw, a + 6)[0]; hh = aw[a:a + hs]; pos = 8
            while pos + 4 <= hs:
                nm = (struct.unpack_from(">I", hh, pos)[0] & 0x7f7f7f7f).to_bytes(4, "big")
                if nm == b"fmt\0": frm = struct.unpack_from(">I", hh, pos + 8)[0]; ins = struct.unpack_from(">H", hh, pos + 12)[0]; app = struct.unpack_from(">H", hh, pos + 14)[0]; pos += 16
                elif nm == b"comp": pos += 16
                elif nm == b"loop": loop = struct.unpack_from(">IIHH", hh, pos + 4); pos += 16
                elif nm == b"ciph": pos += 6
                elif nm == b"ath\0": pos += 6
                elif nm == b"vbr\0": pos += 8
                elif nm == b"rva\0": pos += 8
                else: break
        except Exception:
            if int(wf[0]["LoopFlag"]) == 2: return None      # wie bisher: ohne lesbaren HCA-Kopf keine Schleifendaten
            frm = 0
        total = frm * 1024 - ins - app if frm > 0 and frm * 1024 - ins - app > 0 else nsmp
        if int(wf[0]["LoopFlag"]) != 2: return dict(loop=False, total=total)
        if loop is None: return dict(loop=True, start=0, end=total, total=total)
        ls, le, pre, post = loop
        return dict(loop=True, start=ls * 1024 + pre - ins, end=(le + 1) * 1024 - post - ins, total=total)
    except Exception:
        return None
