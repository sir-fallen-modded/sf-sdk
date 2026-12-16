# Test plan: Sir Fallen public version (merged, Wave 3, 2026-12-12)

**Since 2026-12-15 modded play uses your REAL save** (`%APPDATA%\SirFallen`):
progress, unlocks and achievements count, leaderboards stay off. Section 2.5
tests that. The manager backs the save up before every Launch.

**Everything here is UNTESTED in the game.** Agents never start the game or
Godot. Frogorian runs every step.

This is the one plan. It merges:
`sf-sdk/TEST_PLAN.md` (Wave 1, loader + Mod API), `sf-sdk/TEST_PLAN_packs.md`,
`sf-mod-manager/TEST_PLAN_manager.md` and `mods/<id>/TEST_PLAN_<id>.md` for
modapi (once core), tas, practice, uncapped_fps and level_editor. Those
files stay, with a line at the top pointing here. The friends-test stages that
used to be at the end of this file are in `..\sir-fallen-sdk\TEST_PLAN.md`
(and in this file's git history).

**Order:** setup first, then the riskiest things first. In Part 1, stop at the
first step that fails and send what it asks for. The rest of the plan builds
on it.

## What to send when a step fails

Unless a step says otherwise, send:
1. `sf_report.json` from `%LOCALAPPDATA%\SirFallenModsNext\runtime\<build>\`;
2. `%APPDATA%\SirFallenModdedNext\logs\godot.log`;
3. which mods and packs were on (or a screenshot of the Mods page);
4. what you saw, in a sentence or two (a screenshot or short video helps).

Step ids (like **1.2**) make it easy to say which step.

## Checked without the game (2026-12-12, WSL, from `sf-sdk`)

- `python3 -m unittest discover -s tests`: 92 tests OK.
- `sfmod check`: all 7 mods ok together; load order
  `core, level_editor, practice, tas, uncapped_fps, unlock_everything`.
- `sfmod build all`: all 7 build. The zips are byte for byte the same whether
  sfmod reads the decompile or `game_api.json` (what outside modders have).
- Final review (2026-12-12): `sfmod build all` twice gives the same zips;
  every link function that overrides a game function (78, all mods, Mod API's
  steam.gd link included) has the game's parameters, defaults and return type
  (a script against `game_api.json`); no mod but Mod API ships a file at a game
  path. Server tests 56 OK, index tests 74 OK (`-W error`).
- Not checked: any GDScript (loader, Mod API, mods) actually running, the
  manager's window, the game.

---

# Part 0. Setup

### 0.1 Safety first (UNTESTED)
- [ ] Back up `%APPDATA%\SirFallen` (your Steam save) somewhere. It costs
      nothing.
- [ ] Note the "Date modified" of `%APPDATA%\SirFallenModded` and
      `%LOCALAPPDATA%\SirFallenMods` (the friends-test manager's folders).
      Nothing in this plan may change them (checked in 1.7).
- [ ] Close the friends-test manager.

### 0.2 Build the mods and the local mod list (UNTESTED)
In WSL, from `public/sf-sdk`:
```bash
python3 tools/sfmod.py keygen        # only the first time: TEST keys in sf-sdk/keys
python3 tools/sfmod.py check
python3 tools/sfmod.py build all
python3 tools/sfmod.py pack examples/example_pack   # the Example Pack (for 1.8)
python3 tools/sfmod.py index         # signs dist/ into ../_local_publish/mods (test key)
python3 tools/sfmod.py publish       # copies the zips next to it (local, no network)
python3 tests/fixtures/packs/make_test_packs.py   # test packs into dist/test_packs/
```
- Pass: `check` says every mod `ok`; `index` prints `seq N` and the four mods;
  `publish` says "Published locally".
- Fails? Send the whole output.

### 0.3 Run the local server (a copy of the Pi's) (UNTESTED)
In WSL, from `public/sf-level-server`, in its own window (leave it running):
```bash
LEVELS_MODS=../_local_publish/mods LEVELS_MANAGER=../_local_publish/manager \
LEVELS_DATA=../_local_publish/server_data python3 server.py
```
- Pass: `http://127.0.0.1:8790/api/health` in a browser says `ok`.
- It never talks to the Pi. No game key is needed.
- Fails? Send the server window's output.

### 0.4 Build and start the Next manager (UNTESTED)
In PowerShell, from `public\sf-mod-manager`:
```powershell
npm install
npm run set-keys      # copies the TEST mod-list key (sf-sdk\keys\mods_public.pem)
npm run sync-sdk      # takes sf-sdk\loader\sfboot\*.gd and dist\modapi-1.0.0.zip
npm run tauri dev
```
Run `npm run sync-sdk` again after every `sfmod build modapi` or loader change.
- [ ] The window title says **Sir Fallen Mod Manager (Next)**.
- [ ] Settings > Your save shows `...\SirFallen`; Mods' files shows
      `...\SirFallenModdedNext`; Save backups says none yet.
- [ ] Mods lists Practice, Level Editor, TAS and Uncapped FPS from the local
      server. Mod API isn't listed (it's built in). No "no mod-index key"
      banner.
