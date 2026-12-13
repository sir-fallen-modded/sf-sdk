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

## Not done yet

1.2a/b in-level checks (reset key, `[chain_test]` log line), 1.3 Stats
chain, 1.4 feel checks, 1.5 recording/save states, 1.7 refusal with a wrong
`user_dir`, 1.8 resource packs, Part 2 detail (Practice, Level Editor),
Part 3 (manager), Part 4 (loader refusals).
