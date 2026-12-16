"""Manifest v2 rules and v1 reading (SPEC 1), and the overlap report (SPEC 5).

Run in WSL from sf-sdk:  python3 -m unittest discover -s tests -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import sfmodlib as L  # noqa: E402


def v2(**kw):
    m = {"manifest": 2, "id": "my_mod", "name": "My Mod", "version": "1.0.0", "description": "Does a thing.",
         "authors": ["someone"], "licence": "MIT", "source": "https://example.com/my_mod", "sf_api": 2,
         "requires": {"modapi": ">=1.0.0"}}
    m.update(kw)
    return m


class ReadV1(unittest.TestCase):
    def test_tas_keys_and_practice_keys(self):
        n = L.normalize({"id": "practice", "flags": {"tas_keys": True, "practice_keys": True, "hud_toggle": True}})
        self.assertEqual(n["_v"], 1)
        self.assertEqual(n["sf_api"], 1)
        self.assertEqual(n["type"], "code")
        self.assertEqual(n["reserved_actions"], L.TAS_KEYS_ACTIONS)
        self.assertEqual(n["claims"], ["dev_console_key"])
        self.assertEqual(n["flags"], {"hud_toggle": True})
        self.assertEqual(n["_ignored_flags"], [])

    def test_other_flags_ignored(self):
        n = L.normalize({"id": "x", "flags": {"bhop_fix": True, "reset_unlocked": True}})
        self.assertEqual(sorted(n["_ignored_flags"]), ["bhop_fix", "reset_unlocked"])
        self.assertEqual(n["flags"], {})

    def test_v2_flags_closed(self):
        n = L.normalize(v2(flags={"hud_toggle": True, "tas_keys": True}))
        self.assertEqual(n["flags"], {"hud_toggle": True})
        self.assertEqual(n["_ignored_flags"], ["tas_keys"])
        self.assertEqual(n["reserved_actions"], [])

    def test_license_spelling(self):
        self.assertEqual(L.normalize({"id": "x", "license": "MIT"})["licence"], "MIT")
        self.assertEqual(L.normalize({"id": "x", "license": "MIT", "licence": "CC0-1.0"})["licence"], "CC0-1.0")

    def test_v1_extensions_only_core(self):
        errs, _ = L.validate({"id": "x", "name": "X", "version": "1.0.0", "description": "d",
                              "extensions": [{"target": "res://a.gd"}]})
        self.assertTrue(any("only Mod API" in e for e in errs))


class ValidateV2(unittest.TestCase):
    def test_good(self):
        errs, warns = L.validate(v2(), "my_mod")
        self.assertEqual(errs, [])
        self.assertEqual(warns, [])

    def test_retired_id(self):
        errs, _ = L.validate(v2(id="bhop_fix"), "bhop_fix")
        self.assertTrue(any("retired" in e for e in errs))

    def test_sf_api_too_new(self):
        errs, _ = L.validate(v2(sf_api=3))
        self.assertTrue(any("newer than Mod API" in e for e in errs))

    def test_order_warns(self):
        errs, warns = L.validate(v2(order=2))
        self.assertEqual(errs, [])
        self.assertTrue(any("order" in w for w in warns))

    def test_unknown_field_warns(self):
        _, warns = L.validate(v2(colour="red"))
        self.assertTrue(any("colour" in w for w in warns))

    def test_load_before_core(self):
        errs, _ = L.validate(v2(load_before=["modapi"]))
        self.assertIn("My Mod can't load before Sir Fallen Mod API.", errs)

    def test_pack_with_code_fields(self):
        errs, _ = L.validate(v2(type="pack", autoloads=[{"name": "X", "path": "res://x.gd"}]))
        self.assertTrue(any("resource pack" in e for e in errs))

    def test_core_only_fields(self):
        errs, _ = L.validate(v2(protected=["res://player/player.gd:jump"]))
        self.assertTrue(any("Mod API only" in e for e in errs))

    def test_unknown_claim(self):
        errs, _ = L.validate(v2(claims=["the_moon"]))
        self.assertTrue(errs)

    def test_bad_range(self):
        errs, _ = L.validate(v2(requires={"modapi": "newest"}))
        self.assertTrue(errs)

    def test_steam_target(self):
        errs, _ = L.validate(v2(extensions=[{"target": "res://singletons/steam.gd",
                                             "script": "res://sfmods/my_mod/ext/singletons/steam.gd", "overrides": []}]))
        self.assertTrue(any("steam" in e for e in errs))


class FuncInfo(unittest.TestCase):
    def test_super(self):
        src = ('extends "res://items/spring.gd"\n\nfunc _ready():\n\tsuper()\n\tx = 1\n\n'
               'func hit(n):\n\t# super() in a comment does not count\n\tprint("super()")\n\n'
               'func _process(d):\n\tsuper._process(d)\n')
        info = L.func_info(src)
        self.assertTrue(info["_ready"]["super"])
        self.assertFalse(info["hit"]["super"])
        self.assertTrue(info["_process"]["super"])


GAME = {"res://items/moving_platform.gd": {"_ready", "_input", "_physics_process", "get_pos"},
        "res://player/player.gd": {"_physics_process", "jump_check", "_apply_jump_release_cut", "jump"}}


def link(mid, target, overrides=(), replaces=()):
    rel = target[len("res://"):]
    return {"target": target, "script": "res://sfmods/%s/ext/%s" % (mid, rel),
            "overrides": list(overrides), "replaces": list(replaces)}


class Overlaps(unittest.TestCase):
    def report(self, mods, sources):
        return L.overlap_report([L.normalize(m) for m in mods], lambda mid, p: sources.get(p),
                                lambda t: GAME.get(t, set()))

    def core(self):
        return {"id": "modapi", "name": "Sir Fallen Mod API", "extensions": [
            {"target": "res://items/moving_platform.gd", "script": "res://sfmods/modapi/ext/items/moving_platform.gd",
             "overrides": ["_ready"]},
            {"target": "res://player/player.gd", "script": "res://sfmods/modapi/ext/player/player.gd",
             "overrides": ["jump_check", "_apply_jump_release_cut"]}],
            "protected": ["res://player/player.gd:jump_check", "res://player/player.gd:_apply_jump_release_cut"]}

    CORE_SRC = {
        "res://sfmods/modapi/ext/items/moving_platform.gd": 'extends "res://items/moving_platform.gd"\nfunc _ready():\n\tpass\n',
        "res://sfmods/modapi/ext/player/player.gd": 'extends "res://player/player.gd"\nfunc jump_check():\n\tpass\n'
                                                 'func _apply_jump_release_cut(_a := false) -> void:\n\tpass\n'
                                                 'func _tas_down(a):\n\treturn false\n',
    }

    def test_spec_example_shared(self):
        ue = v2(id="unlock_everything", name="Unlock Everything",
                extensions=[link("unlock_everything", "res://items/moving_platform.gd", ["_ready"])])
        src = dict(self.CORE_SRC)
        src["res://sfmods/unlock_everything/ext/items/moving_platform.gd"] = \
            'extends "res://items/moving_platform.gd"\nfunc _ready():\n\tsuper()\n\treset_unlocked = true\n'
        r = self.report([self.core(), ue], src)
        t = r["targets"]["res://items/moving_platform.gd"]
        self.assertEqual(t["chain"], ["modapi", "unlock_everything"])
        self.assertEqual(t["methods"]["_ready"], [{"mod": "modapi", "how": "override"},
                                                  {"mod": "unlock_everything", "how": "override"}])
        self.assertEqual(r["findings"], [{
            "severity": "info", "kind": "shared", "target": "res://items/moving_platform.gd", "method": "_ready",
            "mods": ["modapi", "unlock_everything"],
            "text": "Sir Fallen Mod API and Unlock Everything both change moving_platform._ready; both changes run."}])

    def test_replace_protected_and_hides(self):
        bad = v2(id="bad", name="Bad", extensions=[link("bad", "res://player/player.gd", replaces=["jump_check"])])
        src = dict(self.CORE_SRC)
        src["res://sfmods/bad/ext/player/player.gd"] = 'extends "res://player/player.gd"\nfunc jump_check():\n\tpass\n'
        kinds = {(f["kind"], f["severity"]) for f in self.report([self.core(), bad], src)["findings"]}
        self.assertIn(("replace_protected", "error"), kinds)
        self.assertIn(("replace_hides", "warn"), kinds)

    def test_replace_twice_and_under(self):
        a = v2(id="a", name="A", extensions=[link("a", "res://player/player.gd", replaces=["jump"])])
        b = v2(id="b", name="B", extensions=[link("b", "res://player/player.gd", replaces=["jump"])])
        c = v2(id="c", name="C", extensions=[link("c", "res://player/player.gd", overrides=["jump"])])
        src = dict(self.CORE_SRC)
        for i in "abc":
            body = "\tsuper(f)\n" if i == "c" else "\tpass\n"
            src["res://sfmods/%s/ext/player/player.gd" % i] = 'extends "res://player/player.gd"\nfunc jump(f):\n' + body
        r = self.report([self.core(), a, b, c], src)
        kinds = [f["kind"] for f in r["findings"]]
        self.assertIn("replace_twice", kinds)
        self.assertIn("replace_under", kinds)
        self.assertEqual(r["findings"][0]["severity"], "error")    # errors sort first

    def test_undeclared_and_no_super(self):
        a = v2(id="a", name="A", extensions=[link("a", "res://items/moving_platform.gd", overrides=["_ready"])])
        src = dict(self.CORE_SRC)
        src["res://sfmods/a/ext/items/moving_platform.gd"] = ('extends "res://items/moving_platform.gd"\n'
                                                              'func _ready():\n\tpass\nfunc get_pos(t):\n\treturn super(t)\n'
                                                              'func a_new():\n\tpass\n')
        r = self.report([self.core(), a], src)
        kinds = {(f["kind"], f["method"]) for f in r["findings"]}
        self.assertIn(("no_super", "_ready"), kinds)
        self.assertIn(("undeclared_override", "get_pos"), kinds)
        self.assertNotIn(("undeclared_override", "a_new"), kinds)

    def test_core_added_functions_count_below(self):
        a = v2(id="a", name="A", extensions=[link("a", "res://player/player.gd", overrides=["_tas_down"])])
        src = dict(self.CORE_SRC)
        src["res://sfmods/a/ext/player/player.gd"] = 'extends "res://player/player.gd"\nfunc _tas_down(x):\n\treturn super(x)\n'
        r = self.report([self.core(), a], src)
        self.assertEqual(r["targets"]["res://player/player.gd"]["methods"]["_tas_down"], [{"mod": "a", "how": "override"}])
        self.assertEqual([f for f in r["findings"] if f["severity"] != "info"], [])

    def test_claims_reserved_autoloads(self):
        a = v2(id="a", name="A", claims=["player_tick"], reserved_actions=["countdown"],
               autoloads=[{"name": "Thing", "path": "res://sfmods/a/t.gd"}])
        b = v2(id="b", name="B", claims=["player_tick"], reserved_actions=["countdown"],
               autoloads=[{"name": "Thing", "path": "res://sfmods/b/t.gd"}])
        r = self.report([self.core(), a, b], self.CORE_SRC)
        self.assertEqual(r["claims"], {"player_tick": ["a", "b"]})
        self.assertEqual(r["reserved_actions"], {"countdown": ["a", "b"]})
        kinds = {f["kind"] for f in r["findings"]}
        self.assertEqual(kinds, {"claim_twice", "reserved_shared", "autoload_twice"})

    def test_class_name_and_steam_targets(self):
        a = v2(id="a", name="A", extensions=[link("a", "res://levels/level.gd"), link("a", "res://singletons/steam.gd")])
        r = L.overlap_report([L.normalize(self.core()), L.normalize(a)], lambda m, p: None, lambda t: set(),
                             class_name_targets={"res://levels/level.gd"})
        kinds = {f["kind"] for f in r["findings"]}
        self.assertEqual(kinds, {"class_name_target", "steam_target"})


if __name__ == "__main__":
    unittest.main()
