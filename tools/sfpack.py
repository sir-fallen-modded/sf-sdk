#!/usr/bin/env python3
"""Resource packs for the SDK tool (SPEC 7.6). Area E.

sfmod.py hands these two commands over:

    sfmod pack <id> [<id> ...]
        Check a pack repo (mods/<id>: manifest.json, pack/<game path>, optional
        preview.png) against SPEC 7.2, then zip it into sf-sdk/dist/<id>-<version>.zip
        the way `sfmod build` zips code mods (fixed timestamps, sorted entries,
        `built` from the last commit date: the same commit gives the same zip).

    sfmod pack-template [--out DIR] [--only pictures,sounds,fonts] [--list-only] [--no-zip]
        The template pack: every picture, sound and font of the game (each file
        that has a .import in the December decompile, SF_VANILLA) copied to
        DIR/pack/<game path>, a manifest.json stub (id my_pack), a list of the
        files and short instructions, zipped to
        _local_publish/templates/sir_fallen_template_pack.zip.
        Default DIR: _local_publish/templates/template_pack/.
        --only      just these kinds (the music alone is about 900 MB of WAV)
        --list-only no game files copied: empty folders, the list and the stub
        --no-zip    only the folder

Stdlib only. Never starts Godot or the game. Writes only through sfmod's write
guard (inside the workspace, never into an original).
"""
from __future__ import annotations

import json
import os
import shutil
import struct
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sfmodlib as L  # noqa: E402

# SPEC 7.2 (the same lists as boot.gd, packs.gd and the scanner's rules.json).
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")
AUDIO_EXT = (".ogg", ".wav", ".mp3")
FONT_EXT = (".ttf", ".otf", ".woff", ".woff2")
PACK_EXT = IMAGE_EXT + AUDIO_EXT + FONT_EXT
KINDS = {"pictures": IMAGE_EXT, "sounds": AUDIO_EXT, "fonts": FONT_EXT}
META_FILES = ("manifest.json", "preview.png", "LICENSE", "LICENSE.txt", "README.md", "CREDITS.txt")
# Repo files that go into the zip next to the manifest (README.md is the
# repo's page and stays out, as for code mods).
ZIP_META = ("preview.png", "LICENSE", "LICENSE.txt", "CREDITS.txt")
BAD_PREFIXES = ("sfmods/", "sfpacks/", "sfboot/", ".godot/")
# Files Windows and macOS drop into folders by themselves. Left out with a
# warning instead of failing the build.
JUNK = ("thumbs.db", "desktop.ini", ".ds_store")
MAX_FILE = 100 * 1024 * 1024
MAX_TOTAL = 500 * 1024 * 1024
MAX_FILES = 20000
PREVIEW_MAX = 512
ZIP_TIME = (2026, 1, 1, 0, 0, 0)
TEMPLATE_ID = "my_pack"
TEMPLATE_ZIP = "sir_fallen_template_pack.zip"
ALLOWED_TEXT = "pictures (.png .jpg .jpeg .webp), sounds (.ogg .wav .mp3) and fonts (.ttf .otf .woff .woff2)"


class PackError(Exception):
    pass


# ---------------------------------------------------------------------------
# reading file headers (no Pillow: stdlib only)
# ---------------------------------------------------------------------------

def image_kind(data: bytes):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def image_size(data: bytes):
    """(width, height) of a PNG, JPG or WebP, or None."""
    kind = image_kind(data)
    try:
        if kind == "png":
            if data[12:16] != b"IHDR":
                return None
            return struct.unpack(">II", data[16:24])
        if kind == "jpg":
            i = 2
            while i + 9 < len(data):
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                    i += 2
                    continue
                seg = struct.unpack(">H", data[i + 2:i + 4])[0]
                if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                    h, w = struct.unpack(">HH", data[i + 5:i + 9])
                    return (w, h)
                i += 2 + seg
            return None
        if kind == "webp":
            chunk = data[12:16]
            if chunk == b"VP8X":
                w = 1 + int.from_bytes(data[24:27], "little")
                h = 1 + int.from_bytes(data[27:30], "little")
                return (w, h)
            if chunk == b"VP8L":
                b = int.from_bytes(data[21:25], "little")
                return ((b & 0x3FFF) + 1, ((b >> 14) & 0x3FFF) + 1)
            if chunk == b"VP8 ":
                w, h = struct.unpack("<HH", data[26:30])
                return (w & 0x3FFF, h & 0x3FFF)
    except (struct.error, IndexError):
        return None
    return None


