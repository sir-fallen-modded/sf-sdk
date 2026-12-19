# Sir Fallen mod SDK

The game-side half of Sir Fallen modding:
- the **loader** (`loader/sfboot/`), which the mod manager puts next to the game;
- **`sfmod`**, the tool that checks, builds and signs mods;
- the design notes.

Mods are not in this repo. Each mod is its own repo in `../mods/<id>`
(Mod API too).

- How it works: [DESIGN.md](DESIGN.md). Formats and the SF API:
  [docs/SPEC.md](docs/SPEC.md).
- Rules every mod follows: [MOD_RULES.md](https://github.com/sir-fallen-modded/sf-mod-manager/blob/main/index/MOD_RULES.md),
  in the mod list ([sf-mod-manager/index](https://github.com/sir-fallen-modded/sf-mod-manager/tree/main/index)).
- Versions and releases: [docs/VERSIONING.md](docs/VERSIONING.md).
- How to contribute: [CONTRIBUTING.md](CONTRIBUTING.md).
  [Code of conduct](CODE_OF_CONDUCT.md). [Security](SECURITY.md).

## Layout

```
loader/sfboot/boot.gd     the loader: checks and mounts zips, Steam gate, chains links, report
loader/sfboot/packs.gd    resource packs (in progress)
tools/sfmod.py            the tool (+ sfmodlib.py: manifest, load order, overlap report)
tools/gdsplit.py          splits a GDScript file into its members
tools/gameapi.py          what sfmod knows about the game: the decompile or game_api.json
game_api/game_api.json    the game's file list, script signatures and pack files (no code)
tools/sfscan/             the mod scanner, vendored from the mod index (sf-mod-manager/index) (VENDORED.txt: commit, sha256s)
sfmod.ps1                 runs sfmod.py in WSL from Windows
devplay.ps1               starts the Steam game with some mods, without the manager
tests/                    unit tests (load order vectors, manifests, overlap report)
dist/                     built zips (not in git)
keys/                     signing keys (not in git)
```

## Setup

`sfmod` is Python 3 with OpenSSL and git. On Windows it runs in WSL:
`.\sfmod.ps1 <command>` runs `python3 tools/sfmod.py <command>` there.

It expects this layout:

```
<workspace>/
  sf-sdk/            this repo
  sf-mod-manager/index/     for the scanner (or set SF_INDEX_REPO)
  sf-mod-manager/    for publish-manager (or SF_MANAGER)
  mods/<id>/         one repo per mod (or SF_MODS)
```

`check`, `build` and `pack` need to know the game's files: which paths are the
game's, each script's functions and parent, and which pictures, sounds and
fonts a pack may replace. They read that from `game_api/game_api.json`, which
is in this repo. You don't need the game's code.

When a decompiled game (`SF_VANILLA`, outside the workspace) is there, sfmod 
reads it instead; the answers are the same (a unit test
checks every mod both ways). `SF_GAME=api` or `SF_GAME=decompile` picks one.
Only the Mod API maintainer commands need the game's code (see
[Maintaining Mod API](#maintaining-mod-api)).

## Commands

```powershell
.\sfmod.ps1 check [ids] [--json]   # manifest rules, the scanner, overlap report of the mods together
.\sfmod.ps1 order [ids]            # the load order of these mods
.\sfmod.ps1 build [ids|all]        # check, then dist\<id>-<version>.zip (same commit = same zip)
.\sfmod.ps1 pack <id>              # build a resource pack (tools/sfpack.py, in progress)
.\sfmod.ps1 pack-template          # the template pack for artists (in progress)
.\sfmod.ps1 keygen                 # TEST signing keys in keys\ (refuses to overwrite)
.\sfmod.ps1 index                  # sign dist\ into a mod list (index-v2.json), on this PC
.\sfmod.ps1 publish                # copy the zips next to that list (on this PC, no network)
.\sfmod.ps1 devprep [mods]         # dist\devplay\: what the manager would write for a launch
.\sfmod.ps1 devreport              # print the loader's last report
.\sfmod.ps1 status                 # what's built, what's in the signed list
.\sfmod.ps1 vendor-scanner [--check]  # copy the mod index (sf-mod-manager/index)\scanner (as committed) into tools\sfscan
```

`index` and `publish` only write files on your PC; nothing here uploads.

## Maintaining Mod API

This section is for whoever maintains Mod API. Making a mod needs none of it.

Mod API is the one part that holds copies of the game's own code, so it is the
one part a game update can break. Maintaining it needs the decompiled game,
which only the maintainer has, with the developer's permission. It isn't
shared.

### The decompile

A folder named `SIR FALLEN ... DECOMP` next to the workspace, holding the
game's `project.godot` (`config/version` is its game version). sfmod only
reads it. Normally there is one, the latest game version. During a game
update there are two, and sfmod uses the newest. `SF_VANILLA` (and, for
`modapi-update`, `SF_OLD`) pick folders by hand.

```powershell
.\sfmod.ps1 modapi-update         # the manifest's extension list; after a game update, merges it into Mod API
.\sfmod.ps1 game-api [--check]    # game_api\game_api.json from the decompile
```

### Editing Mod API

Mod API's files in `mods/modapi` are the source; edit them directly. The
game's code is in them in two places: the functions its links override
(`res/sfmods/modapi/ext/`, `hand/`) and the two full replacements
(`res/levels/level_base.gd`, `res/levels/level.gd`).
`mods/modapi/game_version.txt` says which game version they are built against.

After adding a file to `ext/`, or changing which game functions a link
overrides, run `modapi-update`. With no game update it only brings the
manifest's extension list up to date.

### game_api.json

`game-api` writes it from the decompile. It holds, per game script: its
`res://` path, `extends`, `class_name`, autoload name, every function's
signature (name, parameters with types and defaults, return type, static),
signals and variable names. Then the pictures, sounds and fonts a pack may
replace (checksum, byte size, picture size, whether a sound loops), and the
list of every game file path. No function bodies, no code. Modders' `check`,
`build` and `pack` read it. `game-api --check` says whether the committed file
matches the decompile.

### Game updates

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

## Tests

In WSL, from this folder:

```bash
python3 -m unittest discover -s tests
```

## Status

- Loader and Mod API: chains and the SF API (sf_api 2), tested in the game.
- Resource packs (`packs.gd`, `sfpack.py`): in progress.
- `check` runs the scanner from `sf-mod-manager/index/scanner` when that repo is next
  door, otherwise the vendored copy in `tools/sfscan/`. After a scanner change
  is committed in the index, run `vendor-scanner` (a unit test fails until the
  copies match).
- `devplay.ps1` starts the game with some mods without the manager. Like the
  manager, it plays on your real save and backs it up first. Testing through
  the manager (Add mod folder) is the main way.
- Every release gets a new version ([docs/VERSIONING.md](docs/VERSIONING.md)).

## Licence

MIT. See [LICENSE](LICENSE).
