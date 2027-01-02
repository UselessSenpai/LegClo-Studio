# Changelog

All changes to LegeClo Studio and LegeClo Watch, newest version first. Both programs share one version number.

## 0.1.73-beta (2 January 2027)

More speed for computers without a strong graphics card. Nothing looks different.

### Changed
- LegeClo Watch without a graphics card: **figures need about 40 % less time**, with the same picture. Points that are already covered by a part in front are left out.
- LegeClo Watch without a graphics card: **rain and storm in battles need about a fifth of the time**, again with the same picture. What belongs to a whole drop is calculated once per drop instead of once per point, and the gaps between the drops not at all.
- LegeClo Watch without a graphics card: battle maps with a glow only calculate it where something glows.
- Weak computers therefore show the simple figures (rougher edges when time runs short) less often. Measured four times at 1920x1080 on one processor core with invented figures: in a scene with a camera zoom for 0 % of the pictures instead of 97 %, in one with a large effect for 50 to 84 % instead of 97 %.

### Known issues
- Not yet tested on Windows. Times measured on Linux.
- Computers that draw with the graphics card are as fast as before.

## 0.1.72-beta (30 December 2026)

Wishes from the feedback.

### Added
- LegeClo Watch: **your own name.** Options, General: what the characters call you instead of "the captain". It counts from the next scene on, also in saved videos.
- LegeClo Watch: **full screen for the pages** with F11 or Alt+Enter. Both keys also work in the player, as F does.

### Changed
- LegeClo Watch: **new options window** with three sheets (General, Playback, Saving) and a short explanation for every option, as in the coming player. All settings are kept.
- LegeClo Watch: **sharper buttons, plates and icons.** They had fewer points than they need on the screen and looked washed out, most of all Story Theater and Reprint Events. Now they have twice as many in each direction (enlarged once with Real-ESRGAN, nothing is calculated on your computer).
- LegeClo Watch: the balloon of a voice line is wider to the left, so that the text keeps clear of its outline.
- LegeClo Watch: the list of the characters and the Legend Records move evenly with the mouse wheel and no longer skip several lines.

## 0.1.71-beta (30 December 2026)

### Fixed
- Char Story: **all four versions of Hohenheim were only called "Hohenheim"**, without the version in brackets, and LegeClo Translate had no field for it. Whoever changed the name of one of them changed all of them. They are now called *(little)*, *(old)*, *(origin)* and *(racequeen)*, and two versions of Littley *(dress)* and *(legend)*. All other names were right. If you have already changed the name: right click it, write "Hohenheim" into the name again and the name of the version into the field below.
- LegeClo Translate: the field of a name that several versions share is now called "Name (the same for all versions)".
- LegeClo Watch without a graphics card: **the ground was missing in 43 battle scenes** (8 maps: ruins, ruins_2, castle, underground_passage, arena_large, arena_medium_night, cerberus_field, laboratory_indoor).
- New installations: LegeClo loads UnityPy 1.25 and no longer the newest version. UnityPy 1.26.2, published on 29 December, crashes while reading the scripts of the game. Existing installations keep the version they have.

## 0.1.70-beta (29 December 2026)

### Fixed
- Story Theater: chapters 5 to 8 showed the summary of chapters 1 to 3. The English version of the game has it like this; in the Japanese one they share the summary of chapter 4, now here as well. All other 120 sections were checked and are right.

## 0.1.69-beta (29 December 2026)

### Fixed
- LegeClo Translate: **a finished scene could disappear from the output folder just by paging through it.** 1218 official English lines in 654 scenes have a space at the end. The text field drops it, and that counted as a change: the scene was open again. Your saved lines were not lost.
- After **Save as**, and with a save file of an older version, your own finished scenes were shown as imported ones. They are recognised again, also those where it has already happened.
- The list of changes got a half sentence for every short pause while typing. Now it is one entry per change.
- The window of a scene could not be closed when the save file could not be written (disk full), and no other scene could be opened. A finished scene that cannot be written is now reported.
- "Scene finished and written" was also shown when you had kept the version of another translator.
- After an import, your own scenes that only waited for one of the imported names were written only at the next start.
- After choosing another game folder or output folder, the marks of the lists still belonged to the former one.
- Temporary folders of voices with a changed speed were left behind after a crash.

## 0.1.68-beta (29 December 2026)

### Changed
- LegeClo Watch: **looping films need far less work.** Every loop was read from its file and enlarged again and again. Now its finished pictures stay in the memory while the loop is running (at most a sixth of the free memory, 600 MB), nothing is saved to the disk. Without a graphics card, 1280x720: 11 ms before, 0.9 ms now per picture; the pictures are exactly the same.
- LegeClo Watch: **smoother on screens with 60 Hz.** The clock of the scene and the screen never run quite equally, so a picture was shown twice and the next one left out again and again. Now the screen sets the rhythm. The performance log says how much of the time that worked. Only where the graphics card draws straight into the window.
- The player no longer looks at the clock up to a thousand times per second while it waits, and no longer searches the script for choices each time.

### Fixed
- LegeClo Watch: a film file could stay open after its scene, then Windows did not delete the temporary folder at once.
- LegeClo Watch: a picture of the pages that was damaged in the cache (Watch ended while writing it) was never made anew.
- LegeClo Watch: the button of a voice line could stay on "playing" when its sound could not be written.

## 0.1.67-beta (28 December 2026)

### Fixed
- LegeClo Translate: **a scene with all lines saved could stay unfinished without a word,** because the English name of a speaker was missing. The window of the scene now names the speaker. When the name is added or changed later, all scenes with it are written again by themselves, so that LegeClo Watch shows them.
- **Signs in choices:** the game's font for the choices has no curly quotation marks, long dashes and accents. They were left out in the picture (don’t became dont). In translations the plain signs are written now. Dialogues keep the curly ones.
- LegeClo Watch: a scene that was imported once hid a newer approved translation of the same scene. Now the newer one is shown, the log says so. Scenes of your own always come first.

### Added
- LegeClo Translate warns if a choice is too long for its button, has several lines or contains letters the font does not have.

## 0.1.66-beta (28 December 2026)

### Fixed
- LegeClo Translate took English texts with signs like ～ or ！ for Japanese: it warned about Japanese letters, scenes with such an official English line looked unfinished, and the text of an imported line with ～ was not shown.
- **LegeClo Watch says why a translation is not used.** If a finished or approved translation does not fit the script of your game folder, the scene was shown in Japanese without a word. The log now names the reason (another version of the script, missing lines, missing names).
- A damaged file in `Translate/Output` no longer keeps a scene from playing; Watch then uses the approved translation or the text of the game.

