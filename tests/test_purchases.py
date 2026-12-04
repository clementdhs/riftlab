"""Item purchases (issue #14): import from the timelines, first back, core items, comparison."""

import json

import pytest

from riftlab import db, purchases
from riftlab.api import builds
from riftlab.ingest import parse_match, rebuild
from tests.conftest import load_fixture

ME, REF, OTHER = "me", "ref", "other"


def gold(item_id: int) -> int:
    return purchases.catalog()[str(item_id)]["gold"]


@pytest.fixture
def rows():
    return purchases.parse_purchases("EUW1_ITEMS", load_fixture("item_timeline.json"), {1: ME, 2: OTHER})


def test_purchases_are_parsed_in_order_without_undone_items(rows):
    mine = [r for r in rows if r["puuid"] == ME]
    assert [r["item_id"] for r in mine] == [1055, 2003, 1038, 1001, 3340, 1037, 3031, 2055]
    assert [r["purchase_idx"] for r in rows] == list(range(len(rows)))
    assert {r["match_id"] for r in rows} == {"EUW1_ITEMS"}


def test_gold_paid_deducts_the_components_consumed(rows):
    paid = {r["item_id"]: r["gold"] for r in rows if r["puuid"] == ME}
    assert paid[1038] == gold(1038)
    assert paid[3031] == gold(3031) - gold(1038) - gold(1037)  # the cloak was bought with it


def test_item_kinds():
    assert purchases.item_kind(3031) == "core"
    assert purchases.item_kind(3006) == "boots"
    assert purchases.item_kind(2003) == "consumable"
    assert purchases.item_kind(3340) == "consumable"  # trinket
    assert purchases.item_kind(1055) == "other"  # starting item
    assert purchases.item_kind(1038) == "other"  # component
    assert purchases.item_kind(999_999) == "other"  # unknown item


def test_first_back_is_the_first_group_after_one_minute(rows):
    mine = [r for r in rows if r["puuid"] == ME]
    back = purchases.first_back(mine)
    assert back["timestamp_ms"] == 240_000
    assert back["items"] == [1038, 1001, 3340]  # the undone long sword is gone
    assert back["gold"] == gold(1038) + gold(1001)
    assert purchases.first_back([r for r in rows if r["puuid"] == OTHER]) is None  # starting items only


def test_core_items_and_completed_by_15(rows):
    mine = [r for r in rows if r["puuid"] == ME]
    assert [p["item_id"] for p in purchases.core_items(mine)] == [3031]
    assert purchases.completed_by_15(mine)
    late = [{**p, "timestamp_ms": 16 * 60_000} if p["item_id"] == 3031 else p for p in mine]
    assert not purchases.completed_by_15(late)


def test_parse_match_fills_item_purchases_and_rebuild_keeps_them(tmp_path):
    match, timeline = load_fixture("ranked_match.json"), load_fixture("ranked_timeline.json")
    parsed = parse_match(match, timeline)["item_purchases"]
    assert parsed
    # Gold paid adds up to Riot's goldSpent for most players (one item price per patch, sales ignored).
    spent = {p["puuid"]: p["goldSpent"] for p in match["info"]["participants"]}
    exact = sum(
        sum(r["gold"] or 0 for r in parsed if r["puuid"] == puuid) == total for puuid, total in spent.items()
    )
    assert exact >= 7

    raw = tmp_path / "raw"
    (raw / "matches").mkdir(parents=True)
    (raw / "timelines").mkdir()
    match_id = match["metadata"]["matchId"]

    (raw / "matches" / f"{match_id}.json").write_text(json.dumps(match), encoding="utf-8")
    (raw / "timelines" / f"{match_id}.json").write_text(json.dumps(timeline), encoding="utf-8")
    conn = db.connect(tmp_path / "rebuild.db")
    assert rebuild(conn, raw_dir=raw, log=lambda m: None) == 1
    assert conn.execute("SELECT COUNT(*) FROM item_purchases").fetchone()[0] == len(parsed)
    assert rebuild(conn, raw_dir=raw, log=lambda m: None) == 1  # cleared with the match, not doubled
    assert conn.execute("SELECT COUNT(*) FROM item_purchases").fetchone()[0] == len(parsed)
    conn.close()


# --- comparison ---------------------------------------------------------------------


@pytest.fixture
def conn(tmp_path):
    conn = db.connect(tmp_path / "builds.db")
    db.upsert_player(conn, ME, "Me#TEST", is_me=True)
    db.upsert_player(conn, REF, "Ref#TEST", tier="PLATINUM", division="II", lp=0, ref_role="BOTTOM")
    db.upsert_player(conn, OTHER, "Mid#TEST", tier="PLATINUM", division="II", lp=0, ref_role="MIDDLE")
    yield conn
    conn.close()


_n = 0


