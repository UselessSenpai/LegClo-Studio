# LegeClo Watch – User Guide

Watch plays the story scenes of *legend clover X* in real time, the way the game shows them, from your own copy of the game files.
It can also save each scene as a video. The interface follows the game's own screens: Title → Char Story → Story Theater / Reprint Events.

## Requirements

- Windows PC with Python 3.12 available through `uv` (the same setup as LegeClo Studio).
- The game's resource folder, e.g. `…\com.dmm.johren.ntk.legeclo\files\resource`.
- The extracted APK next to the project: `<project>\legeclo-x_95\assets\bin\Data\data.unity3d` (interface pictures).
- The master tables `Daten\Master_Dump\Master_Tabellen.zip` (texts: character and episode names, voice names, Story Theater, reprint events).
  The texts are built once into `Daten\Watch_Texts\` when the window starts. If that folder is already there, the zip is not needed.

## Start

Double-click **`Start_Watch_Render.bat`**. The first start takes a few seconds longer: the interface pictures are copied from the game files
into `programme\watch_cache\` (not part of the repository, rebuilt when missing).

## Pages

**Title** – click **GAME START**.

**Char Story** (main page)
- Left: all characters, sorted by name (variants such as *(valentine)* in brackets). Pick one.
- Middle: the character's standing model, animated like on the game's character page.
- Right, tab **Episode**: the character story episodes. Click one to play it.
- Tab **Voice**: the character's voice lines. Click one to hear it. The model shows the matching face and the line appears in a balloon.
- Tab **Options**: settings (see below).
- Below the tabs: the character's Legend Record text.
- Bottom left: **Story Theater** and **Reprint Events**. **Back** returns to the title.

**Story Theater** – tabs *Main Quest Pt.1*, *Main Quest Pt.2* and *Sub Quest*. Click a film strip to see its picture and summary,
then the play button to watch it. A chapter plays the way the game's album player does: the scene before the quest,
the komageki of its battle, then the scene after the quest. Battles themselves are not shown. **Back** returns to Char Story.

**Reprint Events** – use **−** / **+** to choose the year, click an event to see its background, event character and summary,
and the play button (or a double click) to watch the event's story. **Back** returns to Char Story.

On Story Theater and Reprint Events, the gear at the top right opens the options.

## Options

| Option | Meaning |
|---|---|
| Import folder | The game's resource folder |
| Language | Interface language (applies after a restart) |
| Auto play | After a scene, continue with the next ones (next episodes / chapters / events) |
| Save video | Also save each chosen scene as a video in the export folder |
| Quality | small, medium, large or lossless (as in LegeClo Studio) |
| Export folder | Where saved videos go. **Open export folder** opens it |

Size, frame rate, subtitles, player name and volumes keep the values stored by earlier Watch versions (default 1920x1080, 60 fps, subtitles as a separate file, volume 50 %).

## Real-time player

Space = pause, Left/Right = 5 s, F = fullscreen, S = subtitles, Esc = leave fullscreen. A choice menu is answered in the player, like in the game.

## Temporary files

Each scene is prepared in `<project>\_Temp_LegeClo\legeclo_echtzeit_*` and removed when its window closes.
Every step is written to `Berichte\Watch_Protokoll.txt`.

## Troubleshooting

- **A scene button is greyed out:** the scene is not in the import folder (`resource\adv\scenario`).
- **"Master texts missing":** `Daten\Master_Dump\Master_Tabellen.zip` (or `Daten\Watch_Texts\`) is not there.
- **No standing model:** the character's files are missing in `resource\characters\<id>\avatar\standing`.
- **A scene does not start:** read `Berichte\Watch_Protokoll.txt`. A scene with something the engine cannot prove from the game data is not shown at all (no guessing).
- `Werkzeuge\Watch_UI_Test.bat` tests the window, a voice and one scene from every page; `Werkzeuge\Watch_Hang_Diag.bat` shows where a preparation waits.
