#!/usr/bin/env python3
"""Test packs for Frogorian's resource pack test (TEST_PLAN_packs.md, SPEC 7.7).

Run in WSL from sf-sdk:
    python3 tests/fixtures/packs/make_test_packs.py [--out DIR]

Writes one pack folder per test into DIR (default sf-sdk/dist/test_packs/,
which git ignores). Some packs are recoloured copies of the game's own
pictures, read from the December decompile (SF_VANILLA): that makes the change
easy to see. They are for testing on this PC only. Never publish them.

    pt_knight      the knight (player.png, player-sheet.png) with colours rotated
    pt_tiles       the castle tiles (tilesets/sir_knight_tiles.png) with colours rotated
    pt_menu        the main menu background (backgrounds/menu_1.png) with colours rotated
    pt_sound       a beep for the jump sound, a 4-note loop for the main music
    pt_font        a Windows font (Comic Sans) for the main menu font, if this PC has it
    pt_wrong_size  a 32x32 spring (the game's is 16x16)
    pt_high        a green checkpoint flag      } turn both on: the higher one must win
    pt_low         a red checkpoint flag        }
    pt_bad_gd      a pack with a .gd file in it (folder and zip): must be refused
"""
import json
import math
import os
import shutil
import struct
import sys
import zipfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
SDK = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
WORKSPACE = os.path.dirname(SDK)
_DECOMP = os.path.join(os.path.dirname(WORKSPACE), "SIR FALLEN DECEMBER DECOMP")
VANILLA = os.environ.get("SF_VANILLA", _DECOMP)
WIN_FONT = "/mnt/c/Windows/Fonts/comic.ttf"


# --- PNG in and out (8-bit RGB/RGBA, the only kinds the game has) -------------

def read_png(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG: " + path)
    i, idat, w = 8, b"", 0
    while i < len(data):
        n = struct.unpack(">I", data[i:i + 4])[0]
        t = data[i + 4:i + 8]
        d = data[i + 8:i + 8 + n]
        if t == b"IHDR":
            w, h, depth, ctype, _c, _f, inter = struct.unpack(">IIBBBBB", d)
            if depth != 8 or ctype not in (2, 6) or inter:
                raise ValueError("only 8-bit RGB/RGBA, not interlaced: " + path)
        elif t == b"IDAT":
            idat += d
        i += 12 + n
    bpp = 4 if ctype == 6 else 3
    raw = zlib.decompress(idat)
    stride = w * bpp
    rows, prev, pos = [], bytearray(stride), 0
    for _ in range(h):
        ft = raw[pos]
        line = bytearray(raw[pos + 1:pos + 1 + stride])
        pos += 1 + stride
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if ft == 1:
                line[x] = (line[x] + a) & 255
            elif ft == 2:
                line[x] = (line[x] + b) & 255
            elif ft == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif ft == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append([tuple(line[x:x + bpp]) + ((255,) if bpp == 3 else ()) for x in range(0, stride, bpp)])
        prev = line
    return rows


def png_bytes(img):
    h, w = len(img), len(img[0])

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"".join(bytes(px) for px in row) for row in img)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def rotate_colours(img):
    """(r, g, b) -> (b, r, g): same shapes, clearly different colours."""
    return [[(b, r, g, a) for (r, g, b, a) in row] for row in img]


def solid_frames(w, h, frame, colour):
    img = []
    for y in range(h):
        row = []
        for x in range(w):
            fx = x % frame
            border = fx in (0, frame - 1) or y in (0, h - 1)
            row.append((0, 0, 0, 255) if border else colour)
        img.append(row)
    return img


# --- WAV (16-bit mono) ---------------------------------------------------------

def wav_bytes(samples, rate=44100):
    data = b"".join(struct.pack("<h", max(-32767, min(32767, int(s * 32767)))) for s in samples)
    fmt = struct.pack("<HHIIHH", 1, 1, rate, rate * 2, 2, 16)
    body = b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(data)) + data
    return b"RIFF" + struct.pack("<I", len(body)) + body


def tone(freq, secs, rate=44100, vol=0.4):
    n = int(secs * rate)
    fade = int(0.01 * rate)
    out = []
    for i in range(n):
        env = min(1.0, i / fade, (n - i) / fade)
        out.append(vol * env * math.sin(2 * math.pi * freq * i / rate))
    return out


# --- packs ------------------------------------------------------------------------