def add_game(conn, puuid, champion, bought, role="BOTTOM", remake=False):
    """One game of `puuid`; `bought` = [(second, item_id, gold), ...]."""
    global _n
    _n += 1
    match_id = f"EUW1_{_n}"
    conn.execute(
        "INSERT INTO matches (match_id, queue_id, game_start, duration_s, is_remake) VALUES (?, 420, ?, 1800, ?)",
        (match_id, _n, int(remake)),
    )
    conn.execute(
        """INSERT INTO participants (match_id, puuid, participant_id, champion, role, team_id, win,
           kills, deaths, assists, cs_total, gold, damage_champs, vision_score)
           VALUES (?, ?, 1, ?, ?, 100, 1, 0, 0, 0, 0, 0, 0, 0)""",
        (match_id, puuid, champion, role),
    )
    for idx, (second, item_id, paid) in enumerate(bought):
        conn.execute(
            "INSERT INTO item_purchases (match_id, purchase_idx, puuid, timestamp_ms, item_id, gold) VALUES (?, ?, ?, ?, ?, ?)",
            (match_id, idx, puuid, second * 1000, item_id, paid),
        )
    return match_id


START = [(5, 1055, 450), (6, 2003, 50)]


def test_builds_compares_me_with_platinum_on_the_same_champion(conn):
    add_game(conn, ME, "Jinx", START + [(300, 1038, 1300), (720, 3031, 1325)])
    add_game(conn, ME, "Jinx", START + [(420, 1037, 875), (1000, 6672, 2125)])
    add_game(conn, ME, "Jinx", START + [(300, 1038, 1300)], remake=True)  # left out
    add_game(conn, REF, "Jinx", START + [(240, 1038, 1300), (600, 3031, 1325), (900, 6672, 3000)])
    add_game(conn, REF, "Caitlyn", START + [(240, 1038, 1300)])
    add_game(conn, OTHER, "Jinx", START + [(240, 1038, 1300)])  # Platinum, but not for BOTTOM
    add_game(conn, ME, "Ezreal", [])  # imported before #14: no purchases

    result = builds.builds(conn, ME, role="BOTTOM")
    assert result["champion"] == "Jinx"  # my most played
    assert result["champions"] == [
        {"value": "Jinx", "mine": 2, "platinum": 1},
    ]
    assert result["missing_purchases"] == 1

    mine, plat = result["mine"], result["platinum"]
    assert mine["games"] == 2 and plat["games"] == 1
    assert mine["first_back"] == {"games": 2, "minute": 6.0, "gold": (1300 + 875) / 2}
    assert plat["first_back"]["minute"] == 4.0
    assert mine["completed_15"] == {"games": 2, "count": 1, "rate": 0.5}
    first = mine["core_slots"][0]
    assert first["games"] == 2
    assert {i["item_id"]: i["games"] for i in first["items"]} == {3031: 1, 6672: 1}
    assert plat["core_slots"][1]["items"][0]["item_id"] == 6672
    assert plat["core_slots"][1]["items"][0]["minute"] == 15.0
    assert mine["core_slots"][1]["games"] == 0


def test_my_games_are_left_out_of_platinum(conn):
    shared = add_game(conn, ME, "Jinx", START + [(300, 1038, 1300)])
    conn.execute(
        """INSERT INTO participants (match_id, puuid, participant_id, champion, role, team_id, win,
           kills, deaths, assists, cs_total, gold, damage_champs, vision_score)
           VALUES (?, ?, 2, 'Jinx', 'BOTTOM', 200, 0, 0, 0, 0, 0, 0, 0, 0)""",
        (shared, REF),
    )
    conn.execute(
        "INSERT INTO item_purchases (match_id, purchase_idx, puuid, timestamp_ms, item_id, gold) VALUES (?, 99, ?, 300000, 1038, 1300)",
        (shared, REF),
    )
    assert builds.builds(conn, ME, role="BOTTOM", champion="Jinx")["platinum"]["games"] == 0


def test_routes(conn, tmp_path):
    from fastapi.testclient import TestClient

    from riftlab.api import main

    match_id = add_game(conn, ME, "Jinx", START + [(300, 1038, 1300), (305, 1001, 300), (720, 3031, 1325)])
    conn.commit()

    def conn_override():
        c = db.connect(tmp_path / "builds.db", check_same_thread=False)
        try:
            yield c
        finally:
            c.close()

    main.app.dependency_overrides[main.get_conn] = conn_override
    try:
        client = TestClient(main.app)
        assert client.get("/api/builds", params={"role": "BOTTOM"}).json()["champion"] == "Jinx"
        detail = client.get(f"/api/matches/{match_id}/purchases").json()
        assert [len(v["items"]) for v in detail["visits"]] == [2, 2, 1]
        assert [v["first_back"] for v in detail["visits"]] == [False, True, False]
        assert detail["visits"][1]["gold"] == 1600
        assert detail["core"][0]["item_id"] == 3031
        assert detail["completed_15"] is True
        assert client.get("/api/matches/EUW1_NOPE/purchases").status_code == 404
    finally:
        main.app.dependency_overrides.clear()
