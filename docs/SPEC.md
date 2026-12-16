# Sir Fallen mods: formats and the SF API

What a mod is made of, how mods change the game's scripts together, and the
functions Sir Fallen Mod API gives them. Section numbers are stable; other docs
refer to them ("SPEC 3.5").

How the pieces work and why: [DESIGN.md](../DESIGN.md). The rules every listed
mod follows: [MOD_RULES.md](https://github.com/sir-fallen-modded/sf-mod-manager/blob/main/index/MOD_RULES.md).

---

## 1. Manifest

A mod's `manifest.json` sits at the root of its repo; in the zip it is at
`sfmods/<id>/manifest.json`.

### 1.1 Fields

| Field | Type | Req. | Meaning / rules |
|---|---|---|---|
| `manifest` | int | yes | `2`. A manifest without it is an older one (1.3). |
| `id` | string | yes | `^[a-z][a-z0-9_]{1,40}$`. Same as the repo folder. Unique forever, also after a mod is removed. `modapi` and `core` are taken. |
| `name` | string | yes | 1–40 characters. Shown in the manager. |
| `version` | string | yes | `MAJOR.MINOR.PATCH`. |
| `type` | `"code"` \| `"pack"` | no | Default `"code"`. Packs: section 7. |
| `description` | string | yes | 1–300 characters, one paragraph. |
| `authors` | string[] | yes | At least one. Display names or GitHub logins. |
| `licence` | string | yes* | SPDX id (`MIT`, `CC-BY-4.0`, ...). *Required to be listed; local mods may leave it out. `license` is accepted too; if both are there, `licence` wins. |
| `source` | string | yes* | `https://` URL of the mod's git repo. *Required to be listed. |
| `sf_api` | int | yes | The SF API level the mod is written for: `2`. A mod needing more than Mod API provides is refused. |
| `game_builds` | string[] | no | Steam build ids the mod was made for. `[]` or absent = any. |
| `requires` | {id: range} | no | Hard dependencies, which load first. Ranges: `*`, `1.2.3`, `>=1.0.0`, `<2.0.0`, `^1.2.0`, `~1.2.0`; a space means "and". Code mods should require `"modapi": ">=1.0.0"`. |
| `conflicts` | string[] | no | Ids that can't run together with this mod. |
| `load_after` | string[] | no | Soft order: load after these **if they are on**. |
| `load_before` | string[] | no | Soft order: load before these if they are on. Must not contain `modapi`. |
| `order` | number | no | Legacy. Only a tiebreak in section 6; `sfmod check` warns about it. |
| `autoloads` | [{`name`, `path`}] | no | Code only. `name` must not be a game autoload, `SFBoot`, `ModAPI` or another mod's autoload. `path` must be inside the mod. |
| `extensions` | [Extension] | no | Code only. Sections 1.2 and 2. |
| `hooks` | string[] | no | SF API registrations the mod makes (names in 3.9). Shown to reviewers; the loader warns when a mod registers one it didn't list. |
| `claims` | string[] | no | Things only one mod may own (3.8). Two mods claiming the same name can't run together. |
| `reserved_actions` | string[] | no | Game input actions whose keys this mod frees for its own hotkeys (3.8). |
| `marks_runs_assisted` | bool | no | Shown in the manager. What counts is `ModAPI.register_mode` (3.5). |
| `flags` | {name: bool} | no | Closed set: only `hud_toggle` (the H key hides the mods' on-screen readouts). Anything else is ignored and listed in the launch report. |
| `help` | object | no | `{about: string \| string[], keys: [{title?, rows: [[key, text]]}]}`: the mod's page in the pause menu's Mods pages. |
| `config` | object | no | The manager's per-mod settings. |
| `pack` | object | no | Packs only: `{preview?: "preview.png"}` (at `sfmods/<id>/preview.png`, PNG, at most 512×512). |
| `built` | string | — | Written by `sfmod build` (the commit date, so builds are reproducible). Never written by hand. |
| `hidden`, `required`, `protected` | — | — | Mod API only. |

Unknown fields are ignored by the readers; `sfmod check` warns about them.

A **pack** must not have `autoloads`, `extensions`, `hooks`, `claims`,
`reserved_actions`, `flags`, `config`, `marks_runs_assisted`, `load_after`,
`load_before`, or `requires` other than `modapi`. `sfmod check`, the mod list's
checks and the manager refuse a pack that has them.

### 1.2 Extension entry

| Field | Type | Req. | Meaning |
|---|---|---|---|
| `target` | string | yes | The game script, e.g. `res://items/spring.gd`. Not a `class_name` script (2.5), not `res://singletons/steam.gd`, not another mod's file. |
| `script` | string | yes | The link, inside this mod. Use `res://sfmods/<id>/ext/<target path without res://>`. Its first line that isn't a comment must be exactly `extends "<target>"`. |
| `autoload` | string | when the target is a game autoload | The autoload's name (`Utils`, `Stats`, `Comms`, `DevConsole`, `SaveAndLoad`, ...). Section 2.4. |
| `overrides` | string[] | yes (may be `[]`) | Functions this link defines that exist further down the chain and that call `super`. |
| `replaces` | string[] | no | Functions this link defines that exist further down and deliberately don't call `super`. |
| `vanilla_methods` | string[] | — | Filled in by `sfmod build` (used to notice when a game update changed a script). Don't write it. |

### 1.3 Older manifests

A manifest without `"manifest": 2` (made for the old Core, before Mod API) is
read like this: no `type` means `"code"`; `sf_api` is `1`, and the manager warns
"made for the old Core (before Mod API); may not work"; `order` is a tiebreak;
`flags.tas_keys` becomes the TAS's reserved actions and `flags.practice_keys`
the `dev_console_key` claim; `flags.hud_toggle` is kept, other flags are
ignored. Such a mod may not extend game scripts. A `requires`, `load_after` or
`load_before` naming `core` means `modapi`. Only manifest 2 mods are listed.

### 1.4 Example: a code mod

```json
{
  "manifest": 2,
  "id": "tas",
  "name": "TAS",
  "version": "1.0.0",
  "type": "code",
  "description": "Tool-assisted speedruns: record frame-by-frame movies and play them back.",
  "authors": ["Frogorian"],
  "licence": "MIT",
  "source": "https://github.com/sir-fallen-modded/sir-fallen-tas",
  "sf_api": 2,
  "game_builds": ["25522898"],
  "requires": { "modapi": ">=1.0.0" },
  "autoloads": [
    { "name": "TASManager", "path": "res://addons/tas/src/tas_manager.gd" }
  ],
  "hooks": ["input_provider", "mode", "pause_button"],
  "reserved_actions": ["ghost_online", "controller_ghost_online"],
  "flags": { "hud_toggle": true },
  "marks_runs_assisted": true,
  "help": {
    "about": ["Tool-assisted speedruns."],
    "keys": [{ "title": "Keys", "rows": [["T", "Open the TAS menu."]] }]
  }
}
```

A mod that changes a game script (section 2):

```json
"extensions": [
  { "target": "res://items/moving_platform.gd",
    "script": "res://sfmods/my_mod/ext/items/moving_platform.gd",
    "overrides": ["_ready"], "replaces": [] }
]
```

```gdscript
extends "res://items/moving_platform.gd"
# My Mod: the platform reset key works from the start.
func _ready():
	super()
	reset_unlocked = true
```

### 1.5 Example: a resource pack

```json
{
  "manifest": 2,
  "id": "crimson_knight",
  "name": "Crimson Knight",
  "version": "1.0.0",
  "type": "pack",
  "description": "A red knight and red springs.",
  "authors": ["someone"],
  "licence": "CC-BY-4.0",
  "source": "https://github.com/someone/crimson_knight",
  "sf_api": 2,
  "pack": { "preview": "preview.png" }
}
```

A finished example: [examples/example_pack](../examples/example_pack/README.md).

### 1.6 Repo and zip layout

| | Repo | Zip |
|---|---|---|
| Code mod | `manifest.json`, `res/<path>` (any files), `CHANGELOG.md`, `LICENSE`, `README.md`, optional `scan_allow.json` | `sfmods/<id>/manifest.json` (+ `built`, `vanilla_methods`), every `res/<path>` at `<path>` |
| Pack | `manifest.json`, `pack/<game path>`, optional `preview.png`, `CHANGELOG.md`, `LICENSE`, `README.md` | `sfmods/<id>/manifest.json`, `sfmods/<id>/preview.png`, every `pack/<game path>` at `sfpacks/<id>/<game path>` |

- Keep a code mod's files under `res://sfmods/<id>/`. Files elsewhere are
  allowed, but never a file the game has, and never one another mod ships.
  `.godot/imported/` may ship (imported assets); other `.godot/` files may not.
- Zip entries: forward slashes, no `..`, no leading `/`, no drive letters, no
  symlinks, no zip64. `sfmod build` makes the zip for you.

---

## 2. How mods change game scripts

### 2.1 Chains

A mod never edits a game file. A **link** is a normal `.gd` file whose first
line is `extends "<target>"`; it overrides only the functions it changes.

At launch the loader compiles the links one by one, in load order. After a link
compiles, it **takes over the target's path** (`take_over_path`). The next
link's `extends "<target>"` then resolves to the previous link instead of the
game's script. Everything in the game that uses the target (scenes, levels,
other scripts) gets the top of the chain. Nothing is changed on disk.

The chain, bottom to top: the game's script, Mod API's link (Mod API always
loads first), then each mod's link in load order. The top link runs first; its
`super()` calls go down through every link to the game's code.

### 2.2 What the loader checks

Before compiling anything, the loader refuses the launch (with a message box)
when:

- a target has a `class_name` (2.5), or is `steam.gd` (2.6), or isn't a game
  script;
- two mods `replace` the same function, or a mod replaces a protected function
  (section 4);
- two mods claim the same thing (3.8) or add the same autoload name.

Then, link by link: the link must compile on top of the link below it; a
function it overrides that isn't in `overrides` or `replaces` is reported
(`undeclared_override`). Parent scripts are linked before their children (a
script whose parent is another game script sees the parent's links). The
launch report (`sf_report.json`, also shown in the manager) lists each chain.

### 2.3 Rules for link authors

- **Call `super()`.** Every function a link defines that exists further down
  the chain must call `super(...)`, unless it is listed in `replaces`. Never in
  `_init`, `_static_init` or `_notification` (Godot calls those on every level
  itself).
- Godot 4 doesn't call the parent's `_ready`, `_process`, `_physics_process`,
  `_input` and so on for you: `super()` is how the game's (and Mod API's) code
  still runs.
- In a function with `await`, call `await super(...)`.
- Keep the exact signature of the function below you. Where Mod API changed a
  signature, match Mod API's, not the game's.
- **Prefix what you add.** Every member a link adds (var, const, signal, enum,
  inner class, new function) starts with `<id>_` or `_<id>_`, so two links on one
  target never clash.
- No `class_name` in mods. No `static func` overrides (they aren't reached
  through the class).
- Never `load()` or `preload()` a link's own path; the loader does that.
- **What a link can see:** the type checker sees the game's script as a link's
  base, not the links under it. Members another link adds must be used by name:
  `get("x")`, `call("f")`, or through the SF API.

### 2.4 Autoloads (Utils, Stats, Comms, DevConsole, SaveAndLoad, ...)

A link on a game autoload works the same way, with one difference: the **top**
link keeps its own path, and the game's autoload is pointed at it. So scripts
that name the autoload (`Stats.something`) get the whole chain. A mod's link on
an autoload needs `"autoload": "<Name>"` in its extension entry.

### 2.5 `class_name` scripts: hooks only

Scripts with a `class_name` (for example `levels/level_base.gd`,
`levels/level.gd`, `singletons/steam.gd`, `items/interactable.gd`,
`characters/enemy/enemy.gd`) can't be extended by mods: taking over such a path
breaks every script compiled later that inherits from it. Mod API carries its
own copies of the two level scripts and calls the SF API from them (the events
in 3.2). A mod that needs a hook there asks for it with a pull request to Mod
API. A script that inherits from a `class_name` script but has none itself may
be extended.

### 2.6 Steam

Only Mod API extends `steam.gd`. The loader's Steam gate sits on top of it (see
DESIGN.md). Mods reach leaderboards through `ModAPI.register_board_provider`
(3.6) and never call Steam's write functions themselves.

