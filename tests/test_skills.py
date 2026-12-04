import json

import pytest

from riftlab import db
from riftlab.api import skills
from riftlab.ingest import parse_match, rebuild
from tests.conftest import load_fixture

ME, REF, MID = "me", "ref", "mid"  # me, a Platinum ADC, a Platinum player kept for MIDDLE only


@pytest.fixture(scope="module")
def raw():
    """A real match with a small timeline: participant 1 levels Q W E Q Q R Q Q E E R E E W W W,
    with one EVOLVE point to leave out, and reaches level 6 at 7:30."""
    return load_fixture("ranked_match.json"), load_fixture("skill_timeline.json")


@pytest.fixture
def conn(tmp_path):
    conn = db.connect(tmp_path / "skills.db")
    db.upsert_player(conn, ME, "Me#TEST", is_me=True)
    db.upsert_player(conn, REF, "Ref#TEST", tier="PLATINUM", division="II", lp=0, ref_role="BOTTOM")
    db.upsert_player(conn, MID, "Mid#TEST", tier="PLATINUM", division="II", lp=0, ref_role="MIDDLE")
    yield conn
    conn.close()


# --- import -------------------------------------------------------------------------


def test_parse_keeps_skill_points_and_level_ups(raw):
    match, timeline = raw
    rows = parse_match(match, timeline)
    first = timeline["info"]["participants"][0]["puuid"]

    mine = [r for r in rows["skill_ups"] if r["puuid"] == first]
    assert [r["seq"] for r in mine] == list(range(1, 17))  # the EVOLVE point is left out
    assert "".join(str(r["skill_slot"]) for r in mine) == "1231141133433222"
    levels = {r["level"]: r["timestamp_ms"] for r in rows["level_ups"] if r["puuid"] == first}
    assert levels == {2: 100_000, 3: 170_000, 4: 240_000, 5: 330_000, 6: 450_000}
    assert len(rows["skill_ups"]) == 17 and len(rows["level_ups"]) == 6  # participant 6 too
    assert all(r["type"] not in ("SKILL_LEVEL_UP", "LEVEL_UP") for r in rows["events"])


def test_rebuild_fills_skill_tables_from_raw_files(raw, tmp_path):
    match, timeline = raw
    match_id = match["metadata"]["matchId"]
    for folder, data in (("matches", match), ("timelines", timeline)):
        (tmp_path / "raw" / folder).mkdir(parents=True)
        (tmp_path / "raw" / folder / f"{match_id}.json").write_text(json.dumps(data), encoding="utf-8")
    conn = db.connect(tmp_path / "rebuild.db")
    try:
        assert rebuild(conn, tmp_path / "raw", log=lambda _: None) == 1
        assert conn.execute("SELECT COUNT(*) FROM skill_ups").fetchone()[0] == 17
        assert conn.execute("SELECT COUNT(*) FROM level_ups").fetchone()[0] == 6
        db.clear_match_data(conn)
        assert conn.execute("SELECT COUNT(*) FROM skill_ups").fetchone()[0] == 0
    finally:
        conn.close()


# --- skill order --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("slots", "order", "start"),
    [
        ([1, 2, 3, 1, 1, 4, 1, 1, 3, 3, 4, 3, 3, 2, 2, 2], "Q > E > W", "Q W E"),
        ([1, 3, 2, 1, 1, 4, 1, 1, 2, 2], "Q > W > E", "Q E W"),  # W has more points than E
        ([3, 1, 2, 1, 1, 4, 1, 1], "Q > E > W", "E Q W"),  # W and E tied: first point decides
        ([1, 2, 3, 1, 1], None, "Q W E"),  # nothing maxed yet
        ([1, 2], None, None),
    ],
)
def test_skill_order_and_opening(slots, order, start):
    assert skills.skill_order(slots) == order
    assert skills.opening(slots) == start


_n = 0


