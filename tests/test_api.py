import json

import httpx
import pytest
from fastapi.testclient import TestClient

from riftlab import db, settings_store
from riftlab.api import main, queries
from riftlab.api.sync import SyncJob
from riftlab.features import rebuild_features
from riftlab.ingest import parse_match
from riftlab.riot_client import RiotClient
from tests.conftest import load_fixture

ME = "puuid-01"
MATCH_ID = "EUW1_1000000001"


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "riftlab.db"
    conn = db.connect(path)
    db.insert_match(conn, parse_match(load_fixture("ranked_match.json"), load_fixture("ranked_timeline.json")))
    db.upsert_player(conn, ME, "Player01#TEST", tier="GOLD", division="II", lp=54, is_me=True)
    rebuild_features(conn, ME)
    conn.close()
    return path


@pytest.fixture
def files(tmp_path, monkeypatch):
    env, prefs = tmp_path / ".env", tmp_path / "settings.json"
    env.write_text("# my comment\nRIOT_API_KEY=RGAPI-1234-abcd-wxyz\nRIOT_ID=Player01#TEST\n", encoding="utf-8")
    for fn in ("public_settings", "save_settings"):
        original = getattr(settings_store, fn)
        monkeypatch.setattr(
            settings_store, fn,
            lambda *a, _o=original, **kw: _o(*a, **{"env_path": env, "prefs_path": prefs, **kw}),
        )
    for name in ("RIOT_API_KEY", "RIOT_ID", "PLATFORM", "REGION", "RIOT_API_KEY_TYPE", "RIOT_API_KEY_SAVED_AT"):
        monkeypatch.delenv(name, raising=False)
    return env, prefs


@pytest.fixture
def client(db_path):
    def conn_override():
        conn = db.connect(db_path, check_same_thread=False)
        try:
            yield conn
        finally:
            conn.close()

    main.app.dependency_overrides[main.get_conn] = conn_override
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


# --- read routes --------------------------------------------------------------------


def test_me(client):
    me = client.get("/api/me").json()
    assert (me["tier"], me["division"], me["lp"], me["main_role"]) == ("GOLD", "II", 54, "Top")


def test_me_without_data(tmp_path):
    def empty():
        conn = db.connect(tmp_path / "empty.db")
        yield conn
        conn.close()

    main.app.dependency_overrides[main.get_conn] = empty
    try:
        assert TestClient(main.app).get("/api/me").status_code == 404
    finally:
        main.app.dependency_overrides.clear()


def test_dashboard(client):
    d = client.get("/api/dashboard", params={"period": "20"}).json()
    assert d["games"] == 1
    k = d["kpis"]
    assert (k["wins"], k["losses"], k["winrate"]) == (1, 0, 1.0)
    assert k["cs_per_min"] == pytest.approx(135 / (1299 / 60))
    assert (k["gold_diff_15"], k["deaths_pre15"]) == (4467 - 6800, 3)
    assert d["recent"][0]["match_id"] == MATCH_ID
    assert d["deaths_map"]["total"] == 3
    assert sum(map(sum, d["deaths_map"]["grid"])) == 3


def test_dashboard_role_filter(client):
    assert client.get("/api/dashboard", params={"role": "MIDDLE"}).json()["games"] == 0
    assert client.get("/api/dashboard", params={"role": "TOP"}).json()["games"] == 1


def test_dashboard_rejects_unknown_period(client):
    assert client.get("/api/dashboard", params={"period": "7"}).status_code == 422


def test_match_detail(client):
    m = client.get(f"/api/matches/{MATCH_ID}").json()
    assert (m["champion"], m["win"], m["queue"]) == ("DrMundo", True, "Classée solo/duo")
    assert m["opponent"]["champion"]
    assert len(m["my_deaths"]) == 4
    assert [d["minute"] for d in m["my_deaths"]] == sorted(d["minute"] for d in m["my_deaths"])
    assert m["gold_curve"][0] == {"minute": 0, "diff": 0}
    versus = {v["label"]: v for v in m["versus"]}
    assert (versus["CS à 10 min"]["me"], versus["CS à 10 min"]["verdict"]) == (54, "bad")
    assert versus["Or à 15 min"]["me"] == 4467
    assert len(m["summary"]) == 3 and m["summary"][0].startswith("Lane perdue")  # no model: no death cost


