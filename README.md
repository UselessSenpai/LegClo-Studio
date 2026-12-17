# LegeClo Studio 6.4.0-test

> **Test build.** LegeClo now installs itself (see below), but it is still a prototype. It needs **your own copy of the game data**, and a scene only plays when all of its files are in that data. Please report problems.

A Windows tool (Python, Qt/PySide6) for preserving and replaying the story scenes of the discontinued game **legend clover X**.
The studio reads the game files (the game's `resource` folder), converts them itself and re-draws every scene with its own engine.
Scenes are drawn the way the game draws them: backgrounds, Spine characters, effects, fades, camera, sound, voices and subtitles.

## Engine ground rules

- **Game data only.** Every value the renderer uses is documented with its source in the game data or game code (`programme/story/belege.py`). Measurements and estimates never go into production as fixed values.
- **Abort instead of guessing.** If evidence or a file is missing, no clip is produced. The log names the reason.
- **Command registry.** Every script command is listed in `programme/story/befehle.py`. Unknown commands block the scene; nothing is skipped silently.
- **Nothing from the game server.** Everything comes from the local game files.

## Getting started

See **[USER_GUIDE.md](USER_GUIDE.md)** for the full installation and user guide. In short:

**Requirements:** Windows 10/11 (64-bit), internet for the first start, about 2 GB free space plus your game data. Nothing else has to be installed.

1. Download this repository (*Code → Download ZIP*) and unpack it to a short path you can write to, e.g. `D:\LegeClo\` (not *Program Files*, not a OneDrive folder).
2. Copy your game folder (e.g. `com.dmm.johren.ntk.legeclo` with `files\resource` inside) into `GameData\`.
3. Double-click `Start_Watch_Render.bat` (or `Start_Studio.bat`). The first start asks before it downloads Python, the Python packages,
   ffmpeg, vgmstream and Node.js into `Tools\`. LegeClo uses external programs only from that folder.

| File | Purpose |
|---|---|
| `Start_Watch_Render.bat` | LegeClo Watch: watch scenes in real time in a game-style interface; optionally save them as videos |
| `Start_Studio.bat` | Full studio: library, batch production, phone sync, story bot |
| `Extras/LegeClo_BlueStacks_Export.bat` | Copies the game data from BlueStacks into your Downloads folder (for people who played on BlueStacks) |

### Where the game data comes from

The game data is the folder `Android/data/com.dmm.johren.…legeclo/files/resource` of the device or emulator the game ran on.
- **BlueStacks:** switch on *Settings → Advanced → Android Debug Bridge (ADB)*, start `Extras/LegeClo_BlueStacks_Export.bat`. It finds the game folder itself and copies only the game files (no account or save data) to `Downloads\LegeClo_GameData\`.
- **Phone / other emulator:** copy the folder with a file manager or `adb pull`.

Then put the package folder (e.g. `com.dmm.johren.ntk.legeclo`) into `GameData\`.

## Folders

| Folder | Contents |
|---|---|
| `GameData/` | your game data (not in the repository) |
| `Extras/` | helper tools (BlueStacks export) |
| `Tools/` | external programs, downloaded by the setup (not in the repository) |
| `Daten/` | game master tables (`Master/`), Watch texts, English scripts (`Handy_Text/`), bot templates |
| `programme/` | Studio, Watch, setup (`setup_tools.py`, `bootstrap.cmd`), central paths (`paths.py`), conversion, audio, player, UI graphics (`watch_assets/`) |
| `programme/story/` | Story engine: script reading (`evsc.py`, `skript_vm.py`), timeline and drawing (`story_render.py`, `raster_gl.py`), build (`story_build.py`), evidence, checks |

Development material (test tools, reports, change log, backups) is kept outside this repository.

## Engine overview

1. **Script** (`.evsc` from `resource/adv/scenario`): commands come from the Japanese script, text from the English one (`evsc.py`). Jumps, conditions and choice menus are executed by the script VM (`skript_vm.py`, evidence from the game code).
2. **Timeline** (`story_render.compile_script`): every command waits exactly as long as in the game; voice lengths come from the ACB files.
3. **Run plan + pre-check** (`story_plan.py`, `engine_blocker_scan.py`): everything needed must be present with file evidence, otherwise the build aborts before rendering.
4. **Drawing**: GPU path (`Scene.frame8`, OpenGL via moderngl) with a CPU fallback (`Scene.frame`). Spine poses come from a persistent node process (`spine_pose.bundle.js`).
5. **Audio**: voices, music (loops per ACB/HCA) and sound effects are mixed (`scene_audio.py`). Subtitles are written as `.ass`/`.srt` or burned in.
6. **Video**: static sections go fast through ffmpeg, the rest is drawn frame by frame on the GPU. Encoding uses x264; NVENC is optional.

### Real-time playback (Watch)

Since 0.7.0 Watch looks like the game's own screens: Title, Char Story (characters, episodes, voices, animated standing model), Story Theater and Reprint Events. Texts come from the game's master tables, pictures from the game files.
See [USER_GUIDE.md](USER_GUIDE.md) for a step-by-step user guide.

Watch draws the scene straight into the window like the game does (`programme/echtzeit_player.py`), about 60 fps at 1080p. Only audio and subtitles are prepared beforehand.
At a choice menu the viewer picks an option and the chosen branch continues.
In a saved video the menu is shown as in the game (graphics and font from the game data, `auswahl_bild.py`). It stays for 3 s, then the first option is taken.

## Notes

- Your game data (the `resource` folder) is not part of this repository; copy it into `GameData`. Everything else LegeClo needs from the game (master tables, UI graphics, English scripts) is included.
- Version: studio `6.4.0-test` (test build). Each program carries its own `__version__`.
- Existing file and tool names are German. New files are named in English. The Studio interface is still German; Watch is English.
- External programs (uv/Python, ffmpeg, vgmstream, Node.js, adb) are downloaded by the setup from their official sources and keep their own licences (see the user guide).
- *legend clover X* and all of its data belong to their owners. Use LegeClo only with game data you own.
