"""Kampfkarten-Szene (ALTER_KOMAGEKI): echte Kampfansicht des Spiels als Hintergrund der Story-Szene.

Alles stammt aus Spieldateien:
  Map      battle_map.py (which map and weather, its material), weather over it: battle_weather.py
  Figuren  Export/Spine/characters/<id>/avatar/sd/export/sd_*.skel|.atlas  +  Export/Bild/characters/<id>/avatar/sd/export/sd_*_material/sd_*.png
  Effekte  Export/Spine/effectspine/<name>/<name>_skeletondata/<name>.skel|.atlas  +  Export/Bild/effectspine/<name>/<name>_skeletondata/<name>.png
Befehle (aus dem Skript, je Zeitpunkt): REAL_BATTLE, CAMERA_MOVE x y ms, CHARA_IN id x y chara team, CHARA_DIR id dir, CHARA_ANIME id anim loop,
CHARA_MOVE id x y ms, CHARA_OUT id, PLAY_EFFECT x y effekt. (x, y = Gitterfeld.)
"""
import os, json, math, subprocess
from pathlib import Path
import numpy as np, cv2

# --- Belege aus Spielcode/-daten (BattleScene, libil2cpp + Prefabs im APK) ---
CELL_UNITS = 4.5            # AreaManager.MASS_SIZE: Weltseite eines Feldes
MAP_QUAD_PX_PER_UNIT = 4096 / 204.8      # SimulationMapQuad (BattleScene3d/3d): Skala 204,8, Textur 4096 px -> 20 px je Einheit
MAP_MID = 2048.0            # the middle of the picture is the middle of the map: SimulationMapQuad lies at (56.25, -56.25) = AreaManager.GetLocalPositionFromSignedMassData of the point size / 2 of the map (rows and columns of SimulationMap/<map>.csv)
CELL = CELL_UNITS * MAP_QUAD_PX_PER_UNIT                       # 90 Kartenpixel je Feld
EASE_POW = 5.0              # BELEGT: CameraMove -> BattleCameraController.TranslatePosition(Ease 15 = DG.Tweening.Ease.OutQuint; Formel (u-1)^5+1), Dauer GetExecutionTime(ms)/1000 s (ohne Schnellmodus = ms)
# BELEGT (Spielcode): Kamerabewegung wird auf die Kartenraender begrenzt (BattleCameraController.GetAdjustEdgeCameraPos, bei CameraMove ist [0x98]=1):
#   local x in [0, 112.5], y in [-112.5, 0]; cell -> local: x = (cx - size / 2) * 4.5 + 58.5, y the same downwards (AreaManager.GetLocalPositionFromSignedMassData)
#   => camera cell in [size / 2 - 13 ; size / 2 + 12], a map of 25 cells: [-0.5 ; 24.5]
CAM_BACK, CAM_ON = 13.0, 12.0
# BELEGT (Spielcode): CHARA_MOVE = Common.TranslateGameObject.TranslatePosition mit Ease 1 (= DG.Tweening.Ease.Linear), Dauer GetExecutionTime(ms)/1000 s
# BELEGT (Spielcode/Prefabs): Figur = UnitView (Wurzel Skala 1, Position = Feldmitte) -> SD-Avatar mit lokaler Position (0, -1,4, 0) (UnitView.SetDirection: x = 0 ohne Support-Avatar;
#   _mainAvatarPosY = MainAvatarPosYDefault -1,4 bei Groesse < 2 ohne Reittier) und Skala UnitView.SimulationMainAvatarScale = 0,9 (x _scale = 1,0 aus AddKomagekiUnitView) x SkeletonDataAsset.scale
AVATAR_SCALE = 0.9
AVATAR_DY = 1.4
# BELEGT (Spielcode): EffectController.Play(Name, Farbe weiss, Schleife, Weltposition der Feldmitte, Animation, Rotation 0, Skala 1,0, Richtung, Tempo 1,0) -> AnimationEffect: Tempo = timeScale 1,0; kein Versatz/Verzug
FX_SCALE = 1.0
FX_SPEED = 1.0
# BELEGT (Spielcode): CHARA_IN: AnimationAvatar.Start -> ChangeMaterialPropertyColor ueber max(ChangeMSecToFrame(arg7), 1) Frames (arg7 = 0 -> 1 Frame = ohne Einblenden); CHARA_OUT: gleiche Funktion, Frames max(.,1) (arg 0 -> 1 Frame), danach SetActive(false)
# Ladezeit der Figur (asynchron) = Geraete-Ladezeit (LADEZEIT) -> 0
UNIT_DELAY = 0.0
# BELEGT (Spielcode libil2cpp, 14.12.): Ein-/Ausblenden der Figur = AnimationAvatar.ChangeMaterialPropertyColor (0x26908b4) auf die MaterialPropertyBlock-Eigenschaft '_Color' (Zeichenkette per Relokation 0x512cfc8 -> 0x53ac070 aufgeloest)
#   Frames = ChangeMSecToFrame(GetExecutionTime(ms)) = trunc(ms/1000f x Application.targetFrameRate) (float32, 0x25a3858); targetFrameRate = 60 (CommonSetting.SetQualitySettings 0x2bc76d0: set_targetFrameRate(0x3c) fest, nowFrameRate = 60 -> FPS_RATE = 1)
#   Frames == 1: Farbe sofort; sonst Coroutine (MoveNext 0x2697444): changeFrame = int(Frames / FPS_RATE / timeScale) = Frames Schritte, je Spielbild ein Schritt (erster Schritt im Bild des Aufrufs), Schritt = (Ziel - Start) / changeFrame auf ALLEN vier Kanaelen, Ende: Endaktion im Bild des letzten Schritts
#   CHARA_IN: AnimationAvatar.Start setzt _Color (0,0,0,0) und blendet dann auf _currentColor (1,1,1,1) ueber max(_firstFadeFrame,1) Frames; CHARA_OUT: _Color -> (0,0,0,0) ueber max(Frames,1), Endaktion entfernt die Figur
#   Shader der SD-Figuren = 'Spine/Skeleton Tint' (aus dem Material-Bundle gelesen; Blend One / OneMinusSrcAlpha; DXBC-Vertexprogramm: vertexColor = v.color x float4(_Color.rgb x _Color.a, _Color.a); Pixelprogramm: rgb = tex.rgb x vertexColor.rgb, a = tex.a x vertexColor.a, _Black = 0 ohne Wirkung)
#   => bei _Color = (f,f,f,f): Farbe x f^2, Alpha x f (je Netz/Slot einzeln gezeichnet, nicht als fertiges Sprite) - das entspricht col x f in DRAW (rgb x col.rgb x col.a, alpha x col.a)
FPS_UPDATE = 60.0
SAME_BATTLE = {'sc_main1_3': 'sc_main1_2'}      # not in the tables of the last version; the second script of the same battle (map confirmed with a recording of the game)
# BELEGT (Spielcode libil2cpp, 14.12.): AlterKomagekiCommand..cctor (0x25a65e4) fuellt AnimationEffectNameDictionary (Dictionary<EffectType,string>, Aufruf Dictionary<Int32Enum,object>.Add 0x3ad14f8);
#   PlayEffect (0x25a485c): Name = GetEffectNameByEffectType(arg3) (0x25a4cf4, reiner Dictionary-Zugriff), Ort = AreaManager.GetWorldPositionFromSignedMassData(arg1, arg2), Animationsnummer = AnimationEffectNoDictionary[arg3] sonst 0,
#   isLoop = (arg5 == 1), EffectController.Play(Name, weiss, isLoop, Ort, Animationsnummer, Rotation 0, Skala 1, Richtung 1, Tempo 1) ; arg4 = Unternummer fuer StopEffect. Animationsnummer -> Name ueber SpineAnimationDerived.GetAnimationItemNameArray (Reihenfolge der Skelettdaten, kein Sort im Code)
EFFECTS = {
    1: 'ef_slg_ko_zangeki_slg', 2: 'ef_slg_defeat', 3: 'ef_slg_skill_heal_common', 4: 'ef_slg_status_damage', 5: 'ef_ba_charge_common',
    8: 'ef_slg_skill_exaggeration', 9: 'ef_slg_skill_defense_formation', 10: 'ef_slg_skill_justice_heart', 11: 'ef_slg_skill_roar',
    12: 'ef_slg_skill_thirst', 13: 'ef_slg_skill_broken_blade', 14: 'ef_slg_heal', 15: 'ef_slg_ko_shutugen_blue_slg', 16: 'ef_slg_ko_shoumetsu_slg',
    17: 'ef_slg_ko_dageki_slg', 18: 'ef_slg_ko_hono_slg', 19: 'ef_slg_ko_hono_slg', 20: 'ef_slg_ko_hono_slg', 21: 'ef_slg_ko_mahou_slg',
    3001: 'ef_slg_buff_attack_up', 3002: 'ef_slg_debuff_attack_down', 3003: 'ef_slg_buff_defense_up', 3004: 'ef_slg_debuff_defense_down',
    3005: 'ef_slg_buff_critical_up', 3006: 'ef_slg_debuff_critical_down', 3007: 'ef_slg_buff_no_down', 4001: 'ef_kouka_attack_thunder_cloud',
    4002: 'ef_kouka_unique_mary_antoinette_02', 4003: 'ef_kouka_unique_mary_antoinette_03_a', 4004: 'ef_kouka_unique_mary_antoinette_03_b',
    4005: 'ef_kouka_unique_asklepios_07', 4006: 'ef_kouka_attack_bloody_curse', 4007: 'ef_kouka_attack_acidrain', 4008: 'ef_kouka_unique_jeanne_02',
    4009: 'ef_kouka_team_enhance_nadia_icon', 4010: 'ef_kouka_team_enhance_blue', 4011: 'ef_slg_filter_blue_30f', 4012: 'ef_kouka_normal_buff_01_s',
    4013: 'ef_kouka_re_aciton_01', 4014: 'ef_kouka_attack_sword_dance', 4015: 'ef_kouka_normal_guard_01_m', 4016: 'ef_kouka_team_enhance_nadia_icon',
    4017: 'ef_kouka_team_enhance_blue', 4018: 'ef_slg_filter_blue_30f', 4019: 'ef_kouka_normal_guard_01_m', 4020: 'ef_kouka_team_enhance_zenith_icon',
    4021: 'ef_kouka_team_enhance_red', 4022: 'ef_slg_filter_red_30f', 4023: 'ef_kouka_unique_cu_chulainn_08', 4024: 'ef_kouka_attack_flameburst',
    4025: 'ef_slg_filter_red_30f', 4026: 'ef_kouka_normal_buff_01_s', 4027: 'ef_kouka_re_aciton_01', 4028: 'ef_kouka_team_enhance_zenith_icon',
    4029: 'ef_kouka_team_enhance_red', 4030: 'ef_slg_filter_red_30f', 4031: 'ef_kouka_unique_yamatotakeru_02',
    4032: 'ef_kouka_team_enhance_origin_icon', 4033: 'ef_kouka_team_enhance_green', 4034: 'ef_slg_filter_green_30f',
    4035: 'ef_kouka_normal_heal_01_s', 4036: 'ef_kouka_normal_buff_01_s', 4037: 'ef_kouka_normal_buff_01_m', 4038: 'ef_kouka_normal_heal_01_l',
    4039: 'ef_kouka_normal_buff_01_m', 4040: 'ef_kouka_attack_thunder_storm', 4041: 'ef__', 4042: 'ef_kouka_normal_debuff_01_m',
    4043: 'ef_kouka_attack_shadow_flare', 4044: 'ef_kouka_unique_napoleon_02', 4045: 'ef_kouka_normal_heal_01_s', 4046: 'ef_kouka_attack_senpuu',
    4047: 'ef_kouka_normal_guard_01_l', 4048: 'ef_kouka_unique_benkei_09', 4049: 'ef_kouka_normal_guard_01_m', 4050: 'ef_kouka_normal_buff_01_s',
    4051: 'ef_kouka_normal_heal_01_s', 4052: 'ef_kouka_unique_unique_richard_i_03', 4053: 'ef_kouka_normal_heal_01_l',
    4054: 'ef_kouka_normal_buff_01_l', 4055: 'ef_kouka_attack_magic_fear', 4056: 'ef_kouka_attack_under_seal', 4057: 'ef_kouka_attack_bloody_curse',
    4058: 'ef__', 4059: 'ef_kouka_attack_clash_harricane', 4060: 'ef_kouka_normal_buff_01_s', 4061: 'ef_kouka_re_aciton_01',
    4062: 'ef_kouka_normal_buff_01_s', 4063: 'ef__', 4064: 'ef_kouka_unique_tristan_02', 4065: 'ef_kouka_team_enhance_origin_icon',
    4066: 'ef_kouka_team_enhance_green', 4067: 'ef_slg_filter_green_30f', 4068: 'ef_kouka_normal_buff_01_s', 4069: 'ef_kouka_re_aciton_01',
    4070: 'ef_kouka_normal_buff_01_s', 4071: 'ef_kouka_re_aciton_01', 4072: 'ef__', 4073: 'ef_kouka_attack_vanflame', 4074: 'ef_slg_filter_red_30f',
    4075: 'ef_kouka_attack_pain', 4076: 'ef_kouka_', 4077: 'ef_kouka_attack_light_road', 4078: 'ef__', 4079: 'ef_kouka_unique_okita_souji_01_01',
    4080: 'ef_kouka_unique_okita_souji_01_02', 4081: 'ef_kouka_team_enhance_zenith_icon', 4082: 'ef_kouka_team_enhance_red',
    4083: 'ef_slg_filter_red_30f', 4084: 'ef_kouka_team_enhance_nadia_icon', 4085: 'ef_kouka_team_enhance_blue', 4086: 'ef_slg_filter_blue_30f',
    4087: 'ef_kouka_attack_hookshot', 4088: 'ef_kouka_team_enhance_zenith_icon', 4089: 'ef_kouka_team_enhance_red', 4090: 'ef_slg_filter_red_30f',
    4091: 'ef_kouka_team_enhance_origin_icon', 4092: 'ef_kouka_team_enhance_green', 4093: 'ef_slg_filter_green_30f', 4094: 'ef__',
    4095: 'ef_kouka_unique_enemy_nug_and_yeb_01_01', 4096: 'ef_kouka_unique_enemy_nug_and_yeb_01_02', 4097: 'ef_kouka_unique_enemy_hastur_01_01',
    4098: 'ef_kouka_unique_enemy_hastur_01_02', 4099: 'ef_kouka_unique_enemy_hastur_02', 4100: 'ef_kouka_attack_ariel_shot',
    4101: 'ef_kouka_unique_sup_anubis_01_01', 4102: 'ef_kouka_unique_sup_anubis_01_02', 4103: 'ef_kouka_unique_sup_poseidon_01',
    4104: 'ef_kouka_unique_sup_susanoo_01_01', 4105: 'ef_kouka_unique_sup_susanoo_01_02', 4106: 'ef_kouka_unique_sup_michael_01',
    4107: 'ef_kouka_unique_sup_apollon_01', 4108: 'ef_kouka_unique_sup_thor_01_01', 4109: 'ef_kouka_unique_sup_thor_01_02',
    4110: 'ef_kouka_unique_sup_loki_01', 4111: 'ef_kouka_unique_sup_nymue_01', 4112: 'ef_kouka_unique_sup_idaten_01',
    4113: 'ef_kouka_unique_sup_joka_01', 4114: 'ef_kouka_unique_sup_nyarlathote_01_01', 4115: 'ef_kouka_unique_sup_nyarlathote_01_02',
    4116: 'ef_kouka_unique_sup_byakko_01', 4117: 'ef_kouka_unique_sup_shiva_01_01', 4118: 'ef_kouka_unique_sup_shiva_01_02',
    4119: 'ef_kouka_unique_sup_shiva_01_03', 4120: 'ef_kouka_unique_enemy_dagon_01_01', 4121: 'ef_kouka_unique_enemy_dagon_01_02',
    4122: 'ef_kouka_unique_enemy_cthugha_03_01', 4123: 'ef_kouka_unique_enemy_cthugha_03_02', 4124: 'ef_kouka_unique_enemy_dagon_02_01',
    4125: 'ef_kouka_unique_enemy_dagon_02_02', 4126: 'ef_kouka_unique_sup_gembu_01_01', 4127: 'ef_kouka_unique_sup_gembu_01_02',
    4128: 'ef_kouka_unique_sup_odin_01_01', 4129: 'ef_kouka_unique_sup_odin_01_02', 4130: 'ef_kouka_unique_sup_odin_01_03',
    4131: 'ef_kouka_unique_sup_artemis_01', 4132: 'ef_kouka_unique_enemy_cthugha_02', 4133: 'ef_kouka_unique_enemy_dagon_03_01',
    4134: 'ef_kouka_unique_enemy_dagon_03_02', 4135: 'ef_kouka_unique_sup_kyuuten_gennyo_01_01', 4136: 'ef_kouka_unique_sup_kyuuten_gennyo_01_02',
    4137: 'ef_kouka_unique_sup_kyuuten_gennyo_01_02', 4138: 'ef_kouka_unique_sup_uriel_01_02', 4139: 'ef_kouka_unique_sup_amaterasu_01_01',
    4140: 'ef_kouka_unique_sup_amaterasu_01_02', 4141: 'ef_kouka_unique_sup_ganesha_01', 4142: 'ef_kouka_unique_sup_ganesha_01',
    4143: 'ef_kouka_unique_sup_rusalka_01_02', 4144: 'ef_kouka_unique_sup_quetzalcoatl_01_01', 4145: 'ef_kouka_unique_sup_quetzalcoatl_01_02',
    4146: 'ef_kouka_unique_sup_cupido_01', 4147: 'ef_kouka_unique_sup_kikimora_01', 4148: 'ef_kouka_unique_sup_mermaid_01',
    4149: 'ef_kouka_unique_sup_koropokkuru_01', 4150: 'ef_kouka_unique_sup_cait_sith_01', 4151: 'ef_kouka_unique_sup_salamander_01',
    4152: 'ef_kouka_unique_sup_seiryu_01_01', 4153: 'ef_kouka_unique_sup_seiryu_01_02', 4154: 'ef_kouka_unique_enemy_gilles_de_rais_makaku_01',
    4155: 'ef_kouka_unique_enemy_ammon_01', 4156: 'ef_kouka_unique_enemy_belial_01', 4157: 'ef_kouka_unique_enemy_satanachia_01',
    4158: 'ef_kouka_unique_enemy_ziz_01', 4159: 'ef_kouka_unique_enemy_dantalion_02', 4160: 'ef_kouka_unique_enemy_dantalion_01',
    4161: 'ef_kouka_unique_enemy_astaroth_01',
}   # EffectType (= PLAY_EFFECT-arg3) -> Effektname (effectspine); 6 and 7: PARTICLE_EFFECTS
EFFECT_NO = {18: 0, 19: 1, 20: 2}      # AnimationEffectNoDictionary (cctor 0x25a8c00..0x25a8c40); alle anderen Typen: Animation 0
BATCH = 48      # poses per request
PARTICLE_EFFECTS = {6: 'ef_ba_charge_common_shuriken', 7: 'ef_slg_trigger_skill'}      # ParticleEffectNameDictionary (same class constructor): particleeffect/prefabs/common/<name>.prefab
# Sound of an effect: EffectController.PlayEffectSound (0x2abc0a8) plays the cue of EffectSoundDataAsset (Resources 'Common/EffectSoundDataAsset', first entry of a name counts, 0x2abe188) through BattleSoundManager.PlaySe,
#   once per PLAY_EFFECT, cue sheet sound/native/se/se_bui.acb (BattleController.LoadBattleSound 0x24cf7e8, also for the album). Effects that are not listed have no sound in the game.
EFFECT_SOUND = {
    'ef_kouka_attack_ariel_shot': 'se_bui_0120', 'ef_kouka_attack_bloody_curse': 'se_bui_0124', 'ef_kouka_attack_clash_harricane': 'se_bui_0123', 'ef_kouka_attack_flameburst': 'se_bui_0125',
    'ef_kouka_attack_hookshot': 'se_bui_0085', 'ef_kouka_attack_light_road': 'se_bui_0128', 'ef_kouka_attack_magic_fear': 'se_bui_0127', 'ef_kouka_attack_pain': 'se_bui_0126', 'ef_kouka_attack_senpuu': 'se_bui_0131',
    'ef_kouka_attack_shadow_flare': 'se_bui_0071', 'ef_kouka_attack_sword_dance': 'se_bui_0072', 'ef_kouka_attack_thunder_storm': 'se_bui_0137', 'ef_kouka_attack_under_seal': 'se_bui_0119',
    'ef_kouka_attack_vanflame': 'se_bui_0073', 'ef_kouka_normal_buff_01_l': 'se_bui_0062', 'ef_kouka_normal_buff_01_m': 'se_bui_0061', 'ef_kouka_normal_buff_01_s': 'se_bui_0060',
    'ef_kouka_normal_guard_01_l': 'se_bui_0122', 'ef_kouka_normal_guard_01_m': 'se_bui_0121', 'ef_kouka_normal_heal_01_l': 'se_bui_0065', 'ef_kouka_normal_heal_01_s': 'se_bui_0063',
    'ef_kouka_re_aciton_01': 'se_bui_0075', 'ef_kouka_team_enhance_blue': 'se_bui_0081', 'ef_kouka_team_enhance_green': 'se_bui_0081', 'ef_kouka_team_enhance_red': 'se_bui_0081',
    'ef_kouka_unique_asklepios_07': 'se_bui_0066', 'ef_kouka_unique_cu_chulainn_08': 'se_bui_0106', 'ef_kouka_unique_enemy_ammon_01': 'se_bui_0115', 'ef_kouka_unique_enemy_astaroth_01': 'se_bui_0136',
    'ef_kouka_unique_enemy_belial_01': 'se_bui_0125', 'ef_kouka_unique_enemy_cthugha_03_01': 'se_bui_0088', 'ef_kouka_unique_enemy_dagon_01_01': 'se_bui_0082', 'ef_kouka_unique_enemy_dagon_02_01': 'se_bui_0091',
    'ef_kouka_unique_enemy_dantalion_01': 'se_bui_0133', 'ef_kouka_unique_enemy_dantalion_02': 'se_bui_0132', 'ef_kouka_unique_enemy_gilles_de_rais_makaku_01': 'se_bui_0126',
    'ef_kouka_unique_enemy_hastur_01_01': 'se_bui_0090', 'ef_kouka_unique_enemy_hastur_02': 'se_bui_0104', 'ef_kouka_unique_enemy_nug_and_yeb_01_01': 'se_bui_0093', 'ef_kouka_unique_enemy_satanachia_01': 'se_bui_0135',
    'ef_kouka_unique_enemy_ziz_01': 'se_bui_0134', 'ef_kouka_unique_jeanne_02': 'se_bui_0067', 'ef_kouka_unique_mary_antoinette_02': 'se_bui_0129', 'ef_kouka_unique_mary_antoinette_03_a': 'se_bui_0130',
    'ef_kouka_unique_napoleon_02': 'se_bui_0070', 'ef_kouka_unique_okita_souji_01_01': 'se_bui_0109', 'ef_kouka_unique_sup_amaterasu_01_01': 'se_bui_0096', 'ef_kouka_unique_sup_anubis_01_01': 'se_bui_0111',
    'ef_kouka_unique_sup_apollon_01': 'se_bui_0098', 'ef_kouka_unique_sup_artemis_01': 'se_bui_0086', 'ef_kouka_unique_sup_byakko_01': 'se_bui_0113', 'ef_kouka_unique_sup_cait_sith_01': 'se_bui_0097',
    'ef_kouka_unique_sup_cupido_01': 'se_bui_0101', 'ef_kouka_unique_sup_ganesha_01': 'se_bui_0087', 'ef_kouka_unique_sup_gembu_01_01': 'se_bui_0089', 'ef_kouka_unique_sup_idaten_01': 'se_bui_0115',
    'ef_kouka_unique_sup_joka_01': 'se_bui_0114', 'ef_kouka_unique_sup_kikimora_01': 'se_bui_0100', 'ef_kouka_unique_sup_koropokkuru_01': 'se_bui_0102', 'ef_kouka_unique_sup_kyuuten_gennyo_01_01': 'se_bui_0095',
    'ef_kouka_unique_sup_loki_01': 'se_bui_0084', 'ef_kouka_unique_sup_mermaid_01': 'se_bui_0099', 'ef_kouka_unique_sup_michael_01': 'se_bui_0079', 'ef_kouka_unique_sup_nyarlathote_01_01': 'se_bui_0105',
    'ef_kouka_unique_sup_nymue_01': 'se_bui_0107', 'ef_kouka_unique_sup_odin_01_01': 'se_bui_0078', 'ef_kouka_unique_sup_poseidon_01': 'se_bui_0080', 'ef_kouka_unique_sup_quetzalcoatl_01_01': 'se_bui_0112',
    'ef_kouka_unique_sup_salamander_01': 'se_bui_0110', 'ef_kouka_unique_sup_seiryu_01_01': 'se_bui_0116', 'ef_kouka_unique_sup_shiva_01_01': 'se_bui_0094', 'ef_kouka_unique_sup_susanoo_01_01': 'se_bui_0092',
    'ef_kouka_unique_sup_thor_01_01': 'se_bui_0083', 'ef_kouka_unique_tristan_02': 'se_bui_0069', 'ef_kouka_unique_yamatotakeru_02': 'se_bui_0074', 'ef_slg_defeat': 'se_bui_0021', 'ef_slg_heal': 'se_bui_0020',
    'ef_slg_status_damage': 'se_bui_0023', 'ef_slg_trigger_skill': 'se_bui_0015',
}
# Drawing order on the card (all in sorting layer 'Default', transparent queue): characters order 2 (AnimationAvatar.Start 0x26907c4: _currentSortingOrder -1 -> 2), effects order 0 (AnimationEffectController._defaultSortingOrder, set to 0
#   by BattleController.SetupComponent 0x24d4914; particle prefabs m_SortingOrder 0). So effects lie BEHIND the characters. The battle itself sets 3 by hand for its own effects (CharacterDeadLogic 0x26605ec), PLAY_EFFECT does not.
#   Same order: far to near, z = -0.1 * row - 0.1 (AreaManager.GetLocalPositionFromSignedMassData 0x2555038), camera at z = -30 looking along +z (prefab BattleScene3d/3d/SimulationMapCamera).
CAM_Z = -30.0
FLAT = os.environ.get('KOMAGEKI_FLAT')       # nur fuer Tests: flacher Ordner mit sd/ und fx/


