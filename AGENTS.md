# AGENTS.md: sir-fallen-sdk

The rules in `C:\Coding\Sir Fallen\AGENTS.md` apply here too.

## Running the game: only devplay, only the test save

Since 2026-12-13 agents may run the game **only** through `devplay.ps1`,
which runs a copy of the exe with the save in `%APPDATA%\SirFallenModdedAgent`
(the agents' test save; devplay and `sfmod.ps1` pick it from `CLAUDECODE=1`).
`%APPDATA%\SirFallenModdedNext` is Frogorian's: never write to it or launch
with it, and run `devprep` only through `sfmod.ps1`, never `python3 sfmod.py`
in WSL directly. (Run by Frogorian, devplay plays on the real save
`%APPDATA%\SirFallen` with achievements; run by an agent it never does.)
Follow the steps in
`C:\Coding\Sir Fallen\AGENTS.md` ("The one exception"): check
`sf_report.json` right after start, run `.\devplay.ps1 -Report` after every
run, and stop everything if "Saves untouched" isn't PASS.

Never: the Steam folder's exe, the friends-test runtime
(`%LOCALAPPDATA%\SirFallenMods\runtime\`), `mod-poc\launch.ps1`, any Godot
binary, or writing to `%APPDATA%\SirFallen` / `%APPDATA%\SirFallenModded` /
`%APPDATA%\SirFallenModdedNext`.

## Fine to run

These are pure Python and never start Godot or the game:
- `sfmod convert`, `sync`, `check`, `build`;
- `sfmod devprep`, which only writes `dist\devplay\` text files and zips;
- `sfmod devreport`, `status`.

`sfmod index` signs with Frogorian's key: only when Frogorian asks. `sfmod publish` changes
what everyone gets: only when Frogorian asks, every time.

When Frogorian has asked, run `.\sfmod.ps1 publish --yes` (and `publish-manager --yes`).
The y/N prompt can't be answered from an agent's shell: piping "y" in from
PowerShell through wsl.exe doesn't arrive, and the command stops with "nothing
sent". `--yes` is the answer Frogorian gave you, not a way around asking.

## Editing Mod API

- Don't hand-edit `mods/modapi/res/sfmods/modapi/ext/`. It is generated: change
  `tools/convert_rules.json` and run `sfmod convert`.
- `hand/`, `mod_api.gd`, `mods_menu.gd`, `local_boards.gd`, `export_compat.gd`
  and `tas_actions.gd` are hand-written. (No stubs, no bridge: the sub-tick
  engine is in the Uncapped FPS mod.)
- An overriding function must keep the game's exact signature, or GDScript
  refuses it.
- New members referenced from *other* scripts through a class or autoload name
  only type-check for autoload scripts (see DESIGN.md).
- After any change: `sfmod check`, `sfmod build all`, then hand Frogorian the stage of
  TEST_PLAN.md that covers it, and say plainly that it's untested.
