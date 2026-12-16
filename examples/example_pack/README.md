# Example Pack

A tiny resource pack for Sir Fallen. It shows how packs work, and it is a
quick way to check that packs load.

A pack for the [Sir Fallen Mod Manager](../../sf-mod-manager/README.md).
Repo: `https://github.com/<org>/example_pack` (TODO: org name).

## What it changes

- The spring (`assets/art/items/spring2.png`): teal and pink.
- The checkpoint flag (`assets/art/items/checkpoint_flag.png`): a purple flag
  that waves (15 frames).

Both pictures are drawn from scratch by `art/make_art.py`. No game art is in
this repo.

## How it is made

```
mods/example_pack/
  manifest.json        "type": "pack"
  pack/                files at the game's own paths
    assets/art/items/spring2.png
    assets/art/items/checkpoint_flag.png
  preview.png          shown in the mod manager (at most 512x512)
  art/make_art.py      draws the three pictures (stdlib Python)
  CHANGELOG.md, LICENSE
```

Remake the pictures: `python3 art/make_art.py` (from this folder).
Build the zip: `.\sfmod.ps1 pack example_pack` in `sf-sdk`.

Make your own pack: [sf-sdk/docs/MAKING_A_PACK.md](../../sf-sdk/docs/MAKING_A_PACK.md).

## Licence

MIT. See [LICENSE](LICENSE).
