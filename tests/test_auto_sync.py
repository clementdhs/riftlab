"""Automatic sync when the app opens (issue #9): guards and import, with a fake Riot API."""

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from riftlab import db, import_lock, settings_store
from riftlab.api import main
from riftlab.api.sync import SyncJob
from riftlab.riot_client import RiotClient
from tests.conftest import load_fixture

ME = "puuid-01"
MATCH_ID = "EUW1_1000000001"
NOW = datetime(2026, 12, 3, 18, 0, tzinfo=UTC)


@pytest.fixture
def calls():
    return []


@pytest.fixture
def job(tmp_path, monkeypatch, calls):
    match, timeline = load_fixture("ranked_match.json"), load_fixture("ranked_timeline.json")

    def handler(request: httpx.Request):
        calls.append(request.url.path)
        path = request.url.path
        if path.startswith("/riot/account"):
            return httpx.Response(200, json={"puuid": ME, "gameName": "Player01", "tagLine": "TEST"})
        if path.startswith("/lol/league"):
            return httpx.Response(200, json=[])
        if path.endswith("/ids"):
            return httpx.Response(200, json=[MATCH_ID] if request.url.params["start"] == "0" else [])
        return httpx.Response(200, json=timeline if path.endswith("/timeline") else match)

    def factory(key, platform, region):
        return RiotClient(key, platform, region, transport=httpx.MockTransport(handler), sleep=lambda s: None)

    monkeypatch.setenv("RIOT_API_KEY", "x")
    monkeypatch.setenv("RIOT_ID", "Player01#TEST")
    monkeypatch.setattr("riftlab.ml.train_and_save", lambda conn: calls.append("retrain"))
    write_env(tmp_path, saved_at=NOW - timedelta(hours=2))
    write_prefs(tmp_path, queues=[420])
    return SyncJob(client_factory=factory, db_path=tmp_path / "sync.db", raw_dir=tmp_path / "raw",
                   prefs_path=tmp_path / "settings.json", env_path=tmp_path / ".env")


def write_env(tmp_path, *, key="RGAPI-test-key", saved_at=None, key_type="dev"):
    lines = [f"RIOT_API_KEY={key}", "RIOT_ID=Player01#TEST", f"RIOT_API_KEY_TYPE={key_type}"]
    if saved_at:
        lines.append(f"RIOT_API_KEY_SAVED_AT={saved_at.isoformat()}")
    (tmp_path / ".env").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_prefs(tmp_path, **prefs):
    path = tmp_path / "settings.json"
    stored = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    path.write_text(json.dumps({**stored, **prefs}), encoding="utf-8")


def test_opening_the_app_imports_and_retrains(job, tmp_path, calls):
    assert job.auto_start(now=NOW) is None
    job.join(10)
    assert job.state["status"] == "done", job.state["message"]
    assert job.state["auto"] and job.state["new"] == 1
    assert "retrain" in calls
    conn = db.connect(tmp_path / "sync.db")
    assert conn.execute("SELECT COUNT(*) FROM features").fetchone()[0] == 1
    conn.close()
    assert settings_store.load_prefs(tmp_path / "settings.json")["last_sync_at"]
    assert import_lock.holder() is None  # released


def test_disabled_option_does_nothing(job, tmp_path, calls):
    write_prefs(tmp_path, auto_sync=False)
    assert job.auto_start(now=NOW) == "disabled"
    assert job.state["status"] == "idle" and calls == []


def test_recent_sync_is_not_repeated(job, tmp_path, calls):
    write_prefs(tmp_path, last_sync_at=(NOW - timedelta(minutes=10)).isoformat())
    assert job.auto_start(now=NOW) == "recent"
    assert job.state["status"] == "idle" and calls == []

    write_prefs(tmp_path, last_sync_at=(NOW - timedelta(minutes=31)).isoformat())
    assert job.auto_start(now=NOW) is None
    job.join(10)


@pytest.mark.parametrize(("env", "reason", "words"), [
    ({"key": ""}, "key_missing", "aucune clé API"),
    ({"saved_at": NOW - timedelta(hours=25)}, "key_expired", "a expiré"),
])
def test_no_or_expired_key_is_said_clearly(job, tmp_path, calls, env, reason, words):
    write_env(tmp_path, **env)
    assert job.auto_start(now=NOW) == reason
    assert job.state["status"] == "skipped" and words in job.state["message"]
    assert calls == []


def test_personal_key_never_expires(job, tmp_path):
    write_env(tmp_path, key_type="personal", saved_at=NOW - timedelta(days=30))
    assert job.auto_start(now=NOW) is None
    job.join(10)


def test_never_runs_during_another_import(job, calls):
    with import_lock.import_lock("riftlab.compare"):
        assert job.auto_start(now=NOW) == "busy"
        assert job.state["status"] == "skipped" and "riftlab.compare" in job.state["message"]
        with pytest.raises(import_lock.ImportBusy):  # the button is refused too
            job.start()
    assert calls == []


def test_import_error_releases_the_lock(job, monkeypatch):
    monkeypatch.setattr("riftlab.api.sync.ingest", lambda *a, **k: (_ for _ in ()).throw(RuntimeError()))
    assert job.auto_start(now=NOW) is None
    job.join(10)
    assert job.state["status"] == "error"
    assert import_lock.holder() is None


def test_server_start_triggers_auto_sync_and_button_gets_409_when_busy(monkeypatch):
    started = []
    monkeypatch.setattr(main.app.state.sync, "auto_start", lambda: started.append(True))
    with TestClient(main.app) as client:
        assert started == [True]
        with import_lock.import_lock("riftlab.compare"):
            r = client.post("/api/sync")
        assert r.status_code == 409 and "riftlab.compare" in r.json()["detail"]


def test_settings_keep_auto_sync_and_last_sync(tmp_path):
    env, prefs = tmp_path / ".env", tmp_path / "settings.json"
    settings_store.record_sync(prefs, at=NOW)
    settings_store.save_settings(riot_id="Player01#TEST", platform="euw1", key_type="dev", queues=[420],
                                 history="100", auto_sync=False, env_path=env, prefs_path=prefs)
    s = settings_store.public_settings(env, prefs)
    assert s["auto_sync"] is False and s["last_sync_at"] == NOW.isoformat()


def test_sync_backs_up_the_database_first(job, tmp_path):
    db.connect(tmp_path / "sync.db").close()  # existing database
    assert job.start()
    job.join(10)
    assert job.state["status"] == "done", job.state["message"]
    copies = list((tmp_path / "backups").glob("riftlab-*-sync.db"))
    assert len(copies) == 1
    conn = db.connect(copies[0])
    assert conn.execute("SELECT COUNT(*) FROM matches").fetchone()[0] == 0  # taken before the import
    conn.close()


def test_failed_backup_cancels_the_sync(job, tmp_path, calls, monkeypatch):
    from riftlab import backup

    def broken(db_path, reason):
        raise backup.BackupError("Sauvegarde de la base impossible (OSError : disque plein).")

    monkeypatch.setattr(backup, "backup_database", broken)
    assert job.start()
    job.join(10)
    assert job.state["status"] == "error"
    assert "Synchro annulée" in job.state["message"]
    assert calls == []  # no API call, nothing imported
    assert import_lock.holder() is None