def audio_kind(data: bytes):
    if data[:4] == b"OggS":
        return "ogg"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if data[:3] == b"ID3" or (len(data) > 1 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0):
        return "mp3"
    return None


def font_kind(data: bytes):
    tag = data[:4]
    if tag in (b"\x00\x01\x00\x00", b"true", b"typ1"):
        return "ttf"
    if tag == b"OTTO":
        return "otf"
    if tag == b"wOFF":
        return "woff"
    if tag == b"wOF2":
        return "woff2"
    if tag == b"ttcf":
        return "ttc"
    return None


def ext_of(rel):
    return os.path.splitext(rel)[1].lower()


def kind_of(rel):
    e = ext_of(rel)
    for k, exts in KINDS.items():
        if e in exts:
            return k
    return None


def forbidden_reason(rel):
    """Why a path under pack/ can't be in a pack (SPEC 7.2), or None."""
    if rel.startswith("/") or "\\" in rel or ":" in rel or ".." in rel.split("/"):
        return "%s: not a plain path inside the pack" % rel
    for p in BAD_PREFIXES:
        if rel.startswith(p):
            return "%s: a pack can't put files under %s" % (rel, p)
    e = ext_of(rel)
    if e not in PACK_EXT:
        what = "a %s file" % e if e else "a file without an extension"
        hint = ""
        if e == ".import":
            hint = " (.import files are Godot's; copy only the picture itself)"
        elif e in (".gd", ".gdc", ".tscn", ".tres", ".scn", ".res", ".gdshader", ".shader", ".json"):
            hint = " (packs carry no code or scenes; that is a code mod)"
        return "%s: %s can't be in a pack. Packs hold only %s%s" % (rel, what, ALLOWED_TEXT, hint)
    return None


# ---------------------------------------------------------------------------
# the game's files (the decompile)
# ---------------------------------------------------------------------------

_GAME = {}


def game_assets(vanilla):
    """{rel path: absolute path} for every file of an allowed type that has a
    .import next to it in the decompile (what packs can replace). Exact case."""
    key = os.path.abspath(vanilla)
    if key in _GAME:
        return _GAME[key]
    out = {}
    if os.path.isdir(vanilla):
        for d, dirs, fs in os.walk(vanilla):
            dirs[:] = sorted(x for x in dirs if not x.startswith("."))
            names = set(fs)
            for f in sorted(fs):
                if ext_of(f) in PACK_EXT and (f + ".import") in names:
                    rel = os.path.relpath(os.path.join(d, f), vanilla).replace(os.sep, "/")
                    out[rel] = os.path.join(d, f)
    _GAME[key] = out
    return out