USER_QUEST_DAT = 'Domains.User.Quest.Infra.UserQuestCommonLocalRepository.dat'
AES_KEY = b'@j98*Xg4VAnFkrfzfZADCVXjrNFPqLTa'      # AesCryptoHelper.Key (dump.cs)
AES_IV = b'7zV2KP_pJ8LA2Hnj'                       # UserDataHelper.Iv (dump.cs)


def _imread(path, flags=cv2.IMREAD_COLOR):
    """cv2.imread, aber auch mit Pfaden, die die Windows-ANSI-Codepage nicht kennt (z. B. Vollbreite-Zeichen wie '＆' in sd_andromeda＆cassiopeia.png): Bytes lesen und dekodieren."""
    try:
        return cv2.imdecode(np.fromfile(str(path), np.uint8), flags)
    except Exception:
        return None

def _nb(sr, msg):
    raise sr.LayoutNichtBelegt(msg)


def ortho_size(sr):
    """Orthografische Kamerasize der Kampfkarte = Kontoeinstellung UserQuestCommon.battleCameraOrthographicSize (BattleCameraController.Setup setzt sie, wenn > 1).
    Quelle: user_data/<Datei> (base64, AES-256-CBC, PKCS7; Schluessel/IV aus dem Spielcode). Fehlt sie oder ist <= 1: kein Beleg -> Abbruch (Standard = Prefab, hier nicht eingelesen)."""
    import base64
    f = sr._res().parent / 'user_data' / USER_QUEST_DAT
    if not f.exists(): _nb(sr, 'Camera setting (user_data/%s) not found' % USER_QUEST_DAT)
    raw = base64.b64decode(f.read_bytes().decode().strip())
    try:
        from Crypto.Cipher import AES
        p = AES.new(AES_KEY, AES.MODE_CBC, AES_IV).decrypt(raw)
    except ImportError:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        d = Cipher(algorithms.AES(AES_KEY), modes.CBC(AES_IV)).decryptor(); p = d.update(raw) + d.finalize()
    j = json.loads(p[:-p[-1]].decode('utf-8'))
    v = float(j['items'][0]['battleCameraOrthographicSize'])
    if v <= 1.0: _nb(sr, 'Orthographic camera size of the battle card = default (prefab) - not read')
    return v


