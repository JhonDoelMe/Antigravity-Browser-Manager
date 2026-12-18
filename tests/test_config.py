import json
import tempfile
import unittest
from pathlib import Path

from abm.config import AppConfig, profile_dir


class ConfigTests(unittest.TestCase):
    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            original = AppConfig(port=9333, profile_name="QA", chrome_path="C:/chrome.exe")
            original.save(path)
            loaded = AppConfig.load(path)
            self.assertEqual(loaded.port, 9333)
            self.assertEqual(loaded.profile_name, "QA")
            self.assertEqual(loaded.chrome_path, "C:/chrome.exe")

    def test_invalid_port_rejected(self):
        with self.assertRaises(ValueError):
            AppConfig(port=80).validate()

    def test_invalid_profile_rejected(self):
        with self.assertRaises(ValueError):
            AppConfig(profile_name="../outside").validate()

    def test_profile_is_under_base(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = profile_dir("Testing", Path(tmp))
            self.assertEqual(result, Path(tmp) / "Testing")


if __name__ == "__main__":
    unittest.main()
