from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class ToolStatus:
    node_path: str | None
    node_version: str
    npx_path: str | None

    @property
    def ready(self) -> bool:
        return bool(self.node_path and self.npx_path)

    def summary(self) -> str:
        if self.ready:
            ver = self.node_version or "OK"
            return f"Node.js {ver} + npx: готово"
        missing: list[str] = []
        if not self.node_path:
            missing.append("Node.js")
        if not self.npx_path:
            missing.append("npx")
        return f"Не знайдено в PATH: {', '.join(missing)}"


def _read_version(executable: str, timeout: float = 3.0) -> str:
    try:
        result = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
        pass
    return ""


def check_node_env() -> ToolStatus:
    node_path = shutil.which("node")
    npx_path = shutil.which("npx")
    node_version = _read_version(node_path) if node_path else ""
    return ToolStatus(node_path=node_path, node_version=node_version, npx_path=npx_path)
