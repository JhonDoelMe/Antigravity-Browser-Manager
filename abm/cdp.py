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
    if not 1024 <= int(port) <= 65535:
        return CDPStatus(False, "Некоректний порт.")
    url = f"http://127.0.0.1:{int(port)}/json/version"
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        browser = str(payload.get("Browser", "Chrome"))
        protocol = str(payload.get("Protocol-Version", ""))
        return CDPStatus(True, "CDP відповідає.", browser, protocol)
    except urllib.error.HTTPError as exc:
        return CDPStatus(False, f"HTTP-помилка CDP: {exc.code}")
    except (urllib.error.URLError, TimeoutError, OSError):
        return CDPStatus(False, "CDP недоступний. Запустіть Chrome і підтвердьте дозвіл.")
    except (json.JSONDecodeError, UnicodeDecodeError, AttributeError):
        return CDPStatus(False, "Chrome відповів у невідомому форматі.")
