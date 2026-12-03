"""ML on synthetic games: the win depends mostly on the team kill difference at 15 min."""

import numpy as np
import pytest

from riftlab import db, ml


def make_db(n=60, roles=("BOTTOM", "MIDDLE"), seed=0):
    rng = np.random.default_rng(seed)
    conn = db.connect(":memory:")
    for i in range(n):
        match_id = f"EUW1_{i}"
        kill_diff = int(rng.integers(-8, 9))
        win = int(kill_diff + rng.normal(0, 2) > 0)
        conn.execute("INSERT INTO matches (match_id, queue_id, game_start, duration_s) VALUES (?, 420, ?, 1800)",
                     (match_id, 1_700_000_000_000 + i * 3_600_000))
        conn.execute(
            """INSERT INTO features (match_id, role, champion, cs_at_10, cs_at_15, gold_diff_15, xp_diff_10,
               deaths_pre15, vision_per_min, kill_participation, dragons_team, win,
               kills_pre15, kill_diff_15, wards_pre15, dragons_pre15)
               VALUES (?, ?, 'Jinx', ?, ?, ?, ?, ?, 1.0, 0.5, 2, ?, ?, ?, ?, ?)""",
            (match_id, roles[i % len(roles)], int(rng.integers(40, 80)), int(rng.integers(70, 130)),
             int(rng.normal(0, 800)), int(rng.normal(0, 400)), int(rng.integers(0, 5)), win,
             int(rng.integers(0, 5)), kill_diff, int(rng.integers(2, 9)), int(rng.integers(0, 2))),
        )
    conn.commit()
    return conn


def test_validation_always_tests_on_more_recent_games():
    for train, test in ml.time_splits(32):
        assert train.max() < test.min()
        assert len(train) >= 16


def test_train_finds_the_real_factor():
    result = ml.train(make_db())
    assert result["n_games"] == 60
    assert result["small_sample"] is True
    top = result["factors"][0]
    assert (top["feature"], top["direction"], top["unexpected"]) == ("kill_diff_15", "win", False)
    assert sum(f["importance"] for f in result["factors"]) == pytest.approx(1)
    cv = result["validation"]
    assert cv["tested"] == sum(f["test"] for f in cv["folds"])
    assert cv["accuracy"] > cv["baseline_accuracy"]


def test_only_adc_and_mid_games_with_early_stats_are_used():
    conn = make_db(n=60, roles=("BOTTOM", "UTILITY", "MIDDLE"))
    conn.execute("UPDATE features SET kills_pre15 = NULL WHERE match_id = 'EUW1_0'")  # BOTTOM, not rebuilt
    frame = ml.load_games(conn)
    assert set(frame["role"]) == {"BOTTOM", "MIDDLE"}
    assert len(frame) == 39
    assert list(frame["game_start"]) == sorted(frame["game_start"])


def test_too_few_games_is_a_clear_error():
    with pytest.raises(ml.NotEnoughGames, match="au moins 20"):
        ml.train(make_db(n=10))


def test_loss_types_cover_every_loss():
    conn = make_db()
    result = ml.train(conn)
    losses = conn.execute("SELECT COUNT(*) FROM features WHERE win = 0").fetchone()[0]
    types = result["loss_types"]
    assert len(types) == 3
    assert sum(t["count"] for t in types) == losses
    assert sum(t["share"] for t in types) == pytest.approx(1)
    assert all(t["name"] and t["advice"] and len(t["profile"]) == 3 for t in types)


def test_simulator_grid():
    sim = ml.train(make_db())["simulator"]
    assert sim["deaths"] == list(range(ml.SIM_DEATHS_MAX + 1))
    assert len(sim["win_rate"]) == len(sim["deaths"])
    assert all(len(row) == len(sim["cs"]) and all(0 <= p <= 1 for p in row) for row in sim["win_rate"])


def test_runs_are_saved_and_read_back():
    conn = make_db()
    assert ml.last_run(conn) is None
    result = ml.train_and_save(conn)
    assert ml.last_run(conn) == result
