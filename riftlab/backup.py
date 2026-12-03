"""Dated copies of the SQLite database (issue #12).

Taken before each import (sync, ingest, compare), before `ingest --rebuild` and
before a schema migration; never on ordinary requests. The copy goes through
SQLite's backup API, consistent even while the server has the database open.
Copies live next to the database, in `backups/` (data/backups/, ignored by Git);
only the KEEP most recent are kept.
"""

from __future__ import annotations

import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path

KEEP = 10
BACKUP_DIRNAME = "backups"
_NAME = re.compile(r"^riftlab-\d{8}-\d{6}-[a-z]+(-\d+)?\.db$")


class BackupError(Exception):
    """The copy could not be made: the caller must not modify the database."""


def backup_dir(db_path: Path | str) -> Path:
    return Path(db_path).parent / BACKUP_DIRNAME


def list_backups(db_path: Path | str) -> list[Path]:
    """Copies of this database, most recent first."""
    folder = backup_dir(db_path)
    if not folder.is_dir():
        return []
    return sorted((p for p in folder.iterdir() if _NAME.match(p.name)), key=lambda p: p.name, reverse=True)


def backup_database(db_path: Path | str, reason: str, *, keep: int = KEEP, now: datetime | None = None) -> Path | None:
    """Copy the database to backups/riftlab-YYYYMMDD-HHMMSS-<reason>.db (local time), then
    delete the oldest copies beyond `keep`. None when there is nothing to save yet
    (in-memory or missing database). Raises BackupError if the copy fails."""
    if str(db_path) == ":memory:" or not Path(db_path).is_file():
        return None
    if not re.fullmatch(r"[a-z]+", reason):
        raise ValueError(f"invalid backup reason: {reason!r}")
    folder = backup_dir(db_path)
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    target = folder / f"riftlab-{stamp}-{reason}.db"
    n = 2
    while target.exists():  # same reason twice in one second
        target = folder / f"riftlab-{stamp}-{reason}-{n}.db"
        n += 1
    tmp = target.with_name(target.name + ".tmp")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        _copy(Path(db_path), tmp)
        os.replace(tmp, target)  # a copy cut short never looks like a good one
    except (sqlite3.Error, OSError) as exc:
        tmp.unlink(missing_ok=True)
        raise BackupError(f"Sauvegarde de la base impossible ({type(exc).__name__} : {exc}).") from exc
    prune(db_path, keep=keep)
    return target


def prune(db_path: Path | str, *, keep: int = KEEP) -> list[Path]:
    """Delete the copies beyond the `keep` most recent; a file that resists is left for next time."""
    removed = []
    for old in list_backups(db_path)[keep:]:
        try:
            old.unlink()
            removed.append(old)
        except OSError:
            pass
    return removed


def _copy(source: Path, target: Path) -> None:
    src = sqlite3.connect(source, timeout=30)  # waits for a writer to finish its transaction
    try:
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
