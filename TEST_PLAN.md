# Test plan: Sir Fallen mod loader, mods and manager

Everything was built without running the game; nothing game-side has been
tested yet. Work up the stages in order. Each one only adds a little to the last,
so when something breaks, you know where. At each stage:

- **Do** the steps, **check** the boxes, and if anything fails, **send Claude**
  what the stage asks for (usually the report output and
  `%APPDATA%\SirFallenModded\logs\godot.log`).
- The Steam save (`%APPDATA%\SirFallen`) must stay untouched at every stage. The
  test scripts check it for you.
- Play the normal game **from Steam** between stages whenever you like: it never
  sees any of this.

What has already been checked without the game:
- the SDK tool: convert, sync, check and build, all mods;
- the server's new endpoints, in a local run;
- the manager's logic: 22 unit tests on a fake filesystem, including "never
  writes into the Steam folder or the Steam save";
- the manager's TypeScript typechecks, and its UI bundles.

Not checked:
- **the game side:** none of the GDScript has been run;
- **the manager's Rust:** no Rust compiler here;
- **the manager's window:** it hasn't been looked at yet.

---

## Stage 1: Proof of concept (`mod-poc\`)

Answers the questions everything else stands on.

```powershell
cd "C:\Coding\Sir Fallen\mod-poc"; .\setup.ps1; .\launch.ps1
```

In the game: the yellow MODDED tag (top right), your progress, the Steam overlay
(Shift+Tab), and finishing one leaderboard level (the counter goes up). Quit, then:

```powershell
.\check.ps1
```

**Pass:** every line PASS (the "new game autoloads" line may FAIL; just note
what it lists).

| If you see | It means | Next |
|---|---|---|
| No MODDED tag, no `sfpoc_report.json` | The game ignores `override.cfg` (Godot 4.6+ can turn it off) | Stop. The whole approach needs another way in; send the check output |
| "The modded save folder is not in use" | `override.cfg` is read, but the save-folder setting is ignored | Send the report. Core would have to move the saves itself |
| "did not load first" | The autoload re-ordering didn't work | Send the report and log |
| "gate did not compile" | The live `steam.gd`'s method types confused the generator | Send the report: it has `gate_source` |
| Steam not connected / no overlay | The copied exe isn't seen as the Steam game | Send it; the fix is starting through a Steam launch option |
| "unknown autoloads" | The September build added autoloads | Fine; send the names |

---

## Stage 2: The SDK tool on your PC

```powershell
cd "C:\Coding\Sir Fallen\sir-fallen-sdk"; .\sfmod.ps1 check; .\sfmod.ps1 build all
```

