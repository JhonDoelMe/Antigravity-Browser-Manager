from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

APP_DIR_NAME = "AntigravityBrowserManager"


def app_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / APP_DIR_NAME
    return Path.home() / "AppData" / "Local" / APP_DIR_NAME


@dataclass
class AppConfig:
    port: int = 9222
    profile_name: str = "Default"
    chrome_path: str = ""
    start_url: str = "chrome://inspect/#remote-debugging"

    def validate(self) -> None:
        if not 1024 <= int(self.port) <= 65535:
            raise ValueError("Порт має бути в діапазоні 1024–65535.")
        name = self.profile_name.strip()
        if not name or name in {".", ".."}:
            raise ValueError("Назва профілю не може бути порожньою.")
        if any(ch in name for ch in '<>:"/\\|?*'):
            raise ValueError("Назва профілю містить недопустимі символи.")
        if len(name) > 40:
            raise ValueError("Назва профілю має містити не більше 40 символів.")

    @classmethod
    def load(cls, path: Path | None = None) -> "AppConfig":
        target = path or app_data_dir() / "settings.json"
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
            cfg = cls(**{k: raw[k] for k in ("port", "profile_name", "chrome_path", "start_url") if k in raw})
            cfg.validate()
            return cfg
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return cls()

    def save(self, path: Path | None = None) -> Path:
        self.validate()
        target = path or app_data_dir() / "settings.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
        return target


def profile_dir(profile_name: str, base: Path | None = None) -> Path:
    cfg = AppConfig(profile_name=profile_name)
    cfg.validate()
    return (base or app_data_dir() / "ChromeProfiles") / profile_name
