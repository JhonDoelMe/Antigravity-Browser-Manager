import http.client
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from abm.cdp import (
    MAX_RESPONSE_BYTES, _NoRedirectHandler, check_cdp,
    detect_active_port_conflict, is_port_in_use,
)


class CDPTests(unittest.TestCase):
    def _mock_response(self, payload, status=200):
        response = MagicMock()
        raw = json.dumps(payload).encode() if not isinstance(payload, bytes) else payload
        response.__enter__.return_value.status = status
        response.__enter__.return_value.read.return_value = raw
        return response

    @patch("abm.cdp._LOOPBACK_OPENER.open")
    def test_connected(self, mocked):
        mocked.return_value = self._mock_response({
            "Browser": "Chrome/144.0.0.0",
            "Protocol-Version": "1.3",
            "webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/browser/abc",
        })
        result = check_cdp(9222)
        self.assertTrue(result.connected)
        self.assertEqual(result.browser, "Chrome/144.0.0.0")
        self.assertEqual(result.protocol_version, "1.3")
        self.assertEqual(result.websocket_url, "ws://127.0.0.1:9222/devtools/browser/abc")

    @patch("abm.cdp._LOOPBACK_OPENER.open")
    def test_missing_browser_field_is_not_cdp(self, mocked):
        mocked.return_value = self._mock_response({"foo": "bar"})
        result = check_cdp(9222)
        self.assertFalse(result.connected)
        self.assertIn("Chrome CDP", result.message)

    @patch("abm.cdp._LOOPBACK_OPENER.open")
    def test_non_chrome_service_is_rejected(self, mocked):
        mocked.return_value = self._mock_response({
            "Browser": "Firefox/123.0",
            "Protocol-Version": "1.3",
        })
        result = check_cdp(9222)
        self.assertFalse(result.connected)
        self.assertIn("не Google Chrome", result.message)

    @patch("abm.cdp._LOOPBACK_OPENER.open")
    def test_missing_protocol_version_is_rejected(self, mocked):
        mocked.return_value = self._mock_response({"Browser": "Chrome/144.0.0.0"})
        result = check_cdp(9222)
        self.assertFalse(result.connected)
        self.assertIn("версії CDP", result.message)

    @patch("abm.cdp._LOOPBACK_OPENER.open")
    def test_invalid_websocket_scheme_rejected(self, mocked):
        mocked.return_value = self._mock_response({
            "Browser": "Chrome/144.0.0.0",
            "Protocol-Version": "1.3",
            "webSocketDebuggerUrl": "http://127.0.0.1:9222/ws",
        })
        result = check_cdp(9222)
        self.assertFalse(result.connected)
        self.assertIn("ws://", result.message)

    @patch("abm.cdp._LOOPBACK_OPENER.open")
    def test_non_loopback_websocket_host_rejected(self, mocked):
        mocked.return_value = self._mock_response({
            "Browser": "Chrome/144.0.0.0",
            "Protocol-Version": "1.3",
            "webSocketDebuggerUrl": "ws://evil.example:9222/devtools/browser/abc",
        })
        result = check_cdp(9222)
        self.assertFalse(result.connected)
        self.assertIn("локальний ws://", result.message)

    @patch("abm.cdp._LOOPBACK_OPENER.open", side_effect=http.client.BadStatusLine("garbage"))
    def test_malformed_http_exception_handled(self, _mocked):
        result = check_cdp(9222)
        self.assertFalse(result.connected)
        self.assertIn("невідомому форматі", result.message)

    @patch("abm.cdp._LOOPBACK_OPENER.open")
    def test_oversized_response_rejected(self, mocked):
        mocked.return_value = self._mock_response(b"{" + b"a" * (MAX_RESPONSE_BYTES + 10))
        result = check_cdp(9222)
        self.assertFalse(result.connected)
        self.assertIn("розмір", result.message.lower())

    @patch("abm.cdp._LOOPBACK_OPENER.open")
    def test_non_200_status_rejected(self, mocked):
        mocked.return_value = self._mock_response({"Browser": "Chrome/144.0.0.0"}, status=503)
        result = check_cdp(9222)
        self.assertFalse(result.connected)
        self.assertIn("503", result.message)

    def test_no_redirect_handler_blocks_redirects(self):
        handler = _NoRedirectHandler()
        self.assertIsNone(handler.redirect_request(None, None, 302, "Found", {}, "http://evil.example/"))

    def test_invalid_port(self):
        result = check_cdp(80)
        self.assertFalse(result.connected)
        self.assertIn("порт", result.message.lower())

    def test_bool_and_float_port_rejected(self):
        for bad in (True, False, 9222.5, "9222.5"):
            with self.subTest(port=bad):
                result = check_cdp(bad)  # type: ignore[arg-type]
                self.assertFalse(result.connected)
                self.assertIn("порт", result.message.lower())

    def test_non_numeric_port(self):
        result = check_cdp("not-a-port")
        self.assertFalse(result.connected)
        self.assertIn("порт", result.message.lower())

    @patch("abm.cdp.socket.create_connection")
    def test_is_port_in_use_true(self, mocked):
        mocked.return_value.__enter__.return_value = object()
        self.assertTrue(is_port_in_use(9222))

    @patch("abm.cdp.socket.create_connection", side_effect=OSError("refused"))
    def test_is_port_in_use_false(self, mocked):
        self.assertFalse(is_port_in_use(9222))

    def test_active_port_conflict_detected_on_uuid_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            active_port = Path(tmp) / "DevToolsActivePort"
            active_port.write_text("9222\n/devtools/browser/stale-uuid\n", encoding="utf-8")
            warning = detect_active_port_conflict(
                9222,
                "ws://127.0.0.1:9222/devtools/browser/live-uuid",
                active_port_file=active_port,
            )
            self.assertIsNotNone(warning)
            self.assertIn("--browser-url=http://127.0.0.1:9222", warning)
            self.assertIn("404", warning)

    def test_active_port_no_conflict_when_uuid_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            active_port = Path(tmp) / "DevToolsActivePort"
            active_port.write_text("9222\n/devtools/browser/same-uuid\n", encoding="utf-8")
            warning = detect_active_port_conflict(
                9222,
                "ws://127.0.0.1:9222/devtools/browser/same-uuid",
                active_port_file=active_port,
            )
            self.assertIsNone(warning)

    def test_active_port_no_conflict_on_different_port_or_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing"
            self.assertIsNone(
                detect_active_port_conflict(9222, "ws://127.0.0.1:9222/devtools/browser/a", missing)
            )
            active_port = Path(tmp) / "DevToolsActivePort"
            active_port.write_text("9223\n/devtools/browser/other\n", encoding="utf-8")
            self.assertIsNone(
                detect_active_port_conflict(9222, "ws://127.0.0.1:9222/devtools/browser/a", active_port)
            )

    def test_active_port_handles_malformed_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            active_port = Path(tmp) / "DevToolsActivePort"
            active_port.write_text("not-valid", encoding="utf-8")
            self.assertIsNone(
                detect_active_port_conflict(9222, "ws://127.0.0.1:9222/devtools/browser/a", active_port)
            )


if __name__ == "__main__":
    unittest.main()