def skeleton_asset(sr, asset_path):
    """(scale, defaultMix) des SkeletonDataAsset (Spine-Unity) aus <name>_skeletondata.asset (UnityFS).
    defaultMix = Ueberblendzeit von SkeletonAnimation.AnimationState.SetAnimation (AnimationStateData.DefaultMix des Assets)."""
    import UnityPy
    if not Path(asset_path).exists(): _nb(sr, 'Skeleton data missing: %s' % asset_path)
    for o in UnityPy.load(str(asset_path)).objects:
        if o.type.name == 'MonoBehaviour':
            t = o.read_typetree()
            if 'skeletonJSON' in t and 'scale' in t:
                if 'defaultMix' not in t: _nb(sr, 'SkeletonDataAsset without defaultMix: %s' % asset_path)
                return float(t['scale']), float(t['defaultMix'])
    _nb(sr, 'SkeletonDataAsset without scale: %s' % asset_path)


def skeleton_scale(sr, asset_path):
    return skeleton_asset(sr, asset_path)[0]


def fade_frames(ms):
    """max(ChangeMSecToFrame(GetExecutionTime(ms)), 1): trunc(float32(ms) / 1000f x 60f) - float32 wie im Spielcode (fdiv, fmul, fcvtzs); GetExecutionTime = ms (nur im Schnellmodus halbiert, Story-Videos laufen nie im Schnellmodus)."""
    f = np.float32(np.float32(ms) / np.float32(1000.0)) * np.float32(FPS_UPDATE)
    return max(int(f), 1)


