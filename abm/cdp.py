from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass


@dataclass(frozen=True)
class CDPStatus:
    connected: bool
    message: str
    browser: str = ""
    protocol_version: str = ""


def check_cdp(port: int, timeout: float = 1.5) -> CDPStatus:
    try:
        normalized_port = int(port)
    except (TypeError, ValueError):
        return CDPStatus(False, "Некоректний порт.")

    if not 1024 <= normalized_port <= 65535:
        return CDPStatus(False, "Некоректний порт.")

    url = f"http://127.0.0.1:{normalized_port}/json/version"
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))

        if not isinstance(payload, dict):
            return CDPStatus(False, "Chrome CDP повернув некоректний формат.")

        browser = payload.get("Browser")
        protocol = payload.get("Protocol-Version")
        if not isinstance(browser, str) or not browser.strip():
            return CDPStatus(False, "На порту немає підтвердженого Chrome CDP.")
        if not browser.lower().startswith(("chrome/", "headlesschrome/")):
            return CDPStatus(False, "На вказаному порту відповідає не Google Chrome.")
        if not isinstance(protocol, str) or not protocol.strip():
            return CDPStatus(False, "Відповідь Chrome не містить версії CDP.")

        return CDPStatus(True, "CDP відповідає.", browser, protocol)
    except urllib.error.HTTPError as exc:
        return CDPStatus(False, f"HTTP-помилка CDP: {exc.code}")
    except (urllib.error.URLError, TimeoutError, OSError):
        return CDPStatus(False, "CDP недоступний. Запустіть Chrome і підтвердьте дозвіл.")
    except (json.JSONDecodeError, UnicodeDecodeError, AttributeError):
        return CDPStatus(False, "Chrome відповів у невідомому форматі.")
