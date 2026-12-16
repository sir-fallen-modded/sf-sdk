"""Resource packs: sfpack.py (SPEC 7.2, 7.6) and the lists packs.gd/boot.gd/the scanner share.

Run in WSL from sf-sdk:  python3 -m unittest discover -s tests -v
Everything is written to temporary folders.
"""
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import unittest
import zipfile
import zlib

SDK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(SDK)
sys.path.insert(0, os.path.join(SDK, "tools"))
import sfmodlib as L  # noqa: E402
import sfpack as P  # noqa: E402


def png(w, h, rgba=(255, 0, 0, 255)):
    """A plain RGBA PNG of one colour."""
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    row = b"\x00" + bytes(rgba) * w
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * h)) + chunk(b"IEND", b""))


def wav(frames=100):
    data = b"\x00\x00" * frames
    fmt = struct.pack("<HHIIHH", 1, 1, 44100, 88200, 2, 16)
    body = b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(data)) + data
    return b"RIFF" + struct.pack("<I", len(body)) + body


OGG = b"OggS" + b"\x00" * 60
TTF = b"\x00\x01\x00\x00" + b"\x00" * 60


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def readtext(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))


def manifest(mid="test_pack", **kw):
    m = {"manifest": 2, "id": mid, "name": "Test Pack", "version": "1.0.0", "type": "pack",
         "description": "A pack for the tests.", "authors": ["tester"], "licence": "MIT",
         "source": "https://example.invalid/test_pack", "sf_api": 2, "game_builds": [], "conflicts": []}
    m.update(kw)
    return m


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sfpack_test_")
        self.game = os.path.join(self.tmp, "game")
        g = self.game
        write(os.path.join(g, "assets/art/items/spring2.png"), png(16, 16, (200, 200, 0, 255)))
        write(os.path.join(g, "assets/art/items/spring2.png.import"), "[remap]\nimporter=\"texture\"\n")
        write(os.path.join(g, "assets/art/Player.png"), png(8, 8))
        write(os.path.join(g, "assets/art/Player.png.import"), "")
        write(os.path.join(g, "assets/sfx/jump.wav"), wav())
        write(os.path.join(g, "assets/sfx/jump.wav.import"), "[params]\n\nedit/loop_mode=0\n")
        write(os.path.join(g, "assets/music/song.ogg"), OGG)
        write(os.path.join(g, "assets/music/song.ogg.import"), "[params]\nloop=true\n")
        write(os.path.join(g, "assets/fonts/Font.ttf"), TTF)
        write(os.path.join(g, "assets/fonts/Font.ttf.import"), "")
        write(os.path.join(g, "assets/art/no_import.png"), png(4, 4))   # not imported: not replaceable
        write(os.path.join(g, "icon.svg"), "<svg/>")
        write(os.path.join(g, "icon.svg.import"), "")
        write(os.path.join(g, ".godot/imported/x.png"), png(2, 2))
        P._GAME.clear()
        self.mods = os.path.join(self.tmp, "mods")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def repo(self, mid="test_pack", files=None, man=None, extra=None):
        folder = os.path.join(self.mods, mid)
        write(os.path.join(folder, "manifest.json"), json.dumps(man or manifest(mid)))
        for rel, data in (files if files is not None else {"assets/art/items/spring2.png": png(16, 16)}).items():
            write(os.path.join(folder, "pack", rel), data)
        for rel, data in (extra or {}).items():
            write(os.path.join(folder, rel), data)
        return folder


