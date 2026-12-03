import pytest

from riftlab import db
from riftlab.api import wards
from riftlab.features import rebuild_features
from riftlab.ingest import parse_match
from tests.conftest import load_fixture

MATCH_ID = "EUW1_1000000001"
ME, REF, MID = "puuid-02", "puuid-09", "puuid-07"  # BOTTOM team 100, BOTTOM team 200, MIDDLE


@pytest.fixture
def conn(tmp_path):
    conn = db.connect(tmp_path / "wards.db")
    db.insert_match(conn, parse_match(load_fixture("ranked_match.json"), load_fixture("ranked_timeline.json")))
    db.upsert_player(conn, ME, "Adc#TEST", is_me=True)
    db.upsert_player(conn, REF, "Ref#TEST", tier="PLATINUM", division="I", lp=0, ref_role="BOTTOM")
    db.upsert_player(conn, MID, "Mid#TEST", tier="PLATINUM", division="I", lp=0, ref_role="MIDDLE")
    rebuild_features(conn, ME)
    conn.execute("DELETE FROM events WHERE type IN ('WARD_PLACED', 'WARD_KILL')")
    yield conn
    conn.close()


def add_events(conn, *events):
    start = conn.execute("SELECT COALESCE(MAX(event_idx), 0) + 1 FROM events").fetchone()[0]
    conn.executemany(
        "INSERT INTO events (match_id, event_idx, timestamp_ms, type, killer_puuid, detail) VALUES (?, ?, ?, ?, ?, ?)",
        [(MATCH_ID, start + i, *e) for i, e in enumerate(events)],
    )


def by_type(result):
    return {row["type"]: row for row in result["by_type"]}


def test_counts_wards_before_15_min_by_type(conn):
    add_events(
        conn,
        (30_000, "WARD_PLACED", ME, "YELLOW_TRINKET"),  # minute 1
        (190_000, "WARD_PLACED", ME, "CONTROL_WARD"),  # minute 4
        (899_999, "WARD_PLACED", ME, "YELLOW_TRINKET"),  # minute 15
        (900_000, "WARD_PLACED", ME, "YELLOW_TRINKET"),  # after 15 min: ignored
        (60_000, "WARD_PLACED", ME, "UNDEFINED"),  # unknown source: ignored
        (60_000, "WARD_PLACED", ME, "TEEMO_MUSHROOM"),  # ability: ignored
        (500_000, "WARD_KILL", ME, "SIGHT_WARD"),
        (500_000, "WARD_KILL", ME, "TEEMO_MUSHROOM"),  # ignored
        (100_000, "WARD_PLACED", REF, "SIGHT_WARD"),
        (100_000, "WARD_PLACED", REF, "BLUE_TRINKET"),
        (100_000, "WARD_PLACED", MID, "SIGHT_WARD"),  # reference player of another role
    )
    result = wards.ward_benchmark(conn, ME, role="BOTTOM")

    assert (result["my_games"], result["ref_games"], result["ref_players"]) == (1, 1, 1)
    assert result["placed"] == {"me": 3, "ref": 2, "diff": 1}
    assert result["killed"] == {"me": 1, "ref": 0, "diff": 1}
    types = by_type(result)
    assert list(types) == list(wards.WARD_TYPES)
    assert types["YELLOW_TRINKET"]["me"] == 2
    assert types["CONTROL_WARD"]["me"] == 1
    assert types["SIGHT_WARD"]["ref"] == 1
    assert types["BLUE_TRINKET"]["diff"] == -1


def test_pace_is_cumulative_per_minute(conn):
    add_events(
        conn,
        (30_000, "WARD_PLACED", ME, "YELLOW_TRINKET"),
        (190_000, "WARD_PLACED", ME, "CONTROL_WARD"),
        (899_999, "WARD_PLACED", ME, "YELLOW_TRINKET"),
    )
    pace = wards.ward_benchmark(conn, ME, role="BOTTOM")["pace"]
    assert [p["minute"] for p in pace] == list(range(1, 16))
    assert [p["me"] for p in pace] == [1, 1, 1, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 3]
    assert all(p["ref"] == 0 for p in pace)


def test_games_without_wards_count_as_zero(conn):
    result = wards.ward_benchmark(conn, ME, role="BOTTOM")
    assert result["placed"] == {"me": 0, "ref": 0, "diff": 0}


def test_flags_low_sample_and_missing_games(conn):
    result = wards.ward_benchmark(conn, ME, role="BOTTOM")
    assert result["low_sample"] is True
    assert result["min_games"] == 5

    other_role = wards.ward_benchmark(conn, ME, role="UTILITY")
    assert other_role["my_games"] == 0
    assert other_role["ref_players"] == 0
    assert other_role["placed"] == {"me": None, "ref": None, "diff": None}
    assert other_role["pace"][0] == {"minute": 1, "me": None, "ref": None}


def test_defaults_to_main_role(conn):
    assert wards.ward_benchmark(conn, ME)["role"] == "BOTTOM"


def test_wards_route(conn, tmp_path):
    from fastapi.testclient import TestClient

    from riftlab.api import main

    conn.commit()

    def conn_override():
        c = db.connect(tmp_path / "wards.db", check_same_thread=False)
        try:
            yield c
        finally:
            c.close()

    main.app.dependency_overrides[main.get_conn] = conn_override
    try:
        client = TestClient(main.app)
        response = client.get("/api/wards", params={"period": "season", "role": "BOTTOM"})
        assert response.status_code == 200
        assert response.json()["role"] == "BOTTOM"
        assert client.get("/api/wards", params={"period": "week"}).status_code == 422
    finally:
        main.app.dependency_overrides.clear()
