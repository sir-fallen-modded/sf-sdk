# Maintaining Mod API

This is for whoever maintains Mod API. Making a mod needs none of it.

Mod API is the one part that holds copies of the game's own code, so it is the
one part a game update can break. Maintaining it needs the decompiled game,
which only the maintainer has, with the developer's permission. It isn't
shared.

## The decompile

A folder named `SIR FALLEN ... DECOMP` next to the workspace, holding the
game's `project.godot` (`config/version` is its game version). sfmod only
reads it. Normally there is one, the latest game version. During a game
update there are two, and sfmod uses the newest. `SF_VANILLA` (and, for
`modapi-update`, `SF_OLD`) pick folders by hand.

```powershell
.\sfmod.ps1 modapi-update         # the manifest's extension list; after a game update, merges it into Mod API
.\sfmod.ps1 game-api [--check]    # game_api\game_api.json from the decompile
```

## Editing Mod API

Mod API's files in `mods/modapi` are the source; edit them directly. The
game's code is in them in two places: the functions its links override
(`res/sfmods/modapi/ext/`, `hand/`) and the two full replacements
(`res/levels/level_base.gd`, `res/levels/level.gd`).
`mods/modapi/game_version.txt` says which game version they are built against.

After adding a file to `ext/`, or changing which game functions a link
overrides, run `modapi-update`. With no game update it only brings the
manifest's extension list up to date.

## game_api.json

`game-api` writes it from the decompile. It holds, per game script: its
`res://` path, `extends`, `class_name`, autoload name, every function's
signature (name, parameters with types and defaults, return type, static),
signals and variable names. Then the pictures, sounds and fonts a pack may
replace (checksum, byte size, picture size, whether a sound loops), and the
list of every game file path. No function bodies, no code. Modders' `check`,
`build` and `pack` read it. `game-api --check` says whether the committed file
matches the decompile.

## Game updates

When the developer updates the game:

1. Decompile the new version into a new `SIR FALLEN ... DECOMP` folder next
   to the workspace. Keep the old one until step 3 is done.
2. `.\sfmod.ps1 modapi-update`. It finds the newest decompile and the one Mod
   API is built against (or set `SF_OLD`), and merges the game's changes into
   Mod API's files like git: base = old game, ours = Mod API, theirs = new
   game. It only touches functions Mod API has and the game changed; the full
   replacements also take the functions the game added or removed.
3. Functions both sides changed on the same lines get `<<<<<<<` markers in
   the file. Merge them by hand and run `modapi-update` again; it refuses
   while markers are left. Read `mods/modapi/UPDATE_REPORT.md` for the rest
   (functions the game removed, names that now clash).
4. `game-api`, `check`, `build`, test in the game, commit both repos. Then
   delete the old decompile.