def test_match_not_found(client):
    assert client.get("/api/matches/EUW1_0").status_code == 404


@pytest.mark.parametrize(("x", "y", "zone"), [
    (500, 500, "base bleue"), (14000, 14000, "base rouge"), (7400, 7500, "lane du milieu"),
    (1000, 9000, "lane du haut"), (9000, 1000, "lane du bas"), (5000, 9800, "rivière haute"),
    (9800, 5100, "rivière basse"), (4000, 7000, "jungle bleue"), (11000, 8000, "jungle rouge"),
])
def test_map_zones(x, y, zone):
    assert queries.map_zone(x, y) == zone


# --- settings -----------------------------------------------------------------------


def test_settings_never_return_the_key(client, files):
    s = client.get("/api/settings").json()
    assert s["key_hint"] == "RGAPI-…wxyz"
    assert "RGAPI-1234-abcd-wxyz" not in json.dumps(s)


def test_save_settings_keeps_other_lines_and_key(client, files):
    env, prefs = files
    payload = {"riot_id": "Mon Pseudo#EUW", "platform": "eun1", "key_type": "dev", "queues": [420, 440],
               "history": "season"}
    s = client.put("/api/settings", json=payload).json()
    text = env.read_text(encoding="utf-8")
    assert "# my comment" in text and "RIOT_API_KEY=RGAPI-1234-abcd-wxyz" in text
    assert 'RIOT_ID="Mon Pseudo#EUW"' in text and 'REGION="europe"' in text
    assert (s["riot_id"], s["platform"], s["queues"], s["history"]) == ("Mon Pseudo#EUW", "eun1", [420, 440], "season")
    assert s["key_expires_at"] is None  # key was not saved through the app


def test_save_new_key_sets_expiry(client, files):
    payload = {"riot_id": "Player01#TEST", "platform": "euw1", "key_type": "dev", "queues": [420],
               "history": "200", "api_key": "RGAPI-new-key-9876"}
    s = client.put("/api/settings", json=payload).json()
    assert s["key_hint"] == "RGAPI-…9876"
    assert s["key_saved_at"] and s["key_expires_at"] > s["key_saved_at"]


@pytest.mark.parametrize("change", [{"riot_id": "SansTag"}, {"queues": []}, {"platform": "na1"}])
def test_invalid_settings_rejected(client, files, change):
    payload = {"riot_id": "Player01#TEST", "platform": "euw1", "key_type": "dev", "queues": [420],
               "history": "200", **change}
    assert client.put("/api/settings", json=payload).status_code == 422


# --- sync ---------------------------------------------------------------------------


def test_sync_job_imports_and_reports(tmp_path, monkeypatch):
    match, timeline = load_fixture("ranked_match.json"), load_fixture("ranked_timeline.json")

    def handler(request: httpx.Request):
        path = request.url.path
        if path.startswith("/riot/account"):
            return httpx.Response(200, json={"puuid": ME, "gameName": "Player01", "tagLine": "TEST"})
        if path.startswith("/lol/league"):
            return httpx.Response(200, json=[])
        if path.endswith("/ids"):
            return httpx.Response(200, json=[MATCH_ID] if request.url.params["start"] == "0" else [])
        return httpx.Response(200, json=timeline if path.endswith("/timeline") else match)

    monkeypatch.setenv("RIOT_API_KEY", "x")
    monkeypatch.setenv("RIOT_ID", "Player01#TEST")
    monkeypatch.setattr("riftlab.api.sync.load_prefs", lambda path: {"queues": [420], "history": "200"})
    monkeypatch.setattr("riftlab.settings_store.record_sync", lambda path: None)

    def factory(key, platform, region):
        return RiotClient(key, platform, region, transport=httpx.MockTransport(handler), sleep=lambda s: None)

    job = SyncJob(client_factory=factory, db_path=tmp_path / "sync.db", raw_dir=tmp_path / "raw")
    assert job.start()
    job.join(10)
    assert job.state["status"] == "done", job.state["message"]
    assert (job.state["new"], job.state["done"], job.state["total"]) == (1, 1, 1)

    conn = db.connect(tmp_path / "sync.db")
    assert conn.execute("SELECT COUNT(*) FROM features").fetchone()[0] == 1
    conn.close()
    assert (tmp_path / "raw" / "matches" / f"{MATCH_ID}.json").exists()


