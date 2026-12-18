from __future__ import annotations

import os
import subprocess


def stop_process_tree(process: subprocess.Popen, timeout: float = 5.0) -> bool:
    """Stop only the process tree rooted at the Popen instance owned by this app."""
    if process.poll() is not None:
        return True

    if os.name == "nt":
        result = subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            capture_output=True, text=True, timeout=timeout, check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            pass
        return result.returncode == 0 or process.poll() is not None

    process.terminate()
    try:
        process.wait(timeout=timeout)
        return True
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=timeout)
        return True
