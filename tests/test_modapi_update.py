"""`sfmod modapi-update` merging a game update into Mod API (SPEC 13.5), on small scripts.

Run in WSL from sf-sdk:  python3 -m unittest discover -s tests -v
Needs git (git merge-file); no decompile.
"""
import os
import sys
import unittest

SDK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(SDK, "tools"))
import sfmod as S  # noqa: E402

OLD = '''extends Node

var speed = 1


func jump():
	var a = 1
	var b = 2
	var c = 3
	var d = 4
	return a + b + c + d


func land():
	print("land")


func fall():
	print("fall")


func gone():
	print("gone")
'''


def new_game(**swap):
    """OLD with some members' text swapped (name -> new text, or None to drop)."""
    from gdsplit import split
    parts = []
    for m in split(OLD):
        if m.name in swap:
            if swap[m.name] is not None:
                parts.append(swap[m.name])
        else:
            parts.append(m.text)
    return "\n\n\n".join(parts) + "\n"


EXT = '''extends "res://player/player.gd"


func jump():
	var a = 1
	var b = 2
	var c = 3
	var d = 40
	return a + b + c + d


func land():
	print("Mod API lands")


func sf_helper():
	pass
'''


class ExtensionMerge(unittest.TestCase):
    def test_no_game_change_keeps_the_file(self):
        out, rep = S.merge_members(EXT, OLD, OLD)
        self.assertEqual(out, EXT)
        self.assertFalse(any(rep.values()))

    def test_clean_merge(self):
        jump = "func jump():\n\tvar a = 10\n\tvar b = 2\n\tvar c = 3\n\tvar d = 4\n\treturn a + b + c + d"
        out, rep = S.merge_members(EXT, OLD, new_game(jump=jump))
        self.assertEqual(rep["merged"], ["func:jump"])
        self.assertIn("var a = 10", out)       # the game's change
        self.assertIn("var d = 40", out)       # Mod API's change
        self.assertNotIn("<<<<<<<", out)

    def test_conflict_gets_markers(self):
        out, rep = S.merge_members(EXT, OLD, new_game(land='func land():\n\tprint("the game lands")'),
                                   labels=("Mod API", "game 1", "game 2"))
        self.assertEqual(rep["conflict"], ["func:land"])
        self.assertIn("<<<<<<< Mod API", out)
        self.assertIn(">>>>>>> game 2", out)
        self.assertTrue(S.MARKER_RE.search(out))

    def test_only_overridden_members_are_touched(self):
        out, rep = S.merge_members(EXT, OLD, new_game(fall='func fall():\n\tprint("FALL")'))
        self.assertEqual(out, EXT)

    def test_gone_and_clashing_members_are_reported(self):
        new = new_game(land=None) + '\n\nfunc sf_helper():\n\tprint("the game has one now")\n'
        out, rep = S.merge_members(EXT, OLD, new)
        self.assertEqual(out, EXT)
        self.assertEqual(len(rep["manual"]), 2)
        self.assertTrue(any("func:land is gone" in x for x in rep["manual"]))
        self.assertTrue(any("func:sf_helper" in x for x in rep["manual"]))

    def test_extends_change_is_reported(self):
        out, rep = S.merge_members(EXT, OLD, OLD.replace("extends Node", "extends Node2D"))
        self.assertTrue(any("extends" in x for x in rep["manual"]))


class FullReplacementMerge(unittest.TestCase):
    # A full replacement: the whole game script, with Mod API's change to jump().
    FULL = "# Mod API's full replacement\n\n" + new_game(
        jump="func jump():\n\tvar a = 1\n\tvar b = 2\n\tvar c = 3\n\tvar d = 40\n\treturn a + b + c + d")

    def test_takes_game_changes_to_members_mod_api_kept(self):
        out, rep = S.merge_members(self.FULL, OLD, new_game(fall='func fall():\n\tprint("FALL")'), full=True)
        self.assertEqual(rep["merged"], ["func:fall"])
        self.assertIn('print("FALL")', out)
        self.assertIn("var d = 40", out)

    def test_adds_and_removes_game_members(self):
        new = new_game(gone=None).replace('func fall():\n\tprint("fall")',
                                          'func fall():\n\tprint("fall")\n\n\nfunc brand_new():\n\tpass')
        out, rep = S.merge_members(self.FULL, OLD, new, full=True)
        self.assertEqual(rep["added"], ["func:brand_new"])
        self.assertEqual(rep["removed"], ["func:gone"])
        self.assertNotIn("func gone", out)
        self.assertLess(out.index("func fall"), out.index("func brand_new"))   # after its neighbour
        self.assertIn("var d = 40", out)

    def test_extension_mode_does_not_add_or_remove(self):
        out, rep = S.merge_members(EXT, OLD, new_game(gone=None) + "\n\nfunc brand_new():\n\tpass\n")
        self.assertEqual(out, EXT)
        self.assertEqual(rep["added"] + rep["removed"], [])


class Versions(unittest.TestCase):
    def test_version_order(self):
        self.assertLess(S._version_key("3.000.009"), S._version_key("3.000.010"))
        self.assertLess(S._version_key("2.904.001"), S._version_key("3.000.007"))

    def test_keep_order(self):
        self.assertEqual(S._keep_order(["b", "a", "gone"], ["a", "b", "c"]), ["b", "a", "c"])


if __name__ == "__main__":
    unittest.main()
