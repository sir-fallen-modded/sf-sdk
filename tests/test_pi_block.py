"""publish / publish-manager --target pi is switched off until the launch
(PI_PUBLISH_BLOCKED, Frogorian 2026-12-13), even with SF_ALLOW_PI=1.

Run in WSL from sf-sdk:  python3 -m unittest discover -s tests -v
"""
import contextlib
import io
import os
import sys
import unittest
from unittest import mock

SDK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(SDK, "tools"))
import sfmod as S  # noqa: E402


class PiBlocked(unittest.TestCase):
    def test_blocked_until_launch(self):
        self.assertTrue(S.PI_PUBLISH_BLOCKED)

    def test_target_pi_refused_even_when_allowed(self):
        err = io.StringIO()
        with mock.patch.dict(os.environ, {"SF_ALLOW_PI": "1"}), contextlib.redirect_stderr(err):
            for args in (["--target", "pi"], ["--target=pi"]):
                with self.assertRaises(SystemExit):
                    S._target(args)
        self.assertIn("switched off until the public launch", err.getvalue())

    def test_local_still_works(self):
        self.assertEqual(S._target([]), "local")
        self.assertEqual(S._target(["--target", "local"]), "local")


if __name__ == "__main__":
    unittest.main()
