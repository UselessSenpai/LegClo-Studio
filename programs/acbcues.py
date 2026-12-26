"""Liest aus einer .acb(.bytes) die Cue-Namen und ordnet jeder Cue-Nummer (z. B. voice_s3_idaten_0031_01 -> 31) die Nummer der WAV-Datei zu (vgmstream: Subsong-Reihenfolge).
Wichtig bei Szenen, in denen eine Cue-Nummer ausgelassen wird: dann ist WAV-Nummer != Cue-Nummer."""
__version__ = "0.1.0"
import json, os, re, struct, threading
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
            elif t==8: const=struct.unpack_from('>f',d,p)[0]; p+=4
            elif t==10: const=S(struct.unpack_from('>I',d,p)[0]); p+=4
            elif t==11: const=('data',)+struct.unpack_from('>II',d,p); p+=8
            elif t in (6,7): const=struct.unpack_from('>Q',d,p)[0]; p+=8
            elif t==9: const=struct.unpack_from('>d',d,p)[0]; p+=8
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
            elif t==8: v=struct.unpack_from('>f',d,q)[0]; q+=4
            elif t==10: v=S(struct.unpack_from('>I',d,q)[0]); q+=4
            elif t==11:
                o,s=struct.unpack_from('>II',d,q); q+=8; v=d[data+o:data+o+s]
            elif t in(6,7): v=struct.unpack_from('>Q',d,q)[0]; q+=8
            elif t==9: v=struct.unpack_from('>d',d,q)[0]; q+=8
            else: v=None
            row[nm]=v
        rows.append(row)
    return rows


_ACB = {}; _ACB_LOCK = threading.Lock()


def acb_bytes(path):
    """Content of an .acb(.bytes); the files used last are kept, a scene asks for the same file many times."""
    st = os.stat(path); k = (str(path), st.st_mtime_ns, st.st_size)
    with _ACB_LOCK:
        if k in _ACB: d = _ACB[k] = _ACB.pop(k); return d
    d = _acb_bytes(path)
    with _ACB_LOCK:
        _ACB[k] = d
        while len(_ACB) > 40: _ACB.pop(next(iter(_ACB)))
    return d


def _acb_bytes(path):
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
        if ci not in m and r["ReferenceType"] not in (1, 2, 3): continue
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
    ev = tb("TrackEventTable"); out = {}
    def synth_of(ti):      # the event list of the track names the synth ("note on", command 2000/2003: type 2 = synth, number); EventIndex itself is not always the number of the synth (se_bui.acb)
        i = trk[ti]["EventIndex"]
        if not ev: return i
        on = [struct.unpack(">HH", x[:4]) for c, x in _commands(ev[i]["Command"]) if c in (2000, 2003)]
        if len(on) != 1 or on[0][0] != 2: raise ValueError("event list of the track")
        return on[0][1]
    for ci, r in enumerate(cue):
        t_, ref = r["ReferenceType"], r["ReferenceIndex"]
        try:
            if t_ == 1: w = ref
            elif t_ == 2: w = syn_wf(ref)
            elif t_ == 3: w = syn_wf(synth_of(struct.unpack(">H", bytes(seq[ref]["TrackIndex"])[:2])[0]))
            else: continue
            out[ci] = wf_id(w)
        except (ValueError, IndexError, struct.error): continue      # cue with another structure: no number
    return out


def _commands(b):
    """Command list of a sequence/track/synth: [(code, data)] (code 2 bytes, length 1 byte, data)."""
    out, p = [], 0
    while p + 3 <= len(b):
        c, n = struct.unpack_from(">HB", b, p); out.append((c, bytes(b[p + 3:p + 3 + n]))); p += 3 + n
    return out