**Pass:** every mod `ok`, and six zips in `dist\`. No Godot involved.

---

## Stage 3: Loader + Core only

This is the big one: about 29 of the game's scripts get the fork's changes as extensions.

```powershell
.\devplay.ps1 core
```

Check in the game:
- [ ] Nothing in the bottom-left corner, in play or paused (the MODDED tag and the "Mods on" list are gone).
- [ ] Pause menu has **Mods**, under Customization. It fades to a page with the Settings menu's scrolling background that says no mods are on (Core is hidden), the line about Steam achievements and leaderboard uploads, and **Back**.
  - [ ] Esc and Back both return to the pause menu, still paused, with Mods highlighted. Esc again unpauses.
  - [ ] The Helpful Guide panel (bottom-left of the pause menu) does not show on top of the Mods page, and is back afterwards.
- [ ] The game plays like normal: main tower, a challenge level, respawns, checkpoints, moving platforms, springs, cannons. Core with no feature mods should feel exactly like the Steam game.
- [ ] Jumps: quick taps are the **normal** game's (Bhop Fix is off).
- [ ] Pause menu: **no Multiplayer button**. Settings: **no Online tab**. No TAS or Level Editor buttons yet.
- [ ] The backtick (`) does what it does in the normal Steam game (the game's own dev console, which only opens for the developer).
- [ ] Finish a challenge level that has a leaderboard: the leaderboard still **shows Steam times** (reads work), and your time does **not** appear on Steam.

Quit, then:

```powershell
.\devplay.ps1 -Report
```

**Pass:** all PASS, including "Steam save untouched". Then:
- **Drift:** read it. "new"/"gone" lists are expected after a game update.
- **OVERRIDDEN BUT GONE:** lines are what break things.

| If you see | Likely cause | Fix |
|---|---|---|
| Message box "Some mods don't fit this version" listing `ext/...` files | That extension didn't compile against the September scripts. `godot.log` says why (`SCRIPT ERROR` / `Parse Error`) | Send the log. Typical: "member X already exists in parent" means the game added that var too: a `drop` rule in `tools/convert_rules.json` |
| "its parent script was loaded before the parent's extension" | Load order | Send the report |
| A level crashes or behaves oddly | A whole function was replaced with the August (3.000.007) version, and the September game changed it | Send the log plus which level. The real fix is the developer's current scripts (see DESIGN.md) |
| Steam save FAIL | Something wrote the real save. Stop playing modded | Send everything. (One false alarm: Steam Cloud downloading a newer save from another PC during the session) |

---

## Stage 4: Small flag mods (one at a time)

```powershell
.\devplay.ps1 bhop_fix
```
- [ ] A very quick jump tap (press and release in one frame) gives a short hop, not a full jump.

```powershell
.\devplay.ps1 unlock_everything
```
- [ ] After the splash, Customization shows every armor, aura, item and Akamaru skin, plus all name and sticker colours.
- [ ] The moving-platform reset key works (it used to be the separate Platform Reset Unlocked mod). Your copied save probably has it unlocked anyway; the real test is a fresh modded save (rename `%APPDATA%\SirFallenModded` first).
- [ ] Phoenixheart DLC is **not** unlocked unless you own it.
- [ ] Report: Steam save untouched.

---

## Stage 5: TAS and Practice (separate mods since 2026-12-06)

First TAS on its own, then Practice on its own, then both together:

```powershell
.\devplay.ps1 tas
```
- [ ] Pause menu has a **TAS** button. Record, play back, frame-step, save states (Shift+1..9 / 1..9).
- [ ] Pause → **Mods** lists TAS. Clicking it opens a page titled TAS with what it does and its keys; check the keys listed are the real ones. Back (or Esc) returns to the list with TAS highlighted; Esc again returns to the pause menu.
- [ ] No speed readouts on the right (those are Practice's now); H hides the TAS panel (it starts shown).
- [ ] The log has no flood of "AnimationPlayer has no current animation" any more.

```powershell
.\devplay.ps1 practice
```
- [ ] The blue and orange speed readouts on the right; H hides them.
- [ ] Practice mode (`), checkpoints, scroll wheel on the max speeds; teleport mode (Alt, shows [TELEPORT MODE]). No FPS counter (that is Uncapped FPS now).
- [ ] No TAS button in the pause menu.

```powershell
.\devplay.ps1 tas practice
```
- [ ] Pause → **Mods** lists Practice and TAS. Up/Down (keyboard and controller) move through the list and Back and never land on a pause menu button behind the page. Practice's page has three key groups (Practice mode, Teleport mode, HUD), headers in gold; if it is taller than the screen, the mouse wheel and Up/Down scroll it.
- [ ] Both work; one press of H hides everything, the next shows it again.
- [ ] While recording a TAS movie, H can't hide the HUD.
- [ ] Press H to show the HUD, quit the game, Launch again: it's still shown. Hide it, quit, Launch: still hidden.

---

## Stage 6: Uncapped FPS

New 2026-12-08. Core changed for it as well: run stages 3 and 4 again after this.
The physics was worked out in `..\sir-fallen-frame-rate` (see `FRAME_RATE.md` there,
"Sub-tick"). This is that mode, ported, with the test keys and overlay left out.

```powershell
.\devplay.ps1 uncapped_fps
```
- [ ] Settings > Display has two new rows at the bottom: **Frame Rate** (60 (Default), 120,
      144, 165, 240, 280, 360, 480, Monitor; 60 the first time) and **Show FPS** (off the
      first time). The Frame Rate box and its list use the labels' text size (smaller than
      Window Mode's). Keyboard and controller reach them, and Back still works.
- [ ] Pause > Mods > Uncapped FPS: two short lines.
- [ ] Show FPS on: "N fps" at the top right, right under the speedrun timer; at the top when
      the timer is off (Gameplay > Speed Run Timer). H hides it.
- [ ] Frame Rate 60: the game exactly as shipped (bhops, slope jumps, the spike-edge
      no-direction bhop, head jump into foot jump).
- [ ] Frame Rate 240 (or your monitor's): the knight moves smoothly; the FPS counter reaches it.
      Then the same checks as at 60, with the same timing: bhop chains, the spike-edge
      no-direction bhop (keeps your speed), jump buffer with the double jump used (jumps
      straight off the landing), slope jumps and the fast down-slope jump, coyote off an
      edge, head bumps (no floating), head jump into foot jump, wall slides and wall jumps,
      moving platforms (ride, then jump off with their speed), springs, spikes, orbs,
      ice, sand, death and respawn.
- [ ] Quit and Launch again: both settings kept.
- [ ] The opening cutscene plays at normal speed with Frame Rate above 60. So do
      Sir Downwell and the April Fools levels (they run at 60 ticks).
- [ ] Flying books spin at their normal speed.
- [ ] Finish an editor level at 240: the time goes on its leaderboard (sub-tick runs
      are not assisted).

```powershell
.\devplay.ps1 uncapped_fps tas practice
```
- [ ] TAS on: the game is at 60 ticks and 60 FPS (record, frame-step, fast-forward all as
      before). TAS off again: back to your frame rate. TAS's Mods page says it stays at 60.
- [ ] Practice on, Show FPS on: the timer, then the blue and orange readouts, then "N fps"
      under them, with no gaps or overlaps.
- [ ] Practice: checkpoints, Ctrl respawn and teleport mode work at 240; respawning at
      a checkpoint is a clean respawn.
- [ ] Without the mod (`.\devplay.ps1 practice`): no new settings rows, the game at 60.

---

## Stage 7: Level Editor

```powershell
.\devplay.ps1 level_editor tas practice
```

Your standalone editor's levels aren't in the modded save yet. Stage 9's import
brings them over; for now, make a quick level.
- [ ] Pause menu has **Level Editor**. Level select opens; make, save and playtest a level; "back to editor" works.
- [ ] Moving springs, turned blocks, darkness, custom art (Art Studio), grass: spot-check the 0.3.x features.
- [ ] Browse tab: needs the level server's address, name and key in `le_online.cfg`. Copy yours from `%APPDATA%\SirFallenLevelEditor` into `%APPDATA%\SirFallenModded`, or wait for Stage 9. Download a level, play it, finish:
  - [ ] the leaderboard shows level-server names;
  - [ ] a clean run is posted to the Pi;
  - [ ] a run with TAS or practice used at any point is **not** posted (the log says "not sending").
- [ ] Your own level's leaderboard: your time only, kept on this PC.
- [ ] The editor never offers its own update (updates come from the manager now).

---

## Stage 8: The manager

One-time setup, on Windows:
1. Install Rust from rustup.rs and Node.js LTS (both official installers).
2. In `sf-mod-manager`: `npm install`. (Placeholder icons are already in `src-tauri\icons`; `npm run tauri icon <png>` replaces them.)
3. `npm run tauri dev`.

Then:
- [ ] The window opens on Home: the knight, "Sir Fallen", the profile dropdown and a big **Launch** button. The top bar title lines up with Home, Mods and Settings.
- [ ] **Settings → Steam folder** shows the SirFallen folder it found, on the right. **Browse...** opens a folder picker: picking the SirFallen folder (or the library or Steam folder above it) works, any other folder says so in the status line.
- [ ] **Mods:** the Pi's mods are listed within a few seconds, in order (Unlock Everything, Practice, Level Editor, TAS, Bhop Fix). Core isn't listed (it's built into the manager). There's no "Add from file" button: only the Pi's mods are offered.
- [ ] **Add to profile** on TAS and Level Editor: each button turns into **Remove**, and Remove takes it out again.
- [ ] **Launch** (the warning about Steam achievements and leaderboards comes first, until you tick "Don't show this again").
  - [ ] It runs `%LOCALAPPDATA%\SirFallenMods\runtime\<build>\sir_fallen.exe`.
  - [ ] The first time, the status says the modded save was made from a copy.
  - [ ] **Settings → Open game logs** opens the modded save's `logs` folder, and **Open runtime folder** opens `runtime\<build>`.
- [ ] Normal play is just Steam's Play button: no Mods entry in the pause menu.
- [ ] **Profile bar** (above the tabs, on every tab): **New** makes an empty profile and switches to it (the Launch button follows the name). **Rename** and **Delete** act on the profile shown. The dropdown switches back, with each profile's own mods. Delete is greyed out with only one profile.
- [ ] **Copy share code**, then **Import a code**: the profile comes back pinned.
- [ ] **Settings → Modded save:** each Launch adds a backup (Open backups). "Start again from my Steam save" works and backs up first.

After `sfmod build core`, run `npm run sync-sdk` in `sf-mod-manager` so the manager carries that Core.

---

## Stage 9: Migration from the standalone Level Editor

- [ ] With a standalone Level Editor on this PC, a green bar at the top offers **Import**. Press it: your levels, downloads, custom art, TAS movies, settings and level-server name come over (files already in the modded save are kept), and the bar goes away for good.
- [ ] **Settings** has a Standalone Level Editor section (marked "imported", with **Import again**). On a PC without one, there's no card and no bar.
- [ ] Launch with Level Editor: your levels are in My Levels, Browse knows your name, and your Pi times are still yours.

---

## Stage 10: The Pi (mod list and manager updates)

The manager talks to the same Pi as the level editor, built in: no address to
type. Old standalone Level Editor copies keep working; the Pi only gains four
read-only addresses (`/api/mods/...`, `/api/manager/...`).

**Keys (once).** Keep both private keys only on this PC, and back them up: losing
one means every friend has to reinstall the manager by hand.
1. Mod list key, in `sir-fallen-sdk`: `.\sfmod.ps1 keygen`
2. Updater key, in `sf-mod-manager`:
   `npm run tauri signer generate -- -w ..\sir-fallen-sdk\keys\manager_updater.key`
   (pick a password and remember it, or press Enter for none).
3. In `sf-mod-manager`: `npm run set-keys`. It copies the two **public** keys
   into the manager.

**Server.** Claude copies the new `level_server\server.py` to the Pi and
restarts the service, only after you say yes. Then, in an old Level Editor copy:
- [ ] Browse, upload and leaderboards work as before.

**Mods.**
1. `.\sfmod.ps1 index`, then `.\sfmod.ps1 publish` (it asks first).
2. In the manager (`npm run tauri dev`): **Mods → Refresh** lists them, in the order Unlock Everything, Uncapped FPS, Practice, Level Editor, TAS, Bhop Fix.
- [ ] No "no mod-index key" banner.
- [ ] Launch: the mods download from the Pi and are checked (zips you added from a file before are ignored).

**Manager updates** (everything stays 1.0.0: builds are told apart by build time).
1. In `sf-mod-manager`: `.\scripts\release.ps1` (asks for the updater key's
   password). Unzip `..\Share\Sir Fallen Mod Manager.zip` and install from it,
   as a friend would.
2. `.\sfmod.ps1 publish-manager` (asks first).
- [ ] The installed manager's "i" box says Version 1.0.0 (build <date and time of step 1>).
3. Change anything small (a word in CHANGELOG.md is enough), run `release.ps1`
   again, then `publish-manager` again.
- [ ] Open the installed manager: nothing shows for a few seconds (it updates in the background, no installer window), then the
      manager opens on the newer build. Double-clicking again meanwhile starts no second copy.
- [ ] Its "i" box now shows the newer build time; profiles and mods are still there.
- [ ] Open it once more: no update this time (it's on the Pi's build).
- [ ] `publish-manager` refuses the same build twice ("already has this build").

**Level server and the old editor**
- [ ] The Level Editor mod: Browse lists levels, upload and leaderboards work
      (also on a PC that never had the standalone editor).
- [ ] The old standalone editor: Browse says "Could not reach the server (it answered 410)".

Then send `Share\Sir Fallen Mod Manager.zip` to one friend first.

## After a Steam update

The manager keeps the old build in `runtime\` and keeps playing it while the mods
list only the old `game_builds`. To move up:
1. Get the developer's current scripts (ideal), or play the new build with
   `devplay.ps1 core` and read the drift.
2. Fix the rules, then run `convert`, bump Core's version, set `game_builds`, and
   build.
3. Repeat stages 3-7 quickly, then publish.

---

## Friends test fixes (2026-12-10)

- [ ] **Title:** after Neverknow's card the title reads **Sir Modded**, centered, at the logo's letter size and height, and fades out as before.
- [ ] **Turned decoration (tile palette):** hold a long decoration, press R: the white outline turns with it and the picture sits where it lands.
- [ ] **Sideways spring:** select a spring, "Sideways launch raises max speed" is on by default (as before).
  - Turn it off, turn the spring sideways and play: a fast launch that slows back to your normal speed in the air, within about a second.
  - Too fast or too slow? That's `LE_SPRING_DRAG` (2.5) in `tools/convert_rules.json`.
- [ ] **Presets:** place one; the preset stays in hand, so clicking again places another. Esc lets go.
- [ ] **Art Studio, new decoration:**
  - [ ] It starts at 2 x 2 blocks (32 x 32), with "Each yellow box is one block in the game..." under the tools.
  - [ ] **Expand** adds a block on every side; **Shrink** takes one away (greyed out at 2 x 2).
  - [ ] Draw at the edge, Shrink, Save: the saved decoration doesn't have those pixels.
  - [ ] Draw at the edge, Shrink, then Expand: what you drew there is back.
  - [ ] Undo undoes an Expand or Shrink.
- [ ] **Back with unsaved drawing:** asks Save / Don't save / Cancel. With nothing changed, Back just goes back.
- [ ] **Spelling:** "color" and "Recolor" everywhere in the Art Studio, and in Unlock Everything's description.
