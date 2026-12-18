from __future__ import annotations

import http.client
import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

MAX_RESPONSE_BYTES = 65_536
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_LOOPBACK_OPENER = urllib.request.build_opener(
    urllib.request.ProxyHandler({}),
    _NoRedirectHandler(),
)


@dataclass(frozen=True)
class CDPStatus:
    connected: bool
    message: str
    browser: str = ""
    protocol_version: str = ""
    websocket_url: str = ""


def _normalize_port(port: object) -> int | None:
    if isinstance(port, (bool, float)):
        return None
    if isinstance(port, str):
        stripped = port.strip()
        if not stripped.isdigit():
            return None
        value = int(stripped)
    elif isinstance(port, int):
        value = port
    else:
        return None
    return value if 1024 <= value <= 65535 else None


def _is_loopback_ws_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(url)
    except ValueError:
        return False
    return parsed.scheme.lower() == "ws" and (parsed.hostname or "").lower() in _LOOPBACK_HOSTS


def is_port_in_use(port: int, timeout: float = 0.25) -> bool:
    normalized = _normalize_port(port)
    if normalized is None:
        return False
    try:
        with socket.create_connection(("127.0.0.1", normalized), timeout=timeout):
            return True
    except OSError:
        return False


def check_cdp(port: int, timeout: float = 1.0) -> CDPStatus:
    normalized_port = _normalize_port(port)
    if normalized_port is None:
        return CDPStatus(False, "Некоректний порт.")

    url = f"http://127.0.0.1:{normalized_port}/json/version"
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with _LOOPBACK_OPENER.open(request, timeout=timeout) as response:
            status_code = getattr(response, "status", 200)
            if isinstance(status_code, int) and status_code != 200:
                return CDPStatus(False, f"HTTP-помилка CDP: {status_code}")
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                return CDPStatus(False, "Відповідь CDP перевищує допустимий розмір.")
            payload = json.loads(raw.decode("utf-8"))

        if not isinstance(payload, dict):
            return CDPStatus(False, "Chrome CDP повернув некоректний формат.")

        browser = payload.get("Browser")
        protocol = payload.get("Protocol-Version")
        ws_url = payload.get("webSocketDebuggerUrl", "")
        if not isinstance(browser, str) or not browser.strip():
            return CDPStatus(False, "На порту немає підтвердженого Chrome CDP.")
        if not browser.lower().startswith(("chrome/", "headlesschrome/")):
            return CDPStatus(False, "На вказаному порту відповідає не Google Chrome.")
        if not isinstance(protocol, str) or not protocol.strip():
            return CDPStatus(False, "Відповідь Chrome не містить версії CDP.")
        if ws_url is not None and not isinstance(ws_url, str):
            return CDPStatus(False, "Некоректний webSocketDebuggerUrl у відповіді CDP.")
        clean_ws = (ws_url or "").strip()
        if clean_ws and not _is_loopback_ws_url(clean_ws):
            return CDPStatus(False, "Очікується локальний ws:// у відповіді CDP.")

        return CDPStatus(True, "CDP відповідає.", browser, protocol, clean_ws)
    except urllib.error.HTTPError as exc:
        return CDPStatus(False, f"HTTP-помилка CDP: {exc.code}")
    except (urllib.error.URLError, TimeoutError, OSError):
        return CDPStatus(False, "CDP недоступний. Запустіть Chrome і підтвердьте дозвіл.")
    except (http.client.HTTPException, json.JSONDecodeError, UnicodeDecodeError, AttributeError):
        return CDPStatus(False, "Chrome відповів у невідомому форматі.")
