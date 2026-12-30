# LegeClo – User Guide

LegeClo plays and saves the story scenes of the discontinued game *legend clover X* from **your own copy** of the game files.
It has three programs:

- **LegeClo Watch** (`Start_Watch_Render.bat`) – watch scenes in real time in an interface that looks like the game. Recommended for most users.
- **LegeClo Translate** (`Start_Translate.bat`) – translate the Japanese scenes and texts into English, line by line.
- **LegeClo Studio** (`Legacy\Start_Studio.bat`) – the full tool: library of all scenes, batch video production, phone sync and story bot.

All of them run on **Windows 10/11 (64-bit)**. You do **not** need to install Python or anything else yourself.

Older computers work, too, with graphics from AMD, Intel or NVIDIA. On the first start, Watch and Translate test whether the graphics card draws correctly and fast enough. If not, the processor draws the same picture. Delete `Logs\drawing_check.json` to repeat the test.

---

## 1. Installation

1. **Download this repository** – on GitHub: *Code → Download ZIP*, then unpack it, or `git clone` it. The name of the file `CHANGELOG_….md` shows the version; Watch shows it in the options at the bottom right.
   You can rename the folder at any time while LegeClo is closed.
   Where to put it:
   - a folder **you can write to** with a **short path**, for example `D:\LegeClo\` or `C:\LegeClo\`
   - enough free space: about 2 GB for the programs, plus your game data and saved videos
   - **not** in `C:\Program Files` (no write access), **not** in a OneDrive/cloud-synced folder (Desktop and Documents often are),
     not on a network drive; best without special characters (ä, ö, ü, …) in the path
   - spaces in the path are fine
   If Windows shows *"Windows protected your PC"* when you start a `.bat` file from the downloaded ZIP: *More info → Run anyway*.
2. **Copy your game data into `GameData`.** Take the game's data folder from your Android device or emulator,
   for example `Android\data\com.dmm.johren.ntk.legeclo`, and copy the whole folder into `GameData`:

   ```
   GameData\com.dmm.johren.ntk.legeclo\files\resource\adv\...
                                                  \characters\...
                                                  \sound\...
                                                  \fileInfo
   ```

   Other publisher versions (e.g. `com.dmm.johren.en.legeclo`) work the same way. Watch and Studio find the folder automatically.
   The more of the game you had downloaded on the device, the more scenes can be played.
3. **Start `Start_Watch_Render.bat`** (double-click). The first start runs the **setup**:
   - A console window asks: *Download uv (Python manager) now? [Y/N]* – press **Y**.
     It downloads Python 3.12 and the Python packages into the `Tools` folder (about 600 MB, a few minutes).
   - Then a window lists the external programs that are still missing – **ffmpeg**, **vgmstream** and **Node.js** – with source, size and licence.
     Click **Download**. (Studio also offers **adb** for the phone connection; it is optional.)
   - When everything is there, Watch opens. Later starts work offline and skip the setup.

Everything the setup downloads is stored only in `Tools\`. LegeClo never uses programs from anywhere else on your PC.
To repair a broken tool, delete its sub folder in `Tools\` and start again – the setup downloads it again.

### What is in the folder

| Folder / file | Contents |
|---|---|
| `Start_Watch_Render.bat` | starts LegeClo Watch |
| `Start_Translate.bat` | starts LegeClo Translate (see section 3) |
| `Legacy\Start_Studio.bat` | starts LegeClo Studio |
| `Update.bat` | loads the newest version of LegeClo |
| `GameData\` | **your** game data (you copy it here; never uploaded) |
| `Tools\` | Python, packages, ffmpeg, vgmstream, Node.js, adb (filled by the setup; never uploaded) |
| `Data\Master\Master_Tables.zip` | the game's master tables (names, episode titles, Story Theater, events) |
| `Data\Watch_Texts\` | texts for Watch, built from the master tables |
| `Data\Phone_Text\` | English story scripts (used by Studio to replace non-English scripts) |
| `programs\` | the programs, the story engine and the interface graphics (`watch_assets`, `story\choice_menu`, `story\chapter_card_data`) |
| `Export\` | saved videos (default; can be changed) |
| `Logs\` | `Watch_log.txt` – every step of Watch; `Performance_log.txt` – hardware and drawing times of every scene played; `File_check.txt` – result of `programs\Check_Files.bat`, an optional check of the game files (missing or unreadable game files) |
| `_Temp\` | temporary work folders (removed automatically) |

---

### Update to a new version

1. Close Studio, Watch and Translate.
2. Double-click `Update.bat` in the main folder. It loads the newest version from GitHub (about 40 MB), or tells you that you already have it. Bars show the progress; at the end you see the name of the changelog.

Only files that belong to the program are replaced. Your game files, scripts, `Tools`, `Export`, settings and translations are not touched.

- **Files you have changed yourself:** in `Data` and `Translate` your version stays. Other program files are replaced, and your version is saved in a folder `Backup_<version>_<date>`.
- **Repair:** if you already have the newest version, `Update.bat` checks all program files. If some are missing or damaged, it asks and then restores only these. A program file you have changed yourself also counts as changed; answer `N` to keep it.
- **Something goes wrong:** the version before is restored. The reason is in `Logs\Update_log.txt`. If the computer was switched off during an update, start `Update.bat` again first.
- **Name of the folder:** it stays as it is. The version is in the name of the changelog and in the options of Watch.
- **Folder made with `git clone`:** it is updated with Git.

Versions up to 0.1.56-beta have no `Update.bat`. Download the new version once by hand.

## 2. LegeClo Watch

### Pages

**Title** – click **GAME START**.

**Char Story** (main page)
- Left: all characters, sorted by name (variants such as *(valentine)* in brackets). Pick one.
- Middle: the character's standing model, animated like on the game's character page. Click the character to hear one of her lines at random, like in the game (on special days also the line of that day).
- Right, tab **Episode**: the character story episodes. Click one to play it.
- Tab **Voice**: the character's voice lines. Click one to hear it; the model shows the matching face and the line appears in a balloon.
- **Search field** above the list: part of a name or version, for example `arthur wedding`.
- **Legend Record 1 to 3**: the story of the character. Some characters have only one record.
- Below the tabs: the character's Legend Record text.
- Bottom left: **Story Theater** and **Reprint Events**. **Back** returns to the title.

**Story Theater** – tabs *Main Quest Pt.1*, *Main Quest Pt.2* and *Sub Quest*. Click a film strip to see its picture and summary,
then the play button to watch it. A chapter plays like the game's album player: the scene before the quest, the komageki of its battle,
then the scene after the quest. Battles themselves are not shown.

**Reprint Events** – use **−** / **+** to choose the year and click an event to see its background, character and summary.
The **Story** button opens the list of its episodes, numbered like in the game: play all, or start at any episode. A double click on the event plays it from the beginning.
In the Story Theater, the play button of a chapter plays all of its scenes in a row; the arrows in the player jump between them. Closing the player ends the playback.

On every page, the gear at the top right opens the options. F11 or Alt+Enter shows the pages in full screen.

### Options

Three sheets: **General** (language, import folder, your name), **Playback** (picture size, auto play) and **Saving**.

| Option | Meaning |
|---|---|
| Your name | What the characters call you, from the next scene on. Empty: "the captain" |
| Import folder | The game's `resource` folder. Leave empty: the folder in `GameData` is used automatically |
| Language | Interface language (applies after a restart) |
| Auto play | After the chosen episode, chapter or event, continue with the next one. The parts of one chapter or event always follow each other |
| Picture size | Only for watching. If the time runs short, Watch first draws the figures a little simpler (hardly visible, and only as long as needed). **Auto**: computers that are still too slow then get a smaller picture (900 or 720 rows, scaled up in the window) instead of a stuttering one; Watch learns from every scene played, and the change counts from the next scene on. **1080p**, **900p**, **720p**: fixed. Saved videos always keep their full size |
| Save video | **Off**: only watch. **Watching**: also save each chosen scene as a video in the export folder. **Only save**: the play button saves the episode, chapter or event without playing it |
| Quality | small, medium, large or lossless |
| Export folder | Where saved videos go (default `Export\` in the LegeClo folder). **Open folder** opens it |

### Save videos without watching

Choose **Only save** in the options and click the play button of an episode, chapter or event. The line at the bottom of the page shows the progress; a click on it stops the saving. You can choose more entries meanwhile, they are saved one after the other.

### Real-time player

Space = pause, Left/Right = 5 s back/forward, F, F11, Alt+Enter or double click = fullscreen, S = text box on/off, Up/Down = volume, M = mute, P/N = previous/next part, Esc = leave fullscreen.
The text appears in the text box of the game. The slider next to **Text box** sets its opacity, like the slider in the game.
In fullscreen, the controls appear when you pause or move the mouse to the lower edge of the screen. Saved videos have subtitles (.ass) instead of the text box.
A choice menu is answered in the player, like in the game.

The player draws the scene live (about 60 fps at 1080p). Before a scene starts, its sound and subtitles are prepared – this takes a few seconds;
the next scene is already prepared while the current one plays.

### Play translations made by others

Some scenes exist only in Japanese. The download contains **suggestions** for many of them (`Translate\Suggestions`), but nobody has checked these texts, so Watch does not show them. Watch shows a translation when a translator has finished it and you have the **save file** (`.json`).

1. Copy the save file into the folder `Translate\Approved`. Several files next to each other are fine.
2. Restart Watch. Finished scenes, titles, profiles and voice lines are now in English.

You do not need LegeClo Translate for this. Save files that are already in `Translate\Approved` of the download work without any step.

| Folder or file | What it is | Shown in Watch |
|---|---|---|
| `Translate\Suggestions` | texts made in advance by an AI, not checked | no |
| Save file in `Translate\Approved` | texts finished by translators | yes |
| `Translate\Output` | scenes you finished yourself | yes, before all others |

A scene that is still Japanese is not finished yet: every Japanese line and every speaker name must be saved. Some character stories are missing.

---

## 3. LegeClo Translate

With `Start_Translate.bat` you translate the Japanese scenes and page texts into English. You need the game data in `GameData`; it is only read, never changed. To see the Japanese text of scenes that are already in English, you also need the scripts of a Japanese version: [where they go](#where-the-japanese-scripts-go-japanese-text-in-scenes-that-are-already-english).
At the first start, enter your name or nickname. It is stored with every line you translate, so everybody can see later who translated what.

### Translate a scene

The pages look like in Watch. Choose an episode, chapter or event the same way. It opens at the first line that is not saved yet.

1. You see a still picture of the scene with the text box of the game. Below it is the English text, which you can edit. Many scenes already have a **suggestion**, made in advance by an AI. Check it and make it better.
2. Listen to the line with **Play / Pause**. The slider next to it sets the speed.
3. **Original text** shows the Japanese text below the English one. Move the mouse over a word to see its reading and meaning. The button **Furigana** (F3) shows the readings in small hiragana above the kanji. Paler readings with a dotted line are uncertain; move the mouse over the word to see the alternatives.
4. **Save line** marks the line as finished. **Next** and **Back** go to the other lines; you can also drag the picture to the left or right.

| What | Key |
|---|---|
| Save the line | Ctrl+S |
| Save the line and go on | Ctrl+Enter |
| Line before / next line | Alt+Left / Alt+Right, Page up / Page down |
| Voice | Ctrl+Space, or click the picture |
| Japanese text on / off | F2 |

- What you type is kept at once, but a line only counts as finished with **Save line**. If you change it later, save it again.
- Scenes that are already English in the game can be edited, too. The window shows where a text comes from: **Official English text of the game**, **Suggestion, not checked by a person**, or the translator's name and the time. An official line stays as it is until you change it.
- The small buttons (♪ ☆ ★ ♡ ♥ … ― ～ “ ”) insert the special characters of the game at the cursor. Other emojis are not in the game's font.
- Keep `<name></name>` in the text. It stands for the name of the player.
- The name of a speaker is translated once and then used in all scenes.
- Names and terms of the official English texts are listed in `Translate\Glossary.md`.

### Everything with the mouse

1. Click into the text field and write, or click **Suggestion**.
2. Click **Save line**. The button shows **✓ Saved**.
3. Click **Next**, or drag the picture to the side.
4. After the last open line the scene is written by itself. At the top right you see **Scene finished and written to the output folder**.

A click on the picture plays the voice.

### Where the Japanese scripts go: Japanese text in scenes that are already English

**Original text** also works there, but LegeClo does not contain the Japanese scripts. Copy the files from `...\files\resource\adv\scenario` of a Japanese game folder directly into `Translate\Originals` (`<scene>.evsc.bytes`; `<scene>.evsc` works, too). Do not put them into `GameData`. You can also choose another folder with the button **Originals** at the bottom of the window. The scripts are only read. The Japanese texts of the pages (names, titles, summaries, Legend Records, voice lines) are already part of LegeClo. For some character stories the Japanese text is missing.

### See what is already translated

| Mark | Meaning |
|---|---|
| Green tick | every line of the episode, chapter or event is saved, or its finished scenes were imported |
| Orange number, e.g. 12/60 | begun: 12 of 60 lines are saved |
| No mark | not begun, or already English in the game |

In the list of characters, ✓ stands for a character with all episodes finished and ● for one that is begun. If the number is full but there is no tick, the name of a speaker is still missing. The marks also count the lines you took over from the save files of others.

When you open an imported scene, you see its text, and at the top who made it. You can change it: a line you save goes into your own save file. The imported scene stays in use until all its lines are saved; then LegeClo Translate asks whether your version should replace it.

### Titles, summaries, profiles and voice lines

Click the text on the page. On buttons and in lists, use the right mouse button.

| Page | Where | What you can edit |
|---|---|---|
| Char Story | right click in the list, or click the name below the figure | name and version (the words in brackets) |
| Char Story | right click an episode or a voice line | title of the episode; name and text of the voice line |
| Char Story | click the Legend Record | the record that is shown |
| Story Theater | right click a film strip, or click title or summary | title, chapter, summary |
| Reprint Events | right click an event, or click name or summary | name, summary |


- Official English texts can be changed, too. **Original text** shows the Japanese text. If there is none, it shows the English text of the game.
- The same text of the game has the same translation everywhere. If it is used at several places, for example the name of a character with several costumes, the window says so, and the change counts for all of them.
- Texts that are part of a picture, for example the logos of the events, cannot be changed.

### Menus, buttons and messages

The button **Menu texts** at the bottom of the window shows the texts of the program itself in a table: pages, options, player and LegeClo Translate.

1. Search for the text and double click the right column.
2. Type your text and click **Save**. An empty field brings back the text of the program.
3. Restart LegeClo Translate and Watch.

- Parts like `%s` and `%d` are filled in by the program and must stay, in the same order.
- The changes count for the interface language English. They are in the save file and in **Export finished scenes**.
- Words that are part of a picture of the game cannot be changed.

### Watch your translation

When every line of a scene is saved and the names of all speakers are translated, the finished scene is written by itself. Watch then plays it instead of the script of the game. Restart Watch if it was already open.

| What | Where |
|---|---|
| Finished scenes | `Translate\Output\adv\scenario\<scene>.evsc`, with the same name as in the game |
| Names, titles, summaries, profiles | `Translate\Output\texts.json` |
| Who made which finished scene | `Translate\Output\Scenes.json` |
| Who translated how much, all changes | `Translate\Output\Credits.txt`, `Changelog.txt` |

- **Japanese scenes** are written only when every line is saved. There is never a half Japanese, half English file. Until then Watch plays the scene in Japanese.
- **Official English scenes**: only the lines you have changed count. The finished file has your lines and the official text for all others.
- If you change a line of a finished scene, the scene is taken out of the output folder until you save the line again.
- Every file is a complete scene. You can copy single ones or delete them; without the file, Watch plays the script of the game again. The game folder is never changed.
- Watch does not need the save file for this.

### Your work after an update

Your work is saved in `Translate\Progress\Translation.save.json`. Every time, a safety copy is also written to your documents, into the folder `LegeClo Translate`. It also keeps the state of the last days.

With `Update.bat` your work simply stays where it is. If you unpack a new version by hand instead:

1. Unpack the new version into a new folder and start `Start_Translate.bat` there.
2. Translate finds the safety copy and asks whether it should be restored. Click **Yes**. Your lines, titles, names of translators and the list of changes are back, and the finished scenes are written again for Watch.

You can also do it yourself with the button **Save file** at the bottom of the window:

| Entry | Meaning |
|---|---|
| Restore ... | Bring back your work from a safety copy or from the save file of an old version (0.1.24 and 0.1.25 wrote no safety copies: choose `Translate\Progress\Translation.save.json` in the old folder) |
| Back up ... | Write a copy to a place of your choice, for example a USB stick |
| Add another save file ... | Take over the work of another translator. A saved line wins against an open one, otherwise the newer one |
| Open ... / Save as ... | Go on working in another save file |
| Export finished scenes ... | All finished scenes, names and page texts in one zip file |
| Import finished scenes ... | Take over such a zip file or single `.evsc` files, see *Work together* |

New suggestions of an update never replace a line that you have edited.

Two things are not in the save file: scenes you have **imported** (import them again) and your Japanese scripts in `Translate\Originals` (copy the folder, or choose one outside of LegeClo with the button **Originals**).

### Suggestions from a model on your own computer (optional)

Some scenes have no suggestion. A language model on your computer can fill them in. It works offline, no text is sent to the internet. Nobody needs this to translate or to watch.

1. Install [Ollama](https://ollama.com) or [LM Studio](https://lmstudio.ai) and download a model that knows Japanese. With 8 GB of graphics memory, models with about 8 to 9 billion parameters fit (a download of about 5 to 8 GB, once). LM Studio: also start its local server.
2. In Translate, click **Local model** at the bottom of the window. The model is found by itself.
3. Choose what to translate (character stories, events, Main Quest and Sub Quest, or all scenes) and click **Start**. You can go on working meanwhile, or stop and continue later.

- Lines that already have a suggestion, or that you have edited, are left alone.
- The model sees the speaker, the lines before and the terms of the glossary. Answers with Japanese letters, without the name of the player or with other mistakes are asked again once, then the line stays empty.
- The suggestions are in your documents, `LegeClo Translate\Local suggestions`, one small file per scene. They are still there after an update. To give them to somebody else, copy the files into the same folder on the other computer.
- They are only a first draft. Check every line before you save it.

### Work together

There are two ways:

| You want to | Use |
|---|---|
| go on working on the lines of others | the **save file** |
| only give away or watch finished scenes | **Export finished scenes** / **Import finished scenes** |

**Save files**

1. Send your save file to the others: **Save file → Back up ...**
2. They take it over with **Save file → Add another save file ...** and go on with the open lines. You can add as many save files as you like, one after the other.

- Lines keep the name of their translator. Lines you translate or change get your name; a line of somebody else that you only save unchanged keeps the other name.
- Only one save file is open at a time. Do not open Translate twice with the same save file.
- Everything is joined line by line, so several people can also work on the same scene.
- If two people have translated the same line, a saved one wins against an open one, otherwise the newer one. LegeClo Translate does not ask. The other text is not lost: it stays in the list of changes (`Translate\Output\Changelog.txt`).
- To avoid double work, agree beforehand who takes which chapter, event or character.
- A suggestion only counts after **Save line**, even if you change nothing. **Ctrl+Enter** saves the line and goes on to the next one.
- `Translate\Output\Credits.txt` shows who translated how much, `Changelog.txt` lists every change.
- To give finished translations to everybody, put the checked save file into `Translate\Approved` of the repository. It is delivered with the next version, see section 2, *Play translations made by others*.

**Finished scenes**

1. **Save file → Export finished scenes ...** writes one zip file. You can also pick single files from `Translate\Output\adv\scenario`.
2. The other one takes it over with **Save file → Import finished scenes ...** (the zip file or one or more `.evsc` files) and can watch the scenes at once.

- If a different version of a scene is already there, you see who made both and when, and choose **Replace** or **Keep**, also for all scenes at once. Nothing is replaced without asking.
- Single `.evsc` files do not say who made them. The zip file does, and it also has the titles and page texts.
- Files that do not belong to the scripts of your game folder are refused. Some character stories are missing in export and import.

---

## 4. LegeClo Studio

Start `Legacy\Start_Studio.bat`. The game data in `GameData` is found automatically (otherwise set it under **Settings → resource**).

| Page | What it does |
|---|---|
| Character Story / Story | Library of all scenes with their state (missing files, ready, produced, exported). Select a scene to see what it needs and to produce it |
| Production | Produce all ready scenes as videos (in the background), retry failed ones |
| Phone & Bot | Sync files from an Android phone over USB (adb) and let the story bot open missing scenes in the game so the device downloads them (optional) |
| Settings | Paths (resource, export, video target), video size/quality, volumes; **Setup assistant** checks programs and paths |
| Log | Everything the studio does |

Studio writes its own data into `Data\` (scene state, names) and `config.json` (settings), and reports into `Reports\`.

---

## 5. Rules of the engine (why a scene may not play)

- **Game data only.** Every picture, sound, timing and text comes from the game files. Nothing comes from the internet or a game server.
- **Abort instead of guessing.** If a file or a piece of evidence is missing, the scene is not produced at all – the log names what is missing.
  So a scene only plays when all of its files are in your `GameData`.

---

## 6. Troubleshooting

| Problem | Solution |
|---|---|
| "No game data found" at start | The folder `com.dmm.johren.*.legeclo` with `files\resource` inside is not in `GameData`. Copy it there (see Installation) |
| A scene says "not in resource" | That scene's script is not in your game data (`resource\adv\scenario`). Open it once in the game on your device and copy the data again |
| Playback is slow or stutters | `Logs\Watch_log.txt` shows at the top which graphics card is used; it also says when Windows uses the weaker one of two. Then play a scene for about a minute, close the player and send `Logs\Performance_log.txt` (hardware and times only) |
| A scene stops with "cannot play – see log" | Open `Logs\Watch_log.txt`. A line *Fehlt: …* / *missing …* names the missing file (voice, figure, background). Same fix as above |
| "Master texts missing" | `Data\Master\Master_Tables.zip` was deleted – download the repository again |
| No standing model | The character's files are missing in `resource\characters\<id>\avatar\standing` |
| Setup download fails | Check the internet connection / proxy and start again. You can also delete the sub folder in `Tools\` and retry |
| The console says "uv download failed" | Download `uv-x86_64-pc-windows-msvc.zip` from github.com/astral-sh/uv/releases and unpack `uv.exe` into `Tools\uv\` |
| Want to move LegeClo | Move the whole folder; `Tools` and `GameData` move with it. Settings that point to old paths can be changed in the options |

---

## 7. Third-party programs

The setup downloads these programs from their official sources. They keep their own licences:

| Program | Source | Licence |
|---|---|---|
| uv / Python | github.com/astral-sh/uv, python-build-standalone | MIT / Apache-2.0, PSF |
| ffmpeg | github.com/BtbN/FFmpeg-Builds (win64-gpl) | GPL |
| vgmstream | github.com/vgmstream/vgmstream | ISC |
| Node.js | nodejs.org | MIT |
| adb (platform-tools) | dl.google.com (Android SDK) | Android SDK licence |

*legend clover X* and all of its data belong to their owners. Use LegeClo only with game data you own.