## 0.1.65-beta (28 December 2026)

### Changed
- LegeClo Translate: **imported scenes count as finished.** They get the green tick in all lists, the window of the scene says who made them, and it shows their text instead of the suggestion. Before, a scene that somebody else had already finished looked as if nobody had worked on it.
- A line of an imported scene that you save unchanged keeps the name of its translator.

## 0.1.64-beta (27 December 2026)

### Fixed
- **Hiccup at the start of a scene:** the picture already ran while Windows was still opening the sound output (70 to 90 ms), and the clock jumped back afterwards. Now the sound is opened first; the first picture stands meanwhile.
- When sound and picture are a little apart, the picture runs up to 10 % faster or slower for a moment instead of jumping.

### Changed
- Windows: while a scene plays, Watch asks for a slightly higher priority on the graphics card too. A game in the background had held up single pictures for up to 0.5 s. The performance log says whether Windows agreed. Whether it helps has not been measured yet.

## 0.1.63-beta (27 December 2026)

### Changed
- **Films cost less with a graphics card:** a film picture is sent in its own size and enlarged by the graphics card, with the same points and weights as before (at most 1 of 255 levels different). For a film of 1334x750 at 1920x1080 that saves the processor about 5 ms per film picture (one core) and half of the data to send. Films larger than the picture size and computers without a graphics card work as before. `LEGECLO_FILM_CARD=0` switches it off.
- The performance log names the size and the picture rate of the films.

### Known issues
- Tested with a software graphics card and an invented film; not yet with a real card.

## 0.1.62-beta (27 December 2026)

### Changed
- **Still pictures and films are no longer drawn again and again:** after the first character or the first fade of a scene, Watch did not notice any more that nothing in the picture changed. Now a still picture is drawn once, and each picture of a film once instead of twice. Less work for the graphics card and the processor; the average time per picture in the player falls accordingly.

### Fixed
- Films: the start of the first film, a loop that begins anew and the change to the next film could hold the picture up for 30 to 50 ms, when pictures were skipped just then. The first five pictures of the running and of the next film are now read in advance (about 30 MB each at 1920x1080).
- Without a graphics card, a still picture (only a background, no figure) became a wrong, blurred one when the window changed its size or was opened again, until something in the scene changed. Found while comparing with the Rust version.

## 0.1.61-beta (27 December 2026)

### Added
- **Simple figures when the time runs short:** if a computer cannot keep up, the figures are drawn with one instead of four samples per point, everything else stays as it is. That takes about half the time, can hardly be seen, and changes within a scene as needed. A smaller picture size only comes after that. For the processor and the graphics card.
- **Four kinds of scenes that stopped or were drawn the slow way**, now with evidence from the game code: effects on "place 9" (`sc_main158_1`, `cs_rllu_01`), a black frame over a film (`sc_event92_3_1`), shaking and zoom with a film (`cs_lancelot_03`, `cs_michael_shogatsu_03`), a third value when a character leaves a battle card (`sc_event111_1_2_koma`).
- Tests that run without game files, also on GitHub for Windows and Linux (`tests/run.py`): drawing, poses, playback, player and the scripts of all 3234 scenes.