---

## 3. The SF API

Mod API's autoload `ModAPI` is the API. `ModAPI.API` is `2`, matching the
manifest's `sf_api`.

**How a mod registers:** from its own autoload's `_ready()` (mods' autoloads
come after the game's, so `ModAPI` and the game's autoloads exist). Functions
that register take the mod's id first, so the launch report can say who
registered what. Providers are asked in priority order, highest first, ties by
load order. Signals fire in load order.

### 3.1 Mods and settings

| Function | Returns | Notes |
|---|---|---|
| `has_mod(id)` | bool | the mod is on |
| `active_mods()` | Array[Dictionary] | manifests in load order: code mods, then packs |
| `mod_config(id)` | Dictionary | the mod's settings from the manager |
| `server_url()` | String | the level server the manager uses; `""` = offline |
| `flag(name)` | bool | only `hud_toggle` can be true |
| `claim_owner(name)` | String | the mod that claimed it, or `""` |
| `reserved_actions()` | Array[String] | every active mod's `reserved_actions` together |

### 3.2 Events (signals on ModAPI)

| Signal | When |
|---|---|
| `scene_changed(scene: Node)` | the current scene changed |
| `save_ready()` | once, when the game has loaded the save |
| `level_loaded(level: Node)` | a level is ready |
| `player_respawned(level: Node, player: Node)` | after the player was placed |
| `before_player_tick(player: Node, delta: float)` | every player physics tick, before the game's |
| `after_player_tick(player: Node, delta: float)` | every player physics tick, after |
| `pause_menu_opened(menu: Node)` | the pause menu opened |
| `hud_visibility_changed(hidden: bool)` | the H key (or a mode) hid or showed the mods' readouts |
| `exclusive_changed(owner: String)` | a full-screen mod UI opened or closed (`""` = none) |
| `stop_modes_requested()` | `stop_modes()` was called |