_BUS = {}
def bus_levels(acb_path):
    """{name of the mixer bus: volume with which it arrives at the output}, None for a bus with effect; from the mixer setting of the game (sound/native/alter.acf, DspBusSetting_0, attached when the ACF is registered: libcri 0xdc0e4).
    Volume of the bus x level of its link to MasterOut x volume of MasterOut. The music is sent to BUS3 (0.79) and not to MasterOut."""
    f = Path(acb_path).parent.parent / "alter.acf.bytes"; key = str(f)
    if key in _BUS: return _BUS[key]
    r = None
    try:
        top = utf(acb_bytes(f))[0]; tb = lambda n: utf(bytes(top[n])); nm = [x["StringValue"] for x in tb("BusNameTable")]; lk = tb("BusLinkTable"); bs = tb("BusTable"); r = {}
        if len(tb("DspSettingTable")) != 1: raise ValueError("mixer settings")
        ma = next(x for x in bs if nm[x["BusNameIndex"]] == "MasterOut")
        ok = lambda x: x["NumFxs"] == 0 and x["Pan3dVolume"] == 1 and x["Pan3dAngle"] == 0 and x["Pan3dDistance"] == 1
        for x in bs:
            n = nm[x["BusNameIndex"]]
            if x["NumFxs"] == 1 and x["NumBusLinks"] == 1:      # bus with the reverb: (settings, volume behind it) under the name with "+"; without it the bus is not known
                fx = tb("DspFxTable")[x["StartFxIndex"]]; l = lk[x["StartBusLinkIndex"]]
                if fx["DspName"] == "CRIWARE/Reverb" and not fx["Bypass"] and fx["NumParameters"] == 5 and ok(dict(x, NumFxs=0)) and nm[l["BusNameIndex"]] == "MasterOut":
                    r[n + "+"] = (struct.unpack(">5f", bytes(fx["Parameters"])), float(x["Volume"]) * float(l["SendLevel"]) * float(ma["Volume"]))
            if x is ma: r[n] = float(x["Volume"]) if ok(x) else None; continue
            l = lk[x["StartBusLinkIndex"]] if x["NumBusLinks"] == 1 else None
            r[n] = float(x["Volume"]) * float(l["SendLevel"]) * float(ma["Volume"]) if ok(x) and ok(ma) and l is not None and nm[l["BusNameIndex"]] == "MasterOut" else None
    except Exception:
        r = None
    _BUS[key] = r
    return r


def _bus(acb_path, top, commands):
    """Volume by the sends of a sequence to the mixer buses (command 111: name number, level / 10000; libcri 0x77ff4); without the command: all to MasterOut."""
    x = [struct.unpack(">HH", d[:4]) for c, d in commands if c == 111]; g = bus_levels(acb_path)
    if g is None: raise ValueError("mixer setting (alter.acf) not readable")
    if not x: return g["MasterOut"]
    nm = [v["StringValue"] for v in utf(bytes(top["StringValueTable"]))]; s = 0.0
    for i, lv in x:
        if lv: s += lv / 10000.0 * g[nm[i]]      # a bus with effect is None -> TypeError -> not readable
    return s


