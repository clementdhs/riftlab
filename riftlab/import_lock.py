"""One Riot import at a time, across processes.

The rate limiter lives in each process: the server's sync and a `riftlab.compare`
run in a terminal would both spend the same API budget. A lock file holding the
owner's PID prevents that; a lock left by a dead process is taken over.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from riftlab.db import DATA_DIR

LOCK_FILE = DATA_DIR / "import.lock"


class ImportBusy(Exception):
    """Another import (sync, ingest or compare) is running."""


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        # os.kill(pid, 0) would terminate the process on Windows: ask the kernel instead.
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def holder(path: Path | None = None) -> dict | None:
    """The live owner of the lock ({pid, name, started_at}), or None."""
    path = path or LOCK_FILE
    try:
        info = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return info if _pid_alive(int(info.get("pid", 0))) else None


def busy_message(info: dict) -> str:
    return f"Un autre import est déjà en cours ({info.get('name', 'inconnu')}) : réessaie quand il sera fini."


@contextmanager
def import_lock(name: str, path: Path | None = None) -> Iterator[None]:
    """Hold the lock while importing; raise ImportBusy if a live process holds it."""
    path = path or LOCK_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"pid": os.getpid(), "name": name,
                          "started_at": datetime.now(UTC).isoformat(timespec="seconds")})
    for _ in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if (info := holder(path)) is not None:
                raise ImportBusy(busy_message(info)) from None
            path.unlink(missing_ok=True)  # left by a dead process
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(payload)
        break
    else:
        raise ImportBusy("Verrou d'import impossible à prendre : réessaie dans un instant.")
    try:
        yield
    finally:
        path.unlink(missing_ok=True)
