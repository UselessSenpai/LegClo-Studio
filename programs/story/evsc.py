import struct,sys
def parse(path):
    path=video_pfad(path)      # Videoerstellung: Befehle aus dem japanischen Skript, Text aus dem englischen (s. video_pfad)
    d=open(path,'rb').read()
    hdr=struct.unpack_from('<8I',d,12)
    ncmd,pool0=hdr[0],hdr[1]
    p=d.find(b'\xff\xff\xff\x26')-1 if False else 44
    recs=[]
    while p<pool0+ 44 and len(recs)<ncmd*4:
        if d[p+1:p+4]!=b'\xff\xff\xff': break
        op,argc=struct.unpack_from('<HH',d,p+4); p+=8
        a=[]
        for i in range(argc):
            t=d[p]; v=struct.unpack_from('<i',d,p+4)[0]; a.append((t,v)); p+=8
        recs.append((op,a))
    return d,hdr,recs,p
def S(d,base,off):
    e=d.find(b'\0',base+off); return d[base+off:e].decode('utf8','replace')

import re, os
from pathlib import Path
_CJK=re.compile(r'[\u3040-\u30ff\uff66-\uff9f\u3400-\u4dbf\u4e00-\u9fff]')


_SUF=re.compile(r'_(\d{4})(?:_\d\d)?$')


class NichtZuordenbar(RuntimeError):
    pass


def _records(d):
    h=struct.unpack_from('<8I',d,12); p=h[1]; q=44; recs=[]
    while q<p:
        if d[q+1:q+4]!=b'\xff\xff\xff': break
        op,argc=struct.unpack_from('<HH',d,q+4); q+=8; a=[]
        for i in range(argc):
            t=d[q]; v=struct.unpack_from('<i',d,q+4)[0]; a.append((t,S(d,p,v) if t==3 else v)); q+=8
        recs.append((op,a))
    return h,p,recs


def _stimmschluessel(a):
    """Schluessel einer Textzeile zum Zuordnen: Nummer der Stimme (z. B. _0036_01); Spielfigur: immer gleich; ohne Stimme: leer."""
    if len(a)<6 or a[5][0]!=3 or not a[5][1]: return ''
    if a[4][1]=='chc_shujinkou' and a[5][1].lower().startswith('chc_shujinkou'): return 'shujinkou'
    m=_SUF.search(a[5][1]); return m.group(0) if m else a[5][1].lower()


