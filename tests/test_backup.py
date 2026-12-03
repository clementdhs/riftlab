"""Database backups (issue #12): always on temporary databases, never data/riftlab.db."""

import sqlite3
from datetime import datetime, timedelta

import pytest

from riftlab import backup, db

T0 = datetime(2026, 12, 3, 21, 45, 1)


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "riftlab.db"
    conn = db.connect(path)
    db.upsert_player(conn, "puuid-01", "Player01#TEST", is_me=True)
    conn.close()
    return path


def players(path):
    conn = sqlite3.connect(path)
    try:
        return [row[0] for row in conn.execute("SELECT puuid FROM players")]
    finally:
        conn.close()


def test_copy_is_dated_and_readable(db_path):
    copy = backup.backup_database(db_path, "sync", now=T0)
    assert copy == db_path.parent / "backups" / "riftlab-20261203-214501-sync.db"
    assert players(copy) == ["puuid-01"]
    assert not list(copy.parent.glob("*.tmp"))


def test_copy_while_the_database_is_open(db_path):
    conn = db.connect(db_path)  # like the running server
    conn.execute("BEGIN")
    conn.execute("INSERT INTO players (puuid, riot_id) VALUES ('puuid-02', 'Other#TEST')")
    copy = backup.backup_database(db_path, "sync", now=T0)
    conn.rollback()
    conn.close()
    assert players(copy) == ["puuid-01"]  # the uncommitted write is not in the copy


def test_only_the_most_recent_copies_are_kept(db_path):
    for i in range(5):
        backup.backup_database(db_path, "ingest", keep=3, now=T0 + timedelta(minutes=i))
    names = [p.name for p in backup.list_backups(db_path)]
    assert names == ["riftlab-20261203-214901-ingest.db", "riftlab-20261203-214801-ingest.db",
                     "riftlab-20261203-214701-ingest.db"]


def test_same_second_does_not_overwrite(db_path):
    first = backup.backup_database(db_path, "sync", now=T0)
    second = backup.backup_database(db_path, "sync", now=T0)
    assert first != second and first.exists() and second.exists()


def test_other_files_in_the_folder_are_left_alone(db_path):
    folder = db_path.parent / "backups"
    folder.mkdir()
    (folder / "my-copy.db").write_bytes(b"")
    backup.backup_database(db_path, "sync", keep=1, now=T0)
    backup.backup_database(db_path, "sync", keep=1, now=T0 + timedelta(minutes=1))
    assert sorted(p.name for p in folder.iterdir()) == ["my-copy.db", "riftlab-20261203-214601-sync.db"]


def test_nothing_to_save_yet(tmp_path):
    assert backup.backup_database(tmp_path / "missing.db", "sync") is None
    assert backup.backup_database(":memory:", "sync") is None
    assert not (tmp_path / "backups").exists()


def test_failure_raises_and_leaves_no_partial_copy(db_path, monkeypatch):
    def broken(source, target):
        target.write_bytes(b"partial")
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(backup, "_copy", broken)
    with pytest.raises(backup.BackupError, match="Sauvegarde de la base impossible"):
        backup.backup_database(db_path, "sync", now=T0)
    assert list((db_path.parent / "backups").iterdir()) == []


class FakeClient:
    def __init__(self, *args):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def cli(db_path, monkeypatch):
    """ingest/compare command lines on a temporary database, with a fake client and no API."""
    from types import SimpleNamespace

    from riftlab import compare, ingest

    settings = SimpleNamespace(api_key="x", platform="euw1", region="europe", riot_id="Player01#TEST",
                               game_name="Player01", tag_line="TEST")
    monkeypatch.setattr(db, "DB_PATH", db_path)
    for module in (ingest, compare):
        monkeypatch.setattr(module, "load_settings", lambda: settings)
        monkeypatch.setattr(module, "RiotClient", FakeClient)
    return ingest, compare


def broken_backup(db_path, reason):
    raise backup.BackupError("Sauvegarde de la base impossible (OSError : disque plein).")


def test_compare_backs_up_first(cli, db_path, monkeypatch):
    _, compare = cli
    seen = []

    def run(client, conn, **kwargs):
        seen.append([p.name for p in backup.list_backups(db_path)])
        raise compare.RiotApiError("stop")

    monkeypatch.setattr(compare, "run_comparison", run)
    assert compare.main([]) == 1
    assert len(seen[0]) == 1 and seen[0][0].endswith("-compare.db")


@pytest.mark.parametrize("module", ["ingest", "compare"])
def test_failed_backup_cancels_the_import(cli, monkeypatch, capsys, module):
    ingest, compare = cli
    mod = ingest if module == "ingest" else compare
    monkeypatch.setattr(backup, "backup_database", broken_backup)
    monkeypatch.setattr(mod, "ingest" if module == "ingest" else "run_comparison",
                        lambda *a, **k: pytest.fail("imported without a backup"))
    if module == "ingest":
        monkeypatch.setattr(FakeClient, "get_account_by_riot_id", lambda self, *a: pytest.fail("API called"),
                            raising=False)
    assert mod.main([]) == 1
    assert "--no-backup" in capsys.readouterr().err


