# LegeClo Studio 6.4.0-test

!!!!CAUTION! This IS a Prototype and will likely Not Work without extensive Setup and knowlesege of the Game Files. Please Wait for Updates!!!!

A Windows tool (Python, Qt/PySide6) for preserving and replaying the story scenes of the discontinued game **legend clover X**.
The studio reads the game files (the game's `resource` folder), converts them itself and re-draws every scene with its own engine.
Scenes are drawn the way the game draws them: backgrounds, Spine characters, effects, fades, camera, sound, voices and subtitles.

## Engine ground rules

- **Game data only.** Every value the renderer uses is documented with its source in the game data or game code (`programme/story/belege.py`). Measurements and estimates never go into production as fixed values.
- **Abort instead of guessing.** If evidence or a file is missing, no clip is produced. The log names the reason.
- **Command registry.** Every script command is listed in `programme/story/befehle.py`. Unknown commands block the scene; nothing is skipped silently.
- **Nothing from the game server.** Everything comes from the local game files.

## Getting started

Requirement: Windows with Python 3. The start scripts set up `uv` themselves. After the first run, all packages load offline from the cache.

| File | Purpose |
|---|---|
| `Start_Studio.bat` | Full studio: library, conversion, story renderer, bot control |
| `Start_Watch_Render.bat` | Lean version: pick a scene and watch it in real time; with "Clips speichern" (save clips) checked, the video is rendered in parallel in the background |

Settings (path to the `resource` folder, output, resolution, frame rate, volumes) live in `config.json` or in the programs.

## Folders

| Folder | Contents |
|---|---|
| `programme/` | Studio, Watch, conversion (`game_extract.py`, `fileinfo.py`), audio (`scene_audio.py`), player |
| `programme/story/` | Story engine: script reading (`evsc.py`, `skript_vm.py`), timeline and drawing (`story_render.py`, `raster_gl.py`), build (`story_build.py`), evidence, checks |
| `programme/tools/` | Bundled tools (node for Spine poses, vgmstream for audio) |
| `programme/old/` | Backup of every file before every change (`<file>.vor_<reason>`) |
| `Werkzeuge/` | Start scripts for tests and checks; each writes a report to `Berichte/` |
| `Berichte/` | Reports of checks and tests |
| `Daten/` | Studio working data (bot, check lists, templates) |

## Engine overview

1. **Script** (`.evsc` from `resource/adv/scenario`): commands come from the Japanese script, text from the English one (`evsc.py`). Jumps, conditions and choice menus are executed by the script VM (`skript_vm.py`, evidence from the game code).
2. **Timeline** (`story_render.compile_script`): every command waits exactly as long as in the game; voice lengths come from the ACB files.
3. **Run plan + pre-check** (`story_plan.py`, `engine_blocker_scan.py`): everything needed must be present with file evidence, otherwise the build aborts before rendering.
4. **Drawing**: GPU path (`Scene.frame8`, OpenGL via moderngl) with a CPU fallback (`Scene.frame`). Spine poses come from a persistent node process (`spine_pose.bundle.js`).
5. **Audio**: voices, music (loops per ACB/HCA) and sound effects are mixed (`scene_audio.py`). Subtitles are written as `.ass`/`.srt` or burned in.
6. **Video**: static sections go fast through ffmpeg, the rest is drawn frame by frame on the GPU. Encoding uses x264; NVENC is optional.

### Real-time playback (Watch)

Since 0.7.0 Watch looks like the game's own screens: Title, Char Story (characters, episodes, voices, animated standing model), Story Theater and Reprint Events. Texts come from the game's master tables, pictures from the game files.
See [USER_GUIDE_Watch.md](USER_GUIDE_Watch.md) for a step-by-step user guide.

Watch draws the scene straight into the window like the game does (`programme/echtzeit_player.py`), about 60 fps at 1080p. Only audio and subtitles are prepared beforehand.
At a choice menu the viewer picks an option and the chosen branch continues.
In a saved video the menu is shown as in the game (graphics and font from the game data, `auswahl_bild.py`). It stays for 3 s, then the first option is taken.

## Working rules for changes

- Before any change, back the file up to `programme/old/<file>.vor_<reason>`.
- Log every change at the top of `Aenderungen.txt` (date, time, what, why, evidence).
- Rendering is only changed when the result is proven identical in picture and sound to the previous state (e.g. `Werkzeuge/Engine_Gleich_*.bat`). Otherwise the change ships as "ready, untested" and is off by default.
- `Stumme_Cues.json` is never written automatically.

## Key check tools (selection)

| Tool | Checks |
|---|---|
| `Engine_Clips_Pruefen.bat` | all scenes completely (resumable), result `engine_fehler.txt` |
| `Engine_Blocker_Pruefen.bat` | which scenes fail and why |
| `Engine_Gleich_*.bat` | new render path against the old one, frame by frame |
| `Echtzeit_Test.bat` | real-time playback: fps, dropped frames, wait time |
| `VM_Pruefen.bat`, `Wahl_Test.bat` | script VM and choice menus |
| `Stand_Pruefen.bat`, `Main_Story_Pruefen.bat` | language state (EN/JP) of the scripts |

## Notes

- The game data itself (the `resource` folder, the APK) is not part of this repository. The studio needs it locally.
- Version: studio `6.4.0-test` (test build). Each program carries its own `__version__`.
- Existing file and tool names are German. New files are named in English.
