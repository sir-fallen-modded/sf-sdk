# Versioning

Every repo has its own version: `MAJOR.MINOR.PATCH`, numbers only. The manager
and sfmod don't accept anything else (no `-beta`).

**A released version never changes.** Anything players can get gets a new
version: a mod in the mod list, the manager, and Mod API inside it. Test on your
own PC first (the Next edition, `devplay`, "Add mod folder"). Only a build you
release gets a new number.

## What to raise

| Part | Patch | Minor | Major |
|---|---|---|---|
| A mod | a bug fix | a new feature or setting | breaks something players have: old files (TAS movies, levels) stop loading, a feature goes, or it needs a much newer Mod API |
| Mod API | fixes; a game update that only merges | new functions mods can call | removes or changes functions mods use |
| Manager | fixes; any Mod API or loader release | new features | drops something, such as an old profile format |
| SDK | tool fixes | new commands; a new `game_api.json` after a game update | changes mod authors' manifests or workflow |

## Mod API's two numbers

- `version` is what mods put in `requires`: `"modapi": ">=1.0.0"`. A mod that
  uses a function added in Mod API 1.1.0 says `">=1.1.0"`, and the manager
  won't run it with an older one.
- `sf_api` (now 2) is the contract between the loader and mods. The manager
  refuses a mod with a higher `sf_api` than its Mod API. Raise it only for a
  breaking change to how mods are loaded or what every mod relies on.

Mod API and the loader ship inside the manager, so releasing either means a
new manager version too.

## Releasing

1. Raise the version: the mod's `manifest.json`; for the manager,
   `package.json`, `src-tauri/tauri.conf.json` and `src-tauri/Cargo.toml`, all
   the same.
2. Add a `## <version>` section to `CHANGELOG.md`.
3. Build, release, and tag the commit `v<version>`. For a mod, the GitHub
   Release holds the zip and the mod index gets a new entry. For the
   manager, run `release.ps1`, then `publish-manager`.

The guards:

- The mod index refuses a second entry with a version that is already listed
  (`same_version_rebuilds` is off), and a listed entry can't be changed.
- `sfmod build` warns when the zip it makes has a released version but
  different contents. For a mod, released means listed in the mod index; for
  Mod API, it means bundled in a released manager (its `v*` tags).
- `release.ps1` refuses a manager version that is already tagged, and
  `publish-manager` refuses one that isn't higher than the live one. Managers
  after 1.0.0 only install a higher version.

## After a game update

1. Mod API maintainer: `modapi-update`, then a Mod API patch (or minor), and a
   manager patch to ship it ([Maintaining Mod API](../README.md#maintaining-mod-api)).
2. SDK: `game-api`, then an SDK minor with the new `game_api.json`.
3. Mods: a mod that lists `game_builds` keeps players on the old game build
   (the manager keeps a copy of it) until it lists the new one. Once the mod
   works with the new game, add the new Steam build id to `game_builds` and
   release a patch: the manifest changed, so it's a new version. A mod with no
   `game_builds` runs on any build and only needs a release when it has to
   change.
