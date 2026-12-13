# AGENTS.md: sir-fallen-sdk

The rules in `C:\Coding\Sir Fallen\AGENTS.md` apply here too.

## NEVER RUN THE GAME

Never start `sir_fallen.exe` or any Godot binary:
- not the runtime copies (`dist\devplay\`, `%LOCALAPPDATA%\SirFallenMods\runtime\`);
- not `devplay.ps1` or `mod-poc\launch.ps1`;
- not the manager's Play button.

Frogorian runs every game test, from [TEST_PLAN.md](TEST_PLAN.md). Never write to
`%APPDATA%\SirFallen*`.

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

## Editing Core

- Don't hand-edit `mods/core/res/sfmods/core/ext/`. It is generated: change
  `tools/convert_rules.json` and run `sfmod convert`.
- `hand/`, `sf_core.gd`, `mods_menu.gd`, `local_boards.gd`, `export_compat.gd`
  and `tas_actions.gd` are hand-written. (No stubs, no bridge: the sub-tick
  engine is in the Uncapped FPS mod.)
- An overriding function must keep the game's exact signature, or GDScript
  refuses it.
- New members referenced from *other* scripts through a class or autoload name
  only type-check for autoload scripts (see DESIGN.md).
- After any change: `sfmod check`, `sfmod build all`, then hand Frogorian the stage of
  TEST_PLAN.md that covers it, and say plainly that it's untested.
