"""Dated copies of the SQLite database (issue #12).

Taken before each import (sync, ingest, compare), before `ingest --rebuild` and
before a schema migration; never on ordinary requests. The copy goes through
SQLite's backup API, consistent even while the server has the database open.
Copies live next to the database, in `backups/` (data/backups/, ignored by Git);
only the KEEP most recent are kept.

    python -m riftlab.backup                     # copy now
    python -m riftlab.backup --list              # list the copies
    python -m riftlab.backup --restore <copy>    # put a copy back (the current base is saved first)
"""

from __future__ import annotations

import argparse
import os
import re
import sqlite3
import sys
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


def backup_database(
    db_path: Path | str, reason: str, *, keep: int | None = KEEP, now: datetime | None = None
) -> Path | None:
    """Copy the database to backups/riftlab-YYYYMMDD-HHMMSS-<reason>.db (local time), then
    delete the oldest copies beyond `keep` (None: delete nothing). None when there is nothing to save yet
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
    if keep is not None:
        prune(db_path, keep=keep)
    return target


def prune(db_path: Path | str, *, keep: int | None = None) -> list[Path]:
    """Delete the copies beyond the `keep` (default KEEP) most recent; a file that resists is left for next time."""
    removed = []
    for old in list_backups(db_path)[KEEP if keep is None else keep:]:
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


def restore(copy: Path | str, db_path: Path | str) -> Path | None:
    """Put a copy back in place of the database, under the import lock (never during an import).
    The current database is saved first (reason "restore"); returns that copy."""
    from riftlab.import_lock import import_lock

    copy = Path(copy)
    if not copy.is_file():
        raise BackupError(f"Copie introuvable : {copy}")
    try:
        check = sqlite3.connect(f"{copy.resolve().as_uri()}?mode=ro", uri=True)
        try:
            ok = check.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        finally:
            check.close()
    except sqlite3.Error:
        ok = False
    if not ok:
        raise BackupError(f"{copy.name} n'est pas une base SQLite valide : restauration annulée.")
    with import_lock("restauration de la base"):
        saved = backup_database(db_path, "restore", keep=None)  # the copy to restore must not be pruned now
        try:
            _copy(copy, Path(db_path))
        except sqlite3.Error as exc:
            raise BackupError(f"Restauration impossible ({exc}). La base d'avant est dans {saved}.") from exc
    prune(db_path)
    return saved


def main(argv: list[str] | None = None) -> int:
    from riftlab.db import DB_PATH
    from riftlab.import_lock import ImportBusy

    parser = argparse.ArgumentParser(prog="python -m riftlab.backup", description="Copies datées de la base.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--list", action="store_true", help="liste les copies, la plus récente d'abord")
    group.add_argument("--restore", metavar="COPIE", help="nom (ou chemin) de la copie à remettre en place")
    args = parser.parse_args(argv)
    try:
        if args.list:
            copies = list_backups(DB_PATH)
            for c in copies:
                print(f"{c.name}  ({c.stat().st_size / 1e6:.1f} Mo)")
            if not copies:
                print(f"Aucune copie dans {backup_dir(DB_PATH)}.")
        elif args.restore:
            copy = Path(args.restore)
            if not copy.is_file():
                copy = backup_dir(DB_PATH) / args.restore
            saved = restore(copy, DB_PATH)
            print(f"Base restaurée depuis {copy.name}.")
            if saved:
                print(f"La base d'avant est gardée dans {saved.name}.")
            print("Redémarre riftlab.serve s'il tournait.")
        else:
            made = backup_database(DB_PATH, "manual")
            print(f"Copie créée : {made}" if made else f"Pas de base à copier ({DB_PATH}).")
        return 0
    except (BackupError, ImportBusy) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
