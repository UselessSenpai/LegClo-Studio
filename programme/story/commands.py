"""Befehlsregister des Story-Renderers: EIN Ort, der fuer JEDEN Skriptbefehl festlegt, ob und wie er behandelt wird.
Die Pruefung (scene_check.py) arbeitet szenen-unabhaengig darauf: ein Befehl, der hier fehlt oder auf 'O' steht, sperrt jede Szene, die ihn benutzt
(kein stilles Ueberspringen). Neue Szene / neuer "Von Anfang An"-Schnipsel = nur dieselbe Pruefung, keine Sonderlogik.

Eintrag: name -> (Status, Stufe, Belege, Zeitverhalten)
  Status  B = Verhalten aus Spielcode/Spieldaten belegt und im Renderer umgesetzt;  O = nicht umgesetzt/nicht belegt (Szene gesperrt)
  Stufe   1 Text/Ton/Blenden, 2 Figuren/Standbilder/Film, 3 Effekte/Kamera/Bewegung, 4 Kampfkarte  (Ausgabe-Aufwand der Szene = hoechste Stufe)
  Belege  Schluessel aus belege.R, die dieser Befehl braucht (jeder muss B sein)
  Zeit    wann das Skript auf den Befehl wartet (Kurztext, Quelle im Spielcode)
Die Zahl vor 'END' (Op 21) ist das Skriptende."""

B, O = 'B', 'O'