class Headers(unittest.TestCase):
    def test_png_size(self):
        self.assertEqual(P.image_size(png(108, 126)), (108, 126))
        self.assertEqual(P.image_kind(png(1, 1)), "png")

    def test_jpg_size(self):
        sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, 30, 40, 1) + b"\x01\x11\x00"
        data = b"\xff\xd8\xff\xe0" + struct.pack(">H", 4) + b"JF" + sof + b"\xff\xd9"
        self.assertEqual(P.image_kind(data), "jpg")
        self.assertEqual(P.image_size(data), (40, 30))

    def test_webp_sizes(self):
        vp8l_bits = (100 - 1) | ((50 - 1) << 14)
        vp8l = b"RIFF\x00\x00\x00\x00WEBPVP8L" + b"\x00\x00\x00\x00" + b"\x2f" + vp8l_bits.to_bytes(4, "little")
        self.assertEqual(P.image_size(vp8l), (100, 50))
        vp8x = b"RIFF\x00\x00\x00\x00WEBPVP8X" + b"\x00" * 8 + (300 - 1).to_bytes(3, "little") + (200 - 1).to_bytes(3, "little")
        self.assertEqual(P.image_size(vp8x), (300, 200))

    def test_audio_and_font_kinds(self):
        self.assertEqual(P.audio_kind(wav()), "wav")
        self.assertEqual(P.audio_kind(OGG), "ogg")
        self.assertEqual(P.audio_kind(b"ID3\x04" + b"\x00" * 10), "mp3")
        self.assertIsNone(P.audio_kind(png(1, 1)))
        self.assertEqual(P.font_kind(TTF), "ttf")
        self.assertEqual(P.font_kind(b"OTTO" + b"\x00" * 8), "otf")
        self.assertEqual(P.font_kind(b"wOF2" + b"\x00" * 8), "woff2")
        self.assertIsNone(P.font_kind(b"<svg"))


class Forbidden(unittest.TestCase):
    def test_allowed(self):
        for rel in ("assets/a.png", "a/b.JPG", "x.webp", "m.ogg", "s.wav", "s.mp3", "f.ttf", "f.otf", "f.woff", "f.woff2"):
            self.assertIsNone(P.forbidden_reason(rel), rel)

    def test_refused(self):
        for rel in ("player/player.gd", "a.gdc", "a.tscn", "a.tres", "a.import", "a.json", "a.dll", "a.zip",
                    "a.svg", "README", "sfboot/a.png", "sfmods/x/a.png", "sfpacks/x/a.png", ".godot/imported/a.png",
                    "../a.png", "a\\b.png", "c:/a.png"):
            self.assertIsNotNone(P.forbidden_reason(rel), rel)

    def test_import_hint(self):
        self.assertIn("copy only the picture", P.forbidden_reason("assets/a.png.import"))
        self.assertIn("code mod", P.forbidden_reason("player/player.gd"))


class GameAssets(Base):
    def test_only_imported_allowed_types(self):
        g = P.game_assets(self.game)
        self.assertEqual(sorted(g), ["assets/art/Player.png", "assets/art/items/spring2.png", "assets/fonts/Font.ttf",
                                     "assets/music/song.ogg", "assets/sfx/jump.wav"])

    def test_loops(self):
        self.assertTrue(P.loops(os.path.join(self.game, "assets/music/song.ogg")))
        self.assertFalse(P.loops(os.path.join(self.game, "assets/sfx/jump.wav")))
        self.assertIsNone(P.loops(os.path.join(self.game, "assets/fonts/Font.ttf")))


