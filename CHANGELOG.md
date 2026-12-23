# Changelog

All changes to LegeClo Studio and LegeClo Watch, newest version first. Both programs share one version number.

## 0.1.0-beta (23 December 2026)

First version of the new numbering. It follows 6.4.0-test.

### Fixed
- **Watch:** the Back button on the Character Story page led to a crash.
- **Watch:** the Character Story episodes of Brunhild (China), Claudette (China), Hijikata Toshizo (China) and Ishikawa Goemon were shown as missing.
- **Figures:** cut-off, stretched or missing parts. This also affected scenes and saved videos. Checked with: Arthur (Christmas, Valentine), Asclepius, Dantalion, Gan Ning, Hades (Taisouhuku), Hattori Hanzou (Mizugi), Hermie, Ishikawa Goemon, Isis, Jeanne d'Arc (Mizugi), Kaede Fuyou, Nadia, Nyarlathotep (Gakuen), Richard I, Yama (Onehalf), Yamato Takeru (Future), Yato.
- **Watch preview:** wrong colours of bright effects (for example Furfur's flame).
- **Watch preview:** the figure shown before could appear for a moment, or the new figure stayed empty.
- **Watch preview:** some figure data was only found when the game folder was named `com.dmm.johren.ntk.legeclo`.
- **Memory:** Watch kept every scene played in memory. In a test on Windows it used 3.0 GB after four scenes; now it is about 0.65 GB after seven.

### Changed
- Logs, messages, command options, and file and folder names are English. The Studio interface is still available in German, French and Japanese.
- `Daten` is now `Data`, `Berichte` is now `Reports`. Existing data is moved on the first start; nothing is overwritten.
- The former German command options still work. The environment variables (`LEGECLO_...`) only have their English names.
- Videos saved with an earlier version keep the old figure errors. Produce them again to get the corrected figures.

### Known issues
- Anubis, Artemis (Bunny), Arthur (Wedding), Ganesha: reported display errors without a cause found so far. A picture from the original game is needed to compare.
- Voice subtitles are missing where the game data has no text: Merlin and Percival (all lines), Artemis (My Page 1), Caesar (Wedding, Affection Lv2), Aids (1 line).
- Saving videos always encodes on the CPU (libx264), although the Watch log names the hardware encoder it found (NVENC, AMF or QSV). Hardware encoding has to be switched on with `LEGECLO_ENCODER=auto`.
- Slow or stuttering playback on AMD graphics cards: not reproduced yet; a log is needed. Saving a clip during playback adds CPU load (see the point above).
- Speech bubble and figure size: reported without details; a screenshot is needed.

## 6.4.0-test (17 December 2026)

- Self-contained installation: Python, ffmpeg, vgmstream and Node.js are downloaded into `Tools` on the first start.
- Game data is found automatically in `GameData`.
- User guide and README in English.
