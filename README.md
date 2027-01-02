# LegeClo Studio 0.1.73-beta

> **Test build.** LegeClo now installs itself (see below), but it is still a prototype. It needs **your own copy of the game data**, and a scene only plays when all of its files are in that data. Please report problems.

A Windows tool (Python, Qt/PySide6) for preserving and replaying the story scenes of the discontinued game **legend clover X**.
The studio reads the game files (the game's `resource` folder), converts them itself and re-draws every scene with its own engine.
Scenes are drawn the way the game draws them: backgrounds, Spine characters, effects, fades, camera, sound, voices and subtitles.

## Engine ground rules

- **Game data only.** Every value the renderer uses is documented with its source in the game data or game code (`programs/story/evidence.py`). Measurements and estimates never go into production as fixed values.
- **Abort instead of guessing.** If evidence or a file is missing, no clip is produced. The log names the reason.
- **Command registry.** Every script command is listed in `programs/story/commands.py`. Unknown commands block the scene; nothing is skipped silently.
- **Nothing from the game server.** Everything comes from the local game files.

## Getting started

See **[USER_GUIDE.md](USER_GUIDE.md)** for the full installation and user guide. In short:

**Requirements:** Windows 10/11 (64-bit), internet for the first start, about 2 GB free space plus your game data. Nothing else has to be installed.

1. Download this repository (*Code → Download ZIP*) and unpack it to a short path you can write to, e.g. `D:\LegeClo\` (not *Program Files*, not a OneDrive folder).
2. Copy your game folder (e.g. `com.dmm.johren.ntk.legeclo` with `files\resource` inside) into `GameData\`.
3. Double-click `Start_Watch_Render.bat` (or `Legacy\Start_Studio.bat`). The first start asks before it downloads Python, the Python packages,
   ffmpeg, vgmstream and Node.js into `Tools\`. LegeClo uses external programs only from that folder.

| File | Purpose |
|---|---|
| `Start_Watch_Render.bat` | LegeClo Watch: watch scenes in real time in a game-style interface; optionally save them as videos |
| `Start_Translate.bat` | LegeClo Translate: translate the Japanese scenes and texts line by line (see `Translate/README.md`) |
| `Legacy\Start_Studio.bat` | Full studio: library, batch production, phone sync, story bot |

### Where the game data comes from

The game data is the folder `Android/data/com.dmm.johren.…legeclo/files/resource` of the device or emulator the game ran on.
Copy it from your phone or emulator with a file manager or `adb pull`.

Then put the package folder (e.g. `com.dmm.johren.ntk.legeclo`) into `GameData\`.

## Folders

| Folder | Contents |
|---|---|
| `GameData/` | your game data (not in the repository) |
| `Tools/` | external programs, downloaded by the setup (not in the repository) |
| `Data/` | game master tables (`Master/`), Watch texts, English scripts (`Phone_Text/`), bot templates |
| `programs/` | Studio, Watch, setup (`setup_tools.py`, `bootstrap.cmd`), central paths (`paths.py`), conversion, audio, player, UI graphics (`watch_assets/`) |
| `programs/story/` | Story engine: script reading (`evsc.py`, `script_vm.py`), timeline and drawing (`story_render.py`, `raster_gl.py`), build (`story_build.py`), evidence, checks |

Development material (test tools, reports, change log, backups) is kept outside this repository.

## Engine overview

1. **Script** (`.evsc` from `resource/adv/scenario`): commands come from the Japanese script, text from the English one (`evsc.py`). Jumps, conditions and choice menus are executed by the script VM (`script_vm.py`, evidence from the game code).
2. **Timeline** (`story_render.compile_script`): every command waits exactly as long as in the game; voice lengths come from the ACB files.
3. **Run plan + pre-check** (`story_plan.py`, `engine_blocker_scan.py`): everything needed must be present with file evidence, otherwise the build aborts before rendering.
4. **Drawing**: GPU path (`Scene.frame8`, OpenGL via moderngl). Without a usable graphics card the processor draws the same picture (`raster_soft.py`, library in `soft/`, source `soft.c`, built with `soft/build.py`; shorter ways for weather and maps in `shader_short.py`). `Scene.frame` is the slow reference in Python. Spine poses come from a persistent node process (`spine_pose.bundle.js`).
5. **Audio**: voices, music (loops per ACB/HCA) and sound effects are mixed (`scene_audio.py`). Subtitles are written as `.ass`/`.srt` or burned in.
6. **Video**: static sections go fast through ffmpeg, the rest is drawn frame by frame on the GPU. Encoding uses x264; NVENC is optional.

### Real-time playback (Watch)

Since 0.7.0 Watch looks like the game's own screens: Title, Char Story (characters, episodes, voices, animated standing model), Story Theater and Reprint Events. Texts come from the game's master tables, pictures from the game files.
See [USER_GUIDE.md](USER_GUIDE.md) for a step-by-step user guide.

Watch draws the scene straight into the window like the game does (`programs/realtime_player.py`), about 60 fps at 1080p. Only audio and subtitles are prepared beforehand.
At a choice menu the viewer picks an option and the chosen branch continues.
In a saved video the menu is shown as in the game (graphics and font from the game data, `auswahl_bild.py`). It stays for 3 s, then the first option is taken.

## Notes

- Your game data (the `resource` folder) is not part of this repository; copy it into `GameData`. Everything else LegeClo needs from the game (master tables, UI graphics, English scripts) is included.
- **`Update.bat`** brings the folder to the newest version. Only program files are replaced; game files, exports, settings and own translations stay as they are.
- Version: `0.1.73-beta` for Studio and Watch. It is also in the name of the changelog and in the options of Watch. All changes and known issues: [CHANGELOG_0.1.73-beta.md](CHANGELOG_0.1.73-beta.md).
- Tests: `python tests/run.py` (no game files needed). GitHub runs them on Windows and Linux for every change of the program.
- Existing file and tool names are German. New files are named in English. The Studio interface is still German; Watch is English.
- The larger interface pictures in `programs/watch_assets/sprites_2x` were made with Real-ESRGAN (BSD 3-Clause, Xintao Wang).
- External programs (uv/Python, ffmpeg, vgmstream, Node.js, adb) are downloaded by the setup from their official sources and keep their own licences (see the user guide).
- *legend clover X* and all of its data belong to their owners. Use LegeClo only with game data you own.