- Wrong title or folder? Stop. Send a screenshot; don't press Play.
- Empty list? Send the server window's output and a screenshot.

### 0.5 Test fixtures (UNTESTED)
These are only ever added with **Add mod folder**. Turn each on only when a
step names it.
- `sf-sdk\tests\fixtures\chain_test`: a second link on `moving_platform.gd`.
- `sf-sdk\tests\fixtures\chain_test_stats`: a second link on the `Stats`
  autoload.
- `sf-sdk\dist\test_packs\pt_*`: test resource packs (0.2 made them).
- The first time you add a folder, the manager warns that local mods aren't
  reviewed. Add it.

---

# Part 1. Highest risk first

### 1.1 First launch: Mod API only (UNTESTED)
Everything else needs this. All mods and packs off.
- [ ] Play. The Launch notice says progress and achievements count and
      leaderboards are off. The game reaches the title ("Sir Modded") with
      your own progress (gold, unlocks) and a level.
- [ ] Settings > Save backups lists one: "first backup, kept". Its folder
      (Open backups folder) has your account folder, `settings.cfg` and
      `backup.json`.
- [ ] Nothing new appeared in `%APPDATA%\SirFallenModded` (the friends-test
      folder; full check in 1.7).
- [ ] `sf_report.json`: `boot` "ok", `format` 2, `edition` "next",
      `user_dir` ends in `SirFallenModdedNext`, `game_save` "SirFallen",
      `steam_progress` true, `gate_took_over_path` true,
      `extension_failures` empty, `chains` has one link (`modapi`) on each
      script, no `overlaps.findings` of severity warn or error, no
      "depth hint" warning.
- [ ] `after_startup.global_steam_uses_gate` true; Steam connected.
- [ ] `planned_autoloads` has no `TASManager`, `PracticeMode` or
      `SFUncappedFps`; `godot.log` has no script errors naming them or
      `SFSubTickEngine`.
- [ ] Moving platforms, flying books and the once-a-second run save work at
      60 FPS.
- [ ] Finish a challenge level with a leaderboard: the board still shows Steam
      times, and your time does **not** go to Steam.
