# Agent test run, 2026-12-13

Run by an agent through `devplay.ps1` with the test save
`%APPDATA%\SirFallenModdedNext` (a copy of the Steam save), following
`C:\Coding\Sir Fallen\AGENTS.md`. Stopped early: see "Stopped" at the end.

## Passed

| Test plan step | Result |
|---|---|
| 1.1 Core only | Loader ok, report format 2, edition next, save in `SirFallenModdedNext`, Steam gate took over (18 write methods gated; `find_leaderboard`, `upload_leaderboard_score`, `upload_chained_score` handed to Core; `guarded` empty), 32 extensions, no drift, no warnings, no `TASManager`/`PracticeMode`/`SFUncappedFps`. "Sir Modded" title shows. Pause menu has Mods; the Mods page says achievements and uploads are off. Steam connected (when started through Explorer, see below); Steam writes blocked (`submit_gold_score`, `leave_lobby`). Leaderboard signs show Steam times. |
| 1.2a Two links on one script | `moving_platform.gd` and `moving_slope_platform.gd`: `core > unlock_everything`; two "both changes run" infos; no failures. |
| 1.2c Three links | `moving_platform.gd`: `core > unlock_everything > chain_test`; info "all changes run"; no failures. (The `[chain_test]` log line is not checked yet.) |
| 1.4 Uncapped FPS (report, menu) | `tick_owner` uncapped_fps, claim `player_tick`; Settings > Display has Frame Rate (60 default; 120/144/165/240/280/360/480/Monitor) and Show FPS; Show FPS shows "60 fps", then "240 fps" after picking 240; jumping works at 240. Feel checks not done. |
| 1.5 TAS | Registrations `input_provider`, `mode`, `pause_button`; T opens the picker; the friends-test movies are listed; "Starter" loads challenge 6 at frame 0 and plays to "Playback done. Frame 443"; played twice, it ends in exactly the same place (frame-exact). |
| 1.6 Paid-DLC guard (owning account) | With Unlock Everything on: no "locked again" warning on this account. (No account without the DLCs to test.) |
| 2.1 All mods together | Load order by id; registrations: level_editor pause_button; practice mode + respawn_handler; tas input_provider + mode + pause_button; uncapped_fps player_tick. Claims `player_tick`, `dev_console_key`; reserved keys as designed. No warnings. Pause menu: ... Customization, TAS, Level Editor, Mods, Quit Game. |
| Unlock Everything | Wells, Set Portal and all colours/stickers unlocked; listed on the Mods page. |

## Found

- **Steam from an agent's shell:** started by `Start-Process` from an agent's
  shell, the game logs "Error: Steam Not Running" and plays a blank profile
  (no saves). Started through Explorer it connects. `devplay.ps1` now starts
  it through Explorer.
- **Overlap on the pause menu:** with Practice/TAS on, two numbers (blue
  65.00, orange 128.00) are drawn top right over the pause menu's Gold
  counter.
- **Logs:** the game's log for a run only appears (as `godot<time>.log`) when
  the next run starts.
- The test profile shows 0 gold and the tutorial guide; the Steam profile
  itself may be like that (it has no "Steam Not Running"), not checked further.

## Stopped (agent's mistake)

