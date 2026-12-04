import pytest

from riftlab import db
from riftlab.api import duo

ME = "me"
_n = 0


@pytest.fixture
def conn(tmp_path):
    conn = db.connect(tmp_path / "duo.db")
    db.upsert_player(conn, ME, "Me#TEST", is_me=True)
    yield conn
    conn.close()


def add_game(conn, support, enemy_adc, enemy_support, win, *, role="BOTTOM", queue=420,
             gold_diff=None, cs15=None, deaths=0):
    """One game of mine with my support and the enemy bot duo (None = nobody in that role)."""
    global _n
    _n += 1
    match_id = f"EUW1_{_n}"
    conn.execute("INSERT INTO matches (match_id, queue_id, game_start, duration_s) VALUES (?, ?, ?, 1800)",
                 (match_id, queue, _n))
    players = [(ME, "Jinx", role, 100, win), (f"sup-{_n}", support, "UTILITY", 100, win),
               (f"eadc-{_n}", enemy_adc, "BOTTOM", 200, not win), (f"esup-{_n}", enemy_support, "UTILITY", 200, not win),
               (f"mid-{_n}", "Ahri", "MIDDLE", 100, win)]
    for i, (p, champ, r, team, won) in enumerate(players, start=1):
        if champ is None:
            continue
        conn.execute(
            """INSERT INTO participants (match_id, puuid, participant_id, champion, role, team_id, win,
               kills, deaths, assists, cs_total, gold, damage_champs, vision_score)
               VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, 0, 0, 0, 0, 0)""",
            (match_id, p, i, champ, r, team, int(won)),
        )
    conn.execute(
        """INSERT INTO features (match_id, role, champion, gold_diff_15, cs_at_15, deaths_pre15, vision_per_min,
           dragons_team, win) VALUES (?, ?, 'Jinx', ?, ?, ?, 0, 0, ?)""",
        (match_id, role, gold_diff, cs15, deaths, int(win)),
    )


def test_stats_by_my_support(conn):
    add_game(conn, "Thresh", "Caitlyn", "Lux", True, gold_diff=300, cs15=120, deaths=0)
    add_game(conn, "Thresh", "Ezreal", "Karma", False, gold_diff=-100, cs15=100, deaths=2)
    add_game(conn, "Thresh", "Ezreal", "Karma", True)  # ended before 15 min: no 15-minute figure
    add_game(conn, "Nami", "Caitlyn", "Lux", False, gold_diff=-500, cs15=90, deaths=1)
    add_game(conn, "Leona", "Ashe", "Lulu", True, role="MIDDLE")  # not a bot lane game

    result = duo.duos(conn, ME)

    assert result["games"] == 4
    assert [r["support"] for r in result["with_support"]] == ["Thresh", "Nami"]
    thresh = result["with_support"][0]
    assert thresh["games"] == 3 and thresh["wins"] == 2 and thresh["winrate"] == pytest.approx(2 / 3)
    assert thresh["gold_diff_15"] == 100 and thresh["cs_at_15"] == 110 and thresh["games_15"] == 2
    assert thresh["deaths_pre15"] == pytest.approx(2 / 3)
    assert thresh["low_sample"] is True and result["min_games"] == duo.DUO_MIN_GAMES


def test_enemy_duos(conn):
    add_game(conn, "Thresh", "Caitlyn", "Lux", True, gold_diff=200)
    add_game(conn, "Nami", "Caitlyn", "Lux", False, gold_diff=-400)
    add_game(conn, "Thresh", "Caitlyn", "Morgana", True)  # same ADC, other support: another duo

    result = duo.duos(conn, ME)

    first, second = result["against"]
    assert first == pytest.approx({
        "adc": "Caitlyn", "support": "Lux", "games": 2, "wins": 1, "winrate": 0.5, "gold_diff_15": -100,
        "cs_at_15": None, "xp_diff_10": None, "deaths_pre15": 0, "kill_diff_15": None, "games_15": 2,
        "low_sample": True,
    })
    assert (second["adc"], second["support"], second["games"]) == ("Caitlyn", "Morgana", 1)


def test_queue_filter_and_missing_support(conn):
    add_game(conn, "Thresh", "Caitlyn", "Lux", True)
    add_game(conn, "Thresh", "Caitlyn", "Lux", False, queue=440)
    add_game(conn, None, "Caitlyn", None, True)  # Riot gave no support position

    solo = duo.duos(conn, ME, queue=420)
    assert solo["games"] == 2 and solo["with_support"][0]["games"] == 1
    assert solo["unknown_support"] == 1 and solo["unknown_enemy"] == 1

    flex = duo.duos(conn, ME, queue=440)
    assert flex["games"] == 1 and flex["with_support"][0]["wins"] == 0


def test_endpoint(conn, tmp_path):
    from fastapi.testclient import TestClient

    from riftlab.api import main

    add_game(conn, "Thresh", "Caitlyn", "Lux", True)
    add_game(conn, "Nami", "Caitlyn", "Lux", True, queue=440)
    conn.commit()

    def conn_override():
        c = db.connect(tmp_path / "duo.db", check_same_thread=False)
        try:
            yield c
        finally:
            c.close()

    main.app.dependency_overrides[main.get_conn] = conn_override
    try:
        body = TestClient(main.app).get("/api/duos?queue=420").json()
    finally:
        main.app.dependency_overrides.clear()
    assert [r["support"] for r in body["with_support"]] == ["Thresh"]
