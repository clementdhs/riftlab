"""Flex games (queue 440) next to solo/duo: import preference and queue filters (issue #8)."""

from riftlab import settings_store
from tests.test_api import _copy_match, client, db_path  # noqa: F401 (pytest fixtures)


def test_sync_imports_solo_and_flex_by_default(tmp_path):
    assert settings_store.load_prefs(tmp_path / "missing.json")["queues"] == [420, 440]


def test_me_lists_my_queues(client, db_path):
    _copy_match(db_path, "EUW1_2", queue=440)
    assert client.get("/api/me").json()["queues"] == [
        {"value": 420, "label": "Classée solo/duo", "games": 1},
        {"value": 440, "label": "Classée flex", "games": 1},
    ]


def test_dashboard_filters_by_queue(client, db_path):
    _copy_match(db_path, "EUW1_2", queue=440, win=False)
    assert client.get("/api/dashboard").json()["kpis"]["wins"] == 1
    assert client.get("/api/dashboard").json()["games"] == 2
    flex = client.get("/api/dashboard", params={"queue": 440}).json()
    assert (flex["games"], flex["kpis"]["losses"]) == (1, 1)
    assert [m["match_id"] for m in flex["recent"]] == ["EUW1_2"]
    assert client.get("/api/dashboard", params={"queue": 420}).json()["kpis"]["wins"] == 1


def test_last_games_count_only_the_chosen_queue(client, db_path):
    # 20 newer solo games must not push the older flex game out of the flex view.
    _copy_match(db_path, "EUW1_FLEX", queue=440, start_shift=-1)
    for i in range(20):
        _copy_match(db_path, f"EUW1_S{i}", queue=420, start_shift=i + 1)
    assert client.get("/api/dashboard", params={"queue": 440, "period": "20"}).json()["games"] == 1


def test_champions_filter_by_queue(client, db_path):
    _copy_match(db_path, "EUW1_2", queue=440, champion="Jinx")
    assert {c["champion"] for c in client.get("/api/champions", params={"queue": 440}).json()["champions"]} == {"Jinx"}
    assert client.get("/api/champions").json()["games"] == 2


def test_goals_follow_the_queue_filter(client, db_path):
    _copy_match(db_path, "EUW1_2", queue=440)
    goal = client.get("/api/goals").json()["goals"][0]
    assert goal["check"]["games"] == 2
    assert client.get("/api/goals", params={"queue": 440}).json()["goals"][0]["check"]["games"] == 1


def test_win_model_uses_solo_and_flex_games():
    from riftlab import ml
    from tests.test_ml import make_db

    conn = make_db(n=60)
    conn.execute("UPDATE matches SET queue_id = 440 WHERE match_id IN ('EUW1_0', 'EUW1_1', 'EUW1_2')")
    result = ml.train(conn)
    assert result["n_games"] == 60
    assert result["queues"] == {"420": 57, "440": 3}