def add_game(conn, puuid, champion, slots, level6_ms, role="BOTTOM", with_me=False):
    """One game of `puuid` on `champion`; my games get a features row. with_me puts me in the same game."""
    global _n
    _n += 1
    match_id = f"EUW1_{_n}"
    conn.execute("INSERT INTO matches (match_id, queue_id, game_start, duration_s) VALUES (?, 420, ?, 1800)",
                 (match_id, _n))
    players = [puuid] + ([ME] if with_me else [])
    for i, p in enumerate(players, start=1):
        conn.execute(
            """INSERT INTO participants (match_id, puuid, participant_id, champion, role, team_id, win,
               kills, deaths, assists, cs_total, gold, damage_champs, vision_score)
               VALUES (?, ?, ?, ?, ?, ?, 1, 0, 0, 0, 0, 0, 0, 0)""",
            (match_id, p, i, champion if p == puuid else "Thresh", role, 100 * i),
        )
    if puuid == ME:
        conn.execute(
            """INSERT INTO features (match_id, role, champion, deaths_pre15, vision_per_min, dragons_team, win)
               VALUES (?, ?, ?, 0, 0, 0, 1)""",
            (match_id, role, champion),
        )
    conn.executemany(
        "INSERT INTO skill_ups (match_id, puuid, seq, timestamp_ms, skill_slot) VALUES (?, ?, ?, 0, ?)",
        [(match_id, puuid, i, s) for i, s in enumerate(slots, start=1)],
    )
    if level6_ms is not None:
        conn.execute("INSERT INTO level_ups (match_id, puuid, level, timestamp_ms) VALUES (?, ?, 6, ?)",
                     (match_id, puuid, level6_ms))
    return match_id


Q_E = [1, 3, 2, 1, 1, 4, 1, 1, 3, 3, 3, 3]  # Q > E > W
Q_W = [1, 2, 3, 1, 1, 4, 1, 1, 2, 2, 2, 2]  # Q > W > E
SHORT = [1, 2, 3, 1]  # no order


def test_mine_next_to_platinum_with_game_counts(conn):
    add_game(conn, ME, "Jinx", Q_W, 7 * 60_000)
    add_game(conn, ME, "Jinx", Q_W, 8 * 60_000)
    add_game(conn, ME, "Jinx", Q_E, None)  # never reached level 6
    add_game(conn, ME, "Ezreal", SHORT, 6 * 60_000)
    add_game(conn, REF, "Jinx", Q_E, 6 * 60_000)
    add_game(conn, REF, "Jinx", Q_E, 7 * 60_000)
    add_game(conn, REF, "Jinx", Q_W, 6 * 60_000, with_me=True)  # I play in it: left out
    add_game(conn, MID, "Jinx", Q_W, 5 * 60_000)  # reference player for another role
    add_game(conn, REF, "Caitlyn", Q_W, 5 * 60_000)

    result = skills.skill_orders(conn, ME, "BOTTOM")

    assert result["missing_games"] == 0
    jinx, ezreal = result["champions"]
    assert jinx["champion"] == "Jinx" and ezreal["champion"] == "Ezreal"
    assert jinx["mine"]["games"] == 3
    assert jinx["mine"]["order"] == {"value": "Q > W > E", "count": 2, "games": 3}
    assert jinx["mine"]["opening"] == {"value": "Q W E", "count": 2, "games": 3}
    assert jinx["mine"]["level6_min"] == pytest.approx(7.5)
    assert jinx["mine"]["level6_games"] == 2
    assert jinx["platinum"]["order"] == {"value": "Q > E > W", "count": 2, "games": 2}
    assert jinx["platinum"]["level6_min"] == pytest.approx(6.5)
    assert jinx["platinum"]["level6_games"] == 2
    assert ezreal["mine"]["order"] == {"value": None, "count": 0, "games": 0}
    assert ezreal["platinum"]["games"] == 0 and ezreal["platinum"]["level6_min"] is None


def test_games_without_skill_data_are_counted_as_missing(conn):
    add_game(conn, ME, "Jinx", Q_W, 7 * 60_000)
    match_id = add_game(conn, ME, "Jinx", Q_W, 7 * 60_000)
    conn.execute("DELETE FROM skill_ups WHERE match_id = ?", (match_id,))
    conn.execute("DELETE FROM level_ups WHERE match_id = ?", (match_id,))

    result = skills.skill_orders(conn, ME, "BOTTOM")

    assert result["missing_games"] == 1
    assert result["champions"][0]["mine"]["games"] == 1


def test_skill_order_route(conn, tmp_path):
    from fastapi.testclient import TestClient

    from riftlab.api import main

    add_game(conn, ME, "Jinx", Q_W, 7 * 60_000)
    conn.commit()

    def conn_override():
        c = db.connect(tmp_path / "skills.db", check_same_thread=False)
        try:
            yield c
        finally:
            c.close()

    main.app.dependency_overrides[main.get_conn] = conn_override
    try:
        response = TestClient(main.app).get("/api/skill-order", params={"role": "BOTTOM"})
        assert response.status_code == 200
        assert response.json()["champions"][0]["mine"]["order"]["value"] == "Q > W > E"
    finally:
        main.app.dependency_overrides.clear()
