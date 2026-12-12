# Sir Fallen mod SDK

The game-side half of Sir Fallen modding:
- the **loader** (`loader/sfboot/`), which the mod manager puts next to the game;
- **`sfmod`**, the tool that checks, builds and signs mods;
- the design notes.

Mods are not in this repo. Each mod is its own repo in `../mods/<id>`
(Core too).

- How it works: [DESIGN.md](DESIGN.md). Shared formats: `SPEC.md` in the
  workspace (sections 1 to 7 for mod authors).
- What to test in the game: [TEST_PLAN.md](TEST_PLAN.md).
- Rules every mod follows: [MOD_RULES.md](../sf-mods-index/MOD_RULES.md)
  (TODO: link to `https://github.com/<org>/sf-mods-index` once it exists).
- How to contribute: [CONTRIBUTING.md](CONTRIBUTING.md).
  [Code of conduct](CODE_OF_CONDUCT.md). [Security](SECURITY.md).

## Layout

```
loader/sfboot/boot.gd     the loader: checks and mounts zips, Steam gate, chains links, report
loader/sfboot/packs.gd    resource packs (in progress)
tools/sfmod.py            the tool (+ sfmodlib.py: manifest, load order, overlap report)
tools/gdsplit.py          splits a GDScript file into its members
tools/convert_rules.json  which game scripts Core extends, plus hand edits
tools/resolved/           hand merges for `sfmod convert`
tools/gen_unlocks.py      regenerates Unlock Everything's list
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
  sf-mods-index/     for the scanner (or set SF_INDEX_REPO)
  sf-mod-manager/    for publish-manager (or SF_MANAGER)
  mods/<id>/         one repo per mod (or SF_MODS)
```

Some commands also read the game's own scripts, decompiled, from outside the
workspace: `SF_VANILLA` (the game as it is on Steam now), plus `SF_BASE` and
`SF_FORK` for `convert` and `sync`. Those folders are only ever read. See SPEC
section 13.1 for every path.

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
.\sfmod.ps1 vendor-scanner         # copy sf-mods-index\scanner into tools\sfscan
.\sfmod.ps1 convert                # Frogorian only: fork scripts -> Core's links
.\sfmod.ps1 sync [mod]             # Frogorian only: fork files -> his mods (sync.json)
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

- Loader and Core: rewritten for chains and the SF API (sf_api 2). Not yet run
  in the game. See [TEST_PLAN.md](TEST_PLAN.md).
- Resource packs (`packs.gd`, `sfpack.py`): in progress.
- The scanner is vendored from `sf-mods-index` later; until then `check` uses
  the sibling repo's copy.
- `devplay.ps1` still uses the friends-test modded save
  (`%APPDATA%\SirFallenModded`). For the public version, test through the
  manager's `next` edition instead.
- Everything stays version `1.0.0` until the public release.

## Licence

MIT. See [LICENSE](LICENSE).