- [ ] **Steam gate split (Wave 3 review fix):** `sf_report.json`
      `gate_delegated_to_core` lists `find_leaderboard`,
      `upload_leaderboard_score` and `upload_chained_score`; `gated` still
      has `upload_ghost`, `host_lobby`, `join_lobby`; `gated_progress` has
      `setAchievement` and `steam_set_stat_int` (they go through when
      progress counts, 2.5); `guarded` is empty. (Before the fix the
      gate also sat on top of Mod API's uploads and `find_leaderboard`, so a
      level editor level's board never got times and waited on a refresh.)
      The challenge-level step above still sends nothing to Steam
      (`blocked_calls` shows `upload_leaderboard_score` blocked by Mod API).
- Game doesn't start, or a message box? Send the box's text plus the usual.

### 1.2 Two links on one game script (SPEC 15.1) (UNTESTED)
The whole design rests on this.

**chain_test** (Unlock Everything is gone, so this fixture is the second link).
- [ ] Add mod folder `chain_test`, turn it on, play a level with a moving platform.
- [ ] `godot.log` has `[chain_test] moving_platform._ready ran on top of Mod API's`.
- [ ] The reset key works at once; editor levels' moving platforms behave as before.
- [ ] Report: chain `modapi, chain_test`; info "Sir Fallen Mod API and Chain Test
      both change moving_platform._ready; both changes run."; a "no depth hint"
      warning (the manager zipped a folder) is fine.

- Fails with "was compiled before the link under it", or platforms act like
  the plain game? Chaining needs the fallback (DESIGN.md). Send the usual.

### 1.3 Two links on an autoload: Stats (SPEC 15.2) (UNTESTED)
- [ ] Add mod folder `chain_test_stats`, turn it on (chain_test off). Play.
- [ ] `godot.log` has `[chain_test_stats] on top of Mod API's Stats link (dev_mode = false)`.
- [ ] Report: `chains["res://singletons/stats.gd"]` is `core, chain_test_stats`;
      the `Stats` autoload in `autoloads` points at chain_test_stats's file.
- [ ] With Practice also on: practice's dev mode (`Stats.dev_mode`) still works.
- Fixed 2026-12-13 (agent run): the loader now installs the autoloads' lower
  links before the Steam gate and points stacked autoloads at the link being
  installed meanwhile. PASSED in the agent's run (chain `core, chain_test_stats`,
  the log line, Practice on too). If it fails for you: "...was compiled before
  the link under it" or "did not compile"; send the usual.

### 1.4 Uncapped FPS: the sub-tick engine through the tick hook (SPEC 15.4) (UNTESTED)
The engine moved from Mod API into the mod; the physics code is the same.
- [ ] Turn on Uncapped FPS only. Play. Report: `claims.player_tick` is
      `uncapped_fps`; `registrations.uncapped_fps` has `player_tick`;
      `after_startup.tick_owner` is `uncapped_fps`; no warning about
      "without claiming".
- [ ] Settings > Display has **Frame Rate** and **Show FPS** at the bottom.
      Keyboard and controller reach them; Back works.
- [ ] Frame Rate 60: exactly the shipped game.
- [ ] At **120**, **240** and **480**, compare with the friends-test Uncapped
      FPS (the `FRAME_RATE.md` checks):
  - [ ] full jump, short hop (quick tap), double jump next to a known edge;
  - [ ] coyote, slope jump, the fast down-slope jump, the 1-tick steep-slope jump;
  - [ ] bhop chain top speed; the spike-edge no-direction bhop; jump buffer
        with the double jump used;
  - [ ] wall slide, wall jump, detach (you stay on the wall);
  - [ ] moving platforms (ride, jump off with their speed), springs, stomps,
        ice, sand, spikes and orbs at the edge of their reach, death, respawn;
  - [ ] head bumps: you drop at once, no floating; head jump into foot jump.
  - [ ] wall jump height (fixed 2026-12-14; it was about 2 px too high): the
        6-block head jump, then hold toward the block and do a full wall jump.
        Your feet should reach the block's top corner for the foot jump, as at
        60, not pass above it. A spring bounce should also reach the same height
        as at 60.
  - [ ] jump timing as at 60 (2026-12-14): every jump press is read on the next
        60 Hz tick, so head jump into foot jump, bhops and slope jumps need the
        same timing as at 60. Settings > Display has no Jump Timing row.
- [ ] Show FPS on: "N fps" top right under the timer (at the top with the timer
      off); about the rate picked; H hides it.
- [ ] Held at 60: the opening cutscene at normal speed; Sir Downwell and the
      April Fools levels normal; flying books spin at normal speed.
- [ ] Change Frame Rate mid-level (240, 60, 480): no jump or teleport.
- [ ] Quit and Play again: both settings kept.
- [ ] Turn the mod off: the game runs at 60, `after_startup.tick_owner` empty.
- Feels different from the friends test? Say which check, at which rate, and
  send a short video if you can, plus the usual.

