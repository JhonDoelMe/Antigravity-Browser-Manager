from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ChromeInfo:
    path: Path
    version: str


def candidate_chrome_paths() -> list[Path]:
    candidates: list[Path] = []
    env_vars = ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")
    for key in env_vars:
        base = os.environ.get(key)
        if base:
            candidates.append(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe")
    found = shutil.which("chrome") or shutil.which("chrome.exe")
    if found:
        candidates.append(Path(found))
    unique: list[Path] = []
    seen: set[str] = set()
    for item in candidates:
        normalized = str(item).lower()
        if normalized not in seen:
            seen.add(normalized)
            unique.append(item)
    return unique


def find_chrome(explicit_path: str | Path | None = None) -> Path | None:
    if explicit_path:
        path = Path(explicit_path).expanduser()
        return path if path.is_file() else None
    return next((p for p in candidate_chrome_paths() if p.is_file()), None)


def read_chrome_version(path: str | Path) -> str:
    """Read Windows file version using PowerShell; return 'Unknown' on failure."""
    exe = str(Path(path))
    script = (
        "(Get-Item -LiteralPath " + "'" + exe.replace("'", "''") +
        "').VersionInfo.ProductVersion"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=8, check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        value = result.stdout.strip()
        return value or "Unknown"
    except (OSError, subprocess.SubprocessError):
        return "Unknown"


def version_tuple(version: str) -> tuple[int, ...] | None:
    match = re.search(r"(\d+(?:\.\d+){0,3})", version)
    if not match:
        return None
    try:
        return tuple(int(part) for part in match.group(1).split("."))
    except ValueError:
        return None


def is_supported_for_antigravity(version: str, minimum: int = 144) -> bool | None:
    parsed = version_tuple(version)
    if parsed is None:
        return None
    return parsed[0] >= minimum


def build_chrome_args(
    port: int,
    user_data_dir: str | Path,
    start_url: str = "chrome://inspect/#remote-debugging",
) -> list[str]:
    if not 1024 <= int(port) <= 65535:
        raise ValueError("Invalid debugging port")
    return [
        f"--remote-debugging-port={int(port)}",
        "--remote-debugging-address=127.0.0.1",
        f"--user-data-dir={Path(user_data_dir)}",
        "--no-first-run",
        "--no-default-browser-check",
        start_url,
    ]


def launch_chrome(
    executable: str | Path,
    port: int,
    user_data_dir: str | Path,
    start_url: str = "chrome://inspect/#remote-debugging",
) -> subprocess.Popen:
    exe = Path(executable)
    if not exe.is_file():
        raise FileNotFoundError(f"Chrome executable not found: {exe}")
    profile = Path(user_data_dir)
    profile.mkdir(parents=True, exist_ok=True)
    args = [str(exe), *build_chrome_args(port, profile, start_url)]
    return subprocess.Popen(
        args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
    )
