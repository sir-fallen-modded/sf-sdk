# Sir Fallen mod SDK

The game-side half of Sir Fallen modding:
- the **loader** (`loader/sfboot/`), which the mod manager puts next to the game;
- **`sfmod`**, the tool that checks, builds and signs mods;
- the design notes.

Mods are not in this repo. Each mod is its own repo in `../mods/<id>`
(Mod API too).

- How it works: [DESIGN.md](DESIGN.md). Shared formats: `SPEC.md` in the
  workspace (sections 1 to 7 for mod authors).
- What to test in the game: [TEST_PLAN.md](TEST_PLAN.md).
- Rules every mod follows: [MOD_RULES.md](https://github.com/sir-fallen-modded/sf-mod-manager/blob/main/index/MOD_RULES.md),
  in the mod list ([sf-mod-manager/index](https://github.com/sir-fallen-modded/sf-mod-manager/tree/main/index)).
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
tools/convert_rules.json  which game scripts Mod API extends, plus hand edits
tools/resolved/           hand merges for `sfmod convert`
tools/sfscan/             the mod scanner, vendored from the mod index (sf-mod-manager/index) (VENDORED.txt: commit, sha256s)
sfmod.ps1                 runs sfmod.py in WSL from Windows
devplay.ps1               starts the Steam game with some mods, without the manager (next edition only)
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

Frogorian also has the decompiled game (`SF_VANILLA`, outside the workspace). When
it is there, sfmod reads it instead; the answers are the same (a unit test
checks every mod both ways). `SF_GAME=api` or `SF_GAME=decompile` picks one.
`convert` and `sync` need the decompile plus `SF_BASE` and `SF_FORK`. Those
folders are only ever read. See SPEC section 13.1 for every path.

### game_api.json

`.\sfmod.ps1 game-api` writes it from the decompile. It holds, per game
script: its `res://` path, `extends`, `class_name`, autoload name, every
function's signature (name, parameters with types and defaults, return type,
static), signals and variable names. Then the pictures, sounds and fonts a
pack may replace (checksum, byte size, picture size, whether a sound loops),
and the list of every game file path. No function bodies, no code.

After a game update: decompile again, run `game-api`, commit the new file.
`game-api --check` says whether the committed file matches the decompile.

## Commands

```powershell
.\sfmod.ps1 check [ids] [--json]   # manifest rules, the scanner, overlap report of the mods together
.\sfmod.ps1 order [ids]            # the load order of these mods
.\sfmod.ps1 build [ids|all]        # check, then dist\<id>-<version>.zip (same commit = same zip)
.\sfmod.ps1 pack <id>              # build a resource pack (tools/sfpack.py, in progress)
.\sfmod.ps1 pack-template          # the template pack for artists (in progress)
.\sfmod.ps1 keygen                 # TEST signing keys in keys\ (refuses to overwrite)
.\sfmod.ps1 index                  # sign dist\ into ..\_local_publish\mods\index-v2.json
.\sfmod.ps1 publish                # copy the zips next to that index (local, no network)
.\sfmod.ps1 publish-manager        # the built manager's update into ..\_local_publish\manager
.\sfmod.ps1 devprep [mods]         # dist\devplay\: what the manager would write for a launch
.\sfmod.ps1 devreport              # print the loader's last report
.\sfmod.ps1 status                 # what's built, what's in the local index
.\sfmod.ps1 vendor-scanner [--check]  # copy the mod index (sf-mod-manager/index)\scanner (as committed) into tools\sfscan
.\sfmod.ps1 game-api [--check]     # Frogorian only: game_api\game_api.json from the decompile
.\sfmod.ps1 convert                # Frogorian only: fork scripts -> Mod API's links
.\sfmod.ps1 sync [mod]             # Frogorian only: fork files -> the mods (sync.json)
```

`publish` and `publish-manager` only reach the real server with
`--target pi` and `SF_ALLOW_PI=1`. Only Frogorian does that.

To serve the local index to the manager's `next` edition, run
`sf-level-server` on port 8790 (its README says how).

## Tests

In WSL, from this folder:

```bash
python3 -m unittest discover -s tests
```

## Status

- Loader and Mod API: rewritten for chains and the SF API (sf_api 2). Not yet run
  in the game. See [TEST_PLAN.md](TEST_PLAN.md).
- Resource packs (`packs.gd`, `sfpack.py`): in progress.
- `check` runs the scanner from `sf-mod-manager/index/scanner` when that repo is next
  door, otherwise the vendored copy in `tools/sfscan/`. After a scanner change
  is committed in the index, run `vendor-scanner` (a unit test fails until the
  copies match).
- `devplay.ps1` runs only the `next` edition: mods' files in
  `%APPDATA%\SirFallenModdedNext`, the game's save your real one (backed up
  first, like the manager). Run by an agent it uses its own test folder
  (`SirFallenModdedAgent`) for both, with no achievements.
  Testing through the next-edition manager is still the main way.
- Everything stays version `1.0.0` until the public release.

## Licence

MIT. See [LICENSE](LICENSE).