While adding a test autoload for 1.3, the agent rewrote
`dist\devplay\override.cfg` with PowerShell `Set-Content`, which added a
byte-order mark. Godot then skipped the save-folder setting. The loader saw
the wrong folder and stopped the game before any game code ran ("The modded
save folder (SirFallenModdedNext) is not in use ... Stopping before the game
touches any save"). But Godot's own log had already started, in the real
folder:

- `%APPDATA%\SirFallen\logs\godot.log` overwritten (this run's log),
- `%APPDATA%\SirFallen\logs\godot2026-12-13T14.58.49.log` new (the old `godot.log`),
- `%APPDATA%\SirFallen\logs\godot2026-12-06T17.09.04.log` deleted (oldest log, rotation).

Everything else in `%APPDATA%\SirFallen` and `%APPDATA%\SirFallenModded`
(saves, backups) is byte-identical. devplay now refuses an `override.cfg`
with a byte-order mark, and `AGENTS.md` says never to edit it by hand.

## Second round (after Frogorian said to keep testing)

Launch files only from `sfmod devprep` (fixtures through a test mods folder,
`public\_agent_test\mods`, with `SF_MODS`); refusal cases changed only
`sf_launch.json`, with Python. "Saves untouched" passed after every launch
(519 files identical).

| Test plan step | Result |
|---|---|
| 1.2b/c chain_test in a level | PASS: the log has `[chain_test] moving_platform._ready ran on top of Core's` (challenge 44, with Unlock Everything also on). |
| 1.3 Two links on Stats | **FAIL (the known risk):** `chain_test_stats/ext/singletons/stats.gd:6: Identifier "dev_mode" not declared`, then "Failed to compile depended scripts" for `res://singletons/steam.gd`. The Steam gate loads `steam.gd` (which names `Stats`) before the chains, so Godot compiles the Stats top link while `Stats` is still the game's script. The loader stopped cleanly ("chain_test_stats: stats.gd (did not compile)"). Mods can't add links to Stats until the loader builds autoload chains for scripts `steam.gd` names before the gate. |
| 1.7 Wrong save folder in the launch file | PASS: `"user_dir": "SirFallen"` gives "The launch file asks for the save folder "SirFallen", which isn't a modded one. Stopping before the game touches any save." |
| 1.8 a Example Pack | Report PASS: `spring2.png` and `checkpoint_flag.png` applied, `in_place` empty. (Look not checked: the screen was in use.) |
| 1.8 b–f | Report PASS: every file applied. `in_place` lists `player-sheet.png` and `player.png` (pt_knight): already loaded before packs, changed in place. The plan expected at most the font there; check the knight looks swapped. |
| 1.8 g wrong size | PASS: "spring2.png is 32x32; the game's picture is 16x16. Applied anyway". |
| 1.8 h high/low | PASS both orders: the higher wins, the lower is skipped "a higher pack replaces it". |
| 1.8 i script in a pack | PASS: `sfmod build` refuses it; the loader refuses the zip ("a resource pack may only hold pictures, sounds and fonts (sfpacks/pt_bad_gd/player/player.gd)"). |
| 4.1 native library | PASS: "contains a native library or program (sfmods/native_test/x.dll)". |
| 4.2 sf_api 3 | PASS: "needs a newer Sir Fallen Core (SF API 3; this one has 2)". |
| 4.3 two claim player_tick | PASS: "Uncapped FPS and Chain Test both claim "player_tick"; only one can be on." |
| 4.4 replaces a protected function | PASS: "Chain Test replaces player.jump_check, which Sir Fallen Core protects (a fix everyone gets)." Wording: it ends "Turn one of them off", odd with one mod. |
| 4.5 broken packs.gd | PASS: "The resource pack loader (sfboot/packs.gd) is broken and can't be loaded." |
| 4.6 a file the game has | PASS: "has a file that the game or another mod already has (singletons/steam.gd.remap)". |
| Level Editor script | PASS (compiles): its autoload preloads `le_online.gd` with the new object-type check; no script errors in any log. The check refusing a level in the game is not tested yet. |
| Manager 0.4 | PASS: title "Sir Fallen Mod Manager (Next)", mod list from the local server, no key banner. |
| Manager: import the standalone editor | PASS: 107 files copied into the test save (6 levels, art, movies, settings); `SirFallenLevelEditor` unchanged. |
| Manager 3.6 profiles | PASS: New ("Speedrun"), mods on per profile, kept after a restart; `profiles.json` right. A save backup is made at each Launch. |
| Manager Launch | PASS: "Playing with mods" warning first; runtime in `SirFallenModsNext\runtime\25522898`; `sf_launch.json` format 2, edition next, user_dir `SirFallenModdedNext`, server `http://127.0.0.1:8790`; mods downloaded from the list (`source: index`); clean `override.cfg`; loader ok. |
| Manager 3.5 | PASS: `sf_launch.json` lists code mods, then the pack (`type: pack`). |

Not checked in round 2: the Last launch view (the manager window came to the
front after a restart, and background clicks pause then), share codes, file
pickers (local mods, Add mod from file), withdrawn mods, offline mode.

## Not done yet

Anything that needs the screen while you use the PC: the look of packs,
1.2 reset key, 1.4 feel checks, 1.5 recording and save states, Practice,
the Level Editor in the game (old levels, saving, online, the new download
check), the manager's Last launch view, share codes and file pickers.

## Third round: the Stats chain fixed (same day)

Two causes, found by running the game:
1. Compiling a lower link (Core's Stats link names `Stats`, `SFCore`,
   `RaceManager`) or loading `steam.gd` for the gate makes Godot compile the
   autoload's top link before the links under it are in.
   Fix in `loader/sfboot/boot.gd`: packs, then the autoloads' lower links,
   then the gate, then the rest; while lower links go in, the stacked
   autoload's ProjectSettings entry points at the link being installed.
   Checked: the old loader fails ("was compiled before the link under it"),
   the new loader without the redirect fails the same way, both together pass.
2. Godot's type checker reads `extends "<game script>"` as the game's script,
   so a link can't name members a lower link adds (`dev_mode` is Core's).
   The test fixture now reads it with `get("dev_mode")`; the rule is in
   DESIGN.md ("What a link can see") and MOD_RULES.md.

| Run | Result |
|---|---|
| 1.3 core + chain_test_stats | PASS: chain `core > chain_test_stats`, Stats autoload on the fixture's link, log "[chain_test_stats] on top of Core's Stats link (dev_mode = false)". |
| 1.3 + Practice | PASS: loads, Practice registers, no script errors (Practice uses `Stats.dev_mode`). Dev mode in play not checked. |
| Core only, all six mods, Unlock + Example Pack + pt_knight | PASS, no warnings. |
| pt_knight `in_place` | Now empty: packs run before the gate, so the knight's pictures are swapped before anything loads them (was the one item for Frogorian's eyes). |