def test_benchmark_compares_me_with_reference_mids(tmp_path):
    conn = db.connect(tmp_path / "bench.db")
    db.insert_match(conn, parse_match(load_fixture("ranked_match.json"), load_fixture("ranked_timeline.json")))
    db.upsert_player(conn, "puuid-05", "Mid#TEST", is_me=True)  # MIDDLE, team 100
    db.upsert_player(conn, "puuid-07", "Ref#TEST", tier="PLATINUM", division="II", lp=10, ref_role="MIDDLE")
    # Plays TOP, or was imported for another role: not counted in the mid comparison.
    db.upsert_player(conn, "puuid-08", "Top#TEST", tier="PLATINUM", division="I", lp=10, ref_role="MIDDLE")
    db.upsert_player(conn, "puuid-09", "Adc#TEST", tier="PLATINUM", division="I", lp=10, ref_role="BOTTOM")
    rebuild_features(conn, "puuid-05")

    def frame(puuid, minute):
        return conn.execute(
            "SELECT cs, gold, level FROM frames WHERE match_id = ? AND puuid = ? AND minute = ?",
            (MATCH_ID, puuid, minute),
        ).fetchone()

    result = queries.benchmark(conn, "puuid-05", role="MIDDLE")
    assert result["ref_players"] == 1
    assert [m["minute"] for m in result["minutes"]] == [10, 15]
    for m in result["minutes"]:
        mine, ref = frame("puuid-05", m["minute"]), frame("puuid-07", m["minute"])
        assert (m["my_games"], m["ref_games"]) == (1, 1)
        for stat in ("cs", "gold", "level"):
            assert m[stat]["me"] == mine[stat]
            assert m[stat]["ref"] == ref[stat]
            assert m[stat]["diff"] == mine[stat] - ref[stat]
    conn.close()


def test_benchmark_without_reference_players(db_path):
    conn = db.connect(db_path)
    result = queries.benchmark(conn, ME)  # ME plays TOP and there are no reference players
    conn.close()
    assert result["ref_players"] == 0
    assert all(m["cs"] == {"me": None, "ref": None, "diff": None} for m in result["minutes"])


def test_benchmark_uses_reference_players_of_the_role(tmp_path):
    conn = db.connect(tmp_path / "bench.db")
    db.insert_match(conn, parse_match(load_fixture("ranked_match.json"), load_fixture("ranked_timeline.json")))
    db.upsert_player(conn, "puuid-02", "Adc#TEST", is_me=True)  # BOTTOM, team 100
    db.upsert_player(conn, "puuid-09", "Ref#TEST", tier="PLATINUM", division="I", lp=0, ref_role="BOTTOM")
    db.upsert_player(conn, "puuid-07", "Mid#TEST", tier="PLATINUM", division="I", lp=0, ref_role="MIDDLE")
    result = queries.benchmark(conn, "puuid-02", role="BOTTOM")
    assert result["ref_players"] == 1
    assert result["minutes"][0]["ref_games"] == 1
    conn.close()


def test_main_role_prefers_adc_on_a_tie(tmp_path):
    conn = db.connect(tmp_path / "roles.db")
    db.insert_match(conn, parse_match(load_fixture("ranked_match.json"), load_fixture("ranked_timeline.json")))
    db.upsert_player(conn, ME, "Player01#TEST", is_me=True)
    rebuild_features(conn, ME)  # one TOP game
    conn.execute("PRAGMA foreign_keys = OFF")  # fake extra games: one ADC, one mid
    conn.execute(
        "INSERT INTO features (match_id, role, champion, deaths_pre15, vision_per_min, dragons_team, win) "
        "SELECT match_id || role, role, 'X', 0, 0, 0, 0 FROM matches, (SELECT 'BOTTOM' role UNION SELECT 'MIDDLE')"
    )
    info = queries.me(conn)
    assert (info["main_role_value"], info["main_role"]) == ("BOTTOM", "ADC")
    conn.close()


