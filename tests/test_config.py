import tempfile
import unittest
from pathlib import Path

from abm.config import AppConfig, list_profiles, profile_dir


class ConfigTests(unittest.TestCase):
    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            original = AppConfig(
                port=9333,
                profile_name="QA",
                chrome_path="C:/chrome.exe",
                start_url="https://example.com",
            )
            original.save(path)
            loaded = AppConfig.load(path)
            self.assertEqual(loaded.port, 9333)
            self.assertEqual(loaded.profile_name, "QA")
            self.assertEqual(loaded.chrome_path, "C:/chrome.exe")
            self.assertEqual(loaded.start_url, "https://example.com")

    def test_invalid_port_rejected(self):
        for bad in (80, True, 9222.9, "9222.9"):
            with self.subTest(port=bad):
                with self.assertRaises(ValueError):
                    AppConfig(port=bad).validate()  # type: ignore[arg-type]

    def test_invalid_profile_rejected(self):
        for bad in ("../outside", "", "   ", "CON", "nul.txt", "bad.", "a" * 41, "a/b"):
            with self.subTest(profile=bad):
                with self.assertRaises(ValueError):
                    AppConfig(profile_name=bad).validate()

    def test_invalid_start_url_rejected(self):
        for bad in ("javascript:alert(1)", "https://example.com\x00bad", "http://", "http://a\nb"):
            with self.subTest(url=bad):
                with self.assertRaises(ValueError):
                    AppConfig(start_url=bad).validate()

    def test_profile_is_under_base_and_trimmed(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = profile_dir("  Testing  ", Path(tmp))
            self.assertEqual(result, (Path(tmp) / "Testing").resolve())

    def test_list_profiles_discovers_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "CustomQA").mkdir()
            (base / "Work").mkdir()
            (base / "not-a-dir.txt").write_text("x", encoding="utf-8")
            items = list_profiles(base)
            self.assertIn("Default", items)
            self.assertIn("CustomQA", items)
            self.assertIn("Work", items)
            self.assertNotIn("not-a-dir.txt", items)

    def test_load_handles_corrupt_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text("{not-json", encoding="utf-8")
            loaded = AppConfig.load(path)
            self.assertEqual(loaded.port, 9222)
            self.assertEqual(loaded.profile_name, "Default")


if __name__ == "__main__":
    unittest.main()
