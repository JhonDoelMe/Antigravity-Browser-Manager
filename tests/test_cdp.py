import json
import unittest
from unittest.mock import patch, MagicMock

from abm.cdp import check_cdp


class CDPTests(unittest.TestCase):
    @patch("abm.cdp.urllib.request.urlopen")
    def test_connected(self, mocked):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({
            "Browser": "Chrome/144.0.0.0",
            "Protocol-Version": "1.3",
        }).encode()
        mocked.return_value = response
        result = check_cdp(9222)
        self.assertTrue(result.connected)
        self.assertEqual(result.browser, "Chrome/144.0.0.0")

    def test_invalid_port(self):
        result = check_cdp(80)
        self.assertFalse(result.connected)
        self.assertIn("порт", result.message.lower())


if __name__ == "__main__":
    unittest.main()
