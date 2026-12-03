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
    ids = [m for t in types for m in t["match_ids"]]
    assert len(ids) == len(set(ids)) == losses
    assert all(t["count"] == len(t["match_ids"]) for t in types)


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


# --- Platinum reference model --------------------------------------------------------


def add_reference_games(conn, n=120, seed=1):
    """Two Platinum ADCs (and a mid) whose wins depend mostly on dragons before 15 min.
    compute_features is replaced by `fake_features`, which serves these rows."""
    rng = np.random.default_rng(seed)
    games = {}
    for puuid, role in (("plat-a", "BOTTOM"), ("plat-b", "BOTTOM"), ("plat-mid", "MIDDLE")):
        db.upsert_player(conn, puuid, f"{puuid}#EUW", tier="PLATINUM", division="II", ref_role=role)
        games[puuid] = []
    for i in range(n):
        match_id = f"PLAT_{i}"
        puuid = ("plat-a", "plat-b")[i % 2]
        dragons = int(rng.integers(0, 3))
        win = int(dragons - 1 + rng.normal(0, 0.6) > 0)
        conn.execute("INSERT INTO matches (match_id, queue_id, game_start, duration_s) VALUES (?, 420, ?, 1800)",
                     (match_id, 1_600_000_000_000 + i * 3_600_000))
        games[puuid].append({
            "match_id": match_id, "role": "BOTTOM", "champion": "Caitlyn", "win": win,
            "cs_at_10": int(rng.integers(50, 90)), "cs_at_15": int(rng.integers(90, 140)),
            "gold_diff_15": int(rng.normal(0, 800)), "xp_diff_10": int(rng.normal(0, 400)),
            "deaths_pre15": int(rng.integers(0, 4)), "kills_pre15": int(rng.integers(0, 4)),
            "kill_diff_15": int(rng.integers(-3, 4)), "wards_pre15": int(rng.integers(3, 10)),
            "dragons_pre15": dragons,
        })
    # The same game seen by both ADCs (they faced each other): mirrored result.
    shared = dict(games["plat-a"][0])
    games["plat-b"].insert(0, {**shared, "win": 1 - shared["win"]})
    # One of my games with plat-a in it: left out of the Platinum model.
    games["plat-a"].append({**shared, "match_id": "EUW1_0"})
    conn.commit()
    return games


@pytest.fixture
def reference_db(monkeypatch):
    conn = make_db()
    db.upsert_player(conn, "me", "Me#EUW", is_me=True)
    conn.execute("INSERT INTO participants (match_id, puuid, participant_id, champion, role, team_id, win, kills, deaths, assists, "
                 "cs_total, gold, damage_champs, vision_score) VALUES ('EUW1_0', 'me', 1, 'Jinx', 'BOTTOM', 100, 1, "
                 "0, 0, 0, 0, 0, 0, 0)")
    games = add_reference_games(conn)
    calls = []

    def fake_features(conn, puuid, role=None):
        calls.append((puuid, role))
        return [g for g in games.get(puuid, []) if role is None or g["role"] == role]

    monkeypatch.setattr(ml, "compute_features", fake_features)
    return conn, calls


def test_reference_games_are_adc_platinum_counted_once(reference_db):
    conn, calls = reference_db
    frame = ml.load_reference_games(conn)
    assert sorted(calls) == [("plat-a", "BOTTOM"), ("plat-b", "BOTTOM")]  # the mid is not used
    assert len(frame) == 120                                              # shared game once, mine left out
    assert frame["match_id"].is_unique and "EUW1_0" not in set(frame["match_id"])
    assert list(frame["game_start"]) == sorted(frame["game_start"])


def test_reference_model_finds_its_own_factor(reference_db):
    conn, _ = reference_db
    result = ml.train(conn)
    plat = result["platinum"]
    assert (plat["role"], plat["n_games"], plat["n_players"]) == ("BOTTOM", 120, 2)
    assert plat["factors"][0]["feature"] == "dragons_pre15"
    assert result["factors"][0]["feature"] == "kill_diff_15"  # my model is unchanged
    cv = plat["validation"]
    assert cv["tested"] == sum(f["test"] for f in cv["folds"])
    assert cv["accuracy"] > cv["baseline_accuracy"]


def test_no_reference_players_means_no_platinum_model():
    assert ml.train(make_db())["platinum"] is None


def test_two_reference_adcs_in_one_real_game_count_once():
    from riftlab.ingest import parse_match
    from tests.conftest import load_fixture

    conn = db.connect(":memory:")
    db.insert_match(conn, parse_match(load_fixture("ranked_match.json"), load_fixture("ranked_timeline.json")))
    for puuid in ("puuid-09", "puuid-02"):  # the two bottom laners of the fixture
        db.upsert_player(conn, puuid, f"{puuid}#TEST", tier="PLATINUM", division="I", ref_role="BOTTOM")
    frame = ml.load_reference_games(conn)
    assert len(frame) == 1 and frame["puuid"].iloc[0] == "puuid-02"
    assert frame["gold_diff_15"].notna().all()