def test_no_backup_option(cli, db_path, monkeypatch):
    _, compare = cli
    monkeypatch.setattr(backup, "backup_database", broken_backup)
    monkeypatch.setattr(compare, "run_comparison", lambda *a, **k: (_ for _ in ()).throw(compare.RiotApiError("stop")))
    assert compare.main(["--no-backup"]) == 1  # got past the backup, stopped by the fake API
    assert backup.list_backups(db_path) == []


def test_migration_is_backed_up_first(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA user_version = 1")  # a database from before the goals (issue #4)
    conn.close()
    db.connect(db_path).close()
    copies = backup.list_backups(db_path)
    assert len(copies) == 1 and copies[0].name.endswith("-migration.db")
    old = sqlite3.connect(copies[0])
    assert old.execute("PRAGMA user_version").fetchone()[0] == 1  # the state before migrating
    old.close()
    db.connect(db_path).close()  # up to date: no new copy
    assert len(backup.list_backups(db_path)) == 1


def test_new_database_is_not_backed_up(tmp_path):
    db.connect(tmp_path / "new.db").close()
    assert backup.list_backups(tmp_path / "new.db") == []


def test_failed_migration_backup_stops_before_migrating(db_path, monkeypatch):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA user_version = 1")
    conn.close()
    monkeypatch.setattr(backup, "backup_database", broken_backup)
    with pytest.raises(backup.BackupError):
        db.connect(db_path)
    conn = sqlite3.connect(db_path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
    conn.close()


def test_rebuild_is_backed_up_first(cli, db_path, tmp_path, monkeypatch):
    ingest, _ = cli
    conn = db.connect(db_path)
    conn.execute("INSERT INTO matches (match_id, queue_id, game_start, duration_s) VALUES ('EUW1_1', 420, 0, 1800)")
    conn.commit()
    conn.close()
    monkeypatch.setattr(ingest, "RAW_DIR", tmp_path / "raw")  # no raw file: the rebuild empties the tables
    assert ingest.main(["--rebuild"]) == 0
    copies = backup.list_backups(db_path)
    assert len(copies) == 1 and copies[0].name.endswith("-rebuild.db")
    old = sqlite3.connect(copies[0])
    assert old.execute("SELECT match_id FROM matches").fetchall() == [("EUW1_1",)]
    old.close()


def test_rebuild_waits_for_the_running_import(cli, db_path):
    from riftlab import import_lock

    ingest, _ = cli
    with import_lock.import_lock("synchro de l'appli"):
        assert ingest.main(["--rebuild"]) == 1
    assert backup.list_backups(db_path) == []


def test_restore_puts_the_copy_back_and_saves_the_current_base(db_path):
    copy = backup.backup_database(db_path, "sync", now=T0)
    conn = db.connect(db_path)
    db.upsert_player(conn, "puuid-02", "Other#TEST")
    conn.close()
    saved = backup.restore(copy, db_path)
    assert players(db_path) == ["puuid-01"]
    assert saved.name.endswith("-restore.db") and sorted(players(saved)) == ["puuid-01", "puuid-02"]


def test_restoring_the_oldest_copy_when_the_folder_is_full(db_path, monkeypatch):
    monkeypatch.setattr(backup, "KEEP", 3)
    oldest = backup.backup_database(db_path, "sync", keep=3, now=T0)
    conn = db.connect(db_path)
    db.upsert_player(conn, "puuid-02", "Other#TEST")
    conn.close()
    for i in (1, 2):
        backup.backup_database(db_path, "sync", keep=3, now=T0 + timedelta(minutes=i))
    backup.restore(oldest, db_path)  # its "restore" copy must not prune it before it is read
    assert players(db_path) == ["puuid-01"]
    assert len(backup.list_backups(db_path)) == 3


def test_restore_refuses_a_file_that_is_not_a_database(db_path, tmp_path):
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"not sqlite at all, really" * 10)
    with pytest.raises(backup.BackupError, match="pas une base SQLite valide"):
        backup.restore(bad, db_path)
    assert players(db_path) == ["puuid-01"]
    assert backup.list_backups(db_path) == []


def test_restore_waits_for_the_running_import(db_path):
    from riftlab import import_lock

    copy = backup.backup_database(db_path, "sync", now=T0)
    with import_lock.import_lock("synchro de l'appli"), pytest.raises(import_lock.ImportBusy):
        backup.restore(copy, db_path)


def test_command_line(db_path, monkeypatch, capsys):
    monkeypatch.setattr(db, "DB_PATH", db_path)
    assert backup.main([]) == 0
    name = backup.list_backups(db_path)[0].name
    assert name.endswith("-manual.db")
    assert backup.main(["--list"]) == 0
    assert name in capsys.readouterr().out
    assert backup.main(["--restore", name]) == 0
    assert "Base restaurée" in capsys.readouterr().out
    assert backup.main(["--restore", "missing.db"]) == 1
