import pytest

from riftlab import db
from riftlab.api import goals
from tests.test_api import client, db_path  # noqa: F401 (fixtures)

ME = "puuid-01"


def test_rolling_means_use_a_shorter_window_at_the_start():
    assert goals.rolling_means([1, 2, 3, 4, 5, 6], window=3) == [1, 1.5, 2, 3, 4, 5]


@pytest.mark.parametrize(("value", "direction", "ok"), [
    (7.0, "at_least", True), (6.9, "at_least", False), (2, "at_most", True), (3, "at_most", False),
])
def test_reached_follows_the_direction(value, direction, ok):
    target = 7.0 if direction == "at_least" else 2
    assert goals.reached(value, target, direction) is ok


def _fake_games(deaths: list[int | None]) -> list[dict]:
    """Games newest first, as `_selected_games` returns them."""
    return [
        {"match_id": f"M{i}", "game_start": 1000 - i, "champion": "Jinx", "deaths_pre15": d}
        for i, d in enumerate(deaths)
    ]


def test_goal_progress_curve_and_check(monkeypatch):
    # 30 games, newest first: the last 10 have 1 death except 3 with 4; older ones all have 5.
    deaths = [1, 4, 1, 1, 4, 1, 1, 4, 1, 1] + [5] * 20
    seen_roles = []
    monkeypatch.setattr(goals, "_selected_games",
                        lambda conn, puuid, period, role, queue=None: seen_roles.append(role) or _fake_games(deaths))
    goal = {"id": 1, "stat": "deaths_pre15", "direction": "at_most", "target": 2, "role": None}

    p = goals.goal_progress(None, ME, goal, role="BOTTOM")

    assert seen_roles == ["BOTTOM"]  # no role on the goal → the dashboard's filter applies
    assert len(p["points"]) == goals.CURVE_GAMES
    assert p["points"][-1]["match_id"] == "M0"  # oldest first, newest last
    assert p["points"][0]["rolling"] == 5  # full window of older games, not a shorter one
    assert p["points"][-1]["rolling"] == pytest.approx((1 + 4 + 1 + 1 + 4) / 5)
    assert p["check"] == {"games": 10, "mean": pytest.approx(1.9), "hits": 7, "reached": True}
    assert p["label"] == "Morts avant 15 min"


def test_goal_progress_skips_missing_values_and_uses_the_goal_role(monkeypatch):
    seen_roles = []
    monkeypatch.setattr(goals, "_selected_games",
                        lambda conn, puuid, period, role, queue=None: seen_roles.append(role) or _fake_games([None, 3]))
    goal = {"id": 1, "stat": "deaths_pre15", "direction": "at_most", "target": 2, "role": "MIDDLE"}

    p = goals.goal_progress(None, ME, goal, role="BOTTOM")

    assert seen_roles == ["MIDDLE"]
    assert [pt["match_id"] for pt in p["points"]] == ["M1"]
    assert p["check"] == {"games": 1, "mean": 3, "hits": 0, "reached": False}


def test_migration_seeds_the_cs_goal_once(tmp_path):
    path = tmp_path / "riftlab.db"
    db.connect(path).close()
    conn = db.connect(path)  # second connection: no second seed
    assert goals.list_goals(conn) == [
        {"id": 1, "stat": "cs_per_min", "direction": "at_least", "target": 7.0, "role": None}
    ]
    conn.close()


def test_get_goals_on_real_game(client):
    d = client.get("/api/goals").json()
    (cs,) = d["goals"]
    assert (cs["stat"], cs["target"], cs["label"]) == ("cs_per_min", 7.0, "CS par minute")
    assert cs["points"][0]["value"] == pytest.approx(135 / (1299 / 60), abs=0.01)
    assert cs["check"]["games"] == 1 and cs["check"]["reached"] is False
    assert {s["key"] for s in d["stats"]} >= {"cs_per_min", "deaths_pre15", "gold_diff_15"}


def test_create_update_delete_goal(client):
    created = client.post("/api/goals", json={"stat": "deaths_pre15", "direction": "at_most", "target": 2})
    assert created.status_code == 201
    goal_id = created.json()["id"]

    third = client.post("/api/goals", json={"stat": "cs_at_15", "direction": "at_least", "target": 100})
    assert third.status_code == 422  # two goals at most

    assert client.put(f"/api/goals/{goal_id}", json={
        "stat": "deaths_pre15", "direction": "at_most", "target": 1, "role": "BOTTOM"}).status_code == 200
    d = client.get("/api/goals").json()["goals"]
    assert (d[1]["target"], d[1]["role"], d[1]["check"]["hits"]) == (1, "BOTTOM", 0)

    assert client.delete(f"/api/goals/{goal_id}").status_code == 200
    assert client.delete(f"/api/goals/{goal_id}").status_code == 404
    assert len(client.get("/api/goals").json()["goals"]) == 1


def test_unknown_stat_rejected(client):
    r = client.put("/api/goals/1", json={"stat": "pentakills", "direction": "at_least", "target": 1})
    assert r.status_code == 422