### 1.5 TAS: movies replay frame-exact (SPEC 15.5) (UNTESTED)
Movies live in `%APPDATA%\SirFallenModdedNext\tas`. First copy one movie
folder from `%APPDATA%\SirFallenModded\tas\` into it by hand (copying out of
the friends-test folder only reads it).
- [ ] Turn on TAS only. Play. Report: `registrations.tas` has
      `input_provider`, `mode`, `pause_button`; no warning about hooks the
      manifest doesn't list.
- [ ] Pause menu: "TAS" after Customization, then "Mods". It closes the pause
      menu and opens the movie picker. T opens the same picker.
- [ ] **Old movie:** pick it. The level restarts at frame 0. O plays it back
      exactly as in the friends test: same route, same finish frame and time.
- [ ] During playback, Esc and the reset keys do nothing. Moving platforms
      reset on the same frame as before when the movie presses the reset key.
- [ ] **New movie:** frame-step (K, period), record (R) a short run with
      jumps, a wall jump, a pause and a platform reset; R to stop. While
      recording, H does nothing (the HUD stays on).
- [ ] Shift+O, then O: playback matches the recording frame for frame.
- [ ] Save states: Shift+1, then 1.
- Doesn't match? Send the movie folder too, and the frame where it drifts.

### 1.6 Paid-DLC guard (SPEC 15.7) (UNTESTED)
On an account that owns the DLCs and, if you can, one that doesn't.
- [ ] With the DLCs: the Phoenix DLC door opens as normal, Phoenix content is
      there, the gold armour (Supporter DLC) is there. No "locked again"
      warning.
- [ ] Without them: the DLC door stays shut, Phoenix stays locked and the
      gold armour is locked (the guard runs on every scene change; with the
      real save, nothing a mod does can unlock them for good).
- Question for Frogorian: should the gold armour stay in the guard?
  (`GUARD_GOLD_ARMOUR` in `mods/modapi/res/sfmods/modapi/mod_api.gd`.)
- Fails? Say which account, which DLCs it owns, and send the usual.

### 1.7 The save folder comes from the launch file (SPEC 15.8) (UNTESTED)
- [ ] After the steps above: the game's save went into `%APPDATA%\SirFallen`
      (your real save) and the mods' files (logs, `sf_hud.cfg`) into
      `%APPDATA%\SirFallenModdedNext`. The "Date modified" of
      `%APPDATA%\SirFallenModded` and `%LOCALAPPDATA%\SirFallenMods` are as
      you noted in 0.1.
- [ ] `runtime\<build>\sf_launch.json` has `format: 2`, `edition: "next"`,
      `user_dir: "SirFallenModdedNext"`, `game_save: "SirFallen"`,
      `steam_progress: true`, `server: "http://127.0.0.1:8790"`, and each
      mod's `type` and `source`.
- [ ] Edit that `sf_launch.json`: `"game_save": "Other"`. Start
      `runtime\<build>\sir_fallen.exe` by hand: the loader stops with a
      message that only SirFallen is allowed.
- [ ] Edit that `sf_launch.json`: `"user_dir": "SirFallen"`. Start
      `runtime\<build>\sir_fallen.exe` by hand (not with Play). The loader stops
      at once with a message about the save folder. Nothing in any save folder
      changed. (Play again from the manager afterwards: it rewrites the file.)
- Anything wrote to the wrong folder? Stop playing modded. Send the folder
  names and times plus the usual.

### 1.8 Resource packs (SPEC 15.3, 7.7) (UNTESTED)
Packs are applied **before** the loader chains the extensions (changed in
Wave 3). The report's `packs` part has `applied`, `in_place` (files the game
had already loaded and that were changed in place), `skipped` (and why),
`warnings` and `node_swap`. Turn on only the packs a row names.

| # | Turn on | Do | Pass if |
|---|---|---|---|
| a | Example Pack (Add mod folder `sf-sdk\examples\example_pack`) | A level with a spring and a checkpoint. | Spring teal and pink, flag purple and waving. `applied` lists `spring2.png` and `checkpoint_flag.png`; `in_place` does **not** list `spring2.png`. |
| b | `pt_knight` | Any level, then the armour menu. | The knight has swapped colours in both. |
| c | `pt_tiles` | A castle level. | Castle tiles have swapped colours. |
| d | `pt_menu` | Main menu. | Background has swapped colours. |
| e | `pt_sound` | Jump; stay on the main menu 10 s. | Jump is a short beep. Menu music is four rising notes (C E G C) and **loops back** without stopping. |
| f | `pt_font` | Main menu. | Menu text in Comic Sans. (No `pt_font`? Copy any `.ttf` to `pt_font\pack\assets\fonts\GOODDP__.TTF`.) |
| g | `pt_wrong_size` | A level with a spring. | Runs; spring is a big yellow square; `warnings` says `spring2.png is 32x32; the game's picture is 16x16`. |
| h | `pt_high` and `pt_low`, `pt_high` above | A level with a checkpoint, then swap their order. | Green flag, then red after the swap. `skipped` shows the lower pack's flag: `a higher pack replaces it`. |
| i | `pt_bad_gd` (folder, then `pt_bad_gd-1.0.0.zip` with Add mod from file) | Add it / Play. | Refused, naming `player/player.gd` (manager or loader). The game never starts with it. |
| j | none | Turn every pack off, Play. | Looks and sounds like the normal game. |

