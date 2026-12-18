from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

APP_DIR_NAME = "AntigravityBrowserManager"
DEFAULT_START_URL = "chrome://inspect/#remote-debugging"
DEFAULT_PROFILES = ("Default", "Development", "Testing")
_ALLOWED_URL_SCHEMES = ("chrome://", "http://", "https://", "about:")
_WINDOWS_RESERVED_NAMES = frozenset({
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
})


def app_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / APP_DIR_NAME
    return Path.home() / "AppData" / "Local" / APP_DIR_NAME


def profiles_root(base: Path | None = None) -> Path:
    return base if base is not None else app_data_dir() / "ChromeProfiles"


def _validate_port(port: object) -> int:
    if isinstance(port, (bool, float)):
        raise ValueError("Порт має бути цілим числом у діапазоні 1024–65535.")
    if isinstance(port, str):
        stripped = port.strip()
        if not stripped.isdigit():
            raise ValueError("Порт має бути цілим числом у діапазоні 1024–65535.")
        value = int(stripped)
    elif isinstance(port, int):
        value = port
    else:
        raise ValueError("Порт має бути цілим числом у діапазоні 1024–65535.")
    if not 1024 <= value <= 65535:
        raise ValueError("Порт має бути в діапазоні 1024–65535.")
    return value


def _validate_profile_name(profile_name: object) -> str:
    if not isinstance(profile_name, str):
        raise ValueError("Назва профілю має бути рядком.")
    name = profile_name.strip()
    if not name or name in {".", ".."}:
        raise ValueError("Назва профілю не може бути порожньою.")
    if name.endswith("."):
        raise ValueError("Назва профілю не може закінчуватися крапкою.")
    if any(ch in name for ch in '<>:"/\\|?*') or any(ord(ch) < 32 for ch in name):
        raise ValueError("Назва профілю містить недопустимі символи.")
    stem = name.split(".", 1)[0].upper()
    if stem in _WINDOWS_RESERVED_NAMES:
        raise ValueError(f"Назва профілю «{name}» зарезервована в Windows.")
    if len(name) > 40:
        raise ValueError("Назва профілю має містити не більше 40 символів.")
    return name


def _validate_start_url(start_url: object) -> str:
    if not isinstance(start_url, str):
        raise ValueError("Стартовий URL має бути рядком.")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in start_url):
        raise ValueError("Стартовий URL містить недопустимі керуючі символи.")
    url = start_url.strip()
    if not url:
        return DEFAULT_START_URL
    lower = url.lower()
    if not lower.startswith(_ALLOWED_URL_SCHEMES):
        raise ValueError(
            "Стартовий URL має починатися з chrome://, http://, https:// або about:."
        )
    if lower.startswith(("http://", "https://", "chrome://")):
        from urllib.parse import urlparse
        parsed = urlparse(url)
        if not parsed.netloc:
            raise ValueError("Стартовий URL має містити коректний хост.")
    return url


@dataclass
class AppConfig:
    port: int = 9222
    profile_name: str = "Default"
    chrome_path: str = ""
    start_url: str = DEFAULT_START_URL

    def validate(self) -> None:
        self.port = _validate_port(self.port)
        self.profile_name = _validate_profile_name(self.profile_name)
        if not isinstance(self.chrome_path, str):
            raise ValueError("Шлях до Chrome має бути рядком.")
        self.chrome_path = self.chrome_path.strip()
        self.start_url = _validate_start_url(self.start_url)

    @classmethod
    def load(cls, path: Path | None = None) -> "AppConfig":
        target = path or app_data_dir() / "settings.json"
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return cls()
            cfg = cls(
                **{
                    k: raw[k]
                    for k in ("port", "profile_name", "chrome_path", "start_url")
                    if k in raw
                }
            )
            cfg.validate()
            return cfg
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return cls()

    def save(self, path: Path | None = None) -> Path:
        self.validate()
        target = path or app_data_dir() / "settings.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(asdict(self), indent=2, ensure_ascii=False)
        fd, tmp_name = tempfile.mkstemp(
            prefix=".settings-", suffix=".tmp", dir=str(target.parent)
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
            os.replace(tmp_name, target)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        return target


def profile_dir(profile_name: str, base: Path | None = None) -> Path:
    clean_name = _validate_profile_name(profile_name)
    root = profiles_root(base).resolve()
    target = (root / clean_name).resolve()
    if target.parent != root:
        raise ValueError("Шлях профілю виходить за межі дозволеної директорії.")
    return target


def list_profiles(base: Path | None = None) -> list[str]:
    names: list[str] = list(DEFAULT_PROFILES)
    seen = {n.lower() for n in names}
    root = profiles_root(base)
    if root.is_dir():
        try:
            for entry in sorted(root.iterdir(), key=lambda p: p.name.lower()):
                if entry.is_dir() and entry.name.lower() not in seen:
                    try:
                        clean = _validate_profile_name(entry.name)
                    except ValueError:
                        continue
                    names.append(clean)
                    seen.add(clean.lower())
        except OSError:
            pass
    return names
