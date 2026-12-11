# Design: mods in the Steam copy of Sir Fallen

This supersedes the file-replacement design in the December 2026 plan. The Steam
build changed underneath that plan: since 25 Sep 2026 (build 25522898) it is
**Godot 4.7.0 with an encrypted pack**. Mods can't ship whole replacements of
game scripts written against the August source; nobody can see whether the
September game changed those files.

## How a modded launch works

```
Mod Manager (Tauri)                         %LOCALAPPDATA%\SirFallenMods\
  Play ─► copies sir_fallen.exe + DLLs ───► runtime\<buildid>\sir_fallen.exe     (Steam folder: read only)
          writes override.cfg, sf_launch.json, sfboot\boot.gd
          starts runtime\<buildid>\sir_fallen.exe ++ --sf-launch=...

Godot startup (override.cfg next to the exe):
  user dir = SirFallenModded · file logging · autoloads: SFBoot, SFCore, <game's, some pointed at Core's extensions>, <mods'>

SFBoot._init (before any game script):
  safety: modded save folder in use + nothing of the game loaded yet, else stop
  mount mod zips (sha256 from the launch file) · read sfmods/<id>/manifest.json
  Steam gate: generated from steam.gd's live method list → take_over_path
  extensions: compile all, take_over_path in order, drift report, chain check
  → sf_report.json (read by the manager to learn new game autoloads; `sfmod devreport` shows it all)
```

## Pieces

| Piece | Where | What |
|---|---|---|
| Bootstrap | `loader/sfboot/boot.gd` | Ships inside the manager (`npm run sync-sdk`). Safety, mounting, gate, extensions, report |
| Core | `mods/core` | Always on. Ships inside the manager next to the bootstrap (`npm run sync-sdk` takes the newest `dist/core-x.y.z.zip`); never in the Pi's mod list, never added from a file. A Core fix goes out as a manager update. The fork's changes to game scripts as **extensions** (`res/sfmods/core/ext/`, generated), the hand-written Steam extension (`hand/`), `SFCore` (flags, board providers, assisted-run tracking), the pause menu's Mods pages (`mods_menu.gd`: what each active mod does and its keys, from the manifests' `help`), stand-ins for TASManager/PracticeMode |
| Feature mods | `mods/<id>` | Add files and autoloads, set flags. Never extend game scripts |
| SDK tool | `tools/sfmod.py` | convert, sync, check, build, keygen, index, publish, publish-manager, devprep, devreport |
| Manager | `../sf-mod-manager` | Tauri 2 + TypeScript; logic in `src/core` (tested), Rust only does I/O |
| Server | `../sir-fallen-level-editor/level_server/server.py` | `/api/mods/index`, `/api/mods/blob/<sha>`, `/api/manager/latest` |

## Why extensions, and why only Core extends

- **What an extension is:** a script `extends "res://player/player.gd"` that
  overrides only the functions the fork changed. Everything else is the live
  game's own code.
- **Where the overrides come from:** `sfmod convert` diffs the fork against the
  3.000.007 decompile (`sir-fallen-multiplayer`) per function. It writes the
  extensions, applying `tools/convert_rules.json`.
- **Scene scripts (player, levels, items, menus, steam):** installed with
  `take_over_path`, so scenes loaded later get the extension. Parents go first
  (`level_base` before `level`); the bootstrap checks the chains.
- **Scripts with a `class_name` (`level_base.gd`/`LevelBase`, `level.gd`/`Level`)
  are fully replaced, not extended.** In the game's Godot build, taking over a
  `class_name` script's path breaks every script compiled later that inherits
  from it (mod-poc lab, 2026-12-06). Core ships
  `levels/level_base.gd` and `levels/level.gd` as text at the game's own paths,
  plus a `.remap` for each that points the path at itself. Godot checks a
  class name against the path the code was loaded from, and follows a `.remap`
  only once. The files are the game's current scripts with the fork's changes,
  made by `convert` (`replace_targets`). There's no drift check for them; after
  a game update, re-run convert on a fresh decompile.
- **`steam.gd` (`Steam_Client`):** nothing inherits from it, so it is still
  extended. Core's extension is compiled first, the gate is generated on top of
  it, and only the gate takes over the path. Core's two upload overrides block
  themselves.
- **Autoload scripts (Utils, Stats, Comms, DevConsole):** override.cfg points
  the autoload at the extension instead. Then `Stats.dev_mode` and other members
  the fork added still type-check in other scripts. GDScript checks
  `Stats.x` against the autoload's own file, and the game's file doesn't have
  `dev_mode`.
