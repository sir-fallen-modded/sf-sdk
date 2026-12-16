"""SPEC 6.2 load-order test vectors, plus the override.cfg plan (6.4).

Run in WSL from sf-sdk:  python3 -m unittest discover -s tests -v
The manager's TypeScript resolver must pass the same vectors.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import sfmodlib as L  # noqa: E402


def mod(mid, **kw):
    m = {"id": mid, "name": kw.pop("name", mid.upper() if len(mid) == 1 else mid)}
    m.update(kw)
    return m


def order_ids(mods):
    return [m["id"] for m in L.load_order(mods)]


class LoadOrderVectors(unittest.TestCase):
    def test_1_legacy_order(self):
        self.assertEqual(order_ids([mod("modapi"), mod("a", order=1), mod("b", order=2)]), ["modapi", "a", "b"])

    def test_2_by_id(self):
        self.assertEqual(order_ids([mod("modapi"), mod("b"), mod("a")]), ["modapi", "a", "b"])

    def test_3_load_after_beats_order(self):
        self.assertEqual(order_ids([mod("modapi"), mod("a", order=1, load_after=["b"]), mod("b", order=2)]),
                         ["modapi", "b", "a"])

    def test_4_requires(self):
        self.assertEqual(order_ids([mod("modapi"), mod("a", order=1, requires={"c": "*"}), mod("c", order=5), mod("d", order=2)]),
                         ["modapi", "d", "c", "a"])

    def test_5_cycle_two(self):
        with self.assertRaises(L.OrderError) as cm:
            L.load_order([mod("modapi"), mod("a", load_before=["b"]), mod("b", load_before=["a"])])
        self.assertEqual(str(cm.exception),
                         "Mods must load in a circle: a -> b -> a. Remove one of their load_after / load_before / requires.")

    def test_6_load_after_not_chosen(self):
        self.assertEqual(order_ids([mod("modapi"), mod("a", load_after=["x"])]), ["modapi", "a"])

    def test_7_frogorians_mods(self):
        mods = [mod("modapi"), mod("tas", order=4), mod("practice", order=2), mod("uncapped_fps", order=1.5),
                mod("unlock_everything", order=1), mod("level_editor", order=3)]
        self.assertEqual(order_ids(mods), ["modapi", "unlock_everything", "uncapped_fps", "practice", "level_editor", "tas"])

    def test_8_load_before_core(self):
        with self.assertRaises(L.OrderError) as cm:
            L.load_order([mod("modapi"), mod("a", load_before=["modapi"])])
        self.assertEqual(str(cm.exception), "A can't load before Sir Fallen Mod API.")

    def test_9_cycle_three(self):
        with self.assertRaises(L.OrderError) as cm:
            L.load_order([mod("modapi"), mod("a", load_after=["c"]), mod("b", load_after=["a"]),
                          mod("c", load_after=["b"]), mod("d")])
        self.assertEqual(str(cm.exception),
                         "Mods must load in a circle: a -> b -> c -> a. Remove one of their load_after / load_before / requires.")

    def test_10_load_before(self):
        self.assertEqual(order_ids([mod("modapi"), mod("z", order=1), mod("y"), mod("x", load_before=["z"])]),
                         ["modapi", "x", "z", "y"])


class LoadOrderExtra(unittest.TestCase):
    def test_input_order_does_not_matter(self):
        a = [mod("modapi"), mod("b", load_after=["a"]), mod("a"), mod("c", order=0.5)]
        b = list(reversed(a))
        self.assertEqual(order_ids(a), order_ids(b))
        self.assertEqual(order_ids(a), ["modapi", "c", "a", "b"])

    def test_numbers_compare_as_numbers(self):
        self.assertEqual(order_ids([mod("modapi"), mod("a", order=10), mod("b", order=9)]), ["modapi", "b", "a"])

    def test_duplicate_edges_count_once(self):
        self.assertEqual(order_ids([mod("modapi"), mod("a", load_before=["b"]), mod("b", load_after=["a"], requires={"a": "*"})]),
                         ["modapi", "a", "b"])

    def test_cycle_found_downstream(self):
        # "a" is not in the cycle; the walk starts there and finds b <-> c.
        with self.assertRaises(L.OrderError) as cm:
            L.load_order([mod("modapi"), mod("a", load_after=["b"]), mod("b", load_after=["c"]), mod("c", load_after=["b"])])
        self.assertIn("b -> c -> b.", str(cm.exception))


VANILLA = [("Utils", "res://singletons/utils.gd"), ("Stats", "res://singletons/stats.gd")]


class AutoloadPlan(unittest.TestCase):
    def core(self):
        return {"id": "modapi", "autoloads": [
            {"name": "ModAPI", "path": "res://sfmods/modapi/mod_api.gd", "early": True},
            {"name": "TASManager", "path": "res://sfmods/modapi/stubs/tas_manager.gd", "stub": True},
        ], "extensions": [{"target": "res://singletons/stats.gd", "script": "res://sfmods/modapi/ext/singletons/stats.gd",
                           "autoload": "Stats"}]}

    def test_core_only(self):
        plan = L.autoload_plan([self.core()], VANILLA)
        self.assertEqual(plan, [
            ("SFBoot", "res://sfboot/boot.gd"),
            ("ModAPI", "res://sfmods/modapi/mod_api.gd"),
            ("Utils", "res://singletons/utils.gd"),
            ("Stats", "res://sfmods/modapi/ext/singletons/stats.gd"),
            ("TASManager", "res://sfmods/modapi/stubs/tas_manager.gd"),
        ])

    def test_last_link_of_an_autoload_wins(self):
        m = {"id": "x", "autoloads": [], "extensions": [
            {"target": "res://singletons/stats.gd", "script": "res://sfmods/x/ext/singletons/stats.gd", "autoload": "Stats"}]}
        plan = dict(L.autoload_plan([self.core(), m], VANILLA))
        self.assertEqual(plan["Stats"], "res://sfmods/x/ext/singletons/stats.gd")

    def test_real_replaces_stub_at_the_end(self):
        tas = {"id": "tas", "autoloads": [{"name": "TASManager", "path": "res://addons/tas/src/tas_manager.gd"}]}
        other = {"id": "other", "autoloads": [{"name": "Other", "path": "res://sfmods/other/o.gd"}]}
        plan = L.autoload_plan([self.core(), other, tas], VANILLA)
        self.assertEqual(plan[-2:], [("Other", "res://sfmods/other/o.gd"), ("TASManager", "res://addons/tas/src/tas_manager.gd")])

    def test_autoload_twice(self):
        a = {"id": "a", "autoloads": [{"name": "Thing", "path": "res://sfmods/a/t.gd"}]}
        b = {"id": "b", "autoloads": [{"name": "Thing", "path": "res://sfmods/b/t.gd"}]}
        with self.assertRaises(L.PlanError):
            L.autoload_plan([self.core(), a, b], VANILLA)

    def test_early_only_core(self):
        a = {"id": "a", "autoloads": [{"name": "Early", "path": "res://sfmods/a/e.gd", "early": True}]}
        with self.assertRaises(L.PlanError):
            L.autoload_plan([self.core(), a], VANILLA)

    def test_game_name_refused(self):
        a = {"id": "a", "autoloads": [{"name": "Utils", "path": "res://sfmods/a/u.gd"}]}
        with self.assertRaises(L.PlanError):
            L.autoload_plan([self.core(), a], VANILLA)

    def test_cfg_text_user_dir(self):
        text = L.override_cfg_text("; x", [("SFBoot", "res://sfboot/boot.gd")], VANILLA, "SirFallenModdedNext")
        self.assertIn('config/custom_user_dir_name="SirFallenModdedNext"', text)
        self.assertIn("Utils=null", text)
        self.assertIn('SFBoot="*res://sfboot/boot.gd"', text)


if __name__ == "__main__":
    unittest.main()
