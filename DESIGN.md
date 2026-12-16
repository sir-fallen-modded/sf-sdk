# Design: mods in the Steam copy of Sir Fallen (public version)

The Steam build (since 25 Sep 2026, build 25522898) is **Godot 4.7.0 with an
encrypted pack**. Mods can't ship whole copies of game scripts. They change the
game by **extending** its scripts, and by hooking into **Sir Fallen Mod API**.

The shared formats are in ../SPEC.md. This file says how the
pieces work and why.

## How a modded launch works

```
Mod Manager (Tauri)                       %LOCALAPPDATA%\SirFallenMods\
  Play ─► copies sir_fallen.exe + DLLs ─► runtime\<buildid>\sir_fallen.exe   (Steam folder: read only)
          writes override.cfg, sf_launch.json (format 2), sfboot\*.gd
          starts runtime\<buildid>\sir_fallen.exe ++ --sf-launch=...

Godot startup (override.cfg next to the exe):
  user dir = SirFallenModded (the mods' files); the game's own save and settings
             stay in %APPDATA%\SirFallen (Mod API's SaveAndLoad link)
  autoloads: SFBoot, ModAPI, <game's, some pointed at the top link of their chain>, <mods'>

SFBoot._init (before any game script runs):
  1. read sf_launch.json, then check the save folder it names is the one in use
  2. list each mod zip, check its sha256, mount it, read its manifest
  3. check the mods together (API level, claims, replaced functions)
  4. resource packs (sfboot/packs.gd): before any chain, so game scripts
     the chains compile preload the packs' files (packs.gd names no game script)
  5. the lower links of every autoload chain (Mod API's Stats link under a mod's)
  6. Steam gate on top of the game's steam.gd (loading it compiles the top
     links of the autoloads it names: Stats, SaveAndLoad, MPManager, RaceManager)
  7. chain the rest of the mods' extensions, game script by game script
  → sf_report.json (the manager reads it; `sfmod devreport` prints it)
```

## Pieces

| Piece | Where | What |
|---|---|---|
| Loader | `loader/sfboot/boot.gd` | Ships inside the manager. Safety, mounting, gate, chains, report |
| Packs | `loader/sfboot/packs.gd` | Resource packs (area E). boot.gd calls it only when a pack is on |
| Mod API | `../mods/modapi` | Always on, ships inside the manager. The SF API (`mod_api.gd`), the fork's game-script changes as links (`ext/`, generated), the Bhop Fix, the paid-DLC guard, the Mods pages, leaderboard routing |
| Mods | `../mods/<id>` | One git repo each. Files, autoloads, links on game scripts, SF API registrations |
| SDK tool | `tools/sfmod.py` (+ `sfmodlib.py`) | convert, sync, check, order, build, keygen, index, publish, devprep, devreport |
| Tests | `tests/` | `python3 -m unittest discover -s tests` in WSL |

## Manifests

- Version 2 has `"manifest": 2`. Section 1 of the spec lists every field.
- Version 1 (the friends test) still reads. The loader, the manager and sfmod
  read it the same way: `tas_keys` becomes `reserved_actions`, `practice_keys`
  becomes the claim `dev_console_key`, other flags are dropped and listed.
- The only flag left is `hud_toggle`.
- `sfmod build` adds three things to the zip's copy: `built` (the repo's last
  commit date, so the same commit gives the same zip), `vanilla_methods` and
  `depth` (both from the decompile).

## Extensions: chains of links

A **link** is a mod's `.gd` file whose first line is `extends "<game script>"`.
It defines only what it changes. Several mods may extend the same game script.
Their links form a **chain**:

```
game's moving_platform.gd ← Mod API's link ← another mod's link
```

How the loader builds a chain:
- Links go in load order. Mod API is always first, so Mod API's links are at the bottom.
- Each link is compiled, checked to sit on the link below it, then it **takes
  over the game script's path**. The next link's `extends "<path>"` then finds it.
  Godot Mod Loader does the same in Godot 4.
- A link's function that also exists further down must call `super()`, unless
  the manifest lists it in `replaces`. Later links run first; `super()` goes down
  to Mod API and then the game.
- Names a link adds start with `<mod id>_`, so two mods can't clash.

Order of the chains:
- **Autoload scripts first** (Utils, Stats, Comms, DevConsole). Every lower link
  of every autoload goes in **before the Steam gate**, then each autoload's top
  link. Any script that names `Stats` makes Godot compile the script
  ProjectSettings has for the Stats autoload: the chain's top link. That has
  to find the whole chain under it. The gate loads `steam.gd`, which names
  Stats, SaveAndLoad, MPManager and RaceManager, so their lower links must be
  in first.