- **Why one owner per file:** each game file has at most one extension, Core's.
  Two mods overriding the same function would silently drop one change. So
  per-mod behaviour is a Core **flag**:
  - Bhop Fix sets `bhop_fix`;
  - Unlock Everything sets `reset_unlocked` (platform reset from the start);
  - TAS Tools sets `tas_keys` (the TAS hotkeys win over the game's ones).
- **Bigger per-mod behaviour lives in Core, behind a stub.** Uncapped FPS needs the
  player's physics tick itself. Core's player extension splits the four movement
  states at `move_and_slide()` (back to back they are the game's functions) and
  hands the tick to Core's hand-written sub-tick engine (`sfmods/core/subtick.gd`)
  while `SFUncappedFps.active()`. The mod only owns the setting and the tick rate.
- **Stand-ins:** game scripts Core extends refer to `TASManager`,
  `PracticeMode` and `SFUncappedFps`. When their mod is off, Core's stand-ins with
  the same names answer "off" (for `SFUncappedFps`: the game's own 60).
- **Settings rows from mods:** `SFCore.add_settings(page, obj, specs)` adds rows to
  one of the game's settings pages (Core extends `menus/settings_page.gd`). They
  read and write the mod's own object, not `Utils`, and the mod saves them.
- **No `class_name` in mods:** the global class list is fixed at startup. TAS
  Tools' three class names became `preload` consts.

## Three copies of the game's code (since 2026-12-06)

With the developer's permission the current Steam game (3.000.009) was
decompiled into `../SIR FALLEN DECEMBER DECOMP`. `sfmod convert` now does a
3-way merge per function, like git:
- **base:** `sir-fallen-multiplayer` (3.000.007), what the fork started from;
- **game:** the December decompile, what Steam runs now;
- **fork:** `sir-fallen-level-editor`.

A function only the fork changed takes the fork's version. One the game also
changed is merged with `git merge-file`. Where both edited the same lines, the
hand-merged version lives in `tools/resolved/`. `convert` writes any new
overlaps to `tools/conflicts/` and stops.

The full replacements of `level_base.gd`/`level.gd` are built from the current
files, so they no longer lose the developer's changes. After the next game
update: decompile again, point `SF_VANILLA` at it (or replace the folder), run
`convert`, and resolve whatever it lists.

## Steam

The gate sits directly on the game's `steam.gd`, under every mod. These calls are
blocked; each block is logged and counted:
- achievements and stat writes;
- all score uploads (`upload_*`, `submit_*`), ghost uploads and file shares;
- lobbies and `auto_online_connect`.

These keep working: leaderboard **reads**, names, the overlay, presence and
screenshots.

`find_leaderboard` is **find-or-create** on Steam, so modded boards must never
reach it:
- Core's Steam extension answers any `custom…` board itself, and hands boards a
  mod claims to that mod's provider;
- the gate also refuses `custom…` names, as a backstop.

Where claimed boards go:
- level editor boards: the Pi, or this PC;
- Extra Levels boards: this PC (`SFCore.claim_local_boards`).

A shared-level time is not posted if TAS, practice or dev mode was on at any
point since the level loaded (`SFCore.run_assisted()`).

Not covered: a *direct* `Steam.xxx()` write that the September build might have
added outside `GlobalSteam`. In 3.000.007 there are none, apart from
sir_procedural's seed boards. The test plan has you check the Steam leaderboards
after modded runs.

## Saves

- Modded play saves only in `%APPDATA%\SirFallenModded`. That folder is made once
  from a copy of the Steam save and backed up before every Play.
- If Godot ever starts with another user dir, the bootstrap stops the game.
- The manager's Rust also refuses any write outside `SirFallenMods` and
  `SirFallenModded`.

## Steam updates

- The manager keeps one runtime folder per Steam build (`keepBuilds`). If the
  mods' `game_builds` don't include the new build, it keeps launching the old
  exe, which still connects to Steam.
- To move Core up:
  - get the current scripts from the developer (best), or read the drift report;
  - adjust the rules, run `convert`, bump the version and set `game_builds`.

## Decisions for Frogorian and the developer

- **Current scripts:** Core's overridden functions are the August versions. Ask
  the developer for the current scripts (or for them to run `sfmod convert`
  against them). Don't extract the pack key.
- **Paid DLC:** Unlock Everything leaves out `phoenix_dlc` and `dlc_door`.
  Unlocking paid DLC in the Steam copy is for the developer to say.
- **Steam's view:** a launch outside Steam still counts as playing Sir Fallen
  (Steam id, overlay). Check that the developer is fine with presence showing
  while modded.

## Old levels and moved game files

Levels saved before the game moved a file still point at the old path, for
example everything from the standalone level editor (August, 3.000.007).
- **Moved game files** get a `.remap` in Core at the old path. Only use this for scripts without `class_name`.
  - Godot follows only ONE remap per load, and the game ships its scripts compiled (`x.gdc`, behind its own `x.gd.remap`). So point straight at the `.gdc`, not the new `.gd`: the `.gd` one loads nothing ("File not found").
  - `res://levels/challenges/challenge.gd` → `res://levels/sub_levels/challenge.gdc`
    (`mods/core/res/levels/challenges/challenge.gd.remap`, hand-made; same uid).
- **Scripts that only the fork had**, which saved levels use as their root,
  ship in the Level Editor mod at their old path.
  - `levels/upside_down/upside_down_tower.gd`, for "Titan Tower: Upside Down"
    (the dropped Extra Levels).

To find more: list the `res://` paths in the saved levels
(`%APPDATA%\SirFallenModded\le_levels`, `le_cache`) that the current game
doesn't have.