def test_migration_moves_reference_role_to_its_own_table(tmp_path):
    import sqlite3

    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute(
        "CREATE TABLE players (puuid TEXT PRIMARY KEY, riot_id TEXT, tier TEXT, division TEXT, lp INTEGER, "
        "is_me INTEGER NOT NULL DEFAULT 0, updated_at TEXT, ref_role TEXT)"
    )
    old.executemany(
        "INSERT INTO players (puuid, tier, is_me, ref_role) VALUES (?, ?, ?, ?)",
        [("me", "BRONZE", 1, None), ("ref", "PLATINUM", 0, "MIDDLE")],
    )
    old.commit()
    old.close()
    conn = db.connect(path)
    roles = [tuple(r) for r in conn.execute("SELECT puuid, role FROM reference_roles")]
    columns = {r["name"] for r in conn.execute("PRAGMA table_info(players)")}
    conn.close()
    assert roles == [("ref", "MIDDLE")]
    assert "ref_role" not in columns

    # Older code still running adds the column back with wrong values: they are not copied again.
    again = sqlite3.connect(path)
    again.execute("ALTER TABLE players ADD COLUMN ref_role TEXT")
    again.execute("UPDATE players SET ref_role = 'BOTTOM' WHERE puuid = 'ref'")
    again.commit()
    again.close()
    conn = db.connect(path)
    roles = [tuple(r) for r in conn.execute("SELECT puuid, role FROM reference_roles")]
    conn.close()
    assert roles == [("ref", "MIDDLE")]


def test_reference_player_can_serve_two_roles(tmp_path):
    conn = db.connect(tmp_path / "bench.db")
    db.insert_match(conn, parse_match(load_fixture("ranked_match.json"), load_fixture("ranked_timeline.json")))
    db.upsert_player(conn, "puuid-05", "Mid#TEST", is_me=True)
    db.upsert_player(conn, "puuid-07", "Ref#TEST", tier="PLATINUM", division="I", lp=0, ref_role="MIDDLE")
    db.upsert_player(conn, "puuid-07", "Ref#TEST", tier="PLATINUM", division="I", lp=0, ref_role="BOTTOM")
    assert queries.benchmark(conn, "puuid-05", role="MIDDLE")["ref_players"] == 1  # still a mid reference
    conn.close()

def test_ml_without_run(client):
    body = client.get("/api/ml").json()
    assert body["run"] is None and body["warn_games"] == 100


def test_ml_train_with_too_few_games_explains_why(client):
    r = client.post("/api/ml/train")
    assert r.status_code == 409
    assert "au moins 20" in r.json()["detail"]


def test_ml_returns_the_last_run(client, db_path):
    from tests.test_ml import make_db

    source = make_db()
    target = db.connect(db_path)
    source.backup(target)  # 60 synthetic games, keep my player row
    db.upsert_player(target, ME, "Player01#TEST", is_me=True)
    target.close()
    trained = client.post("/api/ml/train").json()["run"]
    assert client.get("/api/ml").json()["run"] == trained
    assert trained["n_games"] == 60


def test_win_curve_is_empty_before_training(client):
    assert client.get(f"/api/matches/{MATCH_ID}/win-curve").json() == {"curve": [], "model": None}
    assert client.get("/api/matches/EUW1_0/win-curve").status_code == 404


# --- history and champions ----------------------------------------------------------


def _copy_match(db_path, new_id, *, queue=420, win=True, champion=None, opponent=None, start_shift=1):
    """Duplicate the fixture game under another id, with my result, queue or champions changed."""
    conn = db.connect(db_path)
    me = conn.execute("SELECT * FROM participants WHERE match_id = ? AND puuid = ?", (MATCH_ID, ME)).fetchone()
    conn.execute(
        """INSERT INTO matches (match_id, queue_id, game_start, duration_s, patch, is_remake)
           SELECT ?, ?, game_start + ?, duration_s, patch, is_remake FROM matches WHERE match_id = ?""",
        (new_id, queue, start_shift * 3_600_000, MATCH_ID),
    )
    cols = [r[1] for r in conn.execute("PRAGMA table_info(participants)")]
    conn.execute(
        f"INSERT INTO participants ({', '.join(cols)}) SELECT {', '.join('?' if c == 'match_id' else c for c in cols)} "
        "FROM participants WHERE match_id = ?",
        (new_id, MATCH_ID),
    )
    my_team = me["team_id"]
    conn.execute("UPDATE participants SET win = (team_id = ?) = ? WHERE match_id = ?", (my_team, int(win), new_id))
    if champion:
        conn.execute("UPDATE participants SET champion = ? WHERE match_id = ? AND puuid = ?", (champion, new_id, ME))
    if opponent:
        conn.execute("UPDATE participants SET champion = ? WHERE match_id = ? AND puuid = ?",
                     (opponent, new_id, me["opponent_puuid"]))
    conn.commit()
    rebuild_features(conn, ME)
    conn.close()


