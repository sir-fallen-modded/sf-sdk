# Sir Fallen mod SDK

The game-side half of the Sir Fallen mod manager:
- the bootstrap the manager puts next to the game;
- the mods' source;
- `sfmod`, the tool that builds and publishes them.

Read [DESIGN.md](DESIGN.md) for how it fits together and
[TEST_PLAN.md](TEST_PLAN.md) for how to test it.

```
loader/sfboot/boot.gd     the bootstrap (copied into the manager, with Core's zip: npm run sync-sdk)
mods/<id>/manifest.json   id, version, requires, conflicts, game_builds, autoloads, flags (+ Core: extensions)
                          "help": what the pause menu's Mods page says about the mod:
                          { "about": ["paragraph", ...], "keys": [{ "title": "...", "rows": [["T", "what T does"], ...] }] }
                          (without it, the page shows "description")
mods/<id>/res/...         the mod's files, at their res:// paths
mods/<id>/sync.json       which files come from the level editor fork (sfmod sync)
mods/<id>/CHANGELOG.md    "## <version>" sections; the manager shows them
mods/core/CONVERT_REPORT.md   what `sfmod convert` generated; read the "manual" lines
tools/sfmod.py            the tool (runs in WSL; .\sfmod.ps1 from Windows)
tools/gdsplit.py          splits a GDScript file into its members
tools/convert_rules.json  which game scripts Core extends, plus hand edits
tools/gen_unlocks.py      regenerates Unlock Everything's list
devplay.ps1               run the Steam game with some mods, no manager needed
dist/                     built zips, index.json, devplay/ (not in git)
keys/                     mods_private.pem (`sfmod keygen`, never shared) + mods_public.pem
```

## Commands

```powershell
.\sfmod.ps1 convert              # fork -> Core's extensions (after the fork changes, or new game scripts)
.\sfmod.ps1 sync                 # fork -> feature mods' files
.\sfmod.ps1 check                # rule checks
.\sfmod.ps1 build all            # dist\<id>-<version>.zip
.\devplay.ps1 tas practice       # play the Steam game with Core + TAS + Practice
.\devplay.ps1 -Report            # what happened (after quitting)
.\sfmod.ps1 keygen               # once
.\sfmod.ps1 index                # sign dist\ into dist\index.json
.\sfmod.ps1 publish              # to the Pi (asks first; --yes answers it)
```

## Rules for mods

`sfmod check` enforces these:
- **Only Core extends game scripts.** Other mods add files and autoloads, and
  set flags that Core's extensions read.
- **No `class_name`.** Use `const X = preload("res://...")`.
- **No shipping a file the game has.** Add new files only.
- **No two mods ship the same path.**
- **Autoload names can't be the game's.** A mod may replace a Core *stub* with
  the real thing (TAS's `TASManager`, Practice's `PracticeMode`).
- **Bump the version for every published change.** The changelog section has
  the same version.

## Mods

| id | What | Notes |
|---|---|---|
| core | Shared game-script changes, flags, the pause menu's Mods pages, leaderboard routing, settings rows from mods, the sub-tick engine | Always on, hidden |
| tas | TAS: movies, frame stepping, save states | Sets `tas_keys`, `hud_toggle` |
| practice | Speed readouts, practice mode, dev mode | Sets `tas_keys`, `practice_keys`, `hud_toggle` |
| uncapped_fps | Frame Rate (60 to 480, Monitor) and Show FPS in Settings > Display; sub-tick above 60 | Replaces Core's `SFUncappedFps` stub; the engine is Core's `subtick.gd`. Sets `hud_toggle` |
| level_editor | The level editor and its level server | Its template is the fork's C-10, as `level_editor/le_template.tscn` |
| bhop_fix | Same-frame jump tap cut short | Flag only |
| unlock_everything | Every unlock in the modded save, plus the platform reset key | Sets `reset_unlocked`. No paid DLC |
