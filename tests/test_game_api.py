"""game_api.json (tools/gameapi.py): signatures, and the same answers as the decompile.

Run in WSL from sf-sdk:  python3 -m unittest discover -s tests -v
The comparisons need the December decompile next to the workspace and are
skipped without it (outside modders only have game_api.json).
"""
import json
import os
import re
import sys
import unittest

SDK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(SDK)
sys.path.insert(0, os.path.join(SDK, "tools"))
import gameapi as G  # noqa: E402
from gdsplit import split  # noqa: E402

DECOMP = os.path.join(os.path.dirname(WORKSPACE), "SIR FALLEN DECEMBER DECOMP")
API = os.path.join(SDK, "game_api", "game_api.json")
MODS = os.path.join(WORKSPACE, "mods")


def sig(text):
    return G.func_signature([m for m in split(text) if m.kind == "func"][0])


class Signatures(unittest.TestCase):
    def test_types_defaults_return(self):
        s = sig("func f(a: int, b := 2, c: = {}, d = null, e: Array[int] = [1, 2]) -> void :\n\tpass\n")
        self.assertEqual(s["params"], [
            {"name": "a", "type": "int"},
            {"name": "b", "infer": True, "default": "2"},
            {"name": "c", "infer": True, "default": "{}"},
            {"name": "d", "default": "null"},
            {"name": "e", "type": "Array[int]", "default": "[1, 2]"},
        ])
        self.assertEqual(s["return"], "void")
        self.assertFalse(s["static"])

    def test_static_multiline_and_strings(self):
        s = sig('static func g(\n\tx: String = "a, b",\n\ty: Dictionary = {"k": 1}\n) -> Array[String]:\n\treturn []\n')
        self.assertTrue(s["static"])
        self.assertEqual([p["name"] for p in s["params"]], ["x", "y"])
        self.assertEqual(s["params"][0]["default"], '"a, b"')
        self.assertEqual(s["params"][1], {"name": "y", "type": "Dictionary", "default": '{"k": 1}'})
        self.assertEqual(s["return"], "Array[String]")

    def test_record_has_no_code(self):
        r = G.script_record('class_name Foo\nextends Node\nsignal hit(n: int)\nvar speed := 3\n'
                            'func run():\n\tvar secret = "BODY"\n\tprint(secret)\n')
        self.assertEqual(r["class_name"], "Foo")
        self.assertEqual(r["extends"], "Node")
        self.assertEqual(r["vars"], ["speed"])
        self.assertEqual(r["signals"], [{"name": "hit", "params": [{"name": "n", "type": "int"}]}])
        self.assertNotIn("BODY", json.dumps(r))

    def test_pack_types_match_sfpack(self):
        import sfpack as P
        self.assertEqual(G.PACK_EXT, P.PACK_EXT)

    @unittest.skipUnless(os.path.isfile(API), "no game_api.json")
    def test_committed_file_has_no_bodies(self):
        with open(API, encoding="utf-8") as f:
            text = f.read()
        for bit in ("\n\t", "\\n\\t", "return ", "func ", "await "):
            self.assertNotIn(bit, text)


LOADER = os.path.join(SDK, "loader", "sfboot")


@unittest.skipUnless(os.path.isfile(API), "no game_api.json")
class PacksBeforeChains(unittest.TestCase):
    """boot.gd applies packs before it chains the extensions. That is only safe
    while packs.gd names no game autoload or class_name: naming one compiles a
    game script (and an autoload's top link) before its chain is built."""

    def test_packs_gd_names_no_game_script(self):
        import sfmodlib as L
        g = G.from_json(API)
        names = {n for n, _p in g.autoloads} | set(g.classes().values())
        with open(os.path.join(LOADER, "packs.gd"), encoding="utf-8") as f:
            code = "\n".join(L._strip_comments_and_strings(x) for x in f.read().split("\n"))
        used = set(re.findall(r"\b[A-Za-z_]\w*\b", code))
        self.assertEqual(sorted(used & names), [])

    def test_boot_calls_packs_before_extensions(self):
        with open(os.path.join(LOADER, "boot.gd"), encoding="utf-8") as f:
            text = f.read()
        init = text[text.index("func _init() -> void:"):text.index("\nfunc ", text.index("func _init() -> void:") + 1)]
        # packs, then the autoloads' lower links, then the gate (loading
        # steam.gd compiles the top links of the autoloads it names), then the rest
        self.assertLess(init.index("_apply_packs()"), init.index("_install_autoload_bases()"))
        self.assertLess(init.index("_install_autoload_bases()"), init.index("_install_gate()"))
        self.assertLess(init.index("_install_gate()"), init.index("_install_extensions()"))


@unittest.skipUnless(os.path.isdir(DECOMP) and os.path.isfile(API), "needs the decompile and game_api.json")
class SameAsDecompile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dec = G.from_decompile(DECOMP)
        cls.api = G.from_json(API)

    def test_up_to_date(self):
        d, a = self.dec, self.api
        self.assertEqual(d.files, a.files)
        self.assertEqual(d.scripts, a.scripts)
        self.assertEqual(d.autoloads, a.autoloads)
        self.assertEqual(d.version, a.version)
        self.assertEqual(d.asset_paths(), a.asset_paths())
        for rel in a.asset_paths():
            self.assertEqual(os.path.getsize(os.path.join(DECOMP, rel)), a.asset(rel)["bytes"], rel)
        # Checksums and sizes: every picture and font (the music alone is ~900 MB).
        for rel in a.asset_paths():
            if not rel.endswith((".wav", ".mp3", ".ogg")):
                self.assertEqual(G.asset_info(os.path.join(DECOMP, rel)), a.asset(rel), rel)

    def test_every_script_answers_the_same(self):
        for t in sorted(self.dec.scripts):
            self.assertEqual(self.dec.methods(t), self.api.methods(t), t)
            self.assertEqual(self.dec.parent(t), self.api.parent(t), t)
            self.assertEqual(self.dec.depth(t), self.api.depth(t), t)
            self.assertEqual(self.dec.own_funcs(t), self.api.own_funcs(t), t)
        self.assertEqual(self.dec.classes(), self.api.classes())

    def test_vanilla_autoloads_match(self):
        import sfmod as S
        self.assertEqual([list(a) for a in S.VANILLA_AUTOLOADS], self.api.autoloads)

    @unittest.skipUnless(os.path.isdir(MODS), "no mods/")
    def test_check_build_pack_same_on_every_mod(self):
        import sfmod as S
        import sfpack as P
        out = {}
        for name, g in (("decompile", self.dec), ("api", self.api)):
            S.use_game(g)
            S.VERBOSE = True
            try:
                res = S.run_checks()
                hints = {}
                packs = {}
                for mid in S.mod_ids():
                    man = S.raw_manifest(mid)
                    if man.get("type", "code") == "pack":
                        info = P.check_pack(os.path.join(MODS, mid), g)
                        packs[mid] = (info["problems"], info["warnings"], info["files"])
                        continue
                    for e in man.get("extensions", []) or []:
                        t = e.get("target", "")
                        hints[(mid, t)] = (S.vanilla_methods(t), S.game_depth(t), sorted(S.game_methods(t)))
                out[name] = (res, hints, packs)
            finally:
                S.VERBOSE = False
                S._GAME[:] = []
        self.assertTrue(out["api"][1], "no extensions found")
        self.assertEqual(out["decompile"][0], out["api"][0])
        self.assertEqual(out["decompile"][1], out["api"][1])
        self.assertEqual(out["decompile"][2], out["api"][2])


if __name__ == "__main__":
    unittest.main()