class CheckPack(Base):
    def check(self, folder):
        return P.check_pack(folder, self.game)

    def test_good_pack(self):
        info = self.check(self.repo(files={
            "assets/art/items/spring2.png": png(16, 16),
            "assets/sfx/jump.wav": wav(50),
            "assets/music/song.ogg": OGG + b"x",
            "assets/fonts/Font.ttf": TTF + b"x",
        }))
        self.assertEqual(info["problems"], [])
        self.assertEqual(info["warnings"], [])
        self.assertEqual(len(info["files"]), 4)

    def test_warnings(self):
        info = self.check(self.repo(files={
            "assets/art/items/spring2.png": png(32, 16),                     # wrong size
            "assets/art/player.png": png(8, 8, (0, 0, 255, 255)),            # wrong capitals
            "assets/art/new_thing.png": png(8, 8),                           # not a game file
            "assets/sfx/jump.wav": wav(),                                    # same as the game's
            "assets/art/no_import.png": png(4, 4, (1, 2, 3, 255)),           # not imported
        }))
        self.assertEqual(info["problems"], [])
        text = "\n".join(info["warnings"])
        self.assertIn("32x16, the game's picture is 16x16", text)
        self.assertIn("the game's file is assets/art/Player.png", text)
        self.assertIn("assets/art/new_thing.png: not a game file", text)
        self.assertIn("assets/art/no_import.png: not a game file", text)
        self.assertIn("same as the game's own file", text)

    def test_jpg_named_png_is_a_warning(self):
        sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, 16, 16, 1) + b"\x01\x11\x00"
        jpg = b"\xff\xd8\xff\xe0" + struct.pack(">H", 4) + b"JF" + sof + b"\xff\xd9"
        info = self.check(self.repo(files={"assets/art/items/spring2.png": jpg}))
        self.assertEqual(info["problems"], [])
        self.assertIn("really a JPG picture", "\n".join(info["warnings"]))

    def test_problems(self):
        info = self.check(self.repo(files={
            "player/player.gd": "extends Node\n",
            "assets/art/items/spring2.png.import": "[remap]\n",
            "assets/art/items/spring2.png": b"not a png at all",
            "assets/sfx/jump.wav": OGG,
        }))
        text = "\n".join(info["problems"])
        self.assertIn("player/player.gd: a .gd file can't be in a pack", text)
        self.assertIn("spring2.png.import", text)
        self.assertIn("spring2.png: not a PNG, JPG or WebP picture", text)
        self.assertIn("jump.wav: really a OGG sound", text)

    def test_code_fields_refused(self):
        m = manifest(autoloads=[{"name": "X", "path": "res://x.gd"}], requires={"tas": "*"})
        text = "\n".join(self.check(self.repo(man=m))["problems"])
        self.assertIn("a resource pack can't have autoloads", text)
        self.assertIn("a resource pack can only require core", text)

    def test_code_mod_refused(self):
        m = manifest(type="code")
        m.pop("type")
        self.assertIn("type must be \"pack\"", "\n".join(self.check(self.repo(man=m))["problems"]))

    def test_no_pack_folder(self):
        folder = os.path.join(self.mods, "test_pack")
        write(os.path.join(folder, "manifest.json"), json.dumps(manifest()))
        self.assertIn("keeps its files in pack/", "\n".join(self.check(folder)["problems"]))

    def test_empty_pack(self):
        folder = self.repo(files={})
        os.makedirs(os.path.join(folder, "pack"), exist_ok=True)
        self.assertIn("pack/ has no pictures", "\n".join(self.check(folder)["problems"]))

    def test_preview(self):
        info = self.check(self.repo(man=manifest(pack={"preview": "preview.png"}), extra={"preview.png": png(600, 100)}))
        self.assertIn("preview.png is 600x100; at most 512x512", "\n".join(info["problems"]))
        info = self.check(self.repo(mid="pack_b", man=manifest("pack_b", pack={"preview": "preview.png"})))
        self.assertIn("there is no preview.png", "\n".join(info["problems"]))
        info = self.check(self.repo(mid="pack_c", man=manifest("pack_c", pack={"preview": "art/p.png"})))
        self.assertIn("pack.preview must be", "\n".join(info["problems"]))
        info = self.check(self.repo(mid="pack_d", man=manifest("pack_d", pack={"preview": "preview.png"}),
                                    extra={"preview.png": png(512, 512)}))
        self.assertEqual(info["problems"], [])

    def test_junk_left_out(self):
        info = self.check(self.repo(files={"assets/art/items/spring2.png": png(16, 16), "assets/art/items/Thumbs.db": b"x",
                                           "assets/.hidden.png": png(1, 1)}))
        self.assertEqual(info["problems"], [])
        self.assertEqual([r for r, _ in info["files"]], ["assets/art/items/spring2.png"])
        self.assertIn("Thumbs.db: left out", "\n".join(info["warnings"]))

    def test_id_must_match_folder(self):
        folder = self.repo(mid="test_pack", man=manifest("other_pack"))
        self.assertIn("not the folder name", "\n".join(self.check(folder)["problems"]))