- [ ] `in_place` lists at most the font `Outfit-Bold.ttf` (utils.gd loads it
      before the loader runs). If a pack replaces that font, its text changes.
- **Is the fallback needed?** Only if a row fails **and** `applied` lists the
  file with no warning. Then close the manager, in PowerShell run
  `$env:SF_PACK_NODE_SWAP = "1"` and start the manager from that window
  (`npm run tauri dev`). Play the row again: the report shows
  `"node_swap": true`. Right now? Tell an agent to make it the default.
  Still wrong? Neither works; send the usual.
- Game won't start with a pack on? Look at the end of `godot.log` for a
  `packs.gd` error and send those lines. More detail on the untried Godot
  APIs: `sf-sdk\TEST_PLAN_packs.md`.

---

# Part 2. The mods in detail

### 2.1 All of Frogorian's mods together (SPEC 15.6) (UNTESTED)
- [ ] All four code mods on. Report `mods` order:
      `modapi, level_editor, practice, tas, uncapped_fps`
      (by id now; the old `order` numbers are gone).
- [ ] Pause menu: Customization, TAS, Level Editor, Mods.
- [ ] A normal session: title, a few levels, pause menu, settings.
- [ ] Report `warnings`: none about hooks a manifest doesn't list.
- [ ] One press of H hides every mod's HUD; the next shows it again. The
      choice survives a restart.

### 2.2 Mod API (UNTESTED)
- [ ] **Bhop Fix is built in:** a very quick jump tap always gives a short hop,
      also on the frame of landing. A held jump is full height. Walls and
      slopes feel as before. There is no Bhop Fix mod.
- [ ] **Mods pages:** Pause > Mods lists the mods that are on (Mod API hidden).
      Up/Down (keyboard and controller) move through the list and Back, never
      onto a pause button behind the page. Each mod's page lists its real
      keys. Esc and Back return, with the entry highlighted.
- [ ] No Multiplayer button in the pause menu; no Online tab in Settings.
- [ ] **Jumpable cannonball:** in a level editor level, a cannon set to
      jumpable fires blue balls you can bounce on (`le_ball_top.gd` is in Mod API now).
- [ ] **A friends-test (v1) mod:** add an old v1 mod zip as a local mod. The
      game still starts; `warnings` says it "is made for the old Core (before Mod API)
      (sf_api 1)" and it registers nothing. (Optional.)

### 2.3 TAS (UNTESTED)
- [ ] Finish a level with the TAS on: no leaderboard submit.
- [ ] O does nothing as the game's ghost key. With TAS only, `reserved_actions`
      lists only `ghost_online` and `controller_ghost_online`.
- [ ] Ctrl+R does nothing while the TAS is on. With the picker open, H does nothing.
- [ ] TAS + Uncapped FPS at 240: TAS on drops to 60 FPS / 60 ticks (record,
      frame-step, fast-forward as before); T off goes back to 240. TAS's Mods
      page says it stays at 60.
- [ ] TAS + Practice: turning the TAS on turns practice and teleport mode off.
- [ ] TAS + Level Editor: opening the editor turns the TAS off; T does
      nothing in the editor and its quick Play; back in the game T works.

