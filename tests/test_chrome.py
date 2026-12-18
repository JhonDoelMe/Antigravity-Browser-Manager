import tempfile
import unittest
from pathlib import Path

from abm.chrome import (
    build_chrome_args, find_chrome, is_supported_for_antigravity, version_tuple,
)


class ChromeTests(unittest.TestCase):
    def test_version_tuple(self):
        self.assertEqual(version_tuple("Google Chrome 144.0.7559.0"), (144, 0, 7559, 0))
        self.assertIsNone(version_tuple("unknown"))

    def test_minimum_version(self):
        self.assertTrue(is_supported_for_antigravity("144.0.1"))
        self.assertFalse(is_supported_for_antigravity("143.0.1"))
        self.assertIsNone(is_supported_for_antigravity("Unknown"))

    def test_args_are_loopback_and_isolated(self):
        args = build_chrome_args(9222, "C:/isolated/profile")
        self.assertIn("--remote-debugging-address=127.0.0.1", args)
        self.assertIn("--remote-debugging-port=9222", args)
        self.assertTrue(any(x.startswith("--user-data-dir=") for x in args))

    def test_bad_port_rejected(self):
        with self.assertRaises(ValueError):
            build_chrome_args(80, "profile")

    def test_find_explicit_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "chrome.exe"
            exe.write_bytes(b"")
            self.assertEqual(find_chrome(exe), exe)
            self.assertIsNone(find_chrome(Path(tmp) / "missing.exe"))


if __name__ == "__main__":
    unittest.main()
