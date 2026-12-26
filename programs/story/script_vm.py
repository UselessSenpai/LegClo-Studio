"""Skript-VM der Story-Skripte (.evsc): Systembefehle 0-28 (Spielcode EventScriptCtrl, libil2cpp) - Spruenge, Bedingungen, lokale Variablen.
Benutzt von story_render.compile_script: liefert die Reihenfolge der tatsaechlich ausgefuehrten Datensaetze fuer eine gegebene Spielerwahl.

Belege (eigene Disassemblierung libil2cpp.so, legeclo-x_95, Stand 16.12.):
- Befehlsnummern = Reihenfolge PROC_COMMAND_SYSTEM_INSTRUCTION_FUNC_LIST (0 Add .. 7 Less, 8 LEqual, 9 Greater, 10 GEqual, 11 Equal, 12 NotEqual,
  13 Mov, .., 19 (leer), 20 GoTo, 21 End, 22 If, 23 PushStack, 24 PopStack, .., 28 (leer)); ab 29 Benutzerbefehle (opnames.json, z. B. 55 BRANCH_DISP, 56 BRANCH_RESULT).
- Datensatz-Art (1. Byte): 0 Befehl, 1 Ganzzahl, 2 Kommazahl, 3 Text, 4 Stapel-Variable (FuncList_procCommand_*). Ganzzahl = int32 an Byte 4 (procCommand_Integer 0x260B154: ldrsw [cmd+0x1c]).
- If (0x260C464): a = Arg0, b = Arg1; a == 0 -> Sprung nach b (sonst weiter).  GoTo (0x260C424): Sprung nach Arg0.
- Sprungziel: Befehlsbereich-Anfang + Arg (jumpEVSCCommand 0x260AC90: next = base + offset); base = 44 (erster Datensatz). Jedes Ziel muss auf einen Datensatz-Anfang fallen, sonst Abbruch.
- NotEqual (0x260BE68) / Equal (0x260BD90): Vergleich der beiden Argumente als Kommazahl (fcmp), Ergebnis 0/1.
- BRANCH_DISP (procCommand_UserInstructionBranchDisp 0x238D4F0): zeigt die Auswahl (Text 1, Text 2; Anzahl 1 oder 2) und ist sofort fertig;
  BRANCH_RESULT (0x238D65C): liefert den gewaehlten Index (0 = erster Text) und wartet, solange keiner gewaehlt ist (Ergebnis -1) -> Skript haelt bis zur Wahl.
- PushStack (0x260C4B4) legt eine lokale Variable an, PopStack (0x260C4E8) entfernt Arg0 Variablen; Variable -1 = zuletzt angelegte.
Nicht Belegtes (andere Systembefehle, andere Variablen-Nummern, Kommazahl-/Text-Operanden) -> Abbruch (kein Raten)."""
import struct

BASIS = 44
VERGLEICH = {7: lambda a, b: a < b, 8: lambda a, b: a <= b, 9: lambda a, b: a > b, 10: lambda a, b: a >= b, 11: lambda a, b: a == b, 12: lambda a, b: a != b}
BRANCH_DISP, BRANCH_RESULT, END = 55, 56, 21


class VMFehler(RuntimeError):
    pass


class WahlFehlt(VMFehler):
    """Das Skript braucht an dieser Stelle die Spielerwahl (Auswahlmenue)."""
    def __init__(self, menue):
        super().__init__('Choice menu (BRANCH_DISP %s): the game waits for the choice of the player' % ' / '.join(menue['texte'])); self.menue = menue


def datensaetze(d):
    """Rohe Datensaetze mit Lage: [(lage, art, op, [(typ, wert)])]; lage = Byte-Abstand ab BASIS."""
    h = struct.unpack_from('<8I', d, 12); ende = h[1]; q = BASIS; out = []
    while q < ende + BASIS:
        if d[q + 1:q + 4] != b'\xff\xff\xff': break
        art = d[q]; op, argc = struct.unpack_from('<HH', d, q + 4); wert = struct.unpack_from('<i', d, q + 4)[0]; lage = q - BASIS; q += 8; a = []
        for _ in range(argc if art == 0 else 0):
            a.append((d[q], struct.unpack_from('<i', d, q + 4)[0])); q += 8
        out.append((lage, art, op if art == 0 else wert, a))
    return out


def hat_vm(d):
    """True, wenn das Skript Systembefehle ausser END oder Werte-Datensaetze enthaelt (dann ist die VM noetig)."""
    return any((art != 0) or (op < 29 and op != END) for _, art, op, _ in datensaetze(d))