### Changed
- **Without a graphics card, one processor core, 1920x1080** (invented figures, one of GitHub's Windows computers, processor way without AVX2): 1 to 10 of 900 pictures skipped with one or two figures, camera zoom, film and a large effect. The version before skipped a fifth to more than half of the pictures in a comparison on another computer (films hardly any).
  - Parts of a figure that lie behind opaque ones cost nothing any more: figures take about half the time at full quality.
  - Camera zoom and shaking hardly take extra time (1 to 2 ms instead of 9 to 14 ms).
  - Windows: Watch goes slightly before other programs while a scene plays. With another program that keeps the same core busy, 1 to 7 of 720 pictures are skipped; without this, five of six were.
- Graphics cards: fewer passes over the whole picture; every picture of a film is sent once instead of twice.
- Scenes with many characters start faster: the names of their animations no longer need a program start each (10 ms instead of 70 to 150 ms per character).
- The picture differs by at most 1 of 255 levels at full quality.

### Fixed
- **Windows, one processor core: the picture could stand still for seconds.** Threads that waited for their turn kept the processor busy instead of sleeping. In 10 s that left 16 to 54 of 600 pictures, now 578 to 601. This error was in the versions before as well.
- Computers without any OpenGL kept the pictures and textures of every scene played in memory until Watch was closed.
- Playback waited forever if the program for the poses hung; it is now ended after 20 s and started again.
- Saving videos was no longer possible until the next start after an unexpected error (for example a missing drive).
- After a picture drawn the slow way, a still scene could go on showing it (found in the code, not seen). Such pictures were also up to one level too dark.

### Known issues
- Tested on Windows with placeholder graphics, not yet with the game's own pictures and not yet on a real graphics card.

## 0.1.60-beta (27 December 2026)

### Changed
- Poses of the characters need less than half the time (large character: 0.76 ms instead of 1.92 ms per pose). Texture positions and triangles, the same in every pose, are calculated and handed over once per batch. The poses are the same to the last digit.

### Fixed
- **Hangs in the first second of a scene:** the first picture is now in the window before sound and clock start.
- **Hang when a background or still is shown for the first time:** all of them are on the graphics card before the scene starts.
- **Hangs during camera zooms:** the comparison of the graphics card with the processor is now always done before the scene. It was left for the playback in about one of five scenes.
- **Hang when poses are requested in advance:** permanent helper threads instead of a new one every time. Work that has not begun yet no longer keeps the drawing waiting.
- **Hang of 100 to 150 ms when something moves after a still picture:** the still picture is now shown again and again, so that the graphics card stays awake. This cause is an assumption from the logs and still has to be confirmed.

### Known issues
- Not yet tested on Windows. Checked on Linux with the scripts of all 3234 scenes and placeholder graphics (1.6 million pictures): no scene stops with an error.

## 0.1.59-beta (27 December 2026)

### Fixed
- **"No picture: Frame at ..." in three battle dialogues** (`sc_main3_3` at 11.95 s, `sc_main41_3_koma`, `sc_main41_4_koma`): the scene stopped when a character appeared at a time that a computer cannot store exactly. Checked with the scripts of all 603 battle dialogues, without game graphics.

## 0.1.58-beta (27 December 2026)

### Added
- **Picture size** in the options of Watch: **Auto**, 1080p, 900p or 720p. Weak computers get a smaller picture, scaled up in the window, instead of a stuttering one. With Auto, Watch measures every scene and uses the result for the next one. The size in use is shown at the bottom of the player. Saved videos keep their full size.
- The performance log keeps up to 100 hangs per scene (before: the first 25), the longest ones if there are more, and names the whole time of each picture.

### Changed
- Particles are prepared all at once instead of one after the other: 1.2 ms instead of 22 ms for 600 particles. With a graphics card they need far fewer drawing commands. The picture is the same.
- Fades between two moved backgrounds take 3 ms instead of 18 ms per picture (less than 1 of 255 levels difference, also in saved videos).
- A jump forward in a film goes on from the present picture instead of reading the film from the beginning.

### Fixed
- **Series of short hangs, one every 16 pictures,** in scenes with long movements: poses already removed from the memory were not calculated in advance again, and the ones needed next were removed first.
- **Hang of about 0.1 s when particles begin** in event pictures and battle effects: their state at the start was calculated a second time at that moment.
- Watch and Translate stopped with an error as soon as a file with approved translations was in `Translate/Approved`. The character stories that were left out there before are left out again.
- Poses of short effects were calculated in advance far beyond their end.
- Playback could stop with an error if a picture needed poses whose calculation was just being started.
- Every scene played left a thread and its memory behind until Watch was closed.

### Known issues
- Not yet tested on Windows. Times measured on Linux with invented figures and particles.
- Single long hangs in `cs_asaka_ushio_02` and `sc_event115_0_1` are not explained yet; the performance log should now name the place.

## 0.1.57-beta (26 December 2026)

### Added
- **`Update.bat`** in the main folder brings LegeClo to the newest version from GitHub. It only touches files that belong to the program. Game files, Japanese scripts, `Tools`, `Export`, settings and own translations stay as they are.
  - Files in `Data` and `Translate` that you have changed yourself are kept. Changed program files are replaced, your versions are saved in a folder `Backup_...`.
  - Bars show how far download, check and replacing are.
  - The download is checked file by file before anything is replaced. If something goes wrong, the version before is restored.
  - If you already have the newest version, `Update.bat` looks for missing and damaged program files and offers to load them again.
  - Versions up to 0.1.56-beta do not have it yet: download LegeClo once more by hand.

### Known issues
- `Update.bat` has not been tested on Windows yet.

## 0.1.56-beta (26 December 2026)

### Changed
- The changelog carries the version in its name (`CHANGELOG_0.1.56-beta.md`), and Watch shows the version in the options at the bottom right.
- `Check_Files.bat` has moved from the main folder to `programs`. It is an optional check of the game files and not needed for normal use.
- The program folder is called `programs` instead of `programme`. Pictures and voices already converted are taken along on the first start.
- Reports and backup folders of the Studio have English names and headings throughout (`Resource_Compare.csv`, `Resource_Compare_Applied.txt`, `Backup_...`).

### Fixed
- Scripts put together from English text and Japanese flow were recorded as plain copies of the source after a phone sync or import.
- The Studio named an error file and a list that do not exist (`produktion_fehler.txt`, `Resource_Compare.csv`); the README named three program files by their old names.

## 0.1.55-beta (26 December 2026)

### Changed
- **Without a graphics card**, measured with two processor cores at 1920x1080:
  - Grey or sepia characters with a soft edge (flashbacks in battle dialogues) are drawn by the drawing core instead of in Python: the slowest picture of a test scene takes about 15 ms instead of 160 ms.
  - Characters take about 25 % less time per picture, on processors without AVX2 about 30 % less.
  - Effects of the stage are drawn up to 10 % faster.
  - Films, shaking and moving backgrounds need several ms less per picture.
- The picture is the same up to rounding (at most 1 of 255 levels in three test scenes).

### Known issues
- Not yet tested on Windows.

## 0.1.54-beta (25 December 2026)

### Added
- LegeClo Translate: the button **Menu texts** opens a table with the menus, buttons and messages of Watch, the player and Translate. Every text can be changed. The changes are in the save file and in **Export finished scenes**, and count after a restart, also in LegeClo Watch (interface language English).
- LegeClo Translate: the version of a character (the words in brackets) and the names of the chapters (for example `Ch.1`) can be edited. In the Story Theater a right click on a film strip opens title, chapter and summary, like in the list of events.

### Known issues
- Not yet tested on Windows.

## 0.1.53-beta (25 December 2026)

### Added
- LegeClo Translate: names, titles, summaries, profiles and voice lines on the pages that are already in English can be edited, too, like the Japanese ones (click; on buttons and lists right click). LegeClo Watch shows them after a restart. If a text is used at several places, the window says so.
- LegeClo Translate: **Original text** shows the Japanese text for them, from `page_texts.json` in `Translate/Originals`. The file is made from the Japanese master tables (`watch_texts.py --originals`) and is part of LegeClo; the tables themselves are not.

## 0.1.52-beta (25 December 2026)

### Changed
- User guide: LegeClo Translate explained completely: working with the mouse, special characters, Japanese scripts, where finished scenes are written, official English scenes, export and import, names of the translators.

## 0.1.51-beta (25 December 2026)

### Changed
- LegeClo Translate: the Japanese scripts for **Original text** now have a fixed place, `Translate/Originals`. The folder stays on your computer and is not part of the repository. A folder chosen with **Originals** comes first; `Skripte_JP` next to the LegeClo folder still works.

### Fixed
- LegeClo Translate: whoever only ticks the unchanged line or text of another translator no longer replaces their name. A finished scene now names everybody who translated lines of it, not only the person who finished it.

## 0.1.50-beta (25 December 2026)

### Added
- LegeClo Translate: **Original text** also works in scenes that are already in English. The Japanese scripts come from a folder of your own (button **Originals**; `Skripte_JP` next to the LegeClo folder is found by itself). They are not part of LegeClo. It is missing for some `cs_` scenes.
- LegeClo Translate: buttons for the special characters of the game (♪ ☆ ★ ♡ ♥ … ― ～ “ ”). They are inserted at the cursor.
- LegeClo Translate: **Save file → Export finished scenes** writes all finished scenes, names and page texts into one zip file; **Import finished scenes** takes over such a file or single `.evsc` files. LegeClo Watch plays them without a save file. If another version of a scene is already there, Translate shows who made both and when, and asks which one to use.

### Fixed
- LegeClo Translate: a finished scene that came from somebody else, or from another save file, was deleted from the output folder as soon as one line of it was edited. It now stays until you decide to replace it.

## 0.1.49-beta (25 December 2026)

### Added
- LegeClo Translate: suggestions for six episode titles that were missing on the character pages of Asclepius (New Year), Sigurd (Wedding), Master Saffie (Hot Spring) and Michael (Thanksgiving).

## 0.1.48-beta (25 December 2026)

### Fixed
- **Battle scenes with a small figure that has no sounds of its own** (Syldra, figure 902000100) could stop with "No data evidence: sound ... (.acb: No such file)", for example `sc_main252_2_koma` and `sc_sub11_1_2_koma`. The figure appears in 33 battle scenes.

### Changed
- LegeClo Translate no longer fills the console with sound messages ("QAudioFormat not supported", "device not open"). They were harmless.

## 0.1.47-beta (25 December 2026)

### Fixed
- **Ten scenes could not be played or saved** ("loop points not readable" or "WAV shorter than the waveform"): main story chapters 91 and 92 (`sc_main91_1`, `sc_main91_2_koma`, `sc_main92_1`, `sc_main92_2_koma`) and the event scenes `sc_event16_0_1`, `sc_event27_1_2_koma`, `sc_event27_3_2_koma`, `sc_event27_4_1`, `sc_event40_3_2_koma` and `sc_event51_4_1`. Four pieces of music are stored in a slightly different way, and one sound effect has another sampling rate.

## 0.1.46-beta (24 December 2026)

### Fixed
- **No voices at all in LegeClo Translate with some headphones** ("OpenError", seen with a Corsair VOID PRO Wireless): the sound output refused the format it had been opened with, and every line then showed "No voice". Translate now tries the other formats of the device, and if it refuses all of them, plays through a second way of Windows (waveOut).
- If the sound output cannot be opened, the Play button stays usable, so the line can be tried again.

### Added
- The logs now say which sound format is in use, which ones were refused, and how long a scene needed to load.

## 0.1.45-beta (24 December 2026)

### Fixed
- **Voices in LegeClo Translate broke off right after they had started** when Windows reported a change of any sound device, for example when a screen with sound or a headset woke up. The line now goes on. If the standard output itself changes, the line starts again on the new one.

## 0.1.44-beta (24 December 2026)

### Fixed
- **Voices in LegeClo Translate** (reported in the first episodes of Furfur and Quetzalcoatl):
  - The sound stopped for a moment when the program was busy, for example while the pictures of a scene were being prepared. A voice line is now played on its own and no longer depends on the rest of the program.
  - A line sometimes stayed silent with the message "vgmstream: decoding ..." if it was asked for twice in a short time, for example by quick clicks.

## 0.1.43-beta (24 December 2026)

### Fixed
- **Drawing check:** if the graphics card fails while drawing the test picture, the processor now draws. If a damaged driver ends the whole program during the test, the next start uses the processor instead of running into the same problem again.

## 0.1.42-beta (24 December 2026)

### Added
- **Older computers (AMD, Intel and NVIDIA):** on the first start, Watch and Translate draw a test picture with the graphics card and with the processor, which takes a second or two. If the graphics card draws it wrong or is too slow, and the processor is clearly faster, the processor draws from then on. The picture is the same in both cases. The test runs again after a change of graphics card, driver or processor. The result is in `Logs/Watch_log.txt`.

### Changed
- Fire, force fields and fog need less work of the graphics card, about a quarter less in our measurement. The picture is exactly the same.
- New installations download FFmpeg 8.1 instead of the newest development version. That one no longer works together with the video encoders of older NVIDIA cards (GTX 900 and 1000 series).
- The log now names the video encoder that is really used. Saving always uses the processor (libx264), which works on every computer; the log used to name the graphics card's encoder.

## 0.1.41-beta (24 December 2026)

### Added
- **LegeClo Watch saves videos without playing them:** the option **Save video** now has three settings: **Off**, **While watching** and **Only save**. With **Only save**, the play button saves the episode, chapter or event. The line at the bottom of the page shows the progress, a click on it stops the saving, and more entries can be added meanwhile.

### Changed
- **Save video is off at first.** Before, it was on without anyone having chosen it, so every scene was also saved in the background, which slowed down the playback. If you have used the switch before, your choice stays.
- **Scenes start sooner.** Figures, voices and music that were already needed for another scene are used again instead of being converted again, and the check of the scene and the mixing of the sound take less time. Measured with two scenes of chapters 6 and 7: about a quarter less waiting for the first scene and 40 to 55 % less for the following ones. Picture and sound are the same.
- **Fullscreen:** the controls only appear while paused or when the mouse is at the lower edge of the screen. The mouse pointer disappears after 2.5 seconds as before.

### Fixed
- Two scenes chosen one after the other were saved at the same time and slowed each other down. They now wait for each other.
- Folders that LegeClo Translate left behind in `_Temp` after a crash are now cleaned up.

## 0.1.40-beta (24 December 2026)

### Fixed
- **Camera zoom check in LegeClo Watch:** its limits now have more room, so that the picture from the report about Ch.6 "Rush 2" passes for certain. The same check also slowed down saving videos of such scenes.
- **Playing while "Save video" is on:** saving now runs with lower priority, so that it takes less time away from the player.

## 0.1.39-beta (24 December 2026)

### Fixed
- **LegeClo Watch, very few pictures per second during camera zooms** (reported in Ch.6 "Rush 2", when Hohenheim defeats the Abyss): before a scene the program checks whether the graphics card draws a camera zoom exactly. One slightly different point was enough to fail, and then the processor drew all zoomed pictures, which is about ten times slower. The check now tells harmless rounding of the graphics card from a real error.

### Changed
- `Logs/Performance_log.txt` says how this check ended.

## 0.1.38-beta (24 December 2026)

### Added
- **Furigana in LegeClo Translate:** the button **Furigana** (F3) next to **Original text** shows the reading in small hiragana above the kanji of the Japanese text. It is off at first, and the program remembers it. The picture of the game stays as it is.
- Where the game's script gives a reading itself, that one is shown. All others are chosen from the whole sentence and compared with the dictionary. Paler readings with a dotted line are uncertain: the mouse over the word shows the alternatives.
- The start of LegeClo Translate loads one more package once (Janome, about 20 MB). Without internet the program starts as before and takes the readings from its dictionary only.

## 0.1.37-beta (24 December 2026)

### Fixed
- **Text box missing in pictures of LegeClo Translate:** in scenes with a camera zoom the box disappeared from the first zoomed line on. It is now always drawn, also for the lines that the program has to draw in its slower way (for example a camera zoom over a movie). LegeClo Watch had the same gap in that slower way.
- Camera zooms in LegeClo Translate use the fast way again. The internal check compared a picture with text box against one without and therefore always failed.
- On computers without a usable graphics card, a few characters (for example Yato) could be drawn with misplaced parts of the face and clothes in that slower way.

## 0.1.36-beta (24 December 2026)

### Added
- Prepared suggestions for the first episode of 17 more character stories, 40 in total, among them Solomon, Hades and Michael. They were missing in 0.1.31-beta, although its list called the suggestions complete.
- Names of the speakers in these stories.

## 0.1.35-beta (24 December 2026)

### Added
- **LegeClo Translate shows at a glance what is translated:** a green tick on finished episodes, chapters and events, and a number like 12/60 on those you have begun. In the list of characters, ✓ means all episodes are finished and ● means begun.

### Changed
- **Voices in LegeClo Translate** are played in a new way: the sound output stays open as long as the window is open, so the beginning of a line is not lost while Windows or the headphones wake up. If there is no sound output, the window says so, and the log names the output that is used.

### Known issues
- On one Windows computer a voice line stayed silent and stopped after about a second. The new playback is meant to fix this but is not yet tested on Windows.

## 0.1.34-beta (24 December 2026)

### Fixed
- **LegeClo Translate, voice list on the page Char Story:** a click on a voice line plays it again, and a right click opens the window with the suggestion. Before, both did nothing.

## 0.1.33-beta (24 December 2026)

### Fixed
- **LegeClo Translate:** when save files are joined, the newer line now also wins if the translators live in different time zones. Times are shown in the time of your computer as before.
- `Changelog.txt` lists the changes of an added save file at once.

### Changed
- The user guide explains what happens when two people translate the same line.

## 0.1.32-beta (24 December 2026)

### Added
- **Approved translations:** save files of LegeClo Translate in the folder `Translate/Approved` are delivered with the program. Watch puts the finished scenes, titles, profiles and voice lines together from them, without LegeClo Translate. Several files are possible; for the same line the newest one counts. The own output folder comes first, then the approved translations, then the text of the game. The folder is still empty.
- Some character stories are missing.
- The user guide explains how to play translations made by others and how translators work together.

### Known issues
- LegeClo Translate and the approved translations are not yet tested on Windows.

## 0.1.31-beta (24 December 2026)

### Added
- Prepared suggestions for the first episode of 19 more character stories, 23 in total. Two lines, episodes 2 and 3, and the stories of ten characters are missing.
- Names of the speakers in these stories.
- Translate shows where a line comes from: official English text of the game, suggestion, or the translator. Scenes that are already English are marked.

## 0.1.30-beta (24 December 2026)

### Added
- Prepared suggestions for the page texts: all chapter titles and summaries, all event names, and names, episode titles, profiles and voice lines of 38 Japan-only characters. The texts of ten characters and a few lines are missing.
- Prepared suggestions for the first character stories: Kirin 1, Sherlock Holmes 1, Overlord 1 and Minamotono Yoshitsune 1.

## 0.1.29-beta (24 December 2026)

### Added
- Prepared suggestions for the events 104 to 115. With this, all events are complete. The page texts and the character stories follow.

## 0.1.28-beta (24 December 2026)

### Added
- Prepared suggestions for the events 99 to 103. More will follow.

## 0.1.27-beta (24 December 2026)

### Added
- **LegeClo Translate, Local model:** a language model on your own computer (Ollama or LM Studio) can write suggestions for the lines that have none. Optional, works offline, can be stopped and continued.
- Prepared suggestions for the events: Events 91, 97 and 98 are complete, and the single Japanese scenes of older events. More will follow.

### Known issues
- LegeClo Translate is not yet tested on Windows. The local model was tested with a stand-in, not with a real model.

## 0.1.26-beta (24 December 2026)

### Added
- **LegeClo Translate keeps your work after an update:** every time it saves, it also writes a safety copy to `Documents\LegeClo Translate` and keeps the state of the last seven days there. A new version finds the copy and offers to restore it.
- Button **Save file** with **Restore**, **Back up**, **Add another save file**, **Open** and **Save as**. **Restore** also takes the save file of an older version.
- The user guide explains LegeClo Translate.
- Prepared suggestions: The Main Quest is complete now (Ch.151 to 205), the events follow.

### Fixed
- **LegeClo Translate:** after opening another save file, its finished scenes are written to the output folder too. Before, only titles and names were.
- Folders of an older LegeClo that were still stored as the output or suggestions folder are no longer used by a new version.

### Known issues
- LegeClo Translate is not yet tested on Windows.

## 0.1.25-beta (24 December 2026)

### Added
- **LegeClo Translate:** prepared suggestions for Main Quest Ch.152 to 170, and for the names of all speakers in the Main Quest and the events. More will follow.

### Changed
- **LegeClo Studio** is started with `Legacy\Start_Studio.bat`. It works as before; Watch and Translate stay in the main folder.
- The glossary has more names and terms from the official English texts.

### Known issues
- LegeClo Translate is not yet tested on Windows.

## 0.1.24-beta (24 December 2026)

### Added
- **LegeClo Translate** (`Start_Translate.bat`): translate the Japanese scenes and page texts.
  - One still picture per line with the game's text box, English text to edit, back / next and Save for every line.
  - Voice line with play / pause and a speed slider.
  - Button **Original text**: the Japanese text below the English one. The mouse over a word shows its reading and meaning (dictionary included, works offline).
  - Titles, summaries, profiles and voice lines are edited by a click on them.
  - Save file, changelog, name of the translator for every line, and save files of several people can be put together.
  - Prepared suggestions for Main Quest Ch.151, the titles up to Ch.154 and 84 names. More will follow.
- **Watch** plays finished translations instead of the Japanese text.

### Fixed
- **Choice menus in Watch:** the menu did not appear and the first answer was always taken (19 scenes).

### Known issues
- Not yet tested on Windows.

## 0.1.23-beta (24 December 2026)

### Changed
All of this is about computers without a graphics card:
- **Snow, blizzards and sandstorms** are drawn about twice as fast.
- **Volcano weather** takes less than half the time.
- **Fire, force fields and rain** are drawn 10 to 30 % faster, on processors without AVX2 rain about twice as fast.
- **Battle scenes with moving backgrounds** and characters with soft edges need less preparation for every picture.
- Processors without AVX2 now need SSE4.2 (every processor since 2011) for the fast way of drawing.

### Known issues
- Not yet tested on Windows.

## 0.1.22-beta (24 December 2026)

### Fixed
- **Stutters during playback:** snow, blizzards and sandstorms were calculated a second time at the moment they begin, up to half a second for one picture. The state prepared before the scene starts is now really used.
- **Smaller stutters** when figures change their pose: poses are prepared in smaller parts and with lower priority, so they get in the way of the drawing less often.
- **Without a graphics card:** sandstorms are drawn about 4 times faster. Shaking and zooming backgrounds and blizzards are faster too.

### Known issues
- Not yet tested on Windows.

## 0.1.21-beta (24 December 2026)

### Changed
- **Snow, blizzards, sandstorms and speed lines in dialogues** are drawn by the graphics card. Before, the processor drew every flake on its own: a blizzard took more than a second per picture on a slow computer.
- **Without a graphics card:** rain, fog, fire and the force fields are drawn about twice as fast, blizzards and sandstorms about 10 times as fast.

### Known issues
- Not yet tested on Windows.

## 0.1.20-beta (24 December 2026)

### Fixed
- **Films** showed their first picture twice, ran one picture (1/30 second) late and never showed their last one. Repeating films stuttered a little at every new start. The working copy of a film is made again the first time it is played.
- **Rain** falls slightly tilted, as in the game. With a graphics card it was drawn straight down.
- **Without a graphics card:** pictures with magic effects are drawn about 2 to 3 times faster.

## 0.1.19-beta (23 December 2026)

### New
- **Check_Files.bat** checks the game files in the background and writes Logs/File_check.txt: missing files, event pictures, battle maps, weathers and movies that cannot be read.

### Fixed
- **Event pictures:** the last missing effects are shown (events 4, 8 and 10, bg_event_story_013 and bg_event_legeslot_001). The stage of bg_event_story_012 with its moving spotlights was not shown at all.
- **No pause between scenes:** the next scene starts at once instead of after 0.3 seconds.
- **Without a graphics card:** sandstorms are about 3 times faster.

### Known issues
- Without a graphics card, rain, thunderstorms, sandstorms and the volcano weather are not smooth on processors with few cores.
- Not yet tested on Windows.

## 0.1.18-beta (23 December 2026)

### New
- **Tapping characters:** a click on the character on the Char Story page plays one of her My Page lines, on her season days also the season line, as in the game. Three Japanese lines of Asklepios (Engage Voice 1 to 3) are added.

### Changed
- **Story Theater:** the play button of a chapter plays all of its scenes in a row at once, without the list of parts. The arrows in the player jump between the scenes. Events keep their list of episodes.

### Fixed
- **Short hiccups when a character slides in** during battle dialogues: the soft edge is now calculated on the graphics card instead of being sent to it in every picture.
- sc_main283_1 (the camera zooms out beyond the picture) is no longer refused.
- **Volcano weather** (sc_main239_2_koma, the last refused scene): smoke, embers and the dark sky are drawn. Its material was in a folder of the game files that the program did not look into.
- Event picture bg_event_story_015: the missing effect is shown (same reason).
- **Battle maps without a graphics card:** while the camera stands still, only the moving parts of the map (water, light) are calculated again.

### Known issues
- Five older event pictures lack one effect each: events 4, 8 and 10, bg_event_story_013 and bg_event_legeslot_001.
- Without a graphics card, the volcano weather and sandstorms are not smooth.
- Not yet tested on Windows.

## 0.1.17-beta (23 December 2026)

### Fixed
- **Battle dialogues are smooth:** they took 200 to 300 ms per picture. The poses of the small figures come from the pose program that is already running and are calculated before the scene starts; before, Node was started anew all the time. The soft edge of the talking characters is calculated once instead of in every picture.
- Particle effects and weather in battles are drawn by the graphics card without fetching the picture back (about 90 scenes).

### Known issues
- One scene is still refused: sc_main283_1 (the camera zooms out beyond the picture).
- Not yet tested on Windows.

## 0.1.16-beta (23 December 2026)

### Fixed
- **Camera zoom:** a zoom strength written as a whole number in the script (2 or 3) was read as almost 0. 12 scenes were refused because of this. The game converts the number, so the camera zooms in by 2 or 3.
- **Silent sounds:** for the same reason, sounds with the volume 1 were silent (101 sound effects in 47 scenes, 1 piece of music).
- **Scenes that stopped in the middle:** in 4 scenes (sc_event38_4_1, sc_event39_4_1, sc_event76_3_3, sc_main138_3) the camera shows a narrow strip below the background. The strip now has the colour the game shows there.
- Shaking during a battle (sc_event2_3_2_1_koma): only the talking characters shake, the map stands still.
- Characters with a soft edge that are grey at the same time (sc_event99_3_1).

### Known issues
- One scene is still refused: sc_main283_1 (the camera zooms out beyond the picture).
- Not yet tested on Windows.

## 0.1.15-beta (23 December 2026)

### Fixed
- **Battle dialogues play:** 607 scenes in which a character talks during a battle (events, main story, sub story, tutorial) were refused, so the player jumped over them. An old rule still blocked the soft edge of the talking characters, although it has been implemented since 14 December.

### Known issues
- 15 scenes are still refused because something in them has no evidence yet (14 of them solved in 0.1.16).
- Not yet tested on Windows.

## 0.1.14-beta (23 December 2026)

### Fixed
- **Jerky characters on the page Reprint Events:** the animated event pictures took the number of poses per second from the scene prepared last. In a fresh session that was the old default of 12, and it changed while a scene was being prepared. The page now always uses 60.

### Known issues
- Not yet tested on Windows.

## 0.1.13-beta (23 December 2026)

### Fixed
- **Events have as many episodes as in the game:** the list showed every scene as a part of its own, so an event had up to 15 parts. The game has one episode per quest (usually 5), made of the scenes before, during and after its battle. The list and the player now count like that. The scenes and their order are unchanged, and |< and >| still go scene by scene.

### Known issues
- Not yet tested on Windows.

## 0.1.12-beta (23 December 2026)

Events and chapters play as one, and closing really stops.

### Added
- **List of the parts:** the Story button of an event and the play button of a chapter open a list. Play everything, or start at any scene.
- **All parts in one window:** the next part follows by itself, full screen stays on. Buttons |< and >| (keys P and N) go to the previous and next part.
- **Volume slider** in the player, with mute (keys Up, Down and M). The volume is remembered.

### Changed
- **Auto play** now only decides whether the next event, chapter or episode follows. The parts of one event or chapter always follow each other.

### Fixed
- Closing the player ends the playback. Before, the next scene opened anyway.

### Known issues
- Between two parts there is a short pause while the next scene is set up.
- Not yet tested on Windows.

## 0.1.11-beta (23 December 2026)

Characters and events in Watch are shown like in the game.

### Fixed
- **Size and place of the characters** (Char Story and Reprint Events): every character has the same scale and is placed by the anchor point the game uses. Before, each figure was made to fit into its area together with weapons, wings and capes, so some were tiny and some huge. What is wide now disappears behind the panels.
- **Backgrounds of the events** (Reprint Events): complete and moving. 56 events have an illustration of their own (figures, light, particles), which was missing. The others show the background with all its layers, for example drifting clouds, floating stones and light. The event's character stands in front of it, as large as in the game.
- **Event 23:** the light in two event pictures was a plain square, now it has its texture.
- Colours of the event list as in the game.
- Text in the speech balloons no longer touches the frame.
- **Legend Records:** the story of 216 characters consists of three records. They were joined to one text, now each has its own tab.
- Thin light lines in plates, balloons and patterns are gone.
- The gear icon is no longer squashed.

### Added
- **Search field** for the characters.
- **Options** open in a window of their own, the same on every page (gear at the top right).
- **Reprint Events** rearranged: large logo, clearer list without doubled names, one Story button for the selected event (or double-click it).
- The tabs Episode and Voice hang on the panel like in the game.
- Particle effects: random direction of movement, movement noise that changes with age, shifted stretched particles.

### Known issues
- Six older events show their picture without one small effect (falling petals, dust or light): events 4, 8, 10, 13, 15 and Legeslo. Watch writes this into its log.
- Not yet tested on Windows.

## 0.1.10-beta (23 December 2026)

Battle cards show the right map with the right weather.

### Added
- **Story Theater:** 53 dialogues during battles that were missing in the list (for example main story 1-2, 2-2, 3-2). The game shows them, but their names differ from the others.
- **Weather on battle cards:** rain, mist, snow, sandstorm, thunderstorm and falling lights (46 scenes).
- **Moving maps:** water, light and drifting clouds on the maps move as in the game.

### Fixed
- **Map of the battle cards:** all scenes showed the same forest. Now each scene has the map of its battle (54 maps, by day, cloudy or at night), and the camera stops at the edge of smaller maps as in the game.
- Battle cards are drawn directly in the picture instead of through the main memory.
- **Computers without a graphics card:** rain, mist, fire and similar effects are drawn 20 to 60 times faster (rain: 0.08 instead of 2 seconds per picture, measured on two processor cores at 1080p).
- Anubis, Artemis (Bunny), Arthur (Wedding) and Ganesha, reported with display errors in 0.1.0-beta: checked against the game files. All parts are drawn in the order and transparency the game data states; this is the original artwork.

### Known issues
- One Japanese scene (`sc_main239_2_koma`, volcano weather) is refused: a part of its weather effect has no evidence yet.
- 45 scripts of tutorial battles are refused: they are shown during a running battle, and no map is known for them. They are not in the list of Watch.
- Sandstorm on battle cards takes 0.2 to 0.35 seconds per picture without a graphics card.
- Not yet tested on Windows.

## 0.1.9-beta (23 December 2026)

The 124 scenes that were still refused play now, and the sound follows the rules of the game.

### Added
- **Sandstorm** (49 scenes) and **blizzard** (5 scenes).
- **Event finales** (7 scenes: events 14, 16, 22, 25, 27, 35, 40): particles and the moving light effect.
- **Battle cards** (63 scenes): the last two particle effects.
- **Battle cards:** the sounds of the effects and of the movements of the small characters (weapons, cries), with the reverb of the game. They were missing completely.

### Fixed
- **Missing sound effects:** when a script started the same sound effect again without stopping it first, the earlier one was dropped. About 2400 sounds in 625 scenes were missing.
- **Volume of music and sound effects:** the volume stored in the sound files of the game was ignored. Most music was too loud, and pieces differed in loudness from the game.
- **Volume of the voices:** they come from the middle and were 3 dB too loud compared with music and sound effects.
- A new sound effect with its own volume now also changes the sound effects that are still playing, as in the game.
- Music that is started again while it plays goes on instead of starting from the beginning. A stop command with the name of another piece no longer stops the music.
- Two sound effects that consist of several sounds (56 and 136) played only the first one.
- A sound effect that is cut off by the script fades out instead of ending hard.
- **Battle cards:** effects are drawn behind the characters, as in the game. They were in front.
- **Concentration lines** had the wrong size.

### Known issues
- The new sounds are checked with the original sound files, but not yet by ear on Windows.

## 0.1.8-beta (23 December 2026)

### Added
- **Snow** (11 scenes): the rules of its particles are now taken from the game's engine. Two earlier assumptions about particles were wrong and are corrected.

### Known issues
- 124 scenes are still refused: 63 battle cards (two particle effects), 49 with a sandstorm, 5 with a blizzard and 7 event finales. The list of 0.1.7-beta left out the scenes with sandstorm, blizzard and snow.

## 0.1.7-beta (23 December 2026)

A check of all 3314 scripts for scenes that the program refuses. 70 more scenes play now.

### Added
- **Event pictures:** the large animated pictures at the end of most events and in some main story chapters (figures that move, background, light) are drawn from the game files, in Watch and in videos. 49 scenes were refused because of them. 7 scenes are still refused: 6 with particles (events 14, 22, 25, 27, 35, 40) and 1 with a moving light effect (event 16).
- **Battle cards:** effects that repeat until the script stops them (15 scenes).

### Fixed
- Scenes that switch the darkening or the black frame off without having switched it on were refused (4 scenes). The game simply shows nothing, or a short fade.
- Two scenes name an effect that the game does not know. The game skips it, now the program does too.

### Known issues
- 63 battle card scenes are still refused because of two particle effects.
- On a processor alone (no usable graphics card) the event pictures need more time than other scenes, because figure and light effects fill the whole screen: 34 ms per picture in 1080p and 17 ms in 720p with 2 cores.

## 0.1.6-beta (23 December 2026)

### Added
- **Watch:** titles, summaries, preview pictures, event names, dates and logos, episode titles, profiles and voice lines of the Japanese-only entries, taken from the master tables of the Japanese version. Up to 55 chapters (151 to 205), 19 events (97 to 115) and 48 characters, as far as the scenes are in the game folder. The texts are Japanese.
- Characters and voice lines that also exist in English keep their English name. Characters that exist only in Japan show the name of their files with the Japanese name behind it.
- Events of the Japanese version carry its dates, marked "(Japan)".

### Fixed
- **Watch, Reprint Events:** events without a summary no longer show an empty speech balloon.
- **Watch, Reprint Events:** newer events had no large background picture (it lies in another file than for the older ones).

## 0.1.5-beta (23 December 2026)

### Fixed
- **Fades:** scenes that change the colour of a fade while it is still visible were refused (among them the last main story chapters 204 and 205). The behaviour is now taken from the game code.

## 0.1.4-beta (23 December 2026)

### Added
- **Watch, Story Theater:** main story chapters from 151 on under "Main Quest Pt.2", marked "JP". They were never released in English. How many appear depends on the game data: the global version contains them up to chapter 170, the Japanese version up to chapter 205.
- **Watch, Reprint Events:** 32 events of the English game data that were not in the list, and events that exist only in Japanese (marked "JP"). All events run through in the order of their dates; the Japanese ones, whose dates are not known yet, follow in the order of their numbers.
- **Watch, Char Story:** characters that exist only in Japanese, marked "JP".
- The additional scenes are found in the game data by their file names. Titles, summaries and pictures of the Japanese ones are not in the global data and stay empty; character names come from the file names.

### Fixed
- **Watch, text box:** many Japanese characters were missing. The text now uses the game's own Japanese font.
- **Watch, Reprint Events:** events 71 to 78 were listed one year too early (wrong year in the game's list; the start dates of the event table are right).

### Known issues
- Dialogues in the middle of a battle (53 scenes of the main and sub story) are not listed, because they have no background of their own.
- The Japanese scenes have not been played completely yet; pictures, voices and music of these scenes must be in the game data.

## 0.1.3-beta (23 December 2026)

### Changed
- **Watch without a usable graphics card:** a new drawing core lets all cores of the processor draw the scene, with the same resolution and quality (at most 5 of 255 brightness levels different, a little more at the edges of the text box while it shakes). Measured with 2 processor cores and no graphics card, 1080p, full screen: about 60 pictures per second with one or two figures. Before, one picture took 55 ms (one figure) to 80 ms (two figures). Text box, full screen and the character page work the same way. Used automatically if there is no OpenGL 3.3 or if it is only imitated by the processor; computers with a graphics card draw as before.
- **Watch, on every computer:** the poses of a looping animation are calculated once and then used again. Before, every round was calculated anew for as long as the figure was visible. In one minute of a test scene this took 14.8 s of processor time, now 3.3 s; it also needs less memory.

### Added
- `LEGECLO_DRAW=processor` or `LEGECLO_DRAW=opengl` forces one way of drawing (for tests).

### Known issues
- The new drawing core has not been tried on a real Windows computer yet, only its libraries in a Windows emulation (Wine). The ARM library was tested in an emulator under Linux.
- Some prefab effects are drawn by a slow way if there is no graphics card; the picture can stutter while they are visible.
- Very old processors (before about 2009, for example Core 2) still cannot start LegeClo, because Python packages it needs do not support them.

## 0.1.2-beta (23 December 2026)

### Fixed
- **Watch, real-time playback:** over a still picture without a figure, the text box stopped at its first state and new letters did not appear (error in 0.1.1-beta).

## 0.1.1-beta (23 December 2026)

### Fixed
- **Watch:** after every scene its sound file (about 70 to 120 MB) stayed in `_Temp` for good, because it was still open when the folder was deleted. It is now released first, and deleting is tried again if Windows still holds a file.
- **Watch:** at the start, work folders left behind by a Watch that ended during a scene (or by earlier versions) are deleted.
- **Watch, real-time playback:** Python's memory cleanup could stop everything for a moment; it now runs after the scene. Waiting for the screen no longer holds up the rest of the program.
- **Watch, real-time playback:** hang of about 0.1 s at the first line of text and when a film starts; both are now loaded before the scene begins.

### Changed
- **Watch, character page:** the figure moves with 60 instead of 30 pictures per second and needs less processor time. It is drawn exactly in the size shown.
- **Watch, real-time playback:** the text appears in the game's own text box (name plate, letter by letter, page arrow) instead of a line of text below the picture. Layout, pictures, fonts and typing speed come from the game data. The opacity slider in the player works like the one in the game; the game's value when new is 100 %. Saved videos keep the subtitle settings (.ass).
- **Watch, full screen:** only the picture, without borders. The controls and the mouse pointer disappear after 2.5 seconds without mouse movement. Double click or F switches full screen on and off.
- **Watch, real-time playback:** the graphics card draws straight into the window. Before, every picture was copied into the main memory, scaled by the processor and only then shown. If a system does not support this, the former way is used automatically (`LEGECLO_DIRECT=0` forces it).
- **Watch, real-time playback:** figures are prepared for the graphics card in the background. The processor work per picture is about six times smaller (one figure 1.3 -> 0.2 ms, two figures 1.8 -> 0.3 ms in the same test). Resolution and quality stay the same on every computer.
- Figures need far fewer calls to the graphics driver. The picture differs from the former one by at most 1 of 255 brightness levels (82 pictures compared).
- Poses that have not been needed for a while are removed from memory during playback.

### Added
- **Watch:** hardware detection at the start (processor, x64 or ARM, all graphics cards, the one really used). The way of drawing is chosen by what works on the computer: straight into the window, copied through the main memory, or processor only. The result is in `Logs/Watch_log.txt`, also a note when Windows uses the weaker one of two graphics cards.
- `Logs/Performance_log.txt`: after every scene played, Watch writes the hardware and the measured times. If a picture takes longer than 20 ms, the log also names the place in the program where it was waiting. Please send this file when playback is slow.

### Known issues
- Computers without a usable graphics card do not reach 60 pictures per second in full quality (improved in 0.1.3-beta).
- Tested on Windows with an NVIDIA card only. AMD, Intel and Windows on ARM: please send `Logs/Performance_log.txt`.
- Single short hangs are still possible; the performance log names the place.
- The known issues of 0.1.0-beta remain.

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
- Slow or stuttering playback on AMD graphics cards: not reproduced yet; since 0.1.1-beta `Logs/Performance_log.txt` contains the times needed to find the cause. Saving a clip during playback adds CPU load (see the point above).
- Speech bubble and figure size: reported without details; a screenshot is needed.

## 6.4.0-test (17 December 2026)

- Self-contained installation: Python, ffmpeg, vgmstream and Node.js are downloaded into `Tools` on the first start.
- Game data is found automatically in `GameData`.
- User guide and README in English.
