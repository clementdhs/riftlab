import pytest

from riftlab import db
from riftlab.api import counterpick

ME, REF, OTHER = "me", "ref", "other"  # me, a Platinum ADC, a Platinum player kept for MIDDLE only


@pytest.fixture
def conn(tmp_path):
    conn = db.connect(tmp_path / "counterpick.db")
    db.upsert_player(conn, ME, "Me#TEST", is_me=True)
    db.upsert_player(conn, REF, "Ref#TEST", tier="PLATINUM", division="II", lp=0, ref_role="BOTTOM")
    db.upsert_player(conn, OTHER, "Mid#TEST", tier="PLATINUM", division="II", lp=0, ref_role="MIDDLE")
    yield conn
    conn.close()


_n = 0


def add_game(conn, puuid, champion, opponent, win, gold_diff=None, role="BOTTOM", gold15=None):
    """One lane game of `puuid` against an enemy on `opponent`. My games get a features row (gold_diff);
    the others get frames at 15 min (gold15 = (mine, theirs))."""
    global _n
    _n += 1
    match_id, enemy = f"EUW1_{_n}", f"enemy-{_n}"
    conn.execute("INSERT INTO matches (match_id, queue_id, game_start, duration_s) VALUES (?, 420, ?, 1800)",
                 (match_id, _n))
    for i, (p, champ, team, won, opp) in enumerate(
        [(puuid, champion, 100, win, enemy), (enemy, opponent, 200, not win, puuid)], start=1,
    ):
        conn.execute(
            """INSERT INTO participants (match_id, puuid, participant_id, champion, role, team_id, win,
               kills, deaths, assists, cs_total, gold, damage_champs, vision_score, opponent_puuid)
               VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, 0, 0, 0, 0, 0, ?)""",
            (match_id, p, i, champ, role, team, int(won), opp),
        )
    if puuid == ME:
        conn.execute(
            """INSERT INTO features (match_id, role, champion, gold_diff_15, deaths_pre15, vision_per_min,
               dragons_team, win) VALUES (?, ?, ?, ?, 0, 0, 0, ?)""",
            (match_id, role, champion, gold_diff, int(win)),
        )
    if gold15:
        for p, gold in zip((puuid, enemy), gold15):
            conn.execute(
                "INSERT INTO frames (match_id, puuid, minute, gold, xp, level, cs) VALUES (?, ?, 15, ?, 0, 1, 0)",
                (match_id, p, gold),
            )
    return match_id


def test_ranks_my_champions_with_both_sources(conn):
    add_game(conn, ME, "Jinx", "Caitlyn", True, gold_diff=300)
    add_game(conn, ME, "Jinx", "Caitlyn", True, gold_diff=100)
    add_game(conn, ME, "Ezreal", "Caitlyn", False, gold_diff=-400)
    add_game(conn, ME, "Ezreal", "Draven", True, gold_diff=0)
    add_game(conn, REF, "Ezreal", "Caitlyn", True, gold15=(5000, 4800))
    add_game(conn, REF, "Ezreal", "Caitlyn", False)  # ended before 15 min: no gold figure

    result = counterpick.counterpick(conn, ME, "Caitlyn", "BOTTOM")

    assert [r["champion"] for r in result["ranked"]] == ["Jinx", "Ezreal"]
    jinx, ezreal = result["ranked"]
    assert jinx["mine"]["games"] == 2 and jinx["platinum"]["games"] == 0
    assert jinx["score"] == pytest.approx((2 + 2) / (2 + 4))
    assert jinx["gold_diff_15"] == 200 and jinx["gold_games"] == 2
    assert ezreal["mine"] == {"games": 1, "wins": 0, "winrate": 0, "gold_diff_15": -400, "gold_games": 1}
    assert ezreal["platinum"]["games"] == 2 and ezreal["platinum"]["gold_games"] == 1
    assert ezreal["platinum"]["gold_diff_15"] == 200
    assert ezreal["gold_diff_15"] == pytest.approx(-100)  # (-400 + 200) / 2, weighted by games with gold
    assert ezreal["my_games_on_champion"] == 2 and ezreal["my_winrate_on_champion"] == 0.5


def test_champion_without_data_is_listed_apart(conn):
    add_game(conn, ME, "Jinx", "Caitlyn", True)
    add_game(conn, ME, "Ezreal", "Draven", True)

    result = counterpick.counterpick(conn, ME, "Caitlyn", "BOTTOM")

    assert [r["champion"] for r in result["ranked"]] == ["Jinx"]
    assert [r["champion"] for r in result["no_data"]] == ["Ezreal"]


def test_opponents_list_counts_each_source(conn):
    add_game(conn, ME, "Jinx", "Caitlyn", True)
    add_game(conn, REF, "Ezreal", "Caitlyn", True)
    add_game(conn, REF, "Ezreal", "Varus", True)
    add_game(conn, OTHER, "Ahri", "Zed", True, role="MIDDLE")  # other role
    add_game(conn, OTHER, "Jinx", "Ashe", True)  # not a BOTTOM reference player

    result = counterpick.counterpick(conn, ME, None, "BOTTOM")

    assert result["opponents"] == [
        {"value": "Caitlyn", "mine": 1, "platinum": 1},
        {"value": "Varus", "mine": 0, "platinum": 1},
    ]
    assert result["ranked"] == [] and result["no_data"] == []


def test_my_matches_are_left_out_of_platinum_games(conn):
    match_id = add_game(conn, REF, "Ezreal", "Caitlyn", True)
    conn.execute(
        """INSERT INTO participants (match_id, puuid, participant_id, champion, role, team_id, win,
           kills, deaths, assists, cs_total, gold, damage_champs, vision_score)
           VALUES (?, ?, 3, 'Lulu', 'UTILITY', 100, 1, 0, 0, 0, 0, 0, 0, 0)""",
        (match_id, ME),
    )
    add_game(conn, ME, "Ezreal", "Draven", True)

    result = counterpick.counterpick(conn, ME, "Caitlyn", "BOTTOM")

    assert result["ranked"] == []


def test_counterpick_route(conn, tmp_path):
    from fastapi.testclient import TestClient

    from riftlab.api import main

    add_game(conn, ME, "Jinx", "Caitlyn", True)
    conn.commit()

    def conn_override():
        c = db.connect(tmp_path / "counterpick.db", check_same_thread=False)
        try:
            yield c
        finally:
            c.close()

    main.app.dependency_overrides[main.get_conn] = conn_override
    try:
        response = TestClient(main.app).get("/api/counterpick", params={"opponent": "Caitlyn", "role": "BOTTOM"})
        assert response.status_code == 200
        assert response.json()["ranked"][0]["champion"] == "Jinx"
    finally:
        main.app.dependency_overrides.clear()