def fade_faktor(u, t):
    """Wert f der Eigenschaft _Color (alle vier Kanaele = f) der Figur zur Zeit t, oder None = Figur nicht vorhanden. Schritt k (0,1,..) liegt im k-ten Bild ab dem Aufruf."""
    if t < u['t_in'] + UNIT_DELAY - 1e-9: return None
    k = int(math.floor((t - u['t_in'] - UNIT_DELAY) * FPS_UPDATE + 1e-6))
    f = min(1.0, (k + 1) / float(u['n_in']))
    if u['t_out'] is not None and t >= u['t_out'] - 1e-9:
        ko = int(math.floor((t - u['t_out']) * FPS_UPDATE + 1e-6)); n = u['n_out']
        if n <= 1 or ko >= n - 1: return None        # letzter Schritt = Endaktion entfernt die Figur im selben Bild
        f = 1.0 - (ko + 1) / float(n)
    return f


def out_quint(u):
    u = min(1.0, max(0.0, u)); return 1.0 - (1.0 - u) ** EASE_POW


def map_of(stem):
    """Map and weather of a script (battle_map.of_script) or None."""
    import battle_map as BM
    return BM.of_script(stem) or BM.of_script(SAME_BATTLE.get(stem, ''))


class Komageki:
    def __init__(self, sr, script_stem, kg_events):
        """sr: Modul story_render (Pfade, Zeichnen, Node); kg_events: [dict(t, cmd, a)] in Skriptreihenfolge."""
        self.sr = sr; self.stem = script_stem; self.info = map_of(script_stem); self.size = self.info['size'] if self.info else (25, 25)
        self.cache = {}; self.res = {}; self._map = None; self._wx = None; self._ortho = None
        self.start = None; self.cam = []; self.units = {}; self.fx = []
        self.end = 1e9      # end of the scene, set by the sound part (loops)
        for e in kg_events:
            t, c, a = e['t'], e['cmd'], e['a']
            if c == 'REAL_BATTLE': self.start = t
            elif c == 'CAMERA_MOVE':
                cur = self._cam_at(t) if self.cam else self._clamp(float(a[0]), float(a[1]))
                self.cam.append(dict(t=t, ms=a[2], src=cur, dst=self._clamp(float(a[0]), float(a[1]))))
            elif c == 'CHARA_IN':
                if a[4] != 0: _nb(self.sr, 'CHARA_IN with a support character has no evidence: %s' % (a,))
                self.units[a[0]] = dict(chara=a[3], cell=(float(a[1]), float(a[2])), t_in=t, dir=0, anim=[(t + UNIT_DELAY, 0, 1)], mv=[], t_out=None, team=a[4], n_in=fade_frames(a[6]), n_out=1)
            elif c == 'CHARA_DIR' and a[0] in self.units: self.units[a[0]]['dir'] = a[1]
            elif c == 'CHARA_ANIME' and a[0] in self.units: self.units[a[0]]['anim'].append((t, a[1], a[2]))
            elif c == 'CHARA_MOVE' and a[0] in self.units:
                u = self.units[a[0]]; src = self._unit_cell(u, t)
                u['mv'].append(dict(t=t, ms=a[3], src=src, dst=(float(a[1]), float(a[2]))))
            elif c == 'CHARA_OUT' and a[0] in self.units:
                # further values are not read: AlterKomagekiCommand.CharaOut (0x25a369c) takes the character and the time only
                u_ = self.units[a[0]]
                if u_['t_out'] is not None: _nb(self.sr, 'CHARA_OUT twice for the same character has no evidence: %s' % (a,))
                u_['n_out'] = fade_frames(a[1])
                if u_['n_out'] > 1 and u_['n_in'] > 1 and t < u_['t_in'] + u_['n_in'] / FPS_UPDATE - 1e-6:
                    _nb(self.sr, 'CHARA_OUT during fade-in (order of the colour steps without evidence): %s' % (a,))
                u_['t_out'] = t
            elif c == 'PLAY_EFFECT':
                ax = list(a) + [0] * 7
                self.fx.append(dict(t=t, cell=(float(a[0]), float(a[1])), eid=a[2], sub=ax[3], loop=ax[4] == 1, stop=None))      # arg 5 = 1: AlterKomagekiCommand.PlayEffect (0x25a485c) hands isLoop on to EffectController.Play, the effect repeats until STOP_EFFECT
            elif c == 'STOP_EFFECT':
                ax = list(a) + [0] * 2      # (type, number): StopEffect (0x25a422c) takes all handles that AddAnimationEffectHandle (0x25a4e30) stored under [type][number] and calls EffectController.Stop: gone at once, no fading
                for f_ in self.fx:
                    if f_['eid'] == ax[0] and f_['sub'] == ax[1] and f_['stop'] is None: f_['stop'] = t

    def _clamp(self, x, y):
        return tuple(min(n / 2.0 + CAM_ON, max(n / 2.0 - CAM_BACK, v)) for v, n in zip((x, y), self.size))

    # ------------------------------------------------------------------ Zeitleiste
    def _cam_at(self, t):
        cur = None
        for s in self.cam:
            if s['t'] > t: break
            u = 1.0 if s['ms'] <= 0 else (t - s['t']) / (s['ms'] / 1000.0)
            f = out_quint(u) if s['ms'] > 0 else 1.0
            cur = (s['src'][0] + (s['dst'][0] - s['src'][0]) * f, s['src'][1] + (s['dst'][1] - s['src'][1]) * f)
        return cur if cur is not None else (self.cam[0]['dst'] if self.cam else (0.0, 0.0))

    def _unit_cell(self, u, t):
        cur = u['cell']
        for m in u['mv']:
            if m['t'] > t: break
            f = 1.0 if m['ms'] <= 0 else min(1.0, (t - m['t']) / (m['ms'] / 1000.0))      # Linear = DOTween Ease 1 (belegt)
            cur = (m['src'][0] + (m['dst'][0] - m['src'][0]) * f, m['src'][1] + (m['dst'][1] - m['src'][1]) * f)
        return cur

    def vorpruefung(self):
        """Loest alle Datenbelege vorab auf (Kamera-Einstellung, Skelettskalen, Dateien); fehlt eines -> LayoutNichtBelegt (kein Clip)."""
        if self.info is None: _nb(self.sr, 'Battle card of %s: no battle with this scene in the master tables, so its map has no evidence' % self.stem)
        self._ppu(1080)
        for u in self.units.values(): self._sd(u['chara'])
        for e in self.fx:
            if e['eid'] in PARTICLE_EFFECTS: self._particles(e['eid'])
            else: self._fxr(e['eid'])
        self._map_draw(); self._weather(self.sr.P['W'], self.sr.P['H'])

    def active(self, t):
        return self.start is not None and t >= self.start

    # ------------------------------------------------------------------ Dateien
    def _map_draw(self):
        if self._map is None:
            import battle_map as BM, battle_weather as BW
            try:
                self._map = BM.Map(self.sr._res(), self.info)
                import raster_soft
                if raster_soft.lib() is not None: self._map.prepare()
            except BW._errors() as ex: _nb(self.sr, 'Battle card map %s: %s' % (self.info['map'], ex))
        return self._map

    def _weather(self, W, H):
        """Weather of the battle over the whole view, or None."""
        if not self.info['effect']: return None
        if self._wx is None or (self._wx.W, self._wx.H) != (W, H):
            import battle_weather as BW
            try: self._wx = BW.Weather(self.sr._res(), self.info['effect'], self.stem, W, H)
            except BW._errors() as ex: _nb(self.sr, 'Weather of the battle card (%s): %s' % (self.info['effect'], ex))
        return self._wx

    def _sd(self, chara):
        k = ('sd', chara)
        if k not in self.res:
            sr = self.sr; sub = f'{chara:09d}'; d = stem = png = None
            if FLAT:
                g = next(iter(sorted((Path(FLAT) / 'sd').glob(sub + '_sd_*.atlas'))), None)
                if g: d = str(Path(FLAT) / 'sd'); stem = g.stem; png = Path(FLAT) / 'sd' / (stem + '.png')
            else:
                dd = sr.ROOT / 'Spine/characters' / sub / 'avatar/sd'
                al = sorted(dd.rglob('sd_*.atlas')) or sorted(dd.rglob('*.atlas'))      # Skelett heisst meist sd_<name>, manche SD-Figuren anders (902900300 = tresurebox)
                if len({a.stem for a in al}) > 1 and not any(a.stem.startswith('sd_') for a in al):
                    _nb(sr, 'SD character %s: several skeletons (%s), which one applies has no evidence' % (chara, ', '.join(sorted({a.stem for a in al}))))
                    al = []
                g = al[0] if al else None
                if g:
                    d = str(g.parent); stem = g.stem
                    png = next(iter(sorted((sr.ROOT / 'Bild/characters' / sub / 'avatar/sd').rglob(stem + '.png'))), None)
            if not stem or png is None or not Path(png).exists():
                _nb(sr, 'SD character %s missing (skeleton/atlas/texture)' % chara)
            else:
                tex = cv2.cvtColor(_imread(str(png), cv2.IMREAD_UNCHANGED), cv2.COLOR_BGRA2RGBA)
                names = [a.split(':')[0] for a in subprocess.run([sr.NODE, sr.SPINE, 'anims', d, stem], capture_output=True, text=True).stdout.split()]
                sc_, mix_ = skeleton_asset(sr, sr._res() / 'characters' / sub / 'avatar/sd/export' / (stem + '_skeletondata.asset'))
                self.res[k] = dict(dir=d, stem=stem, tex=tex, names=names, scale=sc_, mix=mix_)
        return self.res[k]

    def sounds(self):
        """[(time, cue)] of the sounds that PLAY_EFFECT starts (EFFECT_SOUND); without entry the effect is silent in the game."""
        return [(e['t'], EFFECT_SOUND[n]) for e in self.fx for n in [PARTICLE_EFFECTS.get(e['eid']) or EFFECTS.get(e['eid'])] if n in EFFECT_SOUND]

    def _sd_prefab(self, chara):
        """(cue sheet, [(animation, time in the animation, cue)]) of a small character: component AnimationAvatar in characters/<id>/avatar/sd/ch<id>.prefab (soundCueSheetName, soundAttachInfoList); frame 1 = 0 s, 60 per second (CheckAnimationFrame 0x2691a4c)."""
        k = ('sdp', chara)
        if k not in self.res:
            import UnityPy
            f = self.sr._res() / 'characters' / f'{chara:09d}' / 'avatar/sd' / f'ch{chara:09d}.prefab'
            if not f.exists(): _nb(self.sr, 'Prefab of the SD character %s missing (sounds of its movements)' % chara)
            r = None
            for o in UnityPy.load(str(f)).objects:
                if o.type.name != 'MonoBehaviour': continue
                try: tr = o.read_typetree()
                except Exception: continue
                if 'soundAttachInfoList' in tr:
                    r = (tr['soundCueSheetName'], [(x['AnimationName'], (x['FrameKey'] - 1) / 60.0, x['cueName']) for x in tr['soundAttachInfoList'] if x['cueName']])
                    if any(x['EffectObject']['m_PathID'] for x in tr.get('_effectAttachInfoList', [])): print('Note: SD character %s has attached effects, they are not drawn' % chara, flush=True)
            if r is None: _nb(self.sr, 'Prefab of the SD character %s: component with the sounds not found' % chara)
            self.res[k] = r
        return self.res[k]

    def unit_sounds(self):
        """[(time, cue, cue sheets loaded so far)] of the movements of the small characters: AnimationAvatar.UpdateIgnitionAnimationTask 0x26912c8 plays a cue when the running animation reaches its frame, also in every loop.
        All characters of the scripts are in the master table of characters, so all have sounds (InitializeAvatarSound 0x2690358). Panning only exists in a battle that has been set up (BattleSoundPanManager.Initialize), not when a story is played: middle."""
        out = []; sheets = sorted((u['t_in'], n) for u in self.units.values() for n in [self._sd_prefab(u['chara'])[0]] if n)      # a figure without sounds names no sheet (902000100)
        for u in self.units.values():
            snd = self._sd_prefab(u['chara'])[1]
            if not snd: continue
            r = self._sd(u['chara']); names = r['names']; end = 1e9 if u['t_out'] is None else u['t_out'] + u['n_out'] / FPS_UPDATE
            for i, (t0, no, loop) in enumerate(u['anim']):
                t1 = min(end, u['anim'][i + 1][0] if i + 1 < len(u['anim']) else self.end); an = names[no] if 0 <= no < len(names) else names[0]; dur = self._anim_len(r, an)
                for name, key, cue in snd:
                    if name != an or key > dur: continue
                    t = t0 + key; n = 0
                    while t < t1 - 1e-6:
                        if n == 0 or key > 0: out.append((t, cue, [s for q, s in sheets if q <= t]))
                        if not loop or dur <= 0: break
                        n += 1; t = t0 + key + n * dur
        return sorted(out, key=lambda x: x[:2])

    def _fxres(self, name):
        k = ('fx', name)
        if k not in self.res:
            sr = self.sr
            if FLAT:
                d = Path(FLAT) / 'fx'; png = d / (name + '.png')
            else:
                d = sr.ROOT / 'Spine/effectspine' / name / (name + '_skeletondata'); png = sr.ROOT / 'Bild/effectspine' / name / (name + '_skeletondata') / (name + '.png')
            if not (d / (name + '.skel')).exists() or not png.exists():
                _nb(sr, 'Effect %s missing (skeleton/texture)' % name)
            else:
                out = subprocess.run([sr.NODE, sr.SPINE, 'anims', str(d), name], capture_output=True, text=True).stdout.split()
                an = [(a.split(':')[0], float(a.split(':')[1])) for a in out]
                self.res[k] = dict(dir=str(d), stem=name, an=an[0][0], dur=an[0][1], ans=an, scale=skeleton_scale(sr, sr._res() / 'effectspine' / name / (name + '_skeletondata.asset')), tex=cv2.cvtColor(_imread(str(png), cv2.IMREAD_UNCHANGED), cv2.COLOR_BGRA2RGBA))
        return self.res[k]

    def _fxr(self, eid):
        if eid not in EFFECTS: _nb(self.sr, 'Battle card effect %s: not in AnimationEffectNameDictionary' % eid)
        return self._fxres(EFFECTS[eid])

    def _particles(self, eid):
        """Particle effect: its one object with the whole history of this scene (event_particles.Instance)."""
        k = ('pfx', eid)
        if k not in self.res:
            import zlib, event_particles as EVP, event_prefab as EP
            from particles_lines import NichtUmgesetzt
            sr = self.sr; res = sr._res(); name = PARTICLE_EFFECTS[eid]; f = [e for e in self.fx if e['eid'] == eid]
            try:
                env = EP._load(res, 'particleeffect/prefabs/common/%s.prefab' % name); ext = [x.path for x in next(iter(env.assets)).externals]; sy = EVP.systems(env, lambda p, what: EVP.material(res, env, ext, p, what), name)
            except NichtUmgesetzt as ex: _nb(sr, 'Battle card effect %s: %s' % (name, ex))
            inst = EVP.Instance(sy, [(e['t'], e['loop'], e['cell']) for e in f], sorted({e['stop'] for e in f if e['stop'] is not None}))
            if any(y.culling == 0 for y in sy): self._always_seen(name, inst)
            self.res[k] = (inst, zlib.crc32(('%s|%s' % (self.stem, name)).encode()) & 0x7fffffff)
        return self.res[k]

    def _always_seen(self, name, inst):
        """Systems with culling mode 'automatic' that loop stand still while nobody sees them: only allowed if the effect is in view the whole time."""
        W, H = self.sr.P['W'], self.sr.P['H']; ppu = self._ppu(H)
        for r in inst.runs:
            if not any(p[1] for p in r['plays']): continue
            for c in self.cam:
                for t in (c['t'], c['t'] + c['ms'] / 1000.0):
                    if t < r['t'] or r['end'] is not None and t > r['end']: continue
                    cell = [p[2] for p in r['plays'] if p[3] <= t][-1]; x, y = self._screen(cell, self._cam_at(t), W, H)
                    if not (-4 * ppu < x < W + 4 * ppu and -4 * ppu < y < H + 4 * ppu): _nb(self.sr, 'Battle card effect %s leaves the picture while it repeats: not implemented' % name)

    def _draw_particles(self, comp, eid, t, cam, W, H):
        import event_particles as EVP
        inst, seed = self._particles(eid); cell = inst.at(t, seed)
        if cell is None: return
        ppu = self._ppu(H); sx, sy = self._screen(cell, cam, W, H); todo = EVP.Todo()
        c = np.array([(cam[0] - cell[0]) * CELL_UNITS, -(cam[1] - cell[1]) * CELL_UNITS, CAM_Z + 0.1 * cell[1] + 0.1])      # camera seen from the effect
        for y in EVP.ordered(inst.sys): todo += EVP.visible(y, W / ppu, c, ppu, sx, sy, W, H)
        if not todo: return
        if hasattr(comp, 'quads'): comp.quads(todo); return      # graphics card: without fetching the picture back
        out = cv2.cvtColor(comp.read_f(), cv2.COLOR_RGB2RGBA)
        if not EVP.blend(out, todo, 1):
            for q in todo:
                p, a = EVP.sample(q, q[0], q[1]); R = out[q[0]:q[1], q[2]:q[3], :3]
                if q[9]: R += p * a[..., None]; np.minimum(R, 1.0, out=R)
                else: R += (p - R) * a[..., None]
        comp.begin_f(np.ascontiguousarray(cv2.cvtColor(out, cv2.COLOR_RGBA2RGB)))

    def _fxan(self, eid):
        """(Animationsname, Dauer) der Effekt-Animation Nr. EFFECT_NO[eid] (sonst 0)."""
        r = self._fxr(eid); n = EFFECT_NO.get(eid, 0)
        if n >= len(r['ans']): _nb(self.sr, 'Effect %s has no animation no. %d (%d present)' % (r['stem'], n, len(r['ans'])))
        return r['ans'][n]

    def _fxdur(self, eid):
        return self._fxan(eid)[1] / FX_SPEED

    def effect_dur(self, eid):
        return self._fxdur(eid)

    # ------------------------------------------------------------------ Posen
    def _pose(self, r, anim, tt, loop=1, prev=None):
        """Pose zur Animationszeit tt. prev = (vorherige Animation, Schleife, deren Laufzeit): SetAnimation ueberblendet ueber SkeletonDataAsset.defaultMix (AnimationState, Spine-Unity)."""
        fps = float(self.sr.P['SPR_FPS']); fi = int(max(tt, 0.0) * fps + 1e-6)
        pv = self._prev_text(r, loop, prev); um = 0 if pv else self._cycle(r, anim, fps); fi = fi % um if um else fi
        d = self.cache.get((r['stem'], anim, pv, fps, fi))
        if d is None: self._load(r, anim, pv, fps, fi // BATCH * BATCH, um); d = self.cache[(r['stem'], anim, pv, fps, fi)]
        return d

    @staticmethod
    def _prev_text(r, loop, prev):
        return '|'.join([prev[0], '1' if prev[1] else '0', '%.5f' % prev[2], '%.5f' % r['mix'], '1' if loop else '0']) if prev else ''

    def _cycle(self, r, anim, fps):
        """Pictures after which the animation repeats itself (its length is a whole number of pictures), otherwise 0; the poses of one round are used again (like story_render._umlauf)."""
        self._anim_len(r, anim); n = self.res[('len', r['stem'])].get(anim, 0.0) * fps; return int(round(n)) if n >= 1 and abs(n - round(n)) < 1e-3 else 0

    def _load(self, r, anim, pv, fps, lo, um=0, n=0):
        """Poses lo .. lo + n - 1 from the pose server that runs all the time. Before, every 24 poses of every figure started Node anew (150 ms on a fast computer)."""
        n = min(n or BATCH, um - lo) if um else n or BATCH; sr = self.sr
        for j, d in enumerate(sr.pose_daten([r['dir'], r['stem'], anim, ','.join('%.5f' % ((lo + k) / fps) for k in range(n))], dict(os.environ, STORY_PREV=pv))):
            if sr.raster_gl is not None and d.get('draw'): d['_g'] = sr.raster_gl.pack(d)
            self.cache[(r['stem'], anim, pv, fps, lo + j)] = d

    def prepare(self, total):
        """Real time (Watch): all poses of the scene in advance (one round of every animation in use, the blendings, mirrored figures), so that no picture waits for them."""
        fps = float(self.sr.P['SPR_FPS']); need = {}
        for eid in sorted({e['eid'] for e in self.fx if e['eid'] in PARTICLE_EFFECTS}): inst, seed = self._particles(eid); inst.prepare(seed)
        if self.sr.raster_gl is not None and self.sr.raster_gl.soft is not None: self._map_draw().moves()      # drawing by the processor: find out now whether the map can be kept

        def want(r, anim, pv, last, flip):
            um = 0 if pv else self._cycle(r, anim, fps); last = min(last, um - 1) if um else last; k = (r['stem'], anim, pv, um); o = need.get(k, (r, -1, -1))
            need[k] = (r, max(o[1], last), max(o[2], last if flip else -1))
        for u in self.units.values():
            r = self._sd(u['chara']); names = r['names'] if r else []; nm = lambda x: names[x] if 0 <= x < len(names) else names[0]
            if not r: continue
            for i, a in enumerate(u['anim']):
                end = u['anim'][i + 1][0] if i + 1 < len(u['anim']) else total; dur = max(0.0, end - a[0]); an = nm(a[1])
                if i > 0 and r['mix'] > 0:
                    pa = u['anim'][i - 1]; want(r, an, self._prev_text(r, a[2], (nm(pa[1]), pa[2], a[0] - pa[0])), int(min(dur, r['mix']) * fps + 1e-6), u['dir'] == 1)
                if not i or dur >= r['mix']: want(r, an, '', int((dur if a[2] else min(dur, max(self._anim_len(r, an) - 1e-3, 0.0))) * fps + 1e-6), u['dir'] == 1)
        for e in self.fx:
            if e['eid'] not in PARTICLE_EFFECTS: want(self._fxr(e['eid']), self._fxan(e['eid'])[0], '', int(self._fxdur(e['eid']) * FX_SPEED * fps + 1e-6), False)
        for (stem, anim, pv, um), (r, last, flip) in need.items():
            for lo in range(0, last + 1, BATCH):
                if any((stem, anim, pv, fps, k) not in self.cache for k in range(lo, min(lo + BATCH, last + 1))): self._load(r, anim, pv, fps, lo, um, min(BATCH, last + 1 - lo) if pv else 0)
            for k in range(flip + 1): self._flip(self.cache[(stem, anim, pv, fps, k)])
        return sum(last + 1 for _, last, _ in need.values())

    def _flip(self, d):
        """Mirrored pose (kept with the pose, a loop shows it again). Entries beginning with _ are what the compositors keep for the other pose."""
        if '_flip' not in d:
            e2 = []
            for e in d['draw']:
                v = np.array(e['verts'], np.float32); v[0::2] *= -1; e2.append({**e, 'verts': v})
            f = {**{k: v for k, v in d.items() if k[0] != '_'}, 'draw': e2}
            if self.sr.raster_gl is not None and e2: f['_g'] = self.sr.raster_gl.pack(f)
            d['_flip'] = f
        return d['_flip']

    # ------------------------------------------------------------------ Bild
    def _ppu(self, H):
        """Bildpixel je Welteinheit: orthografische Kamera zeigt 2 x Orthogroesse Einheiten ueber die Bildhoehe."""
        if self._ortho is None: self._ortho = ortho_size(self.sr)
        return H / (2.0 * self._ortho)

    def _z(self, H):
        return self._ppu(H) / MAP_QUAD_PX_PER_UNIT      # Bildpixel je Kartenpixel

    def _screen(self, cell, cam, W, H):
        z = self._z(H); return W / 2 + CELL * (cell[0] - cam[0]) * z, H / 2 + CELL * (cell[1] - cam[1]) * z

    def _rect(self, cam, W, H):
        """Place of the whole map picture on the screen: x, y, width, height."""
        z = self._z(H); x, y = (W2 / 2 - z * (MAP_MID + (c + 0.5 - n / 2.0) * CELL) for W2, c, n in zip((W, H), cam, self.size)); return x, y, 4096 * z, 4096 * z

    def frame(self, t):
        """View of the battle card at script time t (RGB float 0..1, H x W x 3): the picture of draw(), without a compositor of the caller."""
        import raster_gl
        W, H = self.sr.P['W'], self.sr.P['H']; soft = None
        try:
            import raster_soft
            if raster_soft.lib() is not None: soft = raster_soft.get_comp(W, H)
        except Exception as ex: print('Note: drawing library: %s' % ex, flush=True)      # noqa: BLE001
        c = soft or raster_gl.get_comp(W, H); self.draw(c, t); return np.clip(c.read_f(), 0.0, 1.0)

    def draw(self, comp, t):
        """Battle card as new base picture of a compositor (raster_gl or raster_soft): map, effects, characters, weather."""
        W, H = comp.W, comp.H; ppu = self._ppu(H); cam = self._cam_at(t); self._map_draw().draw(comp, t - self.start, self._rect(cam, W, H))
        todo = [(e['cell'][1], n, e) for n, e in enumerate(self.fx) if e['eid'] not in PARTICLE_EFFECTS]
        for eid in sorted({e['eid'] for e in self.fx if e['eid'] in PARTICLE_EFFECTS}):
            last = [e for e in self.fx if e['eid'] == eid and e['t'] <= t]      # one object: it lies where it was played last
            if last: todo.append((last[-1]['cell'][1], self.fx.index(last[-1]), eid))
        for _, _, e in sorted(todo, key=lambda x: x[:2]):      # effects lie behind the characters, far rows first
            if not isinstance(e, dict): self._draw_particles(comp, e, t, cam, W, H); continue
            if t < e['t'] or (e['stop'] is not None and t >= e['stop']) or (not e['loop'] and t >= e['t'] + self._fxdur(e['eid'])): continue
            r = self._fxr(e['eid'])
            d = self._pose(r, self._fxan(e['eid'])[0], ((t - e['t']) % self._fxdur(e['eid'])) * FX_SPEED); sx, sy = self._screen(e['cell'], cam, W, H)
            comp.sprite(d, r['tex'], FX_SCALE * r['scale'] * ppu, sx, sy, 1.0, 1.0, ('effekt',)); comp.clamp01()
        order = []
        for uid, u in self.units.items():
            if fade_faktor(u, t) is None: continue
            order.append((self._unit_cell(u, t)[1], uid))
        for _, uid in sorted(order):
            u = self.units[uid]; r = self._sd(u['chara'])
            if not r: continue
            idx = max(i for i, a in enumerate(u['anim']) if a[0] <= t + 1e-9); ai = u['anim'][idx]; names = r['names']      # the same tolerance as in fade_faktor: 11.95 s of the player is 11.950000000000001 s of the script
            nm = lambda x: names[x] if 0 <= x < len(names) else names[0]
            an = nm(ai[1]); tt = max(0.0, t - ai[0])
            prev = None
            if idx > 0 and tt < r['mix']:      # Ueberblendung von der vorherigen Animation (defaultMix des SkeletonDataAsset)
                pa = u['anim'][idx - 1]; prev = (nm(pa[1]), pa[2], ai[0] - pa[0])
            if not ai[2]:
                dur = self._anim_len(r, an); tt = min(tt, max(dur - 1e-3, 0.0))
            d = self._pose(r, an, tt, ai[2], prev)
            if u['dir'] == 1: d = self._flip(d)
            sx, sy = self._screen(self._unit_cell(u, t), cam, W, H); sc = AVATAR_SCALE * r['scale'] * ppu
            f_ = fade_faktor(u, t)
            if f_ < 1.0: d = {**{k: v for k, v in d.items() if k[0] != '_'}, 'draw': [{**e, 'col': [c * f_ for c in e['col']]} for e in d['draw']]}      # _Color = (f,f,f,f): je Slot rgb x f^2, alpha x f (Beleg oben)
            comp.sprite(d, r['tex'], sc, sx, sy + AVATAR_DY * ppu, 1.0, 1.0, None)
        w = self._weather(W, H)
        if w is not None: w.draw(comp, t - self.start)

    def _anim_len(self, r, an):
        k = ('len', r['stem'])
        if k not in self.res:
            out = subprocess.run([self.sr.NODE, self.sr.SPINE, 'anims', r['dir'], r['stem']], capture_output=True, text=True).stdout.split()
            self.res[k] = {a.split(':')[0]: float(a.split(':')[1]) for a in out}
        return self.res[k].get(an, 1.0)
