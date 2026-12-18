from __future__ import annotations

import ctypes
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


class _VS_FIXEDFILEINFO(ctypes.Structure):
    _fields_ = [
        ("dwSignature", ctypes.c_uint32),
        ("dwStrucVersion", ctypes.c_uint32),
        ("dwFileVersionMS", ctypes.c_uint32),
        ("dwFileVersionLS", ctypes.c_uint32),
        ("dwProductVersionMS", ctypes.c_uint32),
        ("dwProductVersionLS", ctypes.c_uint32),
        ("dwFileFlagsMask", ctypes.c_uint32),
        ("dwFileFlags", ctypes.c_uint32),
        ("dwFileOS", ctypes.c_uint32),
        ("dwFileType", ctypes.c_uint32),
        ("dwFileSubtype", ctypes.c_uint32),
        ("dwFileDateMS", ctypes.c_uint32),
        ("dwFileDateLS", ctypes.c_uint32),
    ]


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


def _read_version_winapi(exe_path: str) -> str | None:
    """Read PE ProductVersion/FileVersion directly via version.dll without spawning a process."""
    if os.name != "nt":
        return None
    try:
        version_dll = ctypes.windll.version
        handle = ctypes.c_uint32(0)
        size = version_dll.GetFileVersionInfoSizeW(exe_path, ctypes.byref(handle))
        if not size:
            return None
        buffer = ctypes.create_string_buffer(size)
        if not version_dll.GetFileVersionInfoW(exe_path, 0, size, buffer):
            return None
        pointer = ctypes.c_void_p()
        length = ctypes.c_uint(0)
        if not version_dll.VerQueryValueW(
            buffer, "\\", ctypes.byref(pointer), ctypes.byref(length)
        ):
            return None
        if not pointer.value or length.value < ctypes.sizeof(_VS_FIXEDFILEINFO):
            return None
        info = ctypes.cast(pointer, ctypes.POINTER(_VS_FIXEDFILEINFO)).contents
        if info.dwSignature != 0xFEEF04BD:
            return None
        if info.dwProductVersionMS or info.dwProductVersionLS:
            ms, ls = info.dwProductVersionMS, info.dwProductVersionLS
        else:
            ms, ls = info.dwFileVersionMS, info.dwFileVersionLS
        return f"{ms >> 16}.{ms & 0xFFFF}.{ls >> 16}.{ls & 0xFFFF}"
    except (AttributeError, OSError, ValueError):
        return None


def read_chrome_version(path: str | Path) -> str:
    """Read Chrome executable version via WinAPI, falling back to 'Unknown'."""
    exe = Path(path)
    if not exe.is_file():
        return "Unknown"
    direct = _read_version_winapi(str(exe))
    if direct:
        return direct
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
    from .config import _validate_port, _validate_start_url

    normalized_port = _validate_port(port)
    clean_url = _validate_start_url(start_url)
    return [
        f"--remote-debugging-port={normalized_port}",
        "--remote-debugging-address=127.0.0.1",
        f"--user-data-dir={Path(user_data_dir)}",
        "--no-first-run",
        "--no-default-browser-check",
        clean_url,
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
