# Making a resource pack

A resource pack changes how Sir Fallen looks and sounds. It swaps the game's
pictures, sounds and fonts for yours, file by file. No code, no Godot needed.

## What a pack can hold

- Pictures: `.png`, `.jpg`, `.webp`
- Sounds and music: `.ogg`, `.wav`, `.mp3`
- Fonts: `.ttf`, `.otf`, `.woff`, `.woff2`

Nothing else. A pack with any other file (a script, a scene, a `.import`
file) is refused.

A pack only **replaces** files the game already has. It can't add new ones.

## 1. Get the template

Ask for the template pack (`sir_fallen_template_pack.zip`), or make it
yourself if you have the SDK:

```
python3 tools/sfmod.py pack-template
```

Unzip it. You get a folder like this:

```
my_pack/
  manifest.json              your pack's name and details
  pack/                      the game's files, in the game's folders
    assets/art/items/spring2.png
    assets/music/main_rhythm.wav
    ...
  TEMPLATE_FILES.txt         every file you can replace, with picture sizes
  HOW_TO_MAKE_A_PACK.txt     the short version of this page
```

## 2. Name your pack

1. Pick an id: small letters, numbers and `_`, like `crimson_knight`.
2. Rename the folder to that id.
3. Open `manifest.json` in a text editor and fill in:
   - `"id"`: the same id as the folder;
   - `"name"`: what people see, up to 40 characters;
   - `"description"`: one or two sentences;
   - `"authors"`: your name;
   - `"licence"`: how others may use your work. `CC-BY-4.0` (they must credit
     you) is a good default. `MIT` and `CC0-1.0` are fine too.

Optional: a `preview.png` next to `manifest.json` (at most 512x512), and add
`"pack": { "preview": "preview.png" }` to the manifest. The mod manager shows it.

## 3. Edit the files

- Open a picture in any paint program (Aseprite, Krita, GIMP, Photoshop...),
  draw, and save it **over the same file**.
- Keep the name, the folder and the file type. `spring2.png` must stay
  `pack/assets/art/items/spring2.png`. Capitals matter.
- Keep the size. `TEMPLATE_FILES.txt` lists every picture's size. Many are
  sprite sheets: several frames side by side. Keep each frame where it was.
  A picture of a different size still loads, but may look cut off or stretched.
- Sounds: keep the file type (`.wav` stays `.wav`). Music that loops in the
  game loops with your file too, from the end back to the start.
- Fonts: the game keeps its own font settings (pixel fonts stay sharp).

## 4. Delete what you didn't change

The template holds **every** game file. Delete all the ones you didn't edit.
Your pack should only hold your own work. (The game's own files must not be
shared.) Empty folders don't matter.

## 5. Try it

1. Open the Sir Fallen Mod Manager.
2. Go to **Mods**, press **Add mod folder** and pick your pack's folder.
3. Your pack shows under **Resource packs**. Turn it on and press **Launch**.

The manager reads the folder again every time you press Launch, so you can
keep editing, close the game, and Launch again.

If a picture doesn't show:
- Check the path and the capitals against `TEMPLATE_FILES.txt`.
- Wrong sizes show as warnings under **Last launch** in the manager's
  Settings page.
- The full list of what was **applied** and **skipped** (and why) is in
  `sf_report.json` in the manager's runtime folder. "not a game file" means
  the path or the capitals are wrong.

Several packs can be on at once. The one higher in the list wins when two
change the same file.

## 6. Share it

To get your pack into the manager's list for everyone:

1. Put the folder in a public git repository (GitHub is fine): `manifest.json`,
   `pack/`, `preview.png` if you have one, a `LICENSE` file, and a
   `CHANGELOG.md` with what's in this version.
2. Add `"source": "https://github.com/<you>/<id>"` to `manifest.json`.
3. Follow `SUBMITTING.md` in the mod list repository (the mod index (`sf-mod-manager/index`)).
   Someone checks it, then it goes in the list.

Only submit art you made yourself, or art whose licence lets you share it.
Never art from other games.

## For people with the SDK

`sfmod pack <id>` checks a pack in `mods/<id>` and builds its zip. It warns
about wrong sizes, wrong capitals, files the game doesn't have, and files that
are still the game's own. See `examples/example_pack` in sf-sdk for a tiny finished pack.