"Saves untouched" passed after every launch.

## Fourth round: background checks (same day)

| Test plan step | Result |
|---|---|
| 2.3 TAS only | PASS: `reserved_actions` only `ghost_online`, `controller_ghost_online`; registrations `input_provider`, `mode`, `pause_button`; no claims. |
| 2.4 Practice only | PASS: registrations `mode`, `respawn_handler`; `claims.dev_console_key` practice; reserved `countdown`, `controller_countdown`. |
| 2.5 Unlock Everything log line | PASS by behaviour: the line prints only when something new is unlocked (`n > 0`). The test save was already fully unlocked by the first run (wells, Set Portal, every colour and sticker), so later runs print nothing, as written. |
| 2.2 friends-test (v1) mod | PASS: the friends-test Practice zip (v1 manifest) loads; the game starts; warning "practice is made for the old Core (sf_api 1): it registers nothing with the SF API". The same warning is in both `warnings` and `after_startup.warnings`, so a viewer that shows both shows it twice (minor). |
| 3.1 offline / busy, 3.2 withdrawn | Not seen on screen: a freshly started manager window takes the focus, and background clicks are then paused. The logic is covered by the manager's unit tests (`tests/index.test.ts`: "Offline: using the mod list from ...", "The server is busy. Try again later.", "... was withdrawn: ... It has been turned off."). |

"Saves untouched" passed after every launch.

## Fifth round: on screen (same day)

All mods plus Example Pack and pt_knight, local server running, Steam
connected. "Saves untouched" passed.

| Test plan step | Result |
|---|---|
| 1.8 a/b look | PASS: knight in pt_knight colours (pink plume, green helmet) in levels and while walking; Example Pack flag purple; spring teal and pink (editor palette, placed spring, downloaded level). |
| 2.1 H | PASS: one press hides the TAS label and Practice readouts, the next shows them. |
| 2.2 Mods pages | PASS: pause > Mods lists the mods on and the packs "(pack)", Core hidden; Up/Down move the highlight; Enter opens a mod's page with its keys (TAS: "the TAS still runs at 60 FPS" with Uncapped FPS); Esc returns with the entry highlighted, then to the pause menu with Mods highlighted. No Multiplayer button; no Online tab in Settings. |
| 2.4 Practice | PASS: ` shows [PRACTICE MODE] (no dev console); C places a checkpoint (panel shows its speed/fall caps); Ctrl respawns on it; Alt shows [TELEPORT MODE]; ` again turns it all off. |
| 2.3 TAS + Level Editor | PASS: T in the editor doesn't open the TAS picker (the editor uses T itself); the TAS label is hidden while the editor is open. |
| 2.6 Level Editor | PASS: opens from the pause menu; your levels list (ga, Test1, test2, Titan Tower: Upside Down); the upside-down tower plays; Edit, place a spring, Ctrl+S "Saved." with no warning; quick Play in the editor. |
| 2.6 Online | PASS against the local server: claim a username, Share online ("Shared. Everyone can see it in Online now."), Online lists it, download and play. |
| 2.6 Download check (new) | PASS: the stored level with `[node ... type="HTTPRequest" ...]` added: "Not downloaded: it has a kind of object levels can't have (HTTPRequest)." With `position = Vector2(0, 0) [sub_resource type="GDScript" id="x"]`: "Not downloaded: it has a resource line the check can't read." Restored: downloads and plays. |

