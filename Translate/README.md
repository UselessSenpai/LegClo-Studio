# LegeClo Translate

Translate the Japanese texts of the game, line by line. Start: `Start_Translate.bat`.

| | Folder | |
|---|---|---|
| Input 1 | game folder (`GameData`, or the folder set in the options) | is only read |
| Input 2 | `Translate/Suggestions` | texts made in advance (by an AI, not checked by a person); English only, no Japanese text inside |
| Output | `Translate/Output` | finished scenes (`adv/scenario/*.evsc`), `texts.json`, `Changelog.txt`, `Credits.txt` |
| Save file | `Translate/Progress/Translation.save.json` | everything you have done, loaded again at the next start |

After an update: Translate finds the safety copy of your work in `Documents/LegeClo Translate` and offers to restore it. **Save file → Restore** does the same by hand, also with the save file of an older version.

Suggestions, output and save file can be changed in the bar at the bottom of the window. LegeClo Watch plays the finished scenes from the output folder.

## A scene

Choose a scene as in Watch. It opens at the first line that is not saved yet.

| | Button | Key |
|---|---|---|
| Line before / next line | Back, Next, or drag the picture | Alt+Left / Alt+Right, Page up / down |
| Save the line | Save line | Ctrl+S |
| Save and go on | | Ctrl+Enter |
| Voice | Play / Pause, or click the picture | Ctrl+Space |
| Japanese text below the English one | Original text | F2 |
| Readings above the kanji (while the Japanese text is shown) | Furigana | F3 |

- What you type is kept at once. A line only counts as finished with **Save line**; if you change it later, save it again.
- When every line of a scene is saved, the script is written to the output folder.
- Below the text you see where it comes from: official English text, suggestion, or the name of the translator. Official English scenes can be edited, too.
- With **Original text** on, move the mouse over a Japanese word to see its reading and meaning.
- A name is translated once and then used in all scenes.
- `<name></name>` stands for the name of the player. Keep it.

- The small buttons (♪ ☆ ♡ ...) insert special characters at the cursor. The game's font has all of them.
- Scenes that are already in English: **Original text** needs the Japanese scripts. Copy them into `Translate/Originals` (files `<scene>.evsc` or `<scene>.evsc.bytes`) or choose another folder with the button **Originals**. LegeClo does not contain them.

## Titles, summaries, profiles, voice lines

Click the text on the page. On buttons and lists, use the right mouse button.

## Several translators

Everybody enters a name (button at the bottom left). It is stored with every line. **Save file → Add another save file** takes over the work of somebody else: a saved line wins against an open one, otherwise the newer one.

## Finished scenes without a save file

A finished scene is `Translate/Output/adv/scenario/<scene>.evsc`, with the same name as in the game. Watch only needs this file, not the save file.

- **Save file → Export finished scenes**: all finished scenes, names and page texts in one zip file.
- **Save file → Import finished scenes**: takes over such a zip file or single `.evsc` files. They have to belong to the scripts of your game folder.
- If a different version of a scene is already there, you see who made both and when, and choose. Nothing is replaced without asking. `Scenes.json` in the output folder keeps this information.

## Local model

Button **Local model**: a language model on your own computer (Ollama or LM Studio) writes suggestions for lines that have none. Details: `USER_GUIDE.md`, section 3.

## Dictionary

`programme/jp_words.json.gz` is an extract of JMdict and KANJIDIC2, (c) Electronic Dictionary Research and Development Group (www.edrdg.org), licence CC BY-SA 4.0.

The furigana are chosen with [Janome](https://github.com/mocobeta/janome) (Apache License 2.0), which is loaded at the first start and not part of this repository.