def zusammenfuehren(jp,en):
    """Japanisches Skript (Befehle, Zeiten, Ressourcen) + englischer Text -> neues EVSC (Bytes). Jede Zeile (READ_MESSAGE: Sprechername und Text) kommt aus dem englischen Skript; sonst aendert sich nichts.
    Nicht eindeutig zuordenbar (andere Zeilenzahl, andere Stimme) -> NichtZuordenbar (kein Raten). Rueckgabe (Bytes, Anzahl ersetzter Texte, Unterschiede in den Befehlen)."""
    hj,pj,rj=_records(jp); he,pe,re_=_records(en)
    ij=[i for i,(op,a) in enumerate(rj) if len(a)>=2 and a[0][0]==3 and a[1][0]==3 and op==_rm_op(rj)]
    ie=[i for i,(op,a) in enumerate(re_) if len(a)>=2 and a[0][0]==3 and a[1][0]==3 and op==_rm_op(re_)]
    if len(ij)==len(ie): paare=list(zip(ij,ie))
    else:      # andere Zeilenzahl: nur zuordenbar, wenn Global NUR Zeilen MIT Stimme hinzugefuegt hat und alle anderen Zeilen in gleicher Reihenfolge dieselbe Stimme tragen (eindeutig); die zusaetzliche Zeile gibt es im japanischen Original nicht und entfaellt
        if len(ie)<len(ij): raise NichtZuordenbar('different number of lines: Japanese %d, English %d' % (len(ij),len(ie)))
        import difflib
        kj=[_stimmschluessel(rj[x][1]) for x in ij]; ke=[_stimmschluessel(re_[y][1]) for y in ie]
        paare=[]
        for tag,i1,i2,j1,j2 in difflib.SequenceMatcher(None,kj,ke,autojunk=False).get_opcodes():
            if tag=='equal': paare+=list(zip(ij[i1:i2],ie[j1:j2]))
            elif tag=='insert' and all(ke[k] and ke[k]!='shujinkou' for k in range(j1,j2)): continue      # nur eindeutige Stimmen (keine Spielfigur-Rufe, keine stummen Zeilen: dort laege die Position nicht fest)
            else: raise NichtZuordenbar('different number of lines: Japanese %d, English %d (lines cannot be matched clearly)' % (len(ij),len(ie)))
        if len(paare)!=len(ij): raise NichtZuordenbar('different number of lines: Japanese %d, English %d' % (len(ij),len(ie)))
    ersetzt=0; ers={}
    for x,y in paare:
        aj,ae=rj[x][1],re_[y][1]
        if len(aj)!=len(ae): raise NichtZuordenbar('line %d: different number of arguments' % x)
        if len(aj)>5 and aj[5][0]==3 and ae[5][0]==3 and aj[5][1] and ae[5][1] and aj[5][1]!=ae[5][1]:
            sj,se=_SUF.search(aj[5][1]),_SUF.search(ae[5][1])
            if aj[4][1]==ae[4][1]=='chc_shujinkou' and aj[5][1].lower().startswith('chc_shujinkou') and ae[5][1].lower().startswith('chc_shujinkou'): pass      # Stimme der Spielfigur (Ruf/Laut): Global hat eine andere Aufnahme gewaehlt (Zeile gleich, z. B. 'Haa!' _0013 / _0015); es gilt die japanische Cue
            elif not (sj and se and sj.group(0)==se.group(0)): raise NichtZuordenbar('line %d: different voice (%s / %s)' % (x,aj[5][1],ae[5][1]))
            # Global hat die Stimmdatei nur umbenannt (gleiche Zeile, gleiche Nummer, z. B. sildra -> Syldra): es bleibt der japanische Name (so liegen die Dateien im resource-Ordner: chc_sildra.acb)
        for k in (0,1):
            ers[(x,k)]=ae[k][1]
        if not aj[0][1] and ae[0][1]: ers[(x,0)]=''      # japanisches Original ohne Sprecher (Erzaehlerzeile) behaelt das leere Namensschild; ein Sprechername nur im englischen Skript ist ein Uebersetzungs-/Exportfehler (cs_sariel_mizugi_03 Zeile 57: Erzaehlertext ueber Sariel, im englischen mit 'Sariel' als Sprecher)
    gleich_struktur=[op for op,_ in rj]==[op for op,_ in re_] and all(len(a)==len(b) for (_,a),(_,b) in zip(rj,re_))
    if gleich_struktur:      # sonstige japanische Texte (nicht Zeilen) ersetzen, wenn der englische Gegenstueck-Eintrag Text ohne Kana/Ideogramme ist
        for i,((_,a),(_,b)) in enumerate(zip(rj,re_)):
            for k,((t1,v1),(t2,v2)) in enumerate(zip(a,b)):
                if t1==3 and t2==3 and (i,k) not in ers and _CJK.search(v1) and not _CJK.search(v2): ers[(i,k)]=v2
    unterschiede=0
    if gleich_struktur:
        for i,((_,a),(_,b)) in enumerate(zip(rj,re_)):
            for (t1,v1),(t2,v2) in zip(a,b):
                if t1!=3 and v1!=v2: unterschiede+=1
    else: unterschiede=-1      # Aufbau verschieden (nur Zeilen zugeordnet)
    out=bytearray(jp[:pj]); pool=bytearray(); q=44
    for i,(op,a) in enumerate(rj):
        q+=8
        for k,(t,v) in enumerate(a):
            if t==3:
                s=ers.get((i,k),v)
                if s!=v: ersetzt+=1
                struct.pack_into('<i',out,q+4,len(pool)); b=s.encode('utf8')+b'\0'; b+=b'\0'*((-len(b))%4); pool+=b
            q+=8
    h=list(hj); h[2]=len(pool); h[3]=h[5]=pj+len(pool); struct.pack_into('<8I',out,12,*h)
    return bytes(out+pool),ersetzt,unterschiede