Found:
- **Pause menu crowding:** with TAS and Level Editor on (and in a level, "Back to Editor" / "Back to Public levels"), "Quit Game" sits behind the Helpful Guide box.
- **TAS label and Practice readouts** draw over the pause menu's corners (TAS: OFF top left, the numbers over Gold).
- **"Different editor version"** shows for every friends-test level (made with 0.3.x; this is 1.0.0). Expected, but every shared level will show it after the release unless the version check treats 0.3.x levels as fine.
- **Renaming** needs the old name registered on that server ("pick a username first"): expected for a new server, but friends moving to a new server would hit it.
- **Agent environment:** the app keeps a private copy of new `%APPDATA%` folders, so the game's test save was a blank profile and imports had to be copied in by an Explorer-started script (now in AGENTS.md). Doesn't affect players.

Not done: TAS recording and save states, spring bounce and platform reset key, leaderboards on editor levels, the manager's Last launch view, share codes and file pickers, Art Studio, feel and sound.

## Sixth round: more on screen (same day)

Core, Level Editor, TAS, Uncapped FPS (240), Unlock Everything, Example
Pack; local server; Steam connected. "Saves untouched" passed.

| Test plan step | Result |
|---|---|
| 1.4 settings kept | PASS: Frame Rate 240 and Show FPS were still on after a restart. |
| Springs at 240 | PASS: landing on the (Example Pack) spring launches the knight high. |
| 1.5 new movie | PASS: New Movie "AgentRec", R records (K turns frame-step off), R stops at frame 249; Shift+O then O plays back to "Playback done. Frame 249" with the knight in the same spot. |
| 1.5 save states | PASS: Shift+1 "Saved S1 @ 249"; loading (1) works during playback/recording ("State 1 @ frame 249"); in Idle it is ignored by design. |
| 2.3 TAS + Uncapped FPS | PASS: with TAS on the fps counter hides; T off shows 240 fps again. |
| Editor level board (Part 5) | PASS: a new level saved and played at 240 fps: "You Have Finished The Challenge! 00:08:299"; the level's board shows "1. Frogorian 00:08:298". The Steam gate blocked its ghost upload (`upload_ghost(custom_agent_board_test_normal, ...)`). |
| Art Studio (Part 5) | PASS: a new decoration starts at 32x32 (2 x 2 blocks), Shrink off; Expand to 64x64 turns Shrink on; Back with a drawing asks Save / Cancel / Don't save; "Recolor a decoration..." spelling. |
| 3.5 Last launch | PASS: Settings > Last launch > Resource packs > example_pack: 2 files applied; click lists both files. |
| 3.6 share codes | PASS: Copy share code, Import a code (SFMP1:...) makes "Speedrun (2)" with the same mods, pinned to the sharer's versions. |
| 3.4 local mod from file | PASS: first time, the "haven't been reviewed" warning; the zip is added and on, red "Local – not reviewed" tag. Remove local copy asks, removes it, the zip stays. |
| 3.3 claims | PASS: Claim Test (claims player_tick) + Uncapped FPS: red "Claim Test and Uncapped FPS both need player_tick for themselves. Turn one of them off."; Launch refuses with the same message, no game starts. |