- While the lower links go in, each stacked autoload's ProjectSettings entry
  points at the link being installed (its bottom link at first), and is put
  back right after. Mod API's Stats link names `Stats`, `ModAPI` and
  `RaceManager`, and those name `Stats` again: without this, compiling Mod API's
  link compiled the mod's top link too, on the game's script. Godot creates
  the autoload nodes from the list it read at start, so the nodes still get
  the top link. (Tested 2026-12-13: reorder alone, or this alone, still
  fails; both together pass.)
- The **top link of an autoload chain keeps its own path**. override.cfg points
  the autoload at it, so members Mod API adds (`Stats.dev_mode`) type-check.
- **Then the other game scripts, parents before children.** A script's depth comes from the
  decompile (`depth`, written by `sfmod build`). Reading it from the live game
  would compile the script, and its parent, too early. A zip without depth
  hints (a dev folder the manager zipped) keeps manifest order.
- After all chains: a child script must sit on its parent's **top** link. If not,
  the game stops with "loaded before the parent's extension".

### What a link can see

Godot's type checker reads a link's `extends "res://singletons/stats.gd"` as
the **game's** script, not the link that took over that path. So inside a
link, plain names work only for the game's members and the link's own.
Members a lower link adds (Mod API's `Stats.dev_mode`, another mod's
`<id>_...`) must be read by name: `get("dev_mode")`, `call("x_f")`, or through
the SF API. At run time the link still sits on the whole chain, and `super()`
goes down through every link. Other scripts naming the autoload
(`Stats.dev_mode` in Practice) are fine. (Tested 2026-12-13.)

Refused before anything compiles:
- extending a `class_name` script (it breaks every script that inherits from it
  in this Godot build). Mod API replaces `level_base.gd` and `level.gd` whole
  instead, and puts the hooks mods need into them;