def import_params(path):
    """The [params] of a .import file as {key: text}."""
    out, on = {}, False
    try:
        with open(path + ".import", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if line.startswith("["):
                    on = line == "[params]"
                elif on and "=" in line:
                    k, v = line.split("=", 1)
                    out[k.strip()] = v.strip()
    except OSError:
        pass
    return out


def loops(path):
    """True/False if the game's sound loops (from its .import), None if unknown."""
    p = import_params(path)
    if "loop" in p:
        return p["loop"] == "true"
    if "edit/loop_mode" in p:
        # The decompile writes AudioStreamWAV's own loop_mode (0 = no loop).
        return p["edit/loop_mode"] not in ("0", "")
    return None


# ---------------------------------------------------------------------------
# checking a pack repo
# ---------------------------------------------------------------------------

def _read(path):
    with open(path, "rb") as f:
        return f.read()


def check_pack(folder, vanilla, core_api=2):
    """Check a pack repo. Returns {"id", "manifest", "files": [(rel, path)],
    "meta": [(name, path)], "problems": [...], "warnings": [...]}."""
    problems, warnings = [], []
    folder_id = os.path.basename(os.path.normpath(folder))
    mpath = os.path.join(folder, "manifest.json")
    try:
        with open(mpath, encoding="utf-8") as f:
            man = json.load(f)
    except (OSError, ValueError) as e:
        raise PackError("%s: manifest.json can't be read (%s)" % (folder, e))
    if not isinstance(man, dict):
        raise PackError("%s: manifest.json is not an object" % folder)
    errs, warns = L.validate(man, folder_id, core_api=core_api)
    problems += errs
    warnings += warns
    if man.get("type", "code") != "pack":
        problems.append("type must be \"pack\" for `sfmod pack` (this is a code mod: use `sfmod build`)")
    if L.manifest_version(man) != 2:
        problems.append("a resource pack needs \"manifest\": 2")
    mid = man.get("id") if isinstance(man.get("id"), str) else folder_id
    info = {"id": mid, "manifest": man, "files": [], "meta": [], "problems": problems, "warnings": warnings}

    # preview.png (SPEC 1.1: PNG, at most 512x512)
    pk = man.get("pack") if isinstance(man.get("pack"), dict) else {}
    want_prev = pk.get("preview")
    prev = os.path.join(folder, "preview.png")
    if want_prev is not None and want_prev != "preview.png":
        problems.append("pack.preview must be \"preview.png\" (the file next to manifest.json)")
    if want_prev and not os.path.isfile(prev):
        problems.append("pack.preview names preview.png, but there is no preview.png")
    for name in ZIP_META:
        p = os.path.join(folder, name)
        if os.path.isfile(p) and not os.path.islink(p):
            info["meta"].append((name, p))
    if os.path.isfile(prev):
        data = _read(prev)
        size = image_size(data)
        if image_kind(data) != "png" or size is None:
            problems.append("preview.png is not a PNG picture")
        elif size[0] > PREVIEW_MAX or size[1] > PREVIEW_MAX:
            problems.append("preview.png is %dx%d; at most %dx%d" % (size[0], size[1], PREVIEW_MAX, PREVIEW_MAX))

    root = os.path.join(folder, "pack")
    if not os.path.isdir(root):
        problems.append("a resource pack keeps its files in pack/ (pack/<game path>, e.g. pack/assets/art/items/spring2.png)")
        return info
    game = game_assets(vanilla)
    game_lower = {k.lower(): k for k in game}
    if not game:
        warnings.append("no decompile at %s: game paths and sizes not checked" % vanilla)
    total = 0
    for d, dirs, fs in os.walk(root, followlinks=False):
        keep = []
        for x in sorted(dirs):
            full = os.path.join(d, x)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            if os.path.islink(full) or _is_junction(full):
                problems.append("%s/: a link to another folder; copy the files in instead" % rel)
            elif x.startswith("."):
                warnings.append("%s/: hidden folder, left out" % rel)
            else:
                keep.append(x)
        dirs[:] = keep
        for x in sorted(fs):
            full = os.path.join(d, x)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            if x.lower() in JUNK or x.startswith("."):
                warnings.append("%s: left out (a hidden or system file; delete it, the mod manager may refuse the folder)" % rel)
                continue
            if os.path.islink(full):
                problems.append("%s: a link; copy the file in instead" % rel)
                continue
            why = forbidden_reason(rel)
            if why:
                problems.append(why)
                continue
            size = os.path.getsize(full)
            total += size
            if size > MAX_FILE:
                problems.append("%s: over 100 MB" % rel)
                continue
            info["files"].append((rel, full))
            _check_file(rel, full, game, game_lower, problems, warnings)
    if len(info["files"]) > MAX_FILES:
        problems.append("more than %d files" % MAX_FILES)
    if total > MAX_TOTAL:
        problems.append("the files add up to over 500 MB")
    if not info["files"]:
        problems.append("pack/ has no pictures, sounds or fonts")
    elif game and not any(rel in game for rel, _ in info["files"]):
        warnings.append("none of the files replaces a game file: this pack would change nothing")
    return info


def _is_junction(p):
    try:
        return bool(os.lstat(p).st_file_attributes & 0x400)  # Windows reparse point
    except (AttributeError, OSError):
        return False


def _check_file(rel, full, game, game_lower, problems, warnings):
    data = _read(full)
    kind = kind_of(rel)
    e = ext_of(rel)
    if kind == "pictures":
        ik = image_kind(data)
        if ik is None:
            problems.append("%s: not a PNG, JPG or WebP picture" % rel)
            return
        if ik != {".png": "png", ".jpg": "jpg", ".jpeg": "jpg", ".webp": "webp"}[e]:
            warnings.append("%s: really a %s picture saved with a %s name (the game still reads it)" % (rel, ik.upper(), e))
    elif kind == "sounds":
        ak = audio_kind(data)
        if ak is None:
            problems.append("%s: not an OGG, WAV or MP3 sound" % rel)
            return
        if ak != e[1:]:
            problems.append("%s: really a %s sound; the game needs a real %s file at this path" % (rel, ak.upper(), e[1:].upper()))
            return
    elif kind == "fonts":
        if font_kind(data) is None:
            problems.append("%s: not a TTF, OTF, WOFF or WOFF2 font" % rel)
            return
    if not game:
        return
    if rel not in game:
        other = game_lower.get(rel.lower())
        if other:
            warnings.append("%s: the game's file is %s (capitals must match); the game will skip it" % (rel, other))
        else:
            warnings.append("%s: not a game file; the game will skip it" % rel)
        return
    gdata = _read(game[rel])
    if gdata == data:
        warnings.append("%s: the same as the game's own file; delete it from the pack" % rel)
        return
    if kind == "pictures":
        a, b = image_size(data), image_size(gdata)
        if a and b and a != b:
            warnings.append("%s: %dx%d, the game's picture is %dx%d (it may look cut off or stretched)" % (rel, a[0], a[1], b[0], b[1]))


# ---------------------------------------------------------------------------
# building the zip
# ---------------------------------------------------------------------------

def pack_entries(info, built):
    """{zip path: bytes} in the SPEC 1.6 layout."""
    mid = info["id"]
    man = dict(info["manifest"])
    man["built"] = built
    entries = {"sfmods/%s/manifest.json" % mid: json.dumps(man, indent=2).encode("utf-8")}
    for name, path in info["meta"]:
        entries["sfmods/%s/%s" % (mid, name)] = _read(path)
    for rel, path in info["files"]:
        entries["sfpacks/%s/%s" % (mid, rel)] = _read(path)
    return entries


def write_zip(path, entries, guard=lambda p: p, dirs=()):
    """Deterministic zip: fixed timestamps, sorted entries (SPEC 13.4)."""
    tmp = guard(path + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for d in sorted(dirs):
            zi = zipfile.ZipInfo(d.rstrip("/") + "/", ZIP_TIME)
            zi.external_attr = (0o40755 << 16) | 0x10
            z.writestr(zi, b"")
        for arc in sorted(entries):
            zi = zipfile.ZipInfo(arc, ZIP_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            z.writestr(zi, entries[arc])
    os.replace(tmp, guard(path))
    return path


def build_pack(folder, vanilla, dist, built, guard=lambda p: p, core_api=2, extra_check=None):
    """Check, then zip. Returns (zip path, info). Raises PackError with every problem."""
    info = check_pack(folder, vanilla, core_api)
    if extra_check:
        p, w = extra_check(info["id"])
        info["problems"] += p
        info["warnings"] += w
    if info["problems"]:
        raise PackError("\n".join("    - " + p for p in info["problems"]))
    os.makedirs(guard(dist), exist_ok=True)
    out = os.path.join(dist, "%s-%s.zip" % (info["id"], info["manifest"]["version"]))
    write_zip(out, pack_entries(info, built), guard)
    return out, info


# ---------------------------------------------------------------------------
# commands
# ---------------------------------------------------------------------------

def _sfmod():
    """sfmod.py's module: the running one if sfmod is the program, else imported."""
    main = sys.modules.get("__main__")
    if main is not None and hasattr(main, "guard_write") and hasattr(main, "MODS"):
        return main
    import sfmod
    return sfmod


def cmd_pack(args):
    """pack <id> [<id> ...]: check a pack repo (SPEC 7.2/7.6), then zip it into dist/."""
    S = _sfmod()
    ids = [a for a in args if not a.startswith("--")]
    if not ids:
        S.die("usage: sfmod pack <id> [<id> ...]")
    failed = False
    for mid in ids:
        folder = os.path.join(S.MODS, mid)
        if not os.path.isfile(os.path.join(folder, "manifest.json")):
            S.die("no pack %s (mods/%s/manifest.json)" % (mid, mid))
        try:
            out, info = build_pack(folder, S.VANILLA, S.DIST, S.built_date(mid), S.guard_write,
                                   core_api=S.core_api(), extra_check=lambda i: S.scan_mod(i, 2))
        except PackError as e:
            print("%-18s problems:" % mid)
            print(str(e))
            failed = True
            continue
        for w in info["warnings"]:
            print("    ~ " + w)
        sha = S.sha256_file(out)
        print("%-18s %-8s %8.1f KB  %s  (%d file(s))" % (mid, info["manifest"]["version"],
                                                         os.path.getsize(out) / 1024, sha[:16], len(info["files"])))
    if failed:
        S.die("fix the problems above first")


def _opt(args, name, default=None):
    for i, a in enumerate(args):
        if a == name and i + 1 < len(args):
            return args[i + 1]
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
    return default


TEMPLATE_MANIFEST = {
    "manifest": 2,
    "id": TEMPLATE_ID,
    "name": "My Pack",
    "version": "1.0.0",
    "type": "pack",
    "description": "Say in one sentence what your pack changes.",
    "authors": ["Your name"],
    "licence": "CC-BY-4.0",
    "sf_api": 2,
    "game_builds": [],
    "conflicts": [],
}

HOW_TO = """\
Sir Fallen template resource pack
=================================

This folder is a resource pack that changes nothing yet. pack/ holds the
game's own pictures, sounds and fonts, each in the folder the game keeps it in.

1. Rename this folder to your pack's id (small letters, numbers and _ only,
   e.g. crimson_knight) and put the same id in manifest.json ("id").
   Fill in "name", "description" and "authors" in manifest.json too.
2. Edit the files you want to change. Keep each file's name, folder and file
   type exactly (a .png stays a .png). Pictures should keep their size
   (TEMPLATE_FILES.txt lists every size).
3. DELETE every file you did not change. A pack should only hold your own work.
4. In the mod manager: Add mod folder, pick this folder, turn the pack on, Play.

The game's own files are only here so you can see what to draw over. Don't
share them: share only the files you made yourself.

Full guide: sf-sdk/docs/MAKING_A_PACK.md
"""


def template_list(vanilla, only):
    """[(rel, kind, abs path)] of what a pack can replace, sorted."""
    out = []
    for rel, path in sorted(game_assets(vanilla).items()):
        k = kind_of(rel)
        if k in only:
            out.append((rel, k, path))
    return out


def template_files_text(items, copied):
    lines = [
        "Files a resource pack can replace (%d). Your file must have exactly the same" % len(items),
        "path, name and file type. Pictures should keep the size given here.",
        "" if copied else "This template has no copies of the game's files (--list-only); the folders show where each file goes.",
        "",
    ]
    for rel, kind, path in items:
        if kind == "pictures":
            s = image_size(_read(path))
            note = "picture %dx%d" % s if s else "picture"
        elif kind == "sounds":
            lp = loops(path)
            note = "sound (%s)%s" % (ext_of(rel)[1:].upper(), {True: ", loops", False: "", None: ""}[lp])
        else:
            note = "font (%s)" % ext_of(rel)[1:].upper()
        lines.append("%-70s %s" % (rel, note))
    return "\n".join(lines) + "\n"


def write_template(vanilla, out_dir, zip_path, only=("pictures", "sounds", "fonts"), list_only=False,
                   guard=lambda p: p, make_zip=True):
    """Write the template pack folder (and zip). Returns (count, total bytes copied)."""
    items = template_list(vanilla, only)
    if not items:
        raise PackError("no pictures, sounds or fonts with a .import found in %s" % vanilla)
    marker = os.path.join(out_dir, "TEMPLATE_FILES.txt")
    if os.path.isdir(out_dir) and os.listdir(out_dir):
        if not os.path.isfile(marker):
            raise PackError("%s is not empty and is not an earlier template; pick another --out" % out_dir)
        shutil.rmtree(guard(out_dir))
    os.makedirs(guard(os.path.join(out_dir, "pack")), exist_ok=True)
    total = 0
    dirs = set()
    for rel, _kind, path in items:
        dest = os.path.join(out_dir, "pack", rel)
        os.makedirs(guard(os.path.dirname(dest)), exist_ok=True)
        d = os.path.dirname(rel)
        while d:
            dirs.add("pack/" + d)
            d = os.path.dirname(d)
        if not list_only:
            shutil.copyfile(path, guard(dest))
            total += os.path.getsize(path)
    texts = {
        "manifest.json": json.dumps(TEMPLATE_MANIFEST, indent=2) + "\n",
        "HOW_TO_MAKE_A_PACK.txt": HOW_TO,
        "TEMPLATE_FILES.txt": template_files_text(items, not list_only),
    }
    for name, text in texts.items():
        with open(guard(os.path.join(out_dir, name)), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    if make_zip:
        os.makedirs(guard(os.path.dirname(zip_path)), exist_ok=True)
        top = TEMPLATE_ID + "/"
        entries = {top + n: t.encode("utf-8") for n, t in texts.items()}
        if not list_only:
            for rel, _kind, path in items:
                entries[top + "pack/" + rel] = _read(path)
        write_zip(zip_path, entries, guard, dirs=[top + "pack"] + [top + d for d in dirs] if list_only else ())
    return len(items), total


def cmd_template(args):
    """pack-template [--out DIR] [--only pictures,sounds,fonts] [--list-only] [--no-zip]."""
    S = _sfmod()
    tdir = os.path.join(S.PUBLISH, "templates")
    out_dir = os.path.abspath(_opt(args, "--out", os.path.join(tdir, "template_pack")))
    only = tuple(x.strip() for x in _opt(args, "--only", "pictures,sounds,fonts").split(",") if x.strip())
    for k in only:
        if k not in KINDS:
            S.die("--only takes %s" % ", ".join(KINDS))
    zip_path = os.path.join(tdir, TEMPLATE_ZIP)
    try:
        n, total = write_template(S.VANILLA, out_dir, zip_path, only, "--list-only" in args, S.guard_write,
                                  make_zip="--no-zip" not in args)
    except PackError as e:
        S.die(str(e))
    print("Template pack: %d file(s)%s in %s" % (
        n, "" if "--list-only" in args else " (%.1f MB copied)" % (total / 1048576), os.path.relpath(out_dir, S.WORKSPACE)))
    if "--no-zip" not in args:
        print("Zipped: %s (%.1f MB)" % (os.path.relpath(zip_path, S.WORKSPACE), os.path.getsize(zip_path) / 1048576))
    print("The game's own files are in it: keep the template on this PC, never publish it.")


if __name__ == "__main__":
    print(__doc__)
