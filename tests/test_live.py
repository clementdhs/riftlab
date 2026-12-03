"""In-game win probability: gaps per minute (real fixture) and the model (synthetic games)."""

import numpy as np
import pytest

from riftlab import db, live
from riftlab.ingest import parse_match
from tests.conftest import load_fixture

MATCH_ID = "EUW1_1000000001"


def test_gaps_at_15_minutes_match_the_fixture():
    # Hand-counted before 15:00: kills 13 (team 100) vs 7 (team 200);
    # dragons: Chemtech for team 200, Infernal for team 100.
    match, timeline = load_fixture("ranked_match.json"), load_fixture("ranked_timeline.json")
    conn = db.connect(":memory:")
    db.insert_match(conn, parse_match(match, timeline))
    team = {p["participantId"]: p["teamId"] for p in match["info"]["participants"]}
    frame = timeline["info"]["frames"][15]["participantFrames"]
    gold = sum(f["totalGold"] * (1 if team[int(pid)] == 100 else -1) for pid, f in frame.items())

    rows = live.team_minutes(conn).set_index("minute")
    assert rows.loc[15, "kills"] == 13 - 7
    assert rows.loc[15, "dragons"] == 0
    assert rows.loc[15, "gold_k"] == pytest.approx(gold / 1000)
    assert rows.index.min() == 1


def synthetic_db(n=150, seed=0):
    """Team 100 wins when its hidden strength is positive; strength shows up as gold and kills."""
    rng = np.random.default_rng(seed)
    conn = db.connect(":memory:")
    for i in range(n):
        match_id = f"EUW1_{i}"
        strength = rng.normal()
        win_100 = int(strength + rng.normal(0, 0.5) > 0)
        conn.execute("INSERT INTO matches (match_id, queue_id, game_start, duration_s) VALUES (?, 420, ?, 1500)",
                     (match_id, i * 3_600_000))
        for pid in range(1, 11):
            team = 100 if pid <= 5 else 200
            conn.execute(
                """INSERT INTO participants (match_id, puuid, participant_id, champion, team_id, win, kills, deaths,
                   assists, cs_total, gold, damage_champs, vision_score) VALUES (?, ?, ?, 'Jinx', ?, ?, 0,0,0,0,0,0,0)""",
                (match_id, f"p{pid}", pid, team, win_100 if team == 100 else 1 - win_100),
            )
            edge = strength if team == 100 else -strength
            for minute in range(26):
                gold = 500 + minute * (400 + 40 * edge) + rng.normal(0, 150)
                conn.execute("INSERT INTO frames (match_id, puuid, minute, gold, xp, level, cs) VALUES (?, ?, ?, ?, ?, 1, 0)",
                             (match_id, f"p{pid}", minute, int(gold), minute * 500))
        for k in range(int(abs(strength) * 6)):
            killer_team = 100 if strength > 0 else 200
            conn.execute("INSERT INTO events (match_id, event_idx, timestamp_ms, type, team_id) "
                         "VALUES (?, ?, ?, 'CHAMPION_KILL', ?)", (match_id, k, (k + 3) * 90_000, killer_team))
    conn.commit()
    return conn


@pytest.fixture(scope="module")
def trained():
    conn = synthetic_db()
    return conn, live.train(conn, my_puuid=None)


def test_model_is_tested_on_recent_games(trained):
    _, model = trained
    assert (model["train_games"], model["test_games"]) == (150, 30)
    at_20 = next(t for t in model["test"] if t["minute"] == 20)
    assert at_20["games"] == 30 and at_20["accuracy"] > 0.75


def test_even_game_is_fifty_fifty_and_sides_mirror(trained):
    conn, model = trained
    even = np.zeros((1, len(live.COLUMNS)))
    assert live.predict(model, even)[0] == pytest.approx(0.5)
    blue, red = live.win_curve(conn, model, "EUW1_3", 100), live.win_curve(conn, model, "EUW1_3", 200)
    assert blue[0] == {"minute": 0, "p": 0.5}
    assert [round(b["p"] + r["p"], 3) for b, r in zip(blue, red, strict=True)] == [1.0] * len(blue)


def test_too_few_reference_games_gives_no_model():
    assert live.train(synthetic_db(n=20), my_puuid=None) is None
