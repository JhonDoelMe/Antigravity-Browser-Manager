import json
import unittest
from unittest.mock import patch, MagicMock

from abm.cdp import check_cdp


class CDPTests(unittest.TestCase):
    def _mock_response(self, payload):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps(payload).encode()
        return response

    @patch("abm.cdp.urllib.request.urlopen")
    def test_connected(self, mocked):
        mocked.return_value = self._mock_response({
            "Browser": "Chrome/144.0.0.0",
            "Protocol-Version": "1.3",
        })
        result = check_cdp(9222)
        self.assertTrue(result.connected)
        self.assertEqual(result.browser, "Chrome/144.0.0.0")
        self.assertEqual(result.protocol_version, "1.3")

    @patch("abm.cdp.urllib.request.urlopen")
    def test_missing_browser_field_is_not_cdp(self, mocked):
        mocked.return_value = self._mock_response({"foo": "bar"})
        result = check_cdp(9222)
        self.assertFalse(result.connected)
        self.assertIn("Chrome CDP", result.message)

    @patch("abm.cdp.urllib.request.urlopen")
    def test_non_chrome_service_is_rejected(self, mocked):
        mocked.return_value = self._mock_response({
            "Browser": "Firefox/123.0",
            "Protocol-Version": "1.3",
        })
        result = check_cdp(9222)
        self.assertFalse(result.connected)
        self.assertIn("не Google Chrome", result.message)

    @patch("abm.cdp.urllib.request.urlopen")
    def test_missing_protocol_version_is_rejected(self, mocked):
        mocked.return_value = self._mock_response({"Browser": "Chrome/144.0.0.0"})
        result = check_cdp(9222)
        self.assertFalse(result.connected)
        self.assertIn("версії CDP", result.message)

    def test_invalid_port(self):
        result = check_cdp(80)
        self.assertFalse(result.connected)
        self.assertIn("порт", result.message.lower())

    def test_non_numeric_port(self):
        result = check_cdp("not-a-port")
        self.assertFalse(result.connected)
        self.assertIn("порт", result.message.lower())


if __name__ == "__main__":
    unittest.main()