### 2.4 Practice (UNTESTED)
- [ ] Practice only. Report: `registrations.practice` has `mode` and
      `respawn_handler`; `claims.dev_console_key` is `practice`;
      `reserved_actions` has `countdown` and `controller_countdown`.
- [ ] ` turns practice mode on (panel top right); the game's dev console
      doesn't open. The blue and orange speed readouts show; H hides them.
- [ ] C places a checkpoint; dying respawns on it with its max speed, max fall
      speed and double jump. Ctrl respawns at once. M removes it. V and the
      scroll wheel change the caps by 0.5.
- [ ] Alt: teleport mode ([TELEPORT MODE]); Left/Right go through checkpoints.
- [ ] Finish with practice or teleport on: no leaderboard submit. Ctrl+R does
      nothing while practice is on. Practice off: the game's checkpoint again.
- [ ] Practice + Level Editor: in the editor the wheel zooms, ` is quick Play,
      Alt does nothing, no yellow flag; quick Play respawns at the level's
      spawn. Leave the editor: practice is still on.
- [ ] Practice + Uncapped FPS, Show FPS on: timer, then the two readouts, then
      "N fps", no gaps or overlaps.

### 2.5 Your real save (new 2026-12-15) (UNTESTED)
- [ ] **Progress counts:** with only Uncapped FPS on, finish a challenge you
      haven't finished (or beat a time). Quit, start the game from Steam
      without mods: it shows as finished / the new time.
- [ ] **Achievements count:** if you have one left that's quick to get (or a
      jump / slope / spike count close to the next step), earn it modded: it
      shows in Steam. `blocked_calls` doesn't list `setAchievement`.
- [ ] **Leaderboards stay off:** the finished challenge's time is not on the
      Steam board; `blocked_calls` lists the upload.
- [ ] **Assisted runs don't count:** turn Practice on (backtick) in a
      challenge, finish it, go back to the hub. Start the game without mods:
      that challenge is unchanged. Same with a TAS movie playing a level to
      the end. An achievement earned during such a run doesn't reach Steam
      (`blocked_calls` lists `setAchievement`).
- [ ] **Level Editor levels don't count:** play and finish an editor level
      (your own and a downloaded one). Without mods, the game is unchanged and
      nothing named `custom_...` is in the save (the level count and
      percentages in the menus are as before).