class Build(Base):
    def test_layout_and_reproducible(self):
        folder = self.repo(files={"assets/art/items/spring2.png": png(16, 16), "assets/sfx/jump.wav": wav(7)},
                           man=manifest(pack={"preview": "preview.png"}),
                           extra={"preview.png": png(64, 64), "LICENSE": "MIT\n", "README.md": "# hi\n",
                                  "CHANGELOG.md": "## 1.0.0\n", "make_art.py": "print(1)\n"})
        dist = os.path.join(self.tmp, "dist")
        out, info = P.build_pack(folder, self.game, dist, "2026-12-11")
        self.assertEqual(os.path.basename(out), "test_pack-1.0.0.zip")
        with zipfile.ZipFile(out) as z:
            names = z.namelist()
            man = json.loads(z.read("sfmods/test_pack/manifest.json"))
            for zi in z.infolist():
                self.assertEqual(zi.date_time, P.ZIP_TIME)
        self.assertEqual(names, sorted(names))
        self.assertEqual(names, ["sfmods/test_pack/LICENSE", "sfmods/test_pack/manifest.json",
                                 "sfmods/test_pack/preview.png", "sfpacks/test_pack/assets/art/items/spring2.png",
                                 "sfpacks/test_pack/assets/sfx/jump.wav"])
        self.assertEqual(man["built"], "2026-12-11")
        sha1 = sha(out)
        out2, _ = P.build_pack(folder, self.game, dist, "2026-12-11")
        self.assertEqual(sha1, sha(out2))
        # every entry passes the loader's own allow-list rules
        for n in names:
            if n.startswith("sfpacks/test_pack/"):
                self.assertIsNone(P.forbidden_reason(n[len("sfpacks/test_pack/"):]))
            else:
                self.assertIn(n[len("sfmods/test_pack/"):], P.META_FILES)

    def test_problems_stop_the_build(self):
        folder = self.repo(files={"a.gd": "extends Node\n"})
        with self.assertRaises(P.PackError) as cm:
            P.build_pack(folder, self.game, os.path.join(self.tmp, "dist"), "2026-12-11")
        self.assertIn("a.gd", str(cm.exception))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "dist", "test_pack-1.0.0.zip")))

    def test_extra_check_problems_stop_the_build(self):
        folder = self.repo()
        with self.assertRaises(P.PackError) as cm:
            P.build_pack(folder, self.game, os.path.join(self.tmp, "dist"), "2026-12-11",
                         extra_check=lambda i: (["scan says no"], []))
        self.assertIn("scan says no", str(cm.exception))

    def test_guard_sees_every_write(self):
        seen = []
        P.build_pack(self.repo(), self.game, os.path.join(self.tmp, "dist"), "2026-12-11",
                     guard=lambda p: seen.append(p) or p)
        self.assertTrue(seen)
        self.assertTrue(all(p.startswith(self.tmp) for p in seen))


class Template(Base):
    def test_full_template(self):
        out = os.path.join(self.tmp, "out", "template_pack")
        zp = os.path.join(self.tmp, "out", P.TEMPLATE_ZIP)
        n, total = P.write_template(self.game, out, zp)
        self.assertEqual(n, 5)
        self.assertTrue(os.path.isfile(os.path.join(out, "pack/assets/art/items/spring2.png")))
        self.assertFalse(os.path.exists(os.path.join(out, "pack/assets/art/no_import.png")))
        self.assertFalse(os.path.exists(os.path.join(out, "pack/icon.svg")))
        listing = readtext(os.path.join(out, "TEMPLATE_FILES.txt"))
        self.assertRegex(listing, r"assets/art/items/spring2\.png\s+picture 16x16")
        self.assertRegex(listing, r"assets/music/song\.ogg\s+sound \(OGG\), loops")
        self.assertRegex(listing, r"assets/sfx/jump\.wav\s+sound \(WAV\)\n")
        man = json.loads(readtext(os.path.join(out, "manifest.json")))
        errs, _ = L.validate(man, "my_pack")
        self.assertEqual(errs, [])
        with zipfile.ZipFile(zp) as z:
            names = z.namelist()
        self.assertIn("my_pack/manifest.json", names)
        self.assertIn("my_pack/pack/assets/fonts/Font.ttf", names)
        self.assertTrue(all(x.startswith("my_pack/") for x in names))
        # rebuilding over an earlier template is fine and gives the same zip
        before = sha(zp)
        P.write_template(self.game, out, zp)
        self.assertEqual(before, sha(zp))

    def test_template_is_a_pack_that_checks(self):
        out = os.path.join(self.mods, "my_pack")
        P.write_template(self.game, out, os.path.join(self.tmp, "t.zip"), make_zip=False)
        info = P.check_pack(out, self.game)
        self.assertEqual(info["problems"], [])     # (every file "the same as the game's": warnings)
        self.assertTrue(all("same as the game's" in w or "licence" in w or "source" in w for w in info["warnings"]))

    def test_list_only_and_only(self):
        out = os.path.join(self.tmp, "out", "t")
        zp = os.path.join(self.tmp, "out", "t.zip")
        n, total = P.write_template(self.game, out, zp, only=("fonts", "sounds"), list_only=True)
        self.assertEqual((n, total), (3, 0))
        self.assertTrue(os.path.isdir(os.path.join(out, "pack/assets/music")))
        self.assertFalse(os.path.exists(os.path.join(out, "pack/assets/music/song.ogg")))
        self.assertFalse(os.path.exists(os.path.join(out, "pack/assets/art")))
        with zipfile.ZipFile(zp) as z:
            names = z.namelist()
        self.assertIn("my_pack/pack/assets/music/", names)
        self.assertNotIn("my_pack/pack/assets/music/song.ogg", names)

    def test_refuses_other_folders(self):
        out = os.path.join(self.tmp, "busy")
        write(os.path.join(out, "keep.txt"), "mine")
        with self.assertRaises(P.PackError):
            P.write_template(self.game, out, os.path.join(self.tmp, "t.zip"))
        self.assertTrue(os.path.isfile(os.path.join(out, "keep.txt")))