BEFEHLE = {
    # --- Stufe 1: Text, Ton, Blenden ---
    'END':                        (B, 1, (), 'Skriptende (Op 21, ohne Argumente)'),
    'NOP':                        (B, 1, (), 'keine Wirkung'),
    'BRANCH_DISP':                (B, 1, (), 'Auswahlmenue (procCommand_UserInstructionBranchDisp 0x238D4F0, sofort fertig); BRANCH_RESULT (0x238D65C) wartet auf die Spielerwahl; Spruenge/Variablen: script_vm.py. Wahl noetig (story_build --wahl / Watch in Echtzeit), sonst kein Clip'),
    'READ_MESSAGE':               (B, 1, ('TEXTZEIT', 'VOICE_GAP'), 'wartet bis Text UND Stimme fertig (isEndVoice)'),
    'MESSAGE_WINDOW_DISP_SWITCH': (B, 1, (), 'Fensteranimation WIN_ANIM beim Oeffnen'),
    'WAIT_WORK':                  (B, 1, ('EPISODE_WARTEN',), 'wartet Round(ms*60/1000) Frames (changeMillisecToFrame)'),
    'OPEN_EPISODE':               (B, 1, ('KAPITELKARTE', 'EPISODE_WARTEN', 'EPISODE_BLENDE'), 'Flag 0 = wartet 1 Frame (UIFade-Ebene Alpha 0->0, unsichtbar; Beleg EPISODE_BLENDE)'),
    'CLOSE_EPISODE':              (B, 1, ('EPISODE_WARTEN', 'EPISODE_BLENDE'), 'Schwarzblende (UIFade-Ebene, Alpha 0->1 linear ueber Frames); Flag 0 = wartet bis Blende fertig; stopVoiceAll (Beleg EPISODE_BLENDE)'),
    'MESSAGE_WINDOW_TYPE':        (B, 1, ('LADEZEIT',), 'procCommand_UserInstructionSetMessageWindowType (0x238f990): LoadWindowImage, wartet auf IsLoadingWindowImage (Ladezeit 0), SetWindowImage; das Spielfenster wird im Video nicht gezeigt (Untertitel vom Studio)'),
    'MESSAGE_WINDOW_TYPE_RESET':  (B, 1, (), 'procCommand_UserInstructionResetMessageWindowType (0x238fad4): ResetWindowImage, sofort; Spielfenster wird im Video nicht gezeigt'),
    'FILE_PRELOAD':               (B, 1, ('LADEZEIT',), 'laedt nur vor, keine Darstellung'),
    'FILE_LOAD':                  (B, 1, ('LADEZEIT',), 'procCommand_UserInstructionFileLoad (libil2cpp 0x238def0): 3. Arg != 0 = sofort fertig, sonst wartet bis isEndFileLoad = Ladezeit des Geraets; keine Darstellung'),
    'BG_DISP':                    (B, 1, ('BGZ', 'EPISODE_WARTEN'), 'merkt nur die ID; Wechsel beim naechsten DISP_EXECUTION'),
    'BGM_START':                  (B, 1, (), 'procCommand_UserInstructionBgmStart gibt sofort 1 zurueck: kein Warten'),
    'BGM_STOP':                   (B, 1, (), 'procCommand_UserInstructionBgmStop gibt sofort 1 zurueck: kein Warten (ms = Ausblenden)'),
    'SE_START':                   (B, 1, (), 'procCommand_UserInstructionSeStart gibt sofort 1 zurueck: kein Warten'),
    'SE_STOP':                    (B, 1, (), 'procCommand_UserInstructionSeStop gibt sofort 1 zurueck: kein Warten (ms = Ausblenden des Tons)'),
    'BLACK_OUT':                  (B, 1, ('BLENDE',), 'Flag 0 = wartet ms'),
    'BLACK_IN':                   (B, 1, ('BLENDE',), 'Flag 0 = wartet ms'),
    'WHITE_OUT':                  (B, 1, ('BLENDE',), 'Flag 0 = wartet ms'),
    'WHITE_IN':                   (B, 1, ('BLENDE',), 'Flag 0 = wartet ms'),
    'COLOR_OUT':                  (B, 1, ('BLENDE',), 'procCommand_UserInstructionColorFadeOut (0x2390308): (ms, R, G, B, Alpha %, Flag), Flag 0 = wartet ms; wie BLACK_OUT mit eigener Farbe und maxAlpha = Alpha/100'),
    'COLOR_IN':                   (B, 1, ('BLENDE',), 'procCommand_UserInstructionColorFadeIn (0x2390104): (ms, R, G, B, Alpha %, Flag), Flag 0 = wartet ms; wie BLACK_IN mit eigener Farbe und maxAlpha = Alpha/100'),
    'COLOR_OUT_H':                (B, 1, ('BLENDE_WIPE',), 'Flag 0 = wartet ms'),
    'COLOR_IN_H':                 (B, 1, ('BLENDE_WIPE',), 'Flag 0 = wartet ms'),
    # --- Stufe 2: Figuren, Standbilder, Film ---
    'CHARA_DISP_REGISTRATION':    (B, 2, ('K', 'Y0'), 'nur Vormerkung bis DISP_EXECUTION'),
    'DISP_EXECUTION':             (B, 2, ('K', 'Y0', 'ANIM_EIN'), 'wartet ms (3. Arg != 0: nicht)'),
    'CHARA_OUT':                  (B, 2, ('ANIM_AUS',), 'Flag 0 = wartet ms'),
    'TALK_BRIGHTNESS':            (B, 2, ('DIM',), 'sofort'),
    'ALTER_CHANGE_CHARA_ATTACHMENT': (B, 2, (), 'sofort'),
    'STILL_DISP_REGISTRATION':    (B, 2, (), 'Vormerkung bis DISP_EXECUTION'),
    'STILL_OUT':                  (B, 2, (), 'sofort'),
    'MOVIE_PLAY':                 (B, 2, (), 'Modus 2 wartet bis Filmende'),
    'STOP_MOVIE':                 (B, 2, (), 'sofort'),
    'PREFAB_PLAY':                (B, 2, ('EVENT_PREFAB', 'LADEZEIT'), 'animated event picture (0x238ff24): waits 1 frame, stays until PREFAB_STOP or the next PREFAB_PLAY'),
    'PREFAB_STOP':                (B, 2, ('EVENT_PREFAB',), 'at once (0x2390038)'),
    # --- Stufe 3: Effekte, Kamera, Bewegung ---
    'SHAKE':                      (B, 3, (), 'Platz 0 + Flag 0 wartet bis Schuettelende'),
    'CHARA_MOVE':                 (B, 3, ('FIGUR_BEWEGUNG',), 'Flag 0 = wartet bis Ende'),
    'CHARA_SLIDE':                (B, 3, ('FIGUR_BEWEGUNG',), 'Flag 0 = wartet bis Ende'),
    'CHARA_ACTION_JUMP':          (B, 3, ('FIGUR_SPRUNG',), 'Flag 0 = wartet bis Ende'),
    'CAMERA_ZOOM':                (B, 3, ('KAMERA_ZOOM',), 'Flag 0 = wartet bis Ende'),
    'CAMERA_ZOOM_RESET':          (B, 3, ('KAMERA_ZOOM',), 'Flag 0 = wartet bis Ende'),
    'CHARA_EFFECT_ANIMATION':     (B, 3, ('EFFEKT_PLATZ', 'EFF_ABLAUF', 'K'), 'startet den Effekt, Skript wartet nicht (Rueckruf sofort); Schleife bis Stopp'),
    # --- Stufe 4: Kampfkarte ---
    'ALTER_KOMAGEKI':             (B, 4, ('KOMAGEKI_KARTE', 'KAMPFKARTE_PLATZ'), 'REFLECT wartet auf offene CHARA_MOVE (Spielcode), Rest siehe Belege'),
    # --- nicht umgesetzt (kommen in Skripten vor): Szene wird gesperrt ---
    'GRAY_SCALE':                 (B, 3, ('GRAYSCALE',), 'procCommand_UserInstructionSetGrayScale (libil2cpp 0x238ea30): Ebene, Typ, Staerke, ms, Flag; Farbfilter je Ebene (Shader aus Spieldaten), Zeit nur bei ms>0 (sonst sofort)'),
    'DARK_EFFECT_ON':             (B, 3, ('DARK_EFFEKT',), 'procCommand_UserInstructionDarkEfectOn: (ms, Flag); schwarzes Verlaufsbild ueber dem Hintergrund, linear ein; Flag 0 = wartet'),
    'DARK_EFFECT_OFF':            (B, 3, ('DARK_EFFEKT',), 'procCommand_UserInstructionDarkEffectOff: (ms, Flag); linear aus'),
    'CHARA_MASK':                 (B, 3, ('CHARA_MASKE',), 'procCommand_UserInstructionSetAlphaMask (libil2cpp 0x238e870): (Figur, Richtung 0/1/2/99, Fuellung, ms, Flag); registrierte Figur = Plan bis DISP_EXECUTION, unbekannte Figur = ohne Wirkung; Flag 0 = wartet bis isEndAlphaMask'),
    'BLACK_FRAME_ON':             (B, 3, ('SCHWARZRAHMEN',), 'procCommand_UserInstructionBlackFrameOn (libil2cpp 0x238ebf0): (ms, Flag); Frames = changeMillisecToFrame; Flag 0 = wartet bis isEndBlackFrameShow'),
    'BLACK_FRAME_OFF':            (B, 3, ('SCHWARZRAHMEN',), 'procCommand_UserInstructionBlackFrameOff (libil2cpp 0x238ed50): (ms, Flag); Flag 0 = wartet bis isEndBlackFrameHide'),
    'EFFECT_ANIMATION_STOP':      (B, 3, ('EFF_ABLAUF',), 'beendet den Effekt sofort, Skript wartet nicht'),
    'STILL_DELETE':               (B, 2, (), 'procCommand_UserInstructionStillDelete (libil2cpp 0x238f170): (Platz) -> AdvStillManager.deleteStill: AdvStill.release + RemoveAt, sofort ohne Ausblenden, Skript wartet nicht'),
    'VOICE_START':                (B, 1, (), 'procCommand_UserInstructionVoiceStart (libil2cpp 0x238f830): (Cue-Sheet, Cue, Flag) Stimme ohne Text; Flag 0 = Skript wartet bis isPlayVoice false (volle Cue-Laenge aus dem ACB), sonst kein Warten'),
    'VOICE_STOP':                 (B, 1, (), 'procCommand_UserInstructionVoiceStop (libil2cpp 0x238f740): (Cue) beendet die Stimme sofort, Skript wartet nicht'),
    'CHARA_DELETE':               (B, 2, (), 'procCommand_UserInstructionCharaDelete (0x238b654): (talkCharaId) -> charaDelete -> AdvCharacterManager.deleteCharacter: Figur sofort entfernt, gibt 1 zurueck (kein Warten)'),
    'EFFECT_ANIMATION_DELETE':    (B, 3, (), 'procCommand_UserInstructionEffectAnimationDelete (0x238e684): ruft DeleteAnimation (Standard leer, nie gesetzt), gibt 1 zurueck: keine Wirkung, kein Warten'),
    'EFFECT_ANIMATION_COORDINATE': (B, 3, ('EFFEKT_PLATZ', 'EFF_ABLAUF', 'K'), 'procCommand_UserInstructionEffectAnimationCoordinate (0x238fba0): wie CHARA_EFFECT_ANIMATION, Lage (x, y) statt Platz; Flag (8. Arg) != 0: fertig sofort'),
    'CHARA_FACE_PATTERN':         (B, 1, ('GESICHTSMUSTER',), 'Gesichts-Muster der Figur fuer die naechste Registrierung (Animationsgruppe face_pattern_NN)'),
}


def befehlsname(op, opn):
    """Op-Nummer -> Name (opn = Liste opnames.json); Op 21 = END, sonst unbekannt -> 'OP_<n>'."""
    if op == 21: return 'END'
    i = op - 29
    return opn[i] if 0 <= i < len(opn) else 'OP_%d' % op


def pruefe_befehle(namen):
    """namen: Iterable benutzter Befehle -> (nicht_behandelt, stufe, belege)
    nicht_behandelt = sortierte Liste (fehlt im Register oder Status O)."""
    nb, stufe, bel = set(), 1, set()
    for n in set(namen):
        e = BEFEHLE.get(n)
        if e is None or e[0] != B:
            nb.add(n)
            if e is not None: stufe = max(stufe, e[1])
            continue
        stufe = max(stufe, e[1]); bel.update(e[2])
    return sorted(nb), stufe, bel