def manifest(mid, name, desc):
    return {"manifest": 2, "id": mid, "name": name, "version": "1.0.0", "type": "pack",
            "description": desc, "authors": ["test"], "licence": "CC0-1.0", "sf_api": 2,
            "game_builds": [], "conflicts": []}


def write_pack(out, mid, name, desc, files):
    folder = os.path.join(out, mid)
    if os.path.isdir(folder):
        shutil.rmtree(folder)
    for rel, data in files.items():
        p = os.path.join(folder, "pack", rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(manifest(mid, name, desc), f, indent=2)
        f.write("\n")
    print("  %-14s %s" % (mid, ", ".join(sorted(files))))
    return folder


def recoloured(rel):
    return png_bytes(rotate_colours(read_png(os.path.join(VANILLA, rel))))


def main(argv):
    out = os.path.join(SDK, "dist", "test_packs")
    if "--out" in argv:
        out = os.path.abspath(argv[argv.index("--out") + 1])
    if not os.path.isdir(VANILLA):
        sys.exit("no decompile at %s (set SF_VANILLA)" % VANILLA)
    os.makedirs(out, exist_ok=True)
    print("Test packs in %s:" % out)
    knight = ["assets/art/characters/player/player.png", "assets/art/characters/player/player-sheet.png"]
    write_pack(out, "pt_knight", "Test: knight", "Test pack: the knight with rotated colours.",
               {r: recoloured(r) for r in knight})
    write_pack(out, "pt_tiles", "Test: tiles", "Test pack: the castle tiles with rotated colours.",
               {"assets/art/tilesets/sir_knight_tiles.png": recoloured("assets/art/tilesets/sir_knight_tiles.png")})
    write_pack(out, "pt_menu", "Test: menu", "Test pack: the main menu background with rotated colours.",
               {"assets/art/backgrounds/menu_1.png": recoloured("assets/art/backgrounds/menu_1.png")})
    beep = tone(1760, 0.12)
    notes = []
    for f in (262, 330, 392, 523):          # C E G C, one second each: the loop point is easy to hear
        notes += tone(f, 1.0, vol=0.3)
    write_pack(out, "pt_sound", "Test: sounds", "Test pack: a beep for the jump, a 4-note loop for the main music.",
               {"assets/sfx/player_jump.wav": wav_bytes(beep), "assets/music/main_rhythm.wav": wav_bytes(notes)})
    if os.path.isfile(WIN_FONT):
        with open(WIN_FONT, "rb") as f:
            write_pack(out, "pt_font", "Test: font", "Test pack: Comic Sans for the main menu font (this PC only).",
                       {"assets/fonts/GOODDP__.TTF": f.read()})
    else:
        print("  pt_font        skipped: no %s (copy any .ttf to pt_font/pack/assets/fonts/GOODDP__.TTF)" % WIN_FONT)
    write_pack(out, "pt_wrong_size", "Test: wrong size", "Test pack: a 32x32 spring (the game's is 16x16).",
               {"assets/art/items/spring2.png": png_bytes(solid_frames(32, 32, 32, (255, 255, 0, 255)))})
    write_pack(out, "pt_high", "Test: high", "Test pack: a green checkpoint flag. Put it above Test: low.",
               {"assets/art/items/checkpoint_flag.png": png_bytes(solid_frames(240, 16, 16, (0, 220, 0, 255)))})
    write_pack(out, "pt_low", "Test: low", "Test pack: a red checkpoint flag. Put it below Test: high.",
               {"assets/art/items/checkpoint_flag.png": png_bytes(solid_frames(240, 16, 16, (230, 0, 0, 255)))})
    bad = write_pack(out, "pt_bad_gd", "Test: bad pack", "Test pack with a script in it. Must be refused.",
                     {"player/player.gd": b"extends Node\n# A pack may not carry code.\n",
                      "assets/art/items/spring2.png": png_bytes(solid_frames(16, 16, 16, (255, 0, 255, 255)))})
    zp = os.path.join(out, "pt_bad_gd-1.0.0.zip")
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        with open(os.path.join(bad, "manifest.json"), "rb") as f:
            z.writestr("sfmods/pt_bad_gd/manifest.json", f.read())
        for rel in ("player/player.gd", "assets/art/items/spring2.png"):
            with open(os.path.join(bad, "pack", rel), "rb") as f:
                z.writestr("sfpacks/pt_bad_gd/" + rel, f.read())
    print("  %-14s %s" % ("(zip)", zp))
    print("These hold recoloured game art: test on this PC only, never publish them.")


if __name__ == "__main__":
    main(sys.argv[1:])
