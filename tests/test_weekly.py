"""Weekly report (issue #5) on hand-made games: no API call."""

from datetime import datetime, timedelta, timezone

import pytest

from riftlab import db
from riftlab.api import weekly

PARIS = timezone(timedelta(hours=1))
NOW = datetime(2026, 12, 3, 18, 0, tzinfo=PARIS)  # a Thursday
MONDAY = datetime(2026, 11, 30, tzinfo=PARIS)


def ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def add_game(conn, match_id, start, win, role="BOTTOM", cs_total=240, deaths_pre15=1, gold_diff_15=0, cs_at_10=70):
    conn.execute("INSERT INTO matches (match_id, queue_id, game_start, duration_s) VALUES (?, 420, ?, 1800)",
                 (match_id, ms(start)))
    conn.execute(
        """INSERT INTO participants (match_id, puuid, participant_id, champion, role, team_id, win, kills, deaths,
           assists, cs_total, gold, damage_champs, vision_score)
           VALUES (?, 'me', 1, 'Jinx', ?, 100, ?, 5, 3, 4, ?, 10000, 15000, 20)""",
        (match_id, role, win, cs_total),
    )
    conn.execute(
        """INSERT INTO features (match_id, role, champion, cs_at_10, cs_at_15, gold_diff_15, xp_diff_10,
           deaths_pre15, vision_per_min, kill_participation, dragons_team, win)
           VALUES (?, ?, 'Jinx', ?, 110, ?, 0, ?, 1.0, 0.5, 2, ?)""",
        (match_id, role, cs_at_10, gold_diff_15, deaths_pre15, win),
    )


@pytest.fixture
def conn():
    return db.connect(":memory:")


def test_week_starts_on_monday_midnight_local_time():
    assert weekly.week_start(NOW) == MONDAY
    assert weekly.week_start(MONDAY) == MONDAY
    sunday_night = MONDAY - timedelta(minutes=1)
    assert weekly.week_start(sunday_night) == MONDAY - timedelta(days=7)


def test_games_are_split_by_week(conn):
    add_game(conn, "THIS_1", MONDAY + timedelta(hours=1), 1)
    add_game(conn, "THIS_2", NOW - timedelta(hours=1), 0, role="UTILITY")
    add_game(conn, "LAST_1", MONDAY - timedelta(minutes=5), 1)       # Sunday night: last week
    add_game(conn, "OLD_1", MONDAY - timedelta(days=8), 0)           # two weeks ago: ignored
    current, previous = weekly.weekly(conn, "me", None, NOW)["weeks"]
    assert (current["games"], current["wins"], current["role_games"]) == (2, 1, 1)
    assert (previous["games"], previous["wins"]) == (1, 1)
    assert current["winrate"] == 0.5


def test_no_verdict_below_three_games(conn):
    for i in range(3):
        add_game(conn, f"LAST_{i}", MONDAY - timedelta(days=2, hours=i), 1, cs_total=180)
    for i in range(2):
        add_game(conn, f"THIS_{i}", MONDAY + timedelta(hours=i), 1, cs_total=300)
    report = weekly.weekly(conn, "me", None, NOW)
    assert report["enough"] is False
    cs = next(s for s in report["stats"] if s["key"] == "cs_per_min")
    assert cs["verdict"] == "unknown"
    assert cs["current"] == pytest.approx(10) and cs["diff"] == pytest.approx(4)


def test_big_changes_are_called_out_small_ones_are_stable(conn):
    # Last week: low CS, 3 early deaths, even gold. This week: high CS, 1 early death, gold +30.
    for i in range(4):
        add_game(conn, f"LAST_{i}", MONDAY - timedelta(days=2, hours=i), 0,
                 cs_total=150 + i, deaths_pre15=3, gold_diff_15=0)
        add_game(conn, f"THIS_{i}", MONDAY + timedelta(hours=i), 1,
                 cs_total=270 + i, deaths_pre15=1, gold_diff_15=30 + (i % 2) * 2000)
    stats = {s["key"]: s for s in weekly.weekly(conn, "me", None, NOW)["stats"]}
    assert stats["cs_per_min"]["verdict"] == "better"
    assert stats["deaths_pre15"]["verdict"] == "better"      # fewer deaths is better
    assert stats["cs_at_10"]["verdict"] == "stable"          # identical every game: no spread
    # The gold gap moved by 1 030 and its spread over all games is ~875: above half a spread.
    assert stats["gold_diff_15"]["threshold"] == pytest.approx(437.4, abs=0.1)
    assert stats["gold_diff_15"]["verdict"] == "better"


def test_small_change_is_stable(conn):
    for i in range(3):
        add_game(conn, f"LAST_{i}", MONDAY - timedelta(days=1, hours=i), 1, gold_diff_15=(-1) ** i * 1000)
        add_game(conn, f"THIS_{i}", MONDAY + timedelta(hours=i), 1, gold_diff_15=(-1) ** i * 1000 + 100)
    stats = {s["key"]: s for s in weekly.weekly(conn, "me", None, NOW)["stats"]}
    assert stats["gold_diff_15"]["diff"] == pytest.approx(100)
    assert stats["gold_diff_15"]["verdict"] == "stable"


def test_worse_stat(conn):
    for i in range(3):
        add_game(conn, f"LAST_{i}", MONDAY - timedelta(days=1, hours=i), 1, deaths_pre15=0)
        add_game(conn, f"THIS_{i}", MONDAY + timedelta(hours=i), 0, deaths_pre15=3)
    stats = {s["key"]: s for s in weekly.weekly(conn, "me", None, NOW)["stats"]}
    assert stats["deaths_pre15"]["verdict"] == "worse"


def test_losses_take_the_type_of_the_last_ml_run(conn):
    for i in range(4):
        add_game(conn, f"THIS_{i}", MONDAY + timedelta(hours=i), 0)
    run = {"loss_types": [
        {"name": "Farm en retard", "advice": "Last-hit.", "match_ids": ["THIS_0", "THIS_1"]},
        {"name": "Peu de vision", "advice": "Trinket.", "match_ids": ["THIS_2", "OLD"]},
    ]}
    report = weekly.weekly(conn, "me", run, NOW)
    losses = report["weeks"][0]["losses"]
    assert losses["top"] == {"name": "Farm en retard", "advice": "Last-hit.", "count": 2}
    assert [t["count"] for t in losses["types"]] == [2, 1]
    assert losses["unclassified"] == 1          # THIS_3 played after the last training
    assert report["loss_types_available"] is True


def test_run_from_before_match_ids_were_stored(conn):
    add_game(conn, "THIS_0", MONDAY + timedelta(hours=1), 0)
    run = {"loss_types": [{"name": "Farm en retard", "advice": "Last-hit.", "count": 3}]}
    report = weekly.weekly(conn, "me", run, NOW)
    assert report["loss_types_available"] is False
    assert report["weeks"][0]["losses"] == {"types": [], "top": None, "unclassified": 1}