def _rm_op(recs):
    """Befehlsnummer von READ_MESSAGE: der haeufigste Befehl mit zwei Textargumenten am Anfang."""
    from collections import Counter
    c=Counter(op for op,a in recs if len(a)>=6 and a[0][0]==3 and a[1][0]==3 and a[4][0]==3 and a[5][0]==3)
    return c.most_common(1)[0][0] if c else -1


def _englisch(recs):
    op=_rm_op(recs); t=[a[1][1] for o,a in recs if o==op and len(a)>=2 and a[1][0]==3]
    return bool(t) and not any(_CJK.search(x) for x in t) and any(re.search(r'[A-Za-z]{3}',x) for x in t)


_MERGE_STAND='4'      # bei jeder Aenderung an zusammenfuehren() erhoehen: aeltere Dateien in Skripte_Video werden dann neu erzeugt (6.3.62 hatte englische Stimmnamen eingetragen; 4: leerer japanischer Sprecher bleibt leer, 6.3.73)
_stand_ok=set()
def _stand_pruefen(ordner):
    """Skripte_Video ist nur ein Zwischenspeicher: stammt er aus einer anderen Fassung der Zusammenfuehrung, wird er geleert (die Dateien entstehen beim Rendern neu)."""
    k=str(ordner)
    if k in _stand_ok: return
    marke=Path(ordner)/'_stand.txt'
    try:
        alt=marke.read_text(encoding='utf8').strip() if marke.is_file() else None
        if alt!=_MERGE_STAND:
            Path(ordner).mkdir(parents=True,exist_ok=True)
            for f in Path(ordner).glob('*.evsc'):
                try: f.unlink()
                except OSError: pass
            marke.write_text(_MERGE_STAND,encoding='utf8')
    except OSError: pass
    _stand_ok.add(k)


def video_pfad(path):
    """Pfad des Skripts fuer die VIDEOERSTELLUNG. Liegt neben <Projekt>\\Export\\Text\\adv\\scenario\\X.evsc (englischer Text) ein japanisches Original in <Projekt>\\Skripte_JP\\X.evsc,
    entsteht (bei Bedarf neu) <Projekt>\\Skripte_Video\\X.evsc = japanische Befehle + englischer Text; sonst bleibt der Pfad unveraendert. Abschalten: LEGECLO_SCRIPT_JP=0."""
    if os.environ.get('LEGECLO_SCRIPT_JP','1')=='0': return path
    p=Path(path)
    try:
        if p.parent.name!='scenario' or p.parents[2].name!='Text' or p.parents[3].name!='Export': return path
        root=p.parents[4]
    except IndexError: return path
    jp=root/'Skripte_JP'/p.name
    if not jp.is_file(): return path
    ziel=root/'Skripte_Video'/p.name
    _stand_pruefen(ziel.parent)
    try:
        if ziel.is_file() and ziel.stat().st_mtime>=max(p.stat().st_mtime,jp.stat().st_mtime): return str(ziel)
    except OSError: pass
    en=p.read_bytes()
    if not _englisch(_records(en)[2]): return path      # Skript ist selbst nicht englisch (nur japanisch vorhanden): nichts zu verbinden
    try: neu,n,u=zusammenfuehren(jp.read_bytes(),en)
    except NichtZuordenbar as ex: raise NichtZuordenbar('%s: Japanese commands and English text cannot be matched (%s) - no clip' % (p.stem,ex))
    ziel.parent.mkdir(parents=True,exist_ok=True); tmp=ziel.with_suffix('.tmp'); tmp.write_bytes(neu); os.replace(tmp,ziel)
    return str(ziel)


if __name__=='__main__':
    d,h,r,p=parse(sys.argv[1]); print(h,len(r),p, d[p-4:p+40])
