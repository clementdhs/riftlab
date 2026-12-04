"""Rank and LP history (issue #17): saved points, migration, endpoint. No API call."""

import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient

from riftlab import db
from riftlab.api import main, rank
from riftlab.api.sync import SyncJob
from riftlab.riot_client import RiotClient
from tests.conftest import load_fixture

ME = "puuid-01"
MATCH_ID = "EUW1_1000000001"
SOLO = {"queueType": "RANKED_SOLO_5x5", "tier": "GOLD", "rank": "II", "leaguePoints": 54, "wins": 20, "losses": 18}
FLEX = {"queueType": "RANKED_FLEX_SR", "tier": "SILVER", "rank": "I", "leaguePoints": 10, "wins": 3, "losses": 2}
ARENA = {"queueType": "CHERRY", "leaguePoints": 0}


@pytest.fixture
def conn(tmp_path):
    conn = db.connect(tmp_path / "rank.db")
    yield conn
    conn.close()


def history(conn):
    return [dict(r) for r in conn.execute(
        "SELECT queue_id, tier, division, lp, wins, losses FROM rank_history ORDER BY id")]


def test_each_save_adds_one_point_per_ranked_queue(conn):
    db.save_my_rank(conn, ME, "Player01#TEST", [SOLO, FLEX, ARENA])
    db.save_my_rank(conn, ME, "Player01#TEST", [{**SOLO, "leaguePoints": 75}])
    assert history(conn) == [
        {"queue_id": 420, "tier": "GOLD", "division": "II", "lp": 54, "wins": 20, "losses": 18},
        {"queue_id": 440, "tier": "SILVER", "division": "I", "lp": 10, "wins": 3, "losses": 2},
        {"queue_id": 420, "tier": "GOLD", "division": "II", "lp": 75, "wins": 20, "losses": 18},
    ]
    player = conn.execute("SELECT tier, division, lp, is_me FROM players WHERE puuid = ?", (ME,)).fetchone()
    assert tuple(player) == ("GOLD", "II", 75, 1)  # `players` keeps the current solo/duo rank


def test_unranked_adds_no_point(conn):
    db.save_my_rank(conn, ME, "Player01#TEST", [])
    assert history(conn) == []
    assert conn.execute("SELECT tier FROM players").fetchone()[0] is None


def test_migration_3_keeps_the_current_rank_as_first_point(tmp_path):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript(
        "CREATE TABLE players (puuid TEXT PRIMARY KEY, riot_id TEXT, tier TEXT, division TEXT, lp INTEGER,"
        " is_me INTEGER NOT NULL DEFAULT 0, updated_at TEXT);"
        "INSERT INTO players VALUES ('puuid-01', 'Me#EUW', 'GOLD', 'II', 54, 1, '2026-12-01T10:00:00+00:00');"
        "INSERT INTO players VALUES ('ref', 'Ref#EUW', 'PLATINUM', 'I', 10, 0, '2026-12-01T10:00:00+00:00');"
        "PRAGMA user_version = 2;"
    )
    old.close()
    conn = db.connect(path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION == 3
    rows = [tuple(r) for r in conn.execute("SELECT puuid, queue_id, recorded_at, tier, division, lp FROM rank_history")]
    assert rows == [("puuid-01", 420, "2026-12-01T10:00:00+00:00", "GOLD", "II", 54)]
    conn.close()
    assert list((tmp_path / "backups").glob("*-migration.db"))  # copied before migrating
    again = db.connect(path)  # already at version 3: no second point
    assert again.execute("SELECT COUNT(*) FROM rank_history").fetchone()[0] == 1
    again.close()


@pytest.mark.parametrize(
    ("tier", "division", "lp", "expected"),
    [("IRON", "IV", 0, 0), ("GOLD", "II", 54, 1454), ("DIAMOND", "I", 99, 2799),
     ("MASTER", None, 0, 2800), ("CHALLENGER", "I", 1200, 4000)],
)
def test_score(tier, division, lp, expected):
    assert rank.score(tier, division, lp) == expected


def test_history_per_queue_solo_first(conn):
    db.save_my_rank(conn, ME, "Player01#TEST", [FLEX, SOLO])
    db.save_my_rank(conn, ME, "Player01#TEST", [{**SOLO, "rank": "I", "leaguePoints": 5}])
    result = rank.rank_history(conn, ME)
    solo, flex = result["queues"]
    assert (solo["queue_id"], solo["label"], len(solo["points"])) == (420, "Solo/duo", 2)
    assert solo["change"] == 1505 - 1454  # Gold II 54 LP → Gold I 5 LP
    assert solo["current"]["lp"] == 5
    assert (flex["label"], flex["change"]) == ("Flex", 0)


def test_endpoint(tmp_path):
    path = tmp_path / "api.db"
    conn = db.connect(path)
    db.save_my_rank(conn, ME, "Player01#TEST", [SOLO])
    conn.close()

    def conn_override():
        c = db.connect(path, check_same_thread=False)
        try:
            yield c
        finally:
            c.close()

    main.app.dependency_overrides[main.get_conn] = conn_override
    try:
        body = TestClient(main.app).get("/api/rank").json()
    finally:
        main.app.dependency_overrides.clear()
    assert [q["queue_id"] for q in body["queues"]] == [420]
    assert body["queues"][0]["current"]["score"] == 1454


def test_endpoint_without_player(tmp_path):
    def conn_override():
        c = db.connect(tmp_path / "empty.db", check_same_thread=False)
        try:
            yield c
        finally:
            c.close()

    main.app.dependency_overrides[main.get_conn] = conn_override
    try:
        assert TestClient(main.app).get("/api/rank").json() == {"queues": []}
    finally:
        main.app.dependency_overrides.clear()


def test_sync_saves_a_rank_point(tmp_path, monkeypatch):
    match, timeline = load_fixture("ranked_match.json"), load_fixture("ranked_timeline.json")

    def handler(request: httpx.Request):
        path = request.url.path
        if path.startswith("/riot/account"):
            return httpx.Response(200, json={"puuid": ME, "gameName": "Player01", "tagLine": "TEST"})
        if path.startswith("/lol/league"):
            return httpx.Response(200, json=[SOLO, FLEX])
        if path.endswith("/ids"):
            return httpx.Response(200, json=[MATCH_ID] if request.url.params["start"] == "0" else [])
        return httpx.Response(200, json=timeline if path.endswith("/timeline") else match)

    monkeypatch.setenv("RIOT_API_KEY", "x")
    monkeypatch.setenv("RIOT_ID", "Player01#TEST")
    monkeypatch.setattr("riftlab.api.sync.load_prefs", lambda path: {"queues": [420], "history": "200"})
    monkeypatch.setattr("riftlab.settings_store.record_sync", lambda path: None)
    monkeypatch.setattr("riftlab.ml.train_and_save", lambda conn: None)

    def factory(key, platform, region):
        return RiotClient(key, platform, region, transport=httpx.MockTransport(handler), sleep=lambda s: None)

    job = SyncJob(client_factory=factory, db_path=tmp_path / "sync.db", raw_dir=tmp_path / "raw")
    assert job.start()
    job.join(10)
    assert job.state["status"] == "done", job.state["message"]
    conn = db.connect(tmp_path / "sync.db")
    assert [r["queue_id"] for r in history(conn)] == [420, 440]
    conn.close()