def ablauf(d, wahl, texte_von=None, max_schritte=200000):
    """Fuehrt die Systembefehle aus. wahl = Liste der Spielerwahl je Menue (Index ab 0) oder None.
    Rueckgabe (indizes, menues): indizes der ausgefuehrten Benutzerbefehle in Datei-Reihenfolge der Datensaetze; menues = [dict(index, texte, wahl)].
    texte_von(arg) -> Text eines Text-Arguments (Typ 3). Fehlt eine Wahl: WahlFehlt (mit dem Menue)."""
    R = datensaetze(d); pos = {r[0]: i for i, r in enumerate(R)}; lok = []; i = 0; aus = []; menues = []; offenes_menue = None; schritte = 0
    def sprung(z):
        if z not in pos: raise VMFehler('Jump target %d is not on a record' % z)
        return pos[z]
    while i < len(R):
        schritte += 1
        if schritte > max_schritte: raise VMFehler('Script VM: more than %d steps (loop?)' % max_schritte)
        lage, art, op, a = R[i]
        if art != 0: raise VMFehler('Value record (kind %d) at command position %d' % (art, lage))
        # Operanden-Strom: eigene Argumente, danach folgende Werte-Datensaetze
        strom = list(a); j = i + 1
        def naechstes():
            nonlocal j
            if strom: return strom.pop(0)
            if j < len(R) and R[j][1] != 0:
                art_, w_ = R[j][1], R[j][2]; j += 1
                if art_ == 1: return (1, w_)
                raise VMFehler('Operand kind %d without evidence' % art_)
            raise VMFehler('Operand missing (command %d at %d)' % (op, lage))
        def wert(tok):
            nonlocal offenes_menue
            t_, v_ = tok
            if t_ == 1: return v_
            if t_ == 4:
                if v_ != -1 or not lok: raise VMFehler('Stack variable %d not set' % v_)
                return lok[-1]
            if t_ == 0:
                oc, n = v_ & 0xFFFF, v_ >> 16
                if oc in VERGLEICH and n == 2:
                    x_ = wert(naechstes()); y_ = wert(naechstes()); return 1 if VERGLEICH[oc](float(x_), float(y_)) else 0
                if oc == BRANCH_RESULT and n == 0:
                    if offenes_menue is None: raise VMFehler('BRANCH_RESULT without BRANCH_DISP before')
                    k = len(menues)
                    if wahl is None or k >= len(wahl): raise WahlFehlt(offenes_menue)
                    w = int(wahl[k])
                    if not 0 <= w < len(offenes_menue['texte']): raise VMFehler('Choice %d outside the menu (%d texts)' % (w, len(offenes_menue['texte'])))
                    offenes_menue['wahl'] = w; menues.append(offenes_menue); offenes_menue = None; return w
                raise VMFehler('Expression with command %d (%d arguments) without evidence' % (oc, n))
            raise VMFehler('Argument type %d without evidence' % t_)
        nxt = None
        if op < 29:
            if op == END: break
            if op == 23: naechstes(); lok.append(0)
            elif op == 24:
                n_ = wert(naechstes())
                if n_ < 0 or n_ > len(lok): raise VMFehler('PopStack %d with %d variables' % (n_, len(lok)))
                del lok[len(lok) - n_:]
            elif op == 13:
                ziel = naechstes()
                if ziel[0] != 4 or ziel[1] != -1 or not lok: raise VMFehler('Mov target %s without evidence' % (ziel,))
                lok[-1] = wert(naechstes())
            elif op == 22:
                c_ = wert(naechstes()); z_ = wert(naechstes())
                if c_ == 0: nxt = sprung(z_)
            elif op == 20: nxt = sprung(wert(naechstes()))
            else: raise VMFehler('System command %d without evidence' % op)
            if strom: raise VMFehler('Command %d at %d: %d arguments left over' % (op, lage, len(strom)))
        else:
            if any(t_ in (0, 4) for t_, _ in a): raise VMFehler('User command %d with expression argument without evidence' % op)
            aus.append(i)
            if op == BRANCH_DISP:
                tx = [texte_von(v_) if texte_von else str(v_) for t_, v_ in a if t_ == 3]
                tx = [x for x in tx if x]      # Text 2 leer -> nur ein Eintrag (BranchDisp: Anzahl 1 oder 2)
                offenes_menue = dict(index=i, texte=tx, wahl=None)
        i = nxt if nxt is not None else j
    return aus, menues, R


def varianten(d, texte_von=None, hoechstens=8):
    """Alle Wahl-Folgen des Skripts (Baum durchlaufen): [(wahl, menues)]. Mehr als `hoechstens` -> VMFehler."""
    out = []; offen = [[]]
    while offen:
        w = offen.pop(0)
        try:
            _, m, _ = ablauf(d, w, texte_von); out.append((w, m))
        except WahlFehlt as ex:
            for k in range(len(ex.menue['texte'])): offen.append(w + [k])
        if len(out) + len(offen) > hoechstens: raise VMFehler('more than %d choice variants' % hoechstens)
    return out
