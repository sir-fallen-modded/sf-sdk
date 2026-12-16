"""The scanner vendored into tools/sfscan (sfmod vendor-scanner, SPEC 11.1).

Run in WSL from sf-sdk:  python3 -m unittest discover -s tests -v
"""
import hashlib
import importlib.util
import os
import sys
import unittest
from unittest import mock

SDK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(SDK)
sys.path.insert(0, os.path.join(SDK, "tools"))
import sfmod as S  # noqa: E402

VENDORED = os.path.join(SDK, "tools", "sfscan")
INDEX_SCANNER = os.path.join(WORKSPACE, "sf-mod-manager", "index", "scanner")


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


@unittest.skipUnless(os.path.isfile(os.path.join(VENDORED, "VENDORED.txt")), "nothing vendored")
class Vendored(unittest.TestCase):
    def test_files_match_recorded_hashes(self):
        rec = S.vendored_hashes()
        self.assertEqual(sorted(rec), sorted(S.SCANNER_FILES))
        for f, h in rec.items():
            self.assertEqual(sha(os.path.join(VENDORED, f)), h, f)

    @unittest.skipUnless(os.path.isfile(os.path.join(INDEX_SCANNER, "sfscan.py")), "no sf-mod-manager/index next door")
    def test_matches_the_index_repo(self):
        for f in S.SCANNER_FILES:
            src = S.scanner_source(f)
            self.assertIsNotNone(src, f)
            self.assertEqual(hashlib.sha256(src).hexdigest(), sha(os.path.join(VENDORED, f)),
                             "%s: tools/sfscan is out of date; run `sfmod vendor-scanner`" % f)

    def test_index_first_then_vendored(self):
        self.assertEqual(S.scanner_dirs(), [os.path.join(S.INDEX_REPO, "scanner"), VENDORED])
        with mock.patch.object(S, "INDEX_REPO", os.path.join(WORKSPACE, "no-such-index")):
            found = [d for d in S.scanner_dirs() if os.path.isfile(os.path.join(d, "sfscan.py"))]
        self.assertEqual(found[0], VENDORED)

    def test_vendored_copy_loads_and_scans(self):
        spec = importlib.util.spec_from_file_location("sfscan_vendored_test", os.path.join(VENDORED, "sfscan.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        core = os.path.join(WORKSPACE, "mods", "unlock_everything")
        if os.path.isdir(core):
            r = mod.scan_path(core)
            self.assertIn("findings", r)


if __name__ == "__main__":
    unittest.main()