- [ ] **...but their leaderboards still work:** your own level's time is on
      its board (kept on this PC); the downloaded level's time is on its board
      on the level server (another PC or the server's page shows it). A run
      with practice or TAS on still isn't sent to the server.
- [ ] **Practice during the splash (the 2026-12-15 wipe):** hold backtick
      while the game starts, through the splash. After the opening, the pause
      menu shows your gold and the guide "All done"; switch Practice off,
      restart the level: your save is still your save (Settings > Save backups
      lets you check sizes).
- [ ] **Settings:** change a setting (volume) modded; it's the same without
      mods (one `settings.cfg`, the real one).
- [ ] **Steam Cloud:** after a modded session, look at
      store.steampowered.com/account/remotestorage: `game_save_data.dat` has
      a new date (it may only update at your next normal launch; note which).

### 2.6 Level Editor (UNTESTED)
For the online steps the local server from 0.3 must be running.
- [ ] Level Editor only. Report: `registrations.level_editor` has
      `pause_button`; no ModAPI warnings.
- [ ] Pause menu: "Level Editor" after Customization (after "TAS" if on), then
      "Mods". It opens the level select. No "Update" button. Its Mods page
      lists the editor's keys.
- [ ] **Old levels:** copy a friends-test level into
      `%APPDATA%\SirFallenModdedNext\le_levels\` by hand. It opens, plays and
      edits the same (springs, gravity and darkness zones, custom art). A level
      with an upside-down tower and one made with the old challenge path load.
- [ ] **Saving:** edit, Ctrl+S: no "did not load back" / "saved N parts"
      warning. Reopen from the level select: the change is there; play it: there
      too. Save, change, save again, play: the second change is there.
- [ ] **Presets:** save one and pick it at once: it's the new one. Save over it
      with the same name, pick it: the newer one. Placing one keeps it in hand;
      Esc lets go.
- [ ] **Hidden walls:** paint (N), Shift+N hides them (see-through, outlined)
      on old (TileMap) and new (TileMapLayer) levels; Shift+N shows them.
      Played: walk through, fade, as before.
- [ ] **Art in levels:** a level using an older art piece is listed in the Art
      Studio; "update" swaps it to the newest. Someone else's art shows
      "Art by ..." on the card.
- [ ] **Online:** Browse lists the local server's levels; upload, download,
      like, comment, delete work; a shared level's board shows times. A run
      with TAS or practice used is not sent ("not sending" in the log).
- [ ] Server stopped: Browse says it can't reach the server; the rest works.
- [ ] **Download check:** in `_local_publish\server_data`, edit an uploaded
      level's `.tscn` so one line reads
      `position = Vector2(0, 0) [sub_resource type="GDScript" id="x"]`.
      Download it: refused ("a resource line the check can't read").
- [ ] **Object types (2026-12-13):** do the same with a line
      `[node name="x" type="HTTPRequest" parent="."]` added to an uploaded
      level: download refused ("a kind of object levels can't have
      (HTTPRequest)"). Uploading that file from the editor is refused by
      the server too. Every one of your own levels still opens, saves,
      uploads and downloads (all 24 on this PC pass both checks in Python).
- [ ] **Boards (needs the Steam gate fix in 1.1):** play your own level to the
      finish: its board (local) shows the time at once, without a 6 s wait.
      Finish a downloaded level: the time reaches the local server's board.
      Nothing in `blocked_calls` for either.
- [ ] **Old level, moved game file (uid rule, Wave 3 review):** a downloaded
      level made before the game moved `levels/challenges/challenge.gd`
      downloads and plays (it used to be refused with "its uid points to
      another file"). More in `mods/level_editor/TEST_PLAN_level_editor.md` L6b.

---

# Part 3. The manager (UNTESTED unless marked)

### 3.1 Mod list v2 (SPEC 9)
- [ ] Stop the server, restart the manager: "Offline: using the mod list from
      <date>"; mods still launch from downloaded zips.
- [ ] No manager-update check at all in the next edition.
- [ ] Serve an older index (an earlier `index-v2.json` with a lower `seq`):
      refused ("older than the list you have"); the newer one stays.
- [ ] Server answers 429 or 503: "The server is busy. Try again later."
- [ ] An entry with two `urls`, the first wrong: the download falls through to
      the next, then `/api/mods/blob/<sha>`.
- [ ] A large mod (tens of MB) downloads without the manager's memory jumping.
- Fails? Send a screenshot and the server window's output.

### 3.2 Withdrawn mods (SPEC 9.4)
- [ ] Add a mod to `revoked` (by id, `versions: "*"`), rebuild the index,
      Refresh: a red notice "<Name> <version> was withdrawn: <reason>. It has
      been turned off." It's off in every profile; its zip is gone.
- [ ] Restart: the notice doesn't come back. Add mod from file with that zip:
      refused.
- [ ] A profile that had `bhop_fix`: dropped, with "Bhop Fix is now part of
      Sir Fallen Mod API." once.

### 3.3 Overlaps and claims (SPEC 5, 6)
- [ ] Two test mods that both claim `player_tick`: the Mods page shows the
      error; Play refuses.
- [ ] A mod that `replaces` a function another `overrides`: yellow
      **Overlaps** tag; the fold-out says "X replaces f.g, so Y's change to it
      doesn't run."
- [ ] After a launch: Settings > Troubleshooting > Last launch lists the
      loader's warnings.

### 3.4 Local mods (SPEC 8)
- [ ] Add mod from file the first time: the "haven't been reviewed" warning,
      once. A good zip: added, on, red **Local – not reviewed** tag.
- [ ] A zip with a `.dll`, a `../` name, or `sfmods/modapi/`: refused with the reason.
- [ ] Add mod folder on `public\mods\<some mod>`: the path is shown. Change a
      file, Play: the change is in the game (re-zipped into `SirFallenModsNext\dev\`).
- [ ] A folder with a junction inside `res\`: refused ("link or junction").
- [ ] A local copy of a listed mod: the row gets a **Copy: reviewed/local**
      switch; Play uses the chosen one (`sf_launch.json` `source`).
- [ ] **Remove local copy**: gone; the folder itself is untouched.

### 3.5 Resource packs in the manager (SPEC 7.5)
- [ ] Packs are listed under **Resource packs**. The last one turned on is on
      top; ▲/▼ reorder.
- [ ] `sf_launch.json` lists code mods first, then packs in the shown order
      (`"type": "pack"`).
- [ ] **Last launch, per pack (manager 6.5, Wave 3b; needs the game):** after
      a launch with two packs, close the game and open Settings >
      Troubleshooting > **Last launch**. Under **Resource packs** each pack
      shows "N files applied, M skipped". Click a pack: every file is listed.
      Skipped files say why in plain words (a misspelled file, e.g.
      `Knight.png` for `knight.png`, says the game has no file there; the
      lower pack's copy of a shared file says a higher pack replaces it). Pack
      warnings (wrong picture size) show in amber under the packs. A dev pack
      folder with a `Thumbs.db` or `desktop.ini` in it still launches.

### 3.6 Profiles
- [ ] New / Rename / Delete on the profile bar; switching keeps each
      profile's mods and packs. Copy share code, then Import: it comes back.
- [ ] Settings > Save backups: each Launch adds one ("before Launch"); the
      first stays marked "first backup, kept".
- [ ] Restore an older backup (game closed): your save goes back to it, and a
      "before a restore" backup of what you had appears at the top. Restore
      that one: you're back where you were.
- [ ] With the game running, Restore says to close Sir Fallen first.
- [ ] Optional, on a copy of the save only: a much smaller
      `game_save_data.dat` makes Launch warn "much smaller than at your last
      Launch" with Launch anyway / restore.

---

# Part 4. Loader refusals (UNTESTED; each should stop with a clear message before anything loads)

- [ ] **Native code in a zip (SPEC 15.11):** copy `chain_test` somewhere, add
      an empty `res\sfmods\chain_test\x.dll`, Add mod folder, Play: stopped
      with "contains a native library or program (...x.dll)" (by the manager
      or the loader).
- [ ] `"sf_api": 3` in a test mod's manifest: "needs a newer Sir Fallen Mod API".
- [ ] Two mods with `"claims": ["player_tick"]`: "both claim".
- [ ] `"replaces": ["jump_check"]` on `res://player/player.gd`: "Sir Fallen
      Mod API protects".
- [ ] **Broken packs.gd (Wave 3):** with a pack on, Play once, then quit. Add
      a line `this is not gdscript` at the top of
      `runtime\<build>\sfboot\packs.gd` and start `runtime\<build>\sir_fallen.exe`
      by hand. The loader stops with "The resource pack loader
      (sfboot/packs.gd) is broken and can't be loaded" (no crash, no half-loaded
      game). Play from the manager afterwards rewrites the file.
