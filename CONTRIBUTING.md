# Contributing

Thanks for helping. This file covers the SDK and is the main guide for all the
Sir Fallen mods repos. The manager and the mod list have their own short
guides that add to this one.

By taking part you agree to the [code of conduct](CODE_OF_CONDUCT.md). Found a
security problem or a malicious mod? Don't open an issue: see
[SECURITY.md](SECURITY.md).

## Ways to help

- Make a mod or a resource pack (below).
- Fix a bug or improve the loader, `sfmod`, the manager or Mod API.
- Test in the game and report what happened.
- Improve the docs.

## Proposing a change

1. For anything bigger than a small fix, open an issue first and say what you
   want to do. It saves you work if the answer is "not like that".
2. Fork the repo, make a branch, make your change.
3. Run the tests (each repo's README says how) and add tests for new logic.
4. Open a pull request. Say what it changes, why, and how you tested it. If you
   tested in the game, say which mods were on.

Repos: https://github.com/sir-fallen-modded (one repo per mod; the mod list is the `index/` folder of
sf-mod-manager).

## Review and approval

- Frogorian reviews and merges every pull request for now. Trusted reviewers may
  join later; they are listed in each repo's `CODEOWNERS`.
- A reviewer may ask for changes. That's normal.
- Changes to the loader, Mod API's safety parts (Steam gate, paid-DLC guard, zip
  checks), signing or the scanner get the closest look.
- Mods get listed through a separate review: a pull request to the mod index (`sf-mod-manager/index`)
  ([SUBMITTING.md](https://github.com/sir-fallen-modded/sf-mod-manager/blob/main/index/SUBMITTING.md)).

## Commit style

- One change per commit. Small commits are easier to review.
- Subject line: short (under about 70 characters), plain English, says what
  changed. Examples from this repo: "Loader: chains of links, launch file v2,
  zip listing, overlap report"; "sfmod: workspace paths and write guard".
- If the reason isn't obvious, say why in the body.
- Mention the SPEC section if you follow or change one (`SPEC 6.1`).
- **Don't change version numbers.** Everything stays `1.0.0` until the public
  release. Add notes under `## 1.0.0` in `CHANGELOG.md`.

## Code

- `sfmod` and the tests use the Python standard library only.
- Some logic exists twice and must match: the load order and the override.cfg
  autoload plan are in `tools/sfmodlib.py` and in the manager
  (`src/core/resolve.ts`, `src/core/overridecfg.ts`). Change both, and keep the
  test vectors (SPEC 6.2) passing in both.
- Mod API's links in `mods/modapi/res/sfmods/modapi/ext/` and the level replacements
  are generated. Change `tools/convert_rules.json` and run `sfmod convert`
  instead of editing them.
- Plain, short comments and docs.

## Testing in the game safely

(AI agents working on this project are told never to start the game. That rule
is for them, not for you.)

How modded play treats your game:
- It uses your real save (`%APPDATA%\SirFallen`): progress, unlocks and
  achievements count. Runs with an assisted mode (TAS, practice) and Level
  Editor levels don't count at all.
- The manager backs the save up before every launch
  (`%LOCALAPPDATA%\SirFallenModsNext\save_backups\`, or `SirFallenMods`) and
  can restore it.
- Mods' own files go in `%APPDATA%\SirFallenModdedNext` for a manager you built
  yourself (the `next` edition), `%APPDATA%\SirFallenModded` for the released
  one.
- Modded runs never reach Steam leaderboards: the loader blocks those writes.
  The Steam game folder is only ever read.

Good habits:
- Back up `%APPDATA%\SirFallen` yourself before you start. It costs nothing.
- Develop with a `next` edition manager (the default build) and a local
  `sf-level-server`. It uses its own folders and server, so it can't upset a
  released manager.
- Test your mod with **Add mod folder** in the manager. The folder is zipped
  again on every launch, so you see your latest change.
- After a launch, read the loader's report in the manager (or
  `sf_report.json`). It lists chains, overlaps and anything refused.

## Making a mod

1. Make a repo `mods/<id>` next to this one (the id: lowercase letters, digits
   and `_`, starting with a letter).
2. Add `manifest.json` (manifest v2, SPEC section 1), your files under
   `res/sfmods/<id>/`, `README.md`, `CHANGELOG.md` and `LICENSE`. Look at
   `mods/practice` for a small example.
3. Read the [mod rules](https://github.com/sir-fallen-modded/sf-mod-manager/blob/main/index/MOD_RULES.md).
4. Run `.\sfmod.ps1 check <id>` and fix what it says.
5. Try it in the game with **Add mod folder** in the manager.
6. To get it listed: [SUBMITTING.md](https://github.com/sir-fallen-modded/sf-mod-manager/blob/main/index/SUBMITTING.md).

`check`, `build` and `pack` need to know the game's files and each game
script's functions. You don't need the game's code for that: they read
`game_api/game_api.json` in this repo (paths, signatures and pack file lists,
no code). It also tells you the exact signature to copy when your link
overrides a game function. If it looks out of date after a game update, open
an issue.

## Licence

By sending a pull request you agree that your work is shared under the repo's
licence (MIT for the SDK, manager, index, server and Frogorian's mods; a mod repo
may choose its own).