_VOLUMES = {}
def wave_volumes(path):
    """{number of the WAV file: volume of its cue with mixer bus (1.0 = unchanged)}, None if not readable.
    Evidence: libcri_ware_unity.so 0x79600: command 87 (2 bytes) = volume in percent, multiplied with the volume so far; AcbVolume = volume of the whole cue sheet. The music of the game uses it (bgm_scene_0001: 75 %), some sound effects too.
    Command 89 (random volume) is refused; a cue with several tracks is refused (None as value) - no estimate."""
    key = str(path)
    if key in _VOLUMES: return _VOLUMES[key]
    r = None
    try:
        d = acb_bytes(path); top = utf(d)[0]
        tb = lambda n: utf(bytes(top[n])) if isinstance(top.get(n), (bytes, bytearray)) and len(top[n]) else []
        cue, seq, trk, syn = tb("CueTable"), tb("SequenceTable"), tb("TrackTable"), tb("SynthTable"); num = _wav_by_cue(top) or {}; r = {}
        cmd = {k: tb(k) for k in ("SeqCommandTable", "TrackCommandTable", "SynthCommandTable", "TrackEventTable", "CommandTable")}
        def vol(tab, row):      # product of the volume commands of one object
            i = row.get("CommandIndex", 65535); rows = cmd[tab] or cmd["CommandTable"]; v = 1.0
            for c, x in (_commands(rows[i]["Command"]) if i < len(rows) else []):
                if c == 89: return None
                if c == 87: v *= struct.unpack(">H", x[:2])[0] / 100.0
            return v
        for ci, q in enumerate(cue):
            if ci not in num: continue
            v = [float(top.get("AcbVolume", 1.0))]
            if q["ReferenceType"] == 3:
                s = seq[q["ReferenceIndex"]]; sc = cmd["SeqCommandTable"] or cmd["CommandTable"]; i = s.get("CommandIndex", 65535)
                try: v.append(_bus(path, top, _commands(sc[i]["Command"]) if i < len(sc) else []))
                except (TypeError, KeyError, IndexError): v.append(None)
                v.append(vol("SeqCommandTable", s) if s["NumTracks"] == 1 else None)
                if s["NumTracks"] == 1: v.append(vol("TrackCommandTable", trk[struct.unpack(">H", bytes(s["TrackIndex"])[:2])[0]]))
            f = None if None in v else 1.0
            for x in v: f = f * x if f is not None else None
            if num[ci] in r and r[num[ci]] != f: f = None      # two cues with different volume share one waveform: not clear from the file name
            r[num[ci]] = f
    except Exception:
        r = None
    _VOLUMES[key] = r
    return r