### 3.3 Player input (the TAS)

`register_input_provider(mod_id, provider, priority := 0)`

| Provider method | Returns |
|---|---|
| `input_active()` | bool: this provider drives the player now |
| `input_locks_keyboard()` | bool: real keys must not pause or reset |
| `action_down(action: String)` | bool, or `null` to let the next one answer |
| `action_just_pressed(action)` | bool or `null` |
| `action_just_released(action)` | bool or `null` |
| `axis(neg: String, pos: String)` | float or `null` |
| `suppress_visual_tweens()` | bool (optional) |

Actions: `left right down jump pause action reset_level reset_platforms`.

Helpers anyone may call: `input_active()`, `keyboard_locked()`,
`action_down(a)`, `action_just_pressed(a)`, `action_just_released(a)`,
`axis(n, p)`, `suppress_visual_tweens()`, `run_save_allowed()`. With no active
provider they read the real input, as the game does.

### 3.4 The player's physics tick (Uncapped FPS)

`set_player_tick_owner(mod_id, owner) -> bool`. Needs `"claims":
["player_tick"]`; returns false if the mod didn't claim it.

| Owner method | Returns | Called |
|---|---|---|
| `tick_active(player)` | bool | every tick, before the game's movement |
| `player_tick(player, delta)` | void | instead of the game's movement, while active |
| `player_tick_leave(player)` | void | once when it stops being active |
| `start_timer(player, t: Timer)` | bool | when the player starts a timer; false = start it normally |
| `bonus_left(player, t: Timer)` | float or null | while active |
| `action_just_pressed(player, action)` / `action_just_released(...)` | bool or null | while active, after input providers |
| `tick_mult()` | int | ticks per game tick (1 without an owner) |
| `render_save_threshold()` | int | frames between run saves (60 without an owner) |

