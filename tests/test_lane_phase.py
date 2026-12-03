import pytest

from riftlab import db
from riftlab.api import queries
from riftlab.ingest import parse_match
from tests.conftest import load_fixture

ME = "puuid-01"
MATCH_ID = "EUW1_1000000001"


@pytest.fixture
def conn(tmp_path):
    conn = db.connect(tmp_path / "riftlab.db")
    db.insert_match(conn, parse_match(load_fixture("ranked_match.json"), load_fixture("ranked_timeline.json")))
    yield conn
    conn.close()


def _event(conn, idx, ms, kind, actor=None, victim=None, detail=None, x=None, y=None):
    conn.execute(
        "INSERT INTO events (match_id, event_idx, timestamp_ms, type, killer_puuid, victim_puuid, detail, x, y) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (MATCH_ID, idx, ms, kind, actor, victim, detail, x, y),
    )


def test_track_covers_first_15_minutes_only(conn):
    phase = queries.lane_phase(conn, ME, MATCH_ID)
    minutes = [p["minute"] for p in phase["track"]]
    assert minutes == sorted(minutes)
    assert minutes[0] == 0 and max(minutes) <= 15
    assert all(0 <= p["x"] <= phase["map_size"] and 0 <= p["y"] <= phase["map_size"] for p in phase["track"])
    expected = conn.execute(
        "SELECT COUNT(*) FROM frames WHERE match_id = ? AND puuid = ? AND minute <= 15", (MATCH_ID, ME)
    ).fetchone()[0]
    assert len(minutes) == expected


def test_deaths_and_wards_before_15_minutes(conn):
    conn.execute("DELETE FROM events WHERE match_id = ? AND type IN ('CHAMPION_KILL', 'WARD_PLACED')", (MATCH_ID,))
    _event(conn, 9001, 7 * 60_000 + 23_000, "CHAMPION_KILL", actor="puuid-06", victim=ME, x=12000, y=1500)
    _event(conn, 9002, 16 * 60_000, "CHAMPION_KILL", actor="puuid-06", victim=ME, x=7000, y=7000)  # after 15 min
    _event(conn, 9003, 60_000, "WARD_PLACED", actor=ME, detail="YELLOW_TRINKET")
    _event(conn, 9004, 5 * 60_000, "WARD_PLACED", actor=ME, detail="CONTROL_WARD")
    _event(conn, 9005, 6 * 60_000, "WARD_PLACED", actor=ME, detail="UNDEFINED")  # not a real ward
    _event(conn, 9006, 6 * 60_000, "WARD_PLACED", actor="puuid-02", detail="SIGHT_WARD")  # someone else
    _event(conn, 9007, 20 * 60_000, "WARD_PLACED", actor=ME, detail="SIGHT_WARD")  # after 15 min

    phase = queries.lane_phase(conn, ME, MATCH_ID)

    assert phase["deaths"] == [{"minute": 7.38, "x": 12000, "y": 1500, "zone": "lane du bas"}]
    assert [(w["minute"], w["type"]) for w in phase["wards"]] == [(1.0, "YELLOW_TRINKET"), (5.0, "CONTROL_WARD")]
    assert phase["wards"][1]["label"] == "Balise de contrôle"
    assert "x" not in phase["wards"][0]  # Riot gives no ward position


def test_match_detail_includes_lane_phase(conn):
    db.upsert_player(conn, ME, "Player01#TEST", tier="GOLD", division="II", lp=54, is_me=True)
    detail = queries.match_detail(conn, ME, MATCH_ID)
    assert detail["lane_phase"] == queries.lane_phase(conn, ME, MATCH_ID)