Found:
- **Finish time vs board:** 00:08:299 on the finish screen, 00:08:298 on the board (1 ms rounding).
- **TAS in editor levels:** T and the pause menu's TAS button do nothing in a downloaded/editor level (by design, the editor blocks TAS), but the TAS button is still shown and just closes the pause menu.
- **Save-state load inside a building:** after loading a state, the building's front wall stays drawn over the knight until he moves.
- **Launch with a clash:** the "Playing with mods" warning shows before the refusal.
- **Remove local copy:** the profile keeps the removed mod: red "claim_test isn't available." (uses the id, not the name).
- **Agent limits:** folder pickers (Add mod folder) can't be used by an agent (the computer-use safety check allows typing only in a "File name" box); left for Frogorian.

Still not done: Add mod folder (and a dev folder re-zipped on Play), the platform reset key, withdrawn mods and offline/busy notices on screen, feel, sound, controller, a DLC-less account.

## Seventh round: the fixes (same day)

Core, Level Editor, TAS, Practice; local server; Steam connected. "Saves
untouched" passed after every launch (519 files).

| Fix | Result |
|---|---|
| Pause menu crowding | PASS: in an editor level played from My levels (Back to Editor + TAS + Level Editor + Mods: 10 buttons) the buttons sit closer together and "Quit Game" is above the Helpful Guide box. With 9 buttons the spacing stays as before. |
| Overlays over the pause menu | PASS: "TAS: OFF" and Practice's blue/orange numbers show in the level and are gone while the pause menu is open. |
| TAS button on public levels | PASS: on test2 from Online the pause menu has "Back to Public levels" and no TAS button. |
| "Different editor version" | PASS: test2 (le_version 0.3.1, from the local server) plays with no warning. |
| Refusal wording | PASS: Chain Test replacing player.jump_check ends "Turn Chain Test off in the mod manager."; two mods claiming player_tick still end "Turn one of them off". |
| Launch with a clash | PASS (manager preview in a browser, in-memory sample data): Launch puts "Claim Test can't run together with Multiplayer." in the status line and no "Playing with mods" notice opens. |
| Remove local copy | PASS (same preview): removing the only copy of Claim Test takes it out of the profile; status "Removed the local copy. There's no other copy, so it's out of your profiles too."; no "isn't available" error. |

Logs: no script errors; the "Signal ... is already connected" lines are the
same as in earlier runs (the game's own).

Left as they are:
- **Finish time vs board (1 ms):** the game's own timer text and its whole-ms
  score round differently; the same happens on the game's boards.
- **Front wall after a save-state load:** the building's trigger only runs on the
  next physics step, which frame-step holds back.
- **v1 warning twice:** only in the raw report; the manager shows it once.
- **Renaming on a new server:** needs the old name there; a server-side change
  for later.

## Eighth round: after the 2026-12-15 restructure (agent, test folder)

Mod API, Level Editor, Practice, TAS, Uncapped FPS through devplay with the
agents' folder. "Saves untouched (SirFallen, SirFallenModded,
SirFallenModdedNext)" passed (636 files).

| Check | Result |
|---|---|
| Rename | PASS: report `mods` modapi, level_editor, practice, tas, uncapped_fps; registrations as before. |
| Agent launch stays off the real save | PASS: `user_dir` SirFallenModdedAgent, `game_save` "", `steam_progress` false. |
| Gate | PASS: took over the path; `gated_progress` setAchievement, steam_set_stat_int (logged only in an agent launch). |
| Mod API's SaveAndLoad link | PASS: chain `modapi` on save_and_load.gd, no extension failures; 30 game scripts extended; no script errors in godot.log. |

Not checkable by an agent (the real save): TEST_PLAN 2.5 and 3.6 backups /
restore are Frogorian's.

## Ninth round: the save wipe (2026-12-15, agent, test folder)

Frogorian's first real-save launch wiped the save (restored from the manager's
backup). Reproduced in the agents' folder with a copy of that save, holding
backtick (Practice) from startup through the splash: before the fix, gold 0
and the Tutorial Town guide after the opening. After the fix, same steps: gold
70, guide "All done"; Practice off and a restart then saved the full save
(51,684 bytes). Safety net: with a near-empty save loaded and the full save put
on disk behind the game's back, every save was refused (44, "0 finished levels
in memory, 837 in ..."), the file stayed unchanged, the on-screen notice and the
report warning showed. "Saves untouched (SirFallen, SirFallenModded,
SirFallenModdedNext)" passed throughout.