def layers(path):
    """Sound that a cue sheet with ONE cue starts: [dict(n=number of the WAV file, delay=s, volume, attack=s, cents)], None if anything in it is not known.
    A cue can have several tracks that play together, and a track several sounds one after the other (se_scene_0056_01, se_scene_0136_01).
    Evidence (libcri_ware_unity.so): event 2000 = start of a synth, 2001 = wait in ms (cue length in the sheet = delay + length of the last sound); commands 0x77620: 87 = volume in percent, 5 = pitch in cents (criAtomExPlayer_SetPitch),
    36 = attack of the envelope in ms (SetEnvelopeAttackTime; curve 0 = linear). Without effect on the sound: 34 priority, 40 release (only heard after a stop without fader), 65 category, 68/69 distance, 79 limit per cue, 111 bus, 117 loop limit, 121 highest pitch."""
    try:
        top = utf(acb_bytes(path))[0]; tb = lambda n: utf(bytes(top[n])) if isinstance(top.get(n), (bytes, bytearray)) and len(top[n]) else []
        cue, seq, trk, syn, wf, ev = (tb(n) for n in ("CueTable", "SequenceTable", "TrackTable", "SynthTable", "WaveformTable", "TrackEventTable"))
        if len(cue) != 1 or cue[0]["ReferenceType"] != 3: return None
        def par(tab, row, base):
            i = row.get("CommandIndex", 65535); rows = tb(tab); r = dict(base)
            for c, x in (_commands(rows[i]["Command"]) if i < len(rows) else []):
                if c == 87: r["volume"] *= struct.unpack(">H", x[:2])[0] / 100.0
                elif c == 5: r["cents"] += struct.unpack(">h", x[:2])[0]
                elif c == 36 and x[2] == 0: r["attack"] = struct.unpack(">H", x[:2])[0] / 1000.0
                elif c not in (34, 40, 65, 68, 69, 79, 111, 117, 121): raise ValueError("command %d" % c)
            return r
        sq = seq[cue[0]["ReferenceIndex"]]; p0 = par("SeqCommandTable", sq, dict(volume=float(top.get("AcbVolume", 1.0)), cents=0, attack=0.0)); out = []; sc = tb("SeqCommandTable"); i = sq.get("CommandIndex", 65535); p0["volume"] *= _bus(path, top, _commands(sc[i]["Command"]) if i < len(sc) else [])
        for i in range(sq["NumTracks"]):
            t = trk[struct.unpack_from(">H", bytes(sq["TrackIndex"]), 2 * i)[0]]; p1 = par("TrackCommandTable", t, p0); at = 0.0
            for c, x in _commands(ev[t["EventIndex"]]["Command"]):
                if c == 0: break
                if c == 2001: at += struct.unpack(">I", x)[0] / 1000.0
                elif c == 2000 and struct.unpack(">H", x[:2])[0] == 2:
                    y = syn[struct.unpack(">H", x[2:4])[0]]; it = struct.unpack(">%dH" % (len(y["ReferenceItems"]) // 2), bytes(y["ReferenceItems"]))
                    if len(it) != 2 or it[0] != 1: return None      # not exactly one waveform
                    w = wf[it[1]]; sid = w.get("StreamAwbId", 65535)
                    out.append(dict(par("SynthCommandTable", y, p1), delay=at, n=(sid if w.get("Streaming") and sid != 65535 else w["MemoryAwbId"]) + 1))
                else: return None
        return out or None
    except Exception:
        return None


def one_shot(path, cue):
    """(WAV number, volume, length in s) of a cue that plays exactly one waveform once; ValueError if it is anything else or the length does not fit."""
    top = utf(acb_bytes(path))[0]; names = {r["CueName"]: r["CueIndex"] for r in utf(bytes(top["CueNameTable"]))}
    if cue not in names: raise ValueError("cue %s not in %s" % (cue, Path(path).name))
    n = (_wav_by_cue(top) or {}).get(names[cue]); v = (wave_volumes(path) or {}).get(n); q = utf(bytes(top["CueTable"]))[names[cue]]
    for w in utf(bytes(top["WaveformTable"])):
        sid = w.get("StreamAwbId", 65535)
        if (sid if w.get("Streaming") and sid != 65535 else w["MemoryAwbId"]) + 1 == n:
            ms = w["NumSamples"] / float(w["SamplingRate"]) * 1000.0
            if v is None or int(w["LoopFlag"]) == 2 or abs(ms - q["Length"]) > 25: break
            return n, v, ms / 1000.0
    raise ValueError("cue %s of %s is not a single sound that plays once" % (cue, Path(path).name))


def battle_cue(path, cue):
    """Cue of a character sheet (chb_*.acb): dict(n=number of the WAV file, volume, wet=[(reverb settings, volume)], category 1 = sound effect / 2 = voice, length s); None if the sheet has no such cue, ValueError if anything in it is not known.
    One track with one waveform that plays once; volume and buses as in layers(); the send to a bus with reverb is kept apart (reverb.py)."""
    top = utf(acb_bytes(path))[0]; tb = lambda n: utf(bytes(top[n])) if isinstance(top.get(n), (bytes, bytearray)) and len(top[n]) else []
    names = {r["CueName"]: r["CueIndex"] for r in tb("CueNameTable")}
    if cue not in names: return None
    q = tb("CueTable")[names[cue]]; n = (_wav_by_cue(top) or {}).get(names[cue]); bad = ValueError("cue %s of %s: structure not known" % (cue, Path(path).name))
    if q["ReferenceType"] != 3 or n is None: raise bad
    sq = tb("SequenceTable")[q["ReferenceIndex"]]; g = bus_levels(path); nm = [v["StringValue"] for v in tb("StringValueTable")]
    if sq["NumTracks"] != 1 or g is None: raise bad
    t = tb("TrackTable")[struct.unpack(">H", bytes(sq["TrackIndex"])[:2])[0]]; ev = _commands(tb("TrackEventTable")[t["EventIndex"]]["Command"])
    if [c for c, _ in ev] not in ([2000], [2000, 0]): raise bad
    y = tb("SynthTable")[struct.unpack(">H", ev[0][1][2:4])[0]]; r = dict(n=n, volume=float(top.get("AcbVolume", 1.0)), wet=[], category=None); sends = []
    for tab, row in (("SeqCommandTable", sq), ("TrackCommandTable", t), ("SynthCommandTable", y)):
        rows = tb(tab); i = row.get("CommandIndex", 65535)
        for c, x in (_commands(rows[i]["Command"]) if i < len(rows) else []):
            if c == 87: r["volume"] *= struct.unpack(">H", x[:2])[0] / 100.0
            elif c == 65: r["category"] = struct.unpack(">I", x[:4])[0]
            elif c == 111: sends.append(struct.unpack(">HH", x[:4]))
            elif c not in (0, 34, 40, 68, 69, 79, 117, 121): raise ValueError("cue %s of %s: command %d not known" % (cue, Path(path).name, c))
    dry = 0.0 if sends else g["MasterOut"]
    for i, lv in sends:
        if not lv: continue
        if g.get(nm[i]) is not None: dry += lv / 10000.0 * g[nm[i]]
        elif nm[i] + "+" in g: r["wet"].append((g[nm[i] + "+"][0], r["volume"] * lv / 10000.0 * g[nm[i] + "+"][1]))
        else: raise bad
    r["volume"] *= dry
    w = next(x for x in tb("WaveformTable") if (x["StreamAwbId"] if x.get("Streaming") and x.get("StreamAwbId", 65535) != 65535 else x["MemoryAwbId"]) + 1 == n)
    if int(w["LoopFlag"]) == 2 or r["category"] not in (1, 2): raise bad
    r["length"] = w["NumSamples"] / float(w["SamplingRate"]); return r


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
        nsmp = int(wf[0]["NumSamples"]); rate = int(wf[0]["SamplingRate"]); ins = 0; app = 0; frm = 0; loop = None
        try:       # HCA-Kopf der Wellenform (Chunk fmt/loop); er ist die Quelle der Decoder-Laenge - NumSamples der ACB-Tabelle kann davon abweichen (z.B. se_scene_0070_01: ACB 181928, HCA 88 Frames = 89524 Samples = exportierte WAV)
            aw = bytes(top["AwbFile"]); n = struct.unpack_from("<I", aw, 8)[0]; al = struct.unpack_from("<I", aw, 12)[0]; osz = aw[5]; isz = aw[6]; u = {2: "<H", 4: "<I"}      # size of a place and of a number: some banks (bgm_scene_0030) have numbers with 4 bytes
            wid = int(wf[0]["MemoryAwbId"]); ids = [struct.unpack_from(u[isz], aw, 16 + isz * i)[0] for i in range(n)]
            k = ids.index(wid); o0 = struct.unpack_from(u[osz], aw, 16 + isz * n + osz * k)[0]
            a = (o0 + al - 1) // al * al
            if struct.unpack_from(">I", aw, a)[0] & 0x7f7f7f7f != 0x48434100: raise ValueError("not HCA")
            hs = struct.unpack_from(">H", aw, a + 6)[0]; hh = aw[a:a + hs]; pos = 8
            while pos + 4 <= hs:
                nm = (struct.unpack_from(">I", hh, pos)[0] & 0x7f7f7f7f).to_bytes(4, "big")
                if nm == b"fmt\0": rate = struct.unpack_from(">I", hh, pos + 4)[0] & 0xFFFFFF; frm = struct.unpack_from(">I", hh, pos + 8)[0]; ins = struct.unpack_from(">H", hh, pos + 12)[0]; app = struct.unpack_from(">H", hh, pos + 14)[0]; pos += 16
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
        if int(wf[0]["LoopFlag"]) != 2: return dict(loop=False, total=total, rate=rate)
        if loop is None: return dict(loop=True, start=0, end=total, total=total, rate=rate)
        ls, le, pre, post = loop
        return dict(loop=True, start=ls * 1024 + pre - ins, end=(le + 1) * 1024 - post - ins, total=total, rate=rate)
    except Exception:
        return None