def test_history_lists_all_games_with_filters(client, db_path):
    _copy_match(db_path, "EUW1_2", queue=440, win=False, champion="Jinx")
    h = client.get("/api/matches").json()
    assert (h["games"], h["wins"], h["losses"]) == (2, 1, 1)
    assert [m["match_id"] for m in h["matches"]] == ["EUW1_2", MATCH_ID]  # newest first
    assert h["matches"][0]["queue"] == "Classée flex"
    assert {c["value"] for c in h["champions"]} == {"Jinx", h["matches"][1]["champion"]}
    assert [q["value"] for q in h["queues"]] == [420, 440]

    assert client.get("/api/matches", params={"queue": 440}).json()["games"] == 1
    assert client.get("/api/matches", params={"result": "win"}).json()["matches"][0]["match_id"] == MATCH_ID
    assert client.get("/api/matches", params={"champion": "Jinx", "result": "win"}).json()["games"] == 0
    # The filter choices stay complete whatever the filter.
    assert len(client.get("/api/matches", params={"queue": 440}).json()["queues"]) == 2


def test_history_rejects_unknown_result(client):
    assert client.get("/api/matches", params={"result": "draw"}).status_code == 422


def test_champions_stats_and_matchups(client, db_path):
    conn = db.connect(db_path)
    mine, opponent = conn.execute(
        """SELECT p.champion, o.champion FROM participants p
           JOIN participants o ON o.match_id = p.match_id AND o.puuid = p.opponent_puuid
           WHERE p.match_id = ? AND p.puuid = ?""", (MATCH_ID, ME)).fetchone()
    conn.close()
    _copy_match(db_path, "EUW1_2", win=False, champion="Jinx", start_shift=1)
    _copy_match(db_path, "EUW1_3", win=False, opponent="Draven", start_shift=2)
    _copy_match(db_path, "EUW1_4", win=False, opponent="Draven", start_shift=3)
    _copy_match(db_path, "EUW1_5", win=True, opponent="Teemo", start_shift=4)

    c = client.get("/api/champions").json()
    assert c["games"] == 5
    first = c["champions"][0]
    assert (first["champion"], first["games"], first["wins"]) == (mine, 4, 2)
    assert first["low_sample"] is True  # fewer than 5 games
    assert first["kda"] == pytest.approx((first["kills"] + first["assists"]) / max(first["deaths"], 1))
    assert [r["champion"] for r in c["best_matchups"]] == [opponent]  # 1 win in 2 games
    assert [(r["champion"], r["winrate"]) for r in c["worst_matchups"]] == [("Draven", 0.0)]
    assert c["unranked_matchups"] == 1  # Teemo, seen once

    assert client.get("/api/champions", params={"role": "MIDDLE"}).json()["champions"] == []


# --- costly deaths --------------------------------------------------------------------


def test_costly_deaths_empty_before_training(client):
    body = client.get("/api/deaths/costly").json()
    assert body == {"deaths": [], "counted": 0, "avg_cost": None, "model": False}


def test_costly_deaths_worst_first_with_zone_and_match(client, db_path, monkeypatch):
    from riftlab import live, ml

    # Hand-made model: only the kill gap counts, 0.3 per kill.
    weights = [0.3 if c == "kills" else 0.0 for c in live.COLUMNS]
    model = {"columns": live.COLUMNS, "scale": [1.0] * len(live.COLUMNS), "coef": weights}
    monkeypatch.setattr(ml, "last_run", lambda conn: {"live_model": model})

    conn = db.connect(db_path)
    my_deaths = conn.execute("SELECT COUNT(*) FROM events WHERE type = 'CHAMPION_KILL' AND victim_puuid = ?",
                             (ME,)).fetchone()[0]
    conn.close()

    body = client.get("/api/deaths/costly?limit=3").json()
    assert body["model"] is True
    assert 0 < len(body["deaths"]) <= 3
    assert 0 < body["counted"] <= my_deaths
    costs = [d["cost"] for d in body["deaths"]]
    assert costs == sorted(costs)
    first = body["deaths"][0]
    assert first["match_id"] == MATCH_ID
    assert first["cost"] == pytest.approx(first["p_after"] - first["p_before"], abs=2e-4)
    assert first["minute_after"] == first["minute_before"] + 1
    assert isinstance(first["zone"], str) and first["zone"]

    assert client.get("/api/deaths/costly?role=JUNGLE").json()["deaths"] == []