- [ ] **A file the game has (Wave 3 review):** copy `chain_test` somewhere,
      add `res\singletons\steam.gd.remap` (any text), Add mod folder, Play:
      stopped with "has a file that the game or another mod already has
      (singletons/steam.gd.remap)". Frogorian's own mods, all on: no such stop.
(The manager should block the first four before Play; these check the loader
too.)

---

# Part 5. Friends-test features still work (UNTESTED)

Quick checks of what the fork added, now in Mod API and the Level Editor.
- [ ] Title: after Neverknow's card it reads **Sir Modded**, centred, then
      fades as before.
- [ ] Turned decoration: hold a long decoration, R: the outline turns with it.
- [ ] Sideways spring: "Sideways launch raises max speed" on by default; off
      and sideways: a fast launch that slows back within about a second.
- [ ] Art Studio: a new decoration starts at 2 x 2 blocks; Expand/Shrink;
      shrunk pixels don't save; Expand brings them back; Undo undoes them;
      Back with unsaved drawing asks Save / Don't save / Cancel; "color" and
      "Recolor" spelling.
- [ ] Moving springs, turned blocks, darkness, grass: spot-check.
- [ ] A finished editor level at 240 FPS (Uncapped FPS) goes on its board
      (sub-tick runs are not assisted).
