"""Expected values were computed by hand from tests/fixtures/ranked_*.json.

puuid-01: Dr. Mundo top, team 100, win, 2/4/0, vision 9, 1299 s, 135 CS.
Lane opponent: participant 6.
  minute 10: me cs 54, xp 4405   | opponent xp 6012
  minute 15: me cs 79, gold 4467 | opponent gold 6800
  my deaths at 348856, 478474, 876828 and 1198959 ms -> 3 before 15:00
  team 100 kills: 28 ; dragons: Chemtech (team 200), Infernal (team 100)
"""

import copy

import pytest

from riftlab import db
from riftlab.features import compute_features, cs_per_min, kda, last_games, rebuild_features
from riftlab.ingest import parse_match
from tests.conftest import load_fixture

ME = "puuid-01"


@pytest.fixture(scope="module")
def raw():
    return load_fixture("ranked_match.json"), load_fixture("ranked_timeline.json")


def features_for(match, timeline):
    conn = db.connect(":memory:")
    db.insert_match(conn, parse_match(match, timeline))
    db.upsert_player(conn, ME, "Player01#TEST", is_me=True)
    rows = compute_features(conn, ME)
    return conn, rows


def test_features_match_hand_computed_values(raw):
    _, rows = features_for(*raw)
    assert len(rows) == 1
    f = rows[0]
    assert (f["role"], f["champion"], f["win"]) == ("TOP", "DrMundo", 1)
    assert (f["cs_at_10"], f["cs_at_15"]) == (54, 79)
    assert f["gold_diff_15"] == 4467 - 6800
    assert f["xp_diff_10"] == 4405 - 6012
    assert f["deaths_pre15"] == 3
    assert f["vision_per_min"] == pytest.approx(9 / (1299 / 60))
    assert f["kill_participation"] == pytest.approx(2 / 28)
    assert f["dragons_team"] == 1


def test_rebuild_replaces_the_table(raw):
    conn, _ = features_for(*raw)
    assert rebuild_features(conn, ME) == 1
    assert rebuild_features(conn, ME) == 1
    assert conn.execute("SELECT COUNT(*) FROM features").fetchone()[0] == 1


def test_remake_is_excluded(raw):
    match = copy.deepcopy(raw[0])
    match["info"]["gameDuration"] = 200
    _, rows = features_for(match, raw[1])
    assert rows == []


def test_short_game_leaves_15_min_values_empty(raw):
    timeline = copy.deepcopy(raw[1])
    timeline["info"]["frames"] = timeline["info"]["frames"][:13]  # minutes 0..12
    _, rows = features_for(raw[0], timeline)
    f = rows[0]
    assert (f["cs_at_10"], f["xp_diff_10"]) == (54, 4405 - 6012)
    assert (f["cs_at_15"], f["gold_diff_15"]) == (None, None)


def test_no_lane_opponent_leaves_diffs_empty(raw):
    match = copy.deepcopy(raw[0])
    for p in match["info"]["participants"]:
        if p["participantId"] == 6:
            p["teamPosition"] = ""
    _, rows = features_for(match, raw[1])
    f = rows[0]
    assert (f["gold_diff_15"], f["xp_diff_10"]) == (None, None)
    assert f["cs_at_15"] == 79


def test_zero_team_kills_leaves_participation_empty(raw):
    match = copy.deepcopy(raw[0])
    for p in match["info"]["participants"]:
        if p["teamId"] == 100:
            p["kills"] = 0
    _, rows = features_for(match, raw[1])
    assert rows[0]["kill_participation"] is None


def test_kda_and_cs_per_min_like_opgg():
    assert kda(2, 4, 0) == 0.5
    assert kda(5, 1, 8) == 13
    assert kda(5, 0, 8) is None  # shown as "Parfait"
    assert cs_per_min(135, 1299) == pytest.approx(6.2356, abs=1e-4)


def test_last_games_display(raw):
    conn, _ = features_for(*raw)
    lines = last_games(conn, ME, 5)
    assert len(lines) == 2  # header + 1 game
    assert "DrMundo" in lines[1] and "Victoire" in lines[1]
    assert "2/4/0" in lines[1] and " 0.50 " in lines[1] and "6.2" in lines[1]


def test_early_game_stats_stop_at_15_minutes(raw):
    # Hand-counted in the fixture, events before 900 000 ms only:
    # my kills 1 ; team 100 kills 13 vs team 200 kills 7 ; my wards placed 12 ;
    # dragons: Chemtech (team 200, 6:07) and Infernal (team 100, 13:08).
    _, rows = features_for(*raw)
    f = rows[0]
    assert (f["kills_pre15"], f["kill_diff_15"], f["wards_pre15"], f["dragons_pre15"]) == (1, 13 - 7, 12, 1)


def test_features_for_another_player_and_role_filter(raw):
    conn, _ = features_for(*raw)
    rows = compute_features(conn, "puuid-08", role="TOP")  # my lane opponent, team 200, lost
    assert len(rows) == 1
    f = rows[0]
    assert (f["role"], f["win"]) == ("TOP", 0)
    assert f["gold_diff_15"] == 6800 - 4467
    assert f["xp_diff_10"] == 6012 - 4405
    assert compute_features(conn, "puuid-08", role="BOTTOM") == []
