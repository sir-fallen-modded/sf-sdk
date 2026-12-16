#!/usr/bin/env python3
"""Draws the Example Pack's pictures from scratch (no game art is used).

    python3 art/make_art.py        (from the example_pack folder)

Writes:
  pack/assets/art/items/spring2.png         16x16  a teal and pink spring
  pack/assets/art/items/checkpoint_flag.png 240x16 15 frames: a lowered flag,
                                                   then a waving purple flag
  preview.png                               256x256 both, big

The sizes match the game's pictures, so they drop in without stretching.
Same script, same bytes: the PNGs are written without timestamps.
"""
import math
import os
import struct
import zlib

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

T = (0, 0, 0, 0)
OUTLINE = (34, 22, 48, 255)
TEAL = (38, 196, 180, 255)
TEAL_DARK = (20, 122, 120, 255)
PINK = (255, 92, 168, 255)
PINK_LIGHT = (255, 170, 210, 255)
POLE = (210, 210, 222, 255)
POLE_DARK = (120, 120, 140, 255)
FLAG = (150, 70, 230, 255)
FLAG_LIGHT = (200, 140, 255, 255)
STAR = (255, 236, 120, 255)
BG = (28, 24, 40, 255)


def canvas(w, h, fill=T):
    return [[fill for _ in range(w)] for _ in range(h)]


def rect(img, x0, y0, x1, y1, c):
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if 0 <= y < len(img) and 0 <= x < len(img[0]):
                img[y][x] = c


def save_png(img, path):
    h, w = len(img), len(img[0])

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"".join(bytes(px) for px in row) for row in img)
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def spring():
    """16x16: a base, a zigzag coil and a pad on top (the pad at rows 6-7,
    where the game's spring is pressed)."""
    img = canvas(16, 16)
    rect(img, 2, 14, 13, 15, OUTLINE)            # base
    rect(img, 3, 14, 12, 14, TEAL_DARK)
    for i, y in enumerate(range(8, 14)):          # coil
        x0 = 4 if i % 2 == 0 else 6
        rect(img, x0, y, x0 + 5, y, PINK if i % 2 == 0 else PINK_LIGHT)
        img[y][x0 - 1] = OUTLINE
        img[y][x0 + 6] = OUTLINE
    rect(img, 1, 5, 14, 7, OUTLINE)              # pad
    rect(img, 2, 6, 13, 6, TEAL)
    rect(img, 3, 5, 12, 5, TEAL)
    return img


def flag_frame(i):
    """16x16 frame i of 15. Frame 0: the flag hangs low on the pole.
    Frames 1-14: raised and waving."""
    img = canvas(16, 16)
    rect(img, 3, 1, 4, 15, POLE)                 # pole
    rect(img, 4, 1, 4, 15, POLE_DARK)
    rect(img, 1, 15, 6, 15, OUTLINE)             # foot
    rect(img, 3, 0, 4, 0, STAR)                  # knob
    if i == 0:
        rect(img, 5, 9, 7, 14, FLAG)
        rect(img, 5, 9, 5, 14, FLAG_LIGHT)
        return img
    for col in range(9):                         # waving flag, 9 wide, 6 tall
        x = 5 + col
        off = int(round(math.sin((col / 3.0) + i * 0.9) * (col / 8.0) * 1.5))
        top = 2 + off
        rect(img, x, top, x, top + 5, FLAG if col % 3 else FLAG_LIGHT)
        img[top][x] = OUTLINE if col == 8 else img[top][x]
    sx = 8
    soff = int(round(math.sin((3 / 3.0) + i * 0.9) * (3 / 8.0) * 1.5))
    img[4 + soff][sx] = STAR
    return img


def checkpoint_sheet():
    sheet = canvas(240, 16)
    for i in range(15):
        f = flag_frame(i)
        for y in range(16):
            for x in range(16):
                sheet[y][i * 16 + x] = f[y][x]
    return sheet


def preview(spring_img, flag_img):
    img = canvas(256, 256, BG)

    def blit(src, ox, oy, scale):
        for y, row in enumerate(src):
            for x, c in enumerate(row):
                if c[3]:
                    rect(img, ox + x * scale, oy + y * scale, ox + x * scale + scale - 1, oy + y * scale + scale - 1, c)
    blit(spring_img, 16, 96, 7)
    blit(flag_img, 136, 96, 7)
    rect(img, 0, 220, 255, 255, (44, 38, 60, 255))
    return img


def main():
    s = spring()
    sheet = checkpoint_sheet()
    save_png(s, os.path.join(HERE, "pack", "assets", "art", "items", "spring2.png"))
    save_png(sheet, os.path.join(HERE, "pack", "assets", "art", "items", "checkpoint_flag.png"))
    save_png(preview(s, flag_frame(5)), os.path.join(HERE, "preview.png"))
    print("Wrote pack/assets/art/items/spring2.png, checkpoint_flag.png and preview.png")


if __name__ == "__main__":
    main()