def gd_list(path, const):
    text = readtext(path)
    m = re.search(r"const %s := \[(.*?)\]" % const, text, re.S)
    return re.findall(r'"([^"]+)"', m.group(1)) if m else None


class SameListsEverywhere(unittest.TestCase):
    """SPEC 7.2 is written down four times: here, boot.gd, packs.gd and the scanner."""
    LOADER = os.path.join(SDK, "loader", "sfboot")

    def exts(self):
        return sorted(e[1:] for e in P.PACK_EXT)

    def test_packs_gd(self):
        p = os.path.join(self.LOADER, "packs.gd")
        got = gd_list(p, "IMAGE_EXT") + gd_list(p, "AUDIO_EXT") + gd_list(p, "FONT_EXT")
        self.assertEqual(sorted(got), self.exts())
        self.assertEqual(gd_list(p, "META_FILES"), list(P.META_FILES))
        self.assertEqual(gd_list(p, "BAD_PREFIXES"), list(P.BAD_PREFIXES))

    def test_boot_gd(self):
        p = os.path.join(self.LOADER, "boot.gd")
        self.assertEqual(sorted(gd_list(p, "PACK_EXT")), self.exts())
        self.assertEqual(gd_list(p, "PACK_META_FILES"), list(P.META_FILES))

    @unittest.skipUnless(os.path.isfile(os.path.join(WORKSPACE, "sf-mod-manager", "index", "scanner", "rules.json")), "no scanner")
    def test_scanner_rules(self):
        rules = json.loads(readtext(os.path.join(WORKSPACE, "sf-mod-manager", "index", "scanner", "rules.json")))
        r = rules["rules"]["pack.file"]
        self.assertEqual(sorted(r["mod_folder_files"]), sorted(P.META_FILES))
        self.assertEqual(sorted(e.lstrip(".") for e in r["pack_extensions"]), self.exts())


EXAMPLE = os.path.join(SDK, "examples", "example_pack")
DECOMP = os.path.join(os.path.dirname(WORKSPACE), "SIR FALLEN DECEMBER DECOMP")


@unittest.skipUnless(os.path.isfile(os.path.join(EXAMPLE, "manifest.json")), "no examples/example_pack")
class ExamplePack(unittest.TestCase):
    def test_example_pack_checks(self):
        vanilla = DECOMP if os.path.isdir(DECOMP) else os.path.join(EXAMPLE, "no-decompile")
        info = P.check_pack(EXAMPLE, vanilla)
        self.assertEqual(info["problems"], [])
        if os.path.isdir(DECOMP):
            self.assertEqual(info["warnings"], [])


if __name__ == "__main__":
    unittest.main()