- extending `steam.gd` (Mod API only);
- two mods replacing one function, or a mod replacing a function Mod API protects
  (`protected` in Mod API's manifest: the Bhop Fix functions);
- two mods claiming one thing, two mods adding one autoload.

Fallback if chaining two links fails in Frogorian's test (SPEC 2.1): rewrite the
`extends` line of every link above the first to the link below it, and load
links with `CACHE_MODE_IGNORE`. A plan, not code.

## The overlap report

One format, three writers: the manager (before Play), the loader (at boot, from
the scripts' real functions) and `sfmod check` (offline, all mods together). It
lists each chain and who changes which function, plus findings:
- info: two mods change one function and both run (`shared`);
- warn: a mod's replace hides another's change, a function overrides without
  being declared, a declared override doesn't call `super()`;
- error: the refusals above. The manager blocks Play; the loader stops.

## Mod API's SF API (`ModAPI`, sf_api 2)

Mods register from their own autoload's `_ready()`. Every call takes the mod id
first, so the report says who registered what (`registrations`). Highest
priority is asked first; ties go by load order.

- **Events**: `scene_changed`, `save_ready`, `level_loaded`, `player_respawned`,
  `before_player_tick`, `after_player_tick`, `pause_menu_opened`,
  `hud_visibility_changed`, `exclusive_changed`, `stop_modes_requested`.
- **Input** (TAS): an input provider answers the player's input reads. Order in
  the player: provider, then the tick owner, then the keyboard.
- **Player tick** (Uncapped FPS): one mod may own the player's physics tick. It
  needs `claims: ["player_tick"]`.
- **Modes** (TAS, Practice): make runs assisted, own the keyboard, can force the
  modded HUD on or block H. `stop_modes()` turns them off.
- **Pause buttons, respawn handlers, settings rows, exclusive screens, boards.**
- **Claims and reserved actions**: `dev_console_key` (the ` key) and
  `player_tick`. Reserved actions lose their keys after every bind pass.

Mod API's own game-script changes call the API instead of naming a mod. They are
generated: change `tools/convert_rules.json` and run `sfmod convert`. Never edit
`mods/modapi/res/sfmods/modapi/ext/` or the level replacements by hand.

**Mods made for sf_api 1** still load, but nothing registers them: Mod API has
no bridge and no stub autoloads any more (removed in Wave 2). ModAPI adds a
report warning that such a mod registers nothing. Frogorian's mods all use the SF
API now; the sub-tick engine lives in Uncapped FPS (`sfmods/uncapped_fps/subtick.gd`).
Mod API never names a mod's autoload (`sfmod check` refuses it), so it works
whatever mods are off.

## Always on in Mod API

- **Bhop Fix.** A quick jump tap is always cut short, even when the press and
  release land in the same frame. No mod, no flag. (The old `bhop_fix` mod is gone.)
- **Paid-DLC guard.** On every scene change and before `level_loaded`, Mod API puts
  `phoenix_dlc`, `items.dlc_door` and `armors.gold` back to what Steam says this
  account owns. Mods can't extend `steam.gd`, so they can't fake the answer.
  (Whether `armors.gold` belongs in it is Frogorian's call: `GUARD_GOLD_ARMOUR`.)

## Steam

The gate sits directly on the game's `steam.gd`, under everything. Achievements
and stats (`setAchievement`, `steam_set_stat_int`) go through when the launch
file says `"steam_progress": true` and progress counts (`ModAPI.progress_counts`:
not an assisted run, not a Level Editor level); otherwise they are logged.
Blocked (and logged): every score and ghost upload, file shares,
lobbies, `auto_online_connect`. Still working: leaderboard reads, names, the
overlay, presence, screenshots. `find_leaderboard` is find-or-create on Steam:
Mod API's Steam link answers `custom…` boards itself (never calling the game's
code for them). The gate leaves to Mod API's link the write methods it defines
itself (`gate_delegated_to_core` in the report: the two uploads, which go to a
mod's board provider or are blocked there, and `find_leaderboard`); it gates
the rest. Mods reach boards through `ModAPI.register_board_provider`.

## Saves

- Modded play uses the player's real save (`%APPDATA%\SirFallen`): the launch
  file says `"game_save": "SirFallen"`, and Mod API's SaveAndLoad link puts the
  save and `settings.cfg` there. The game's `user://` is the mods' folder,
  `%APPDATA%\SirFallenModded` (levels, TAS movies, mod settings, logs), which
  Steam Cloud doesn't sync.
- Progress doesn't count in assisted runs (TAS, practice, teleport, dev mode)
  or Level Editor levels (`ModAPI.progress_counts`): nothing is saved, and on
  leaving the level the progress is read back from the save file. A save with
  fewer finished levels than the file on disk is never written.
- The manager backs the save up before every launch.
- The loader reads the launch file first, then stops the game if Godot uses any
  other `user://` folder.

## Zips

- Before mounting a zip the loader lists it: no `..`, no absolute paths, no
  native libraries or programs (`.dll .so .dylib .gdextension .gdnlib .pck .exe
  .bat .cmd .ps1 .sh`), no files under `sfboot/`, and (every mod but Mod API) no
  file the game or an earlier mod already has. A resource pack may only hold
  pictures, sounds and fonts. Each id once; Mod API first.
- `sfmod build` zips are reproducible: fixed timestamps, sorted entries,
  `built` from the commit date. Files starting with `.` (except
  `.godot/imported/`) and `*.uid` files are left out.

## The SDK tool

- Mods live next to the SDK (`mods/<id>`), each its own repo. Game files it
  reads (`SF_VANILLA` and friends) are only read. Every write goes through one
  guard: inside the workspace only.
- Keys made by `sfmod keygen` (in `keys/`, not in git) are test keys.
- `index` signs a mod list on this PC; `publish` copies the zips next to it.
  Nothing uploads.
- `check` runs the scanner from `sf-mod-manager/index/scanner` when it is next door,
  else the copy in `tools/sfscan` (`sfmod vendor-scanner` copies the committed
  files and records the commit and sha256s in `VENDORED.txt`). Scanner errors are only warnings for v1 manifests and for Mod API
  (Mod API's `scan_allow.json` is Frogorian's own list).

## Three copies of the game's code

`sfmod convert` does a 3-way merge per function, like git:
- **base:** `sir-fallen-multiplayer` (3.000.007), what the fork started from;
- **game:** `SIR FALLEN DECEMBER DECOMP`, what Steam runs now;
- **fork:** `sir-fallen-level-editor`.

A function only the fork changed takes the fork's version. One both changed is
merged with `git merge-file`; hand merges live in `tools/resolved/`. New
overlaps go to `tools/conflicts/` and convert stops. After a game update:
decompile again, point `SF_VANILLA` at it, run `convert`, resolve what it lists.

## Old levels and moved game files

Levels saved before the game moved a file still point at the old path.
- Moved game files get a `.remap` in Mod API at the old path, pointing straight at
  the `.gdc` (Godot follows only one remap). Only for scripts without
  `class_name`. Example: `levels/challenges/challenge.gd` →
  `levels/sub_levels/challenge.gdc`.
- Scripts only the fork had, which saved levels use, ship in the Level Editor mod
  at their old path (`levels/upside_down/upside_down_tower.gd`).
