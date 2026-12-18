from __future__ import annotations

import os
import subprocess


def stop_process_tree(process: subprocess.Popen, timeout: float = 5.0) -> bool:
    """Stop only the process tree rooted at the Popen instance owned by this app.

    Attempts graceful termination first to avoid Chrome's 'Restore pages?' prompt,
    then falls back to forceful termination if the process does not exit in time.
    """
    if process.poll() is not None:
        return True

    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        grace_timeout = max(0.5, min(timeout, timeout * 0.5))
        force_timeout = max(0.5, min(timeout, timeout * 0.5))
        try:
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=grace_timeout,
                check=False,
                creationflags=creationflags,
            )
            process.wait(timeout=grace_timeout)
            return True
        except subprocess.TimeoutExpired:
            pass

        returncode = 1
        try:
            result = subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=force_timeout,
                check=False,
                creationflags=creationflags,
            )
            returncode = result.returncode
            process.wait(timeout=force_timeout)
        except subprocess.TimeoutExpired:
            pass
        return returncode == 0 or process.poll() is not None

    process.terminate()
    try:
        process.wait(timeout=timeout)
        return True
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=timeout)
        return True