### 3.5 Modes and assisted runs (TAS, practice, teleport)

`register_mode(mod_id, obj, opts := {})`, with `opts` `assisted` (default true)
and `owns_keyboard` (default true).

| Mode method | Req. | Meaning |
|---|---|---|
| `mode_active()` | yes | the mode is on |
| `stop_mode()` | no | turn it off (called by `stop_modes()`) |
| `hud_forced_on()` | no | the mods' readouts must show (e.g. while recording) |
| `hud_key_blocked()` | no | the H key does nothing now |

- `run_assisted()`: an assisted mode (or the game's dev mode) was on at any
  point in this level.
- `progress_counts()`: false in an assisted run and in Level Editor levels.
  Then nothing is saved, achievements and stats don't reach Steam, and when the
  level is left the progress is read back from the save file.
- `modes_own_keyboard()`: a mode owns the keyboard (the game's shortcuts stand
  down). `stop_modes()`: turn every mode off.

### 3.6 Leaderboards, settings rows, pause menu, HUD, full-screen UIs

| Function | Notes |
|---|---|
| `register_board_provider(p)` | Boards for a mod's own levels. `p.claims(board) -> bool`; `p.request_board(board)`, `p.download(board)`, `p.upload(board, ms)`. Results go back through the game's own leaderboard signals. |
| `claim_local_boards(prefixes)` | Boards whose names start with these prefixes are kept on this PC (never created on Steam). |
| `register_name(id, name)`, `persona_name(id)`, `my_steam_id()` | names for rows a provider returns |
| `add_settings(page_id, obj, specs)` | Rows on the game's settings pages (`"display"`, `"gameplay"`): `[{"type": "option", "label": ..., "key": ..., "items": [...]}, {"type": "toggle", ...}]`. The rows read and write `obj.<key>` and call `obj.settings_changed()`; the mod saves its own settings. |
| `add_pause_button(mod_id, label, callable, order := 0, shown := Callable())` | A button in the pause menu after Customization, sorted by `order`, then load order. A callable that takes one argument gets the pause menu (close it with `change_pause()`). `shown` (optional, returns bool) is asked each time the menu opens; false hides the button. |
| `register_respawn_handler(mod_id, obj, priority := 0)` | `obj.place_on_respawn(level, player, camera) -> bool`; the first true wins; none = the game's spawn point. |
| `hud_hidden` (var) | the mods' readouts are hidden (H) |
| `pause_menu_open` (var) | true while the pause menu is open; readouts in the screen corners should hide |
| `begin_exclusive(mod_id)`, `end_exclusive(mod_id)`, `exclusive_owner()` | a full-screen mod UI is open (the Level Editor): modes stand down their hotkeys |

Each mod's `help` (1.1) is shown in the pause menu's **Mods** pages.

### 3.7 Paid DLC

Mods must not unlock paid DLC. On every scene change, and right before
`level_loaded`, Mod API sets the Phoenix DLC, its door and the gold armour back
to what Steam says the account owns. Mods can't extend `steam.gd`, so they
can't change that answer. The mod list's scanner also flags these save keys.

### 3.8 Claims and reserved actions

- `claims`: `player_tick` (3.4) and `dev_console_key` (the backtick key; the
  game's own console only gets it when no mod claimed it). Two active mods
  claiming one name can't run together.
- `reserved_actions`: the keys of these game input actions are freed for the
  mod's own hotkeys. Two mods may reserve the same action.

### 3.9 Hook names for the manifest's `hooks`

`input_provider`, `player_tick`, `mode`, `respawn_handler`, `board_provider`,
`local_boards`, `settings_rows`, `pause_button`, `exclusive`, and any signal
name from 3.2 the mod connects to.

---

## 4. Protected functions

Mod API's manifest lists functions (`"<target>:<method>"`) that no mod may
replace, because every player must get Mod API's version of them. A mod may
still override them with `super()`.

---

## 5. Overlap report

The manager (before launch), the loader (at launch) and `sfmod check` (offline)
report the same thing: which mods change which game functions, and whether that
can go wrong.

| Finding | Severity | When |
|---|---|---|
| `shared` | info | two or more links override one function and all call `super` (all changes run) |
| `replace_hides` | warn | a link replaces a function that a link **below** it changes (that change doesn't run) |
| `replace_under` | info | a link replaces; links above it override with `super` (all run) |
| `replace_twice` | error | two mods replace one function |
| `replace_protected` | error | a mod replaces a protected function (section 4) |
| `claim_twice` | error | two mods claim one name |
| `reserved_shared` | info | two mods reserve one action |
| `class_name_target` | error | a mod extends a `class_name` script |
| `steam_target` | error | a mod other than Mod API extends `steam.gd` |
| `undeclared_override` | warn | a function overrides but isn't in `overrides` or `replaces` |
| `no_super` | warn | a function in `overrides` has no `super` call |
| `autoload_twice` | error | two mods add the same autoload name |

Errors stop the launch (the manager won't start it; the loader stops the game;
`sfmod check` fails). In the manager, a mod with a warning shows an "Overlaps"
badge.

---

## 6. Load order

### 6.1 How it's decided

Only code mods (packs have their own order, 7.5). Edges "x loads before y":

- `modapi` before every other mod;
- each mod in `requires` before the mod;
- each mod in `load_after` (if it's on) before the mod;
- the mod before each mod in `load_before` (if it's on). `load_before` with
  `modapi` is an error.

Among the mods that can go next, the smallest key goes first: (Mod API first,
then the legacy `order` number, then the id). A circle is an error naming it:
"Mods must load in a circle: a -> b -> a. Remove one of their load_after /
load_before / requires."

Load order is also the order of chain links (2.1) and of the mods' autoloads.
A mod whose `_ready` depends on another mod must say `load_after` (or
`requires`).

### 6.2 Test vectors

The manager (TypeScript) and `sfmod` (Python) must both give these:

| # | Mods (fields not shown are empty) | Result |
|---|---|---|
| 1 | modapi; a `order:1`; b `order:2` | modapi, a, b |
| 2 | modapi; b; a | modapi, a, b |
| 3 | modapi; a `order:1 load_after:[b]`; b `order:2` | modapi, b, a |
| 4 | modapi; a `order:1 requires:{c}`; c `order:5`; d `order:2` | modapi, d, c, a |
| 5 | modapi; a `load_before:[b]`; b `load_before:[a]` | error, circle `a -> b -> a` |
| 6 | modapi; a `load_after:[x]` (x not on) | modapi, a |
| 7 | modapi; tas `order:4`; practice `order:2`; uncapped_fps `order:1.5`; unlock_everything `order:1`; level_editor `order:3` | modapi, unlock_everything, uncapped_fps, practice, level_editor, tas |
| 8 | modapi; a `load_before:[modapi]` | error |
| 9 | modapi; a `load_after:[c]`; b `load_after:[a]`; c `load_after:[b]`; d | error, circle `a -> b -> c -> a` |
| 10 | modapi; z `order:1`; y; x `load_before:[z]` | modapi, x, z, y |

---

## 7. Resource packs

### 7.1 What a pack is

No code. A pack replaces game pictures, sounds and fonts, file by file, at the
game's own paths. It never adds files: a file whose game path doesn't exist is
skipped.

### 7.2 Allowed files

| Where in the zip | Allowed |
|---|---|
| `sfmods/<id>/` | `manifest.json`, `preview.png`, `LICENSE`, `LICENSE.txt`, `README.md`, `CREDITS.txt` |
| `sfpacks/<id>/` | images `.png .jpg .jpeg .webp`; audio `.ogg .wav .mp3`; fonts `.ttf .otf .woff .woff2` |

Anything else is refused (the whole pack, not just the file).

### 7.3 How packs are applied

At launch, before any game scene loads, the loader reads each pack file and
puts the result in Godot's resource cache under the game's path, so every later
`load()`, scene and tileset gets the pack's version. A picture with a different
size than the original is used anyway, with a warning in the launch report.
Sounds keep the original's loop settings.

### 7.5 Order

The manager lists packs in their own section; the top of the list wins when two
packs replace the same file. Packs need no load order and can be on together
with any mods.

### 7.6 Tools

- `sfmod pack <id or folder>`: checks a pack and builds its zip.
- `sfmod pack-template`: a template pack with the game's replaceable files.
- How to make one: [MAKING_A_PACK.md](MAKING_A_PACK.md).

### 7.7 What to check in the game

A replaced picture shows (a sprite, a tileset, a menu picture); a replaced
sound and music track play and loop right; a replaced font shows; a
wrong-size picture gives a warning but works; with two packs replacing one
file, the higher one wins.