def test_champion_benchmark_compares_same_champion(tmp_path):
    conn = db.connect(tmp_path / "bench.db")
    db.insert_match(conn, parse_match(load_fixture("ranked_match.json"), load_fixture("ranked_timeline.json")))
    db.upsert_player(conn, "puuid-05", "Mid#TEST", is_me=True)  # MIDDLE, team 100
    db.upsert_player(conn, "puuid-07", "Ref#TEST", tier="PLATINUM", division="II", lp=10, ref_role="MIDDLE")
    my_champ = conn.execute(
        "SELECT champion FROM participants WHERE match_id = ? AND puuid = 'puuid-05'", (MATCH_ID,)
    ).fetchone()[0]
    rebuild_features(conn, "puuid-05")

    # The reference mid plays another champion: no Platinum numbers for mine.
    result = queries.champion_benchmark(conn, "puuid-05", "MIDDLE")
    assert result["ref_players"] == 1
    (row,) = result["champions"]
    assert (row["champion"], row["my_games"], row["ref_games"]) == (my_champ, 1, 0)
    assert row["my_low_sample"] and row["ref_low_sample"]
    assert row["minutes"][0]["cs"]["ref"] is None and row["minutes"][0]["cs"]["diff"] is None
    assert row["minutes"][0]["cs"]["me"] is not None

    # Same champion on the reference side: averages and differences per minute.
    conn.execute("UPDATE participants SET champion = ? WHERE puuid = 'puuid-07'", (my_champ,))
    (row,) = queries.champion_benchmark(conn, "puuid-05", "MIDDLE")["champions"]
    assert (row["my_games"], row["ref_games"]) == (1, 1)
    assert [m["minute"] for m in row["minutes"]] == [10, 15]
    for m in row["minutes"]:
        for stat in ("cs", "gold", "level"):
            mine, ref = (conn.execute(
                f"SELECT {stat} FROM frames WHERE match_id = ? AND puuid = ? AND minute = ?",
                (MATCH_ID, p, m["minute"]),
            ).fetchone()[0] for p in ("puuid-05", "puuid-07"))
            assert m[stat] == {"me": mine, "ref": ref, "diff": mine - ref}
    conn.close()


def test_champion_benchmark_route_flags_small_samples(client, db_path):
    def copy_with_frames(new_id, **kwargs):
        _copy_match(db_path, new_id, **kwargs)
        conn = db.connect(db_path)
        cols = [r[1] for r in conn.execute("PRAGMA table_info(frames)")]
        conn.execute(
            f"INSERT INTO frames ({', '.join(cols)}) SELECT {', '.join('?' if c == 'match_id' else c for c in cols)} "
            "FROM frames WHERE match_id = ?",
            (new_id, MATCH_ID),
        )
        conn.commit()
        conn.close()

    for i in range(4):
        copy_with_frames(f"EUW1_20000000{i}", start_shift=i + 1)
    body = client.get("/api/champions/benchmark?role=TOP").json()
    assert body["role"] == "TOP" and body["ref_players"] == 0
    (row,) = body["champions"]
    assert row["my_games"] == 5 and not row["my_low_sample"]
    assert row["ref_games"] == 0 and row["ref_low_sample"]
    # Flex games are left out, as in the role comparison.
    copy_with_frames("EUW1_300000000", queue=440, start_shift=9)
    assert client.get("/api/champions/benchmark?role=TOP").json()["champions"][0]["my_games"] == 5


def test_week_report(client):
    d = client.get("/api/week").json()
    assert [w["label"] for w in d["weeks"]] == ["Cette semaine", "Semaine dernière"]
    assert d["weeks"][0]["end"] == d["weeks"][1]["start"] + 2 * (d["weeks"][1]["end"] - d["weeks"][1]["start"])
    assert {s["key"] for s in d["stats"]} == {"cs_per_min", "cs_at_10", "deaths_pre15", "gold_diff_15"}
    assert d["loss_types_available"] is False  # no ML run yet
