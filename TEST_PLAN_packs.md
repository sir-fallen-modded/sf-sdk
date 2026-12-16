> **Merged into [sf-sdk/TEST_PLAN.md](TEST_PLAN.md) (Wave 3, 2026-12-12). Follow that one; this file is kept for reference.**

# Test plan: resource packs (area E) -- UNTESTED

Nobody has run any of this in the game. `packs.gd` was written against the
Godot 4 docs only. These steps are SPEC 7.7, plus a few checks for the parts
we're least sure of.

## Before you start

1. Use the **next edition** manager (`SirFallenModsNext`, local server). Never
   the friends-test one.
2. The manager must carry the new loader: `src/assets/sfboot/packs.gd` is
   there (area E ran `npm run sync-sdk`). Start it with `npm run tauri dev`, or
   build it.
3. Make the test packs (WSL, from `sf-sdk`):

   ```
   python3 tools/sfmod.py pack example_pack
   python3 tests/fixtures/packs/make_test_packs.py
   ```

   The second one writes pack folders to `sf-sdk\dist\test_packs\`. Some are
   the game's own pictures with the colours swapped round, so you can see the
   change at a glance. Keep them on this PC.
4. Add a pack: **Add mod folder**, pick the pack's folder (for example
   `sf-sdk\dist\test_packs\pt_knight`). Packs show in their own list. Turn
   on only the packs a step names.

## Where to look

After each Play, open `sf_report.json` next to the runtime exe
(`%LOCALAPPDATA%\SirFallenModsNext\runtime\<build>\sf_report.json`). Its
`"packs"` part says:

- `applied`: files that took the game's place;
- `in_place`: files the game had **already loaded** before packs ran, which
  were changed in place (see step 9);
- `skipped`: files left out, and why;
- `warnings`: wrong sizes and anything odd;
- `node_swap`: whether the fallback was on.

If the game doesn't start at all with a pack on, look at the end of
`%APPDATA%\SirFallenModdedNext\logs\godot.log` for an error in `packs.gd`
(a typo or an API name Godot 4.7 doesn't know). Send the lines to an agent.

## Steps

| # | Turn on | Do | Pass if |
|---|---|---|---|
| 0 | Example Pack (`mods\example_pack`) | Start a level with a spring and a checkpoint. | The spring is teal and pink, the flag purple and waving. Report: `applied` lists `spring2.png` and `checkpoint_flag.png`. |
| 1 | `pt_knight` | Start any level. | The knight has swapped colours, in the level and in the armour menu. |
| 2 | `pt_tiles` | Start a castle level. | The castle tiles have swapped colours. |
| 3 | `pt_menu` | Go to the main menu. | The menu background has swapped colours. |
| 4 | `pt_sound` | Jump. Then stay on the main menu for 10 seconds. | The jump is a short beep. The menu music is four notes going up (C E G C), and it **loops back to the first note** without stopping. |
| 5 | `pt_font` | Main menu. | The menu text is in Comic Sans. (No `pt_font` folder? Copy any `.ttf` to `pt_font\pack\assets\fonts\GOODDP__.TTF`.) |
| 6 | `pt_wrong_size` | Start a level with a spring. | The game runs. The spring is a big yellow square. Report `warnings` says `spring2.png is 32x32; the game's picture is 16x16`. |
| 7 | `pt_high` and `pt_low`, `pt_high` **above** | Level with a checkpoint. Then swap their order and play again. | First the flag is green, after the swap red. Report `skipped` shows the lower pack's flag with `a higher pack replaces it`. |
| 8 | `pt_bad_gd` (folder, then `pt_bad_gd-1.0.0.zip` with Add mod from file) | Try to add it / Play. | Refused with a message that names `player/player.gd` (by the manager, or by the loader: "a resource pack may only hold pictures, sounds and fonts"). The game never starts with it. |
| 9 | Example Pack | Look at the spring again (step 0). | See "Already loaded" below. |
| 10 | none | Turn every pack off and Play. | Everything looks and sounds like the normal game again. |

## Already loaded (step 9)

Mod API extends `items/spring.gd`, and that script preloads `spring2.png`. Since
Wave 3 the loader applies packs **before** it chains Mod API's extensions, so the
spring picture is already the pack's when the chain compiles `spring.gd`. The
report lists `spring2.png` under `applied` only, not under `in_place`.

- Spring right, not in `in_place`: as planned.
- Spring still the game's own: the cache swap didn't reach scripts' preloads.
  Send `sf_report.json`.
- `in_place` should only list files the game loaded before the loader ran:
  the font `Outfit-Bold.ttf` (preloaded by `utils.gd`). If a pack replaces it,
  check text in that font changed (`FontFile.data` set in place).

## Is the fallback needed?

The main approach puts each new file in Godot's resource cache under the
game's path. It works only if scenes load their pictures through that cache.

You need the fallback if a step fails **and** the report lists the file under
`applied` with no warning about it. Then:

1. Close the manager. In PowerShell:
   ```
   $env:SF_PACK_NODE_SWAP = "1"
   ```
   and start the manager from that same window (`npm run tauri dev`, or the
   built exe). The game inherits the variable.
2. Play the failing step again. The report shows `"node_swap": true`.
3. Now right? The fallback is needed: tell an agent to make it the default
   (or move it into Mod API, SPEC 7.3). Still wrong? Neither works: the last
   fallback is an `sfmod pack --import` run that you do with a Godot editor
   (SPEC 7.3). Not built.

The fallback swaps pictures on sprites, texture rects, buttons, animated
sprites (frames), tile maps (same-size pictures only) and the stream on audio
players. It doesn't reach fonts or pictures inside themes.

## Godot APIs nobody has run in the Steam build (4.7)

From the Godot 4 docs; any of them could behave differently:

- `Resource.take_over_path` (the old cached resource keeps working for whoever
  holds it; new loads get the pack's one).
- Godot's cache keeps only a weak pointer: `packs.gd` keeps every replacement
  alive (meta `sf_packs` on SFBoot). If pictures come back as the game's own
  after a few scene changes, this is why.
- `ResourceLoader.exists` / `has_cached` / `load` on imported game paths.
- `ZIPReader` to list a pack's zip; `DirAccess` only if the zip path is unknown.
- `FileAccess.get_file_as_bytes` on a raw file inside a mounted zip.
- `Image.load_png_from_buffer` / `load_jpg_from_buffer` / `load_webp_from_buffer`,
  `ImageTexture.create_from_image`.
- `AudioStreamWAV.load_from_buffer` (Godot 4.4+), `AudioStreamOggVorbis.load_from_buffer`,
  `AudioStreamMP3.data`. WAV loop points are worked out again for the new
  length (step 4).
- `FontFile.data` (WOFF/WOFF2 untested; TTF/OTF more likely fine), copying the
  game font's settings (antialiasing etc.).
- `RenderingServer.texture_replace` + `texture_2d_create` (step 9).
- Fallback: `SceneTree.node_added`, connected when SFBoot enters the tree.
