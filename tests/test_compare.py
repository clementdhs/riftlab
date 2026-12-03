import copy

import httpx
import pytest

from riftlab import db
from riftlab.compare import candidates, import_player, run_comparison
from riftlab.riot_client import RiotClient
from tests.conftest import load_fixture

REF = "puuid-07"  # MIDDLE in the recorded match


def _variant(match, match_id, role=None):
    m = copy.deepcopy(match)
    m["metadata"]["matchId"] = match_id
    if role:
        next(p for p in m["info"]["participants"] if p["puuid"] == REF)["teamPosition"] = role
    return m


class FakeRiot:
    """Fake league-v4 + match-v5 API that records every call."""

    def __init__(self, matches, timeline, ids, pages):
        self.matches, self.timeline, self.ids, self.pages = matches, timeline, ids, pages
        self.calls: list[str] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append(path)
        if "/league/v4/entries/" in path:
            return httpx.Response(200, json=self.pages.get(path.rsplit("/", 1)[1], []))
        if path.endswith("/ids"):
            return httpx.Response(200, json=self.ids.get(path.split("/")[6], []))
        match_id = path.split("/")[5]
        if path.endswith("/timeline"):
            return httpx.Response(200, json=self.timeline)
        return httpx.Response(200, json=self.matches[match_id])

    def count(self, suffix: str) -> int:
        return sum(1 for c in self.calls if "/matches/EUW1" in c and c.endswith(suffix))

    def client(self) -> RiotClient:
        return RiotClient("x", transport=httpx.MockTransport(self.handler), sleep=lambda s: None)


@pytest.fixture
def raw():
    return load_fixture("ranked_match.json"), load_fixture("ranked_timeline.json")


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "riftlab.db")
    yield c
    c.close()


def _entry(puuid, division, **extra):
    return {"puuid": puuid, "tier": "PLATINUM", "rank": division, "leaguePoints": 40, **extra}


def test_only_role_games_get_a_timeline_and_are_stored(raw, conn, tmp_path):
    match, timeline = raw
    matches = {
        "EUW1_1": _variant(match, "EUW1_1"),
        "EUW1_2": _variant(match, "EUW1_2"),
        "EUW1_3": _variant(match, "EUW1_3", role="TOP"),
    }
    api = FakeRiot(matches, timeline, {REF: list(matches)}, {})
    with api.client() as client:
        result = import_player(client, conn, REF, games=20, role="MIDDLE", raw_dir=tmp_path)
        assert result.role_games == 2
        assert result.riot_id is not None
        assert api.count("/timeline") == 2
        assert result.downloaded == 5  # 3 details + 2 timelines
        assert db.known_match_ids(conn) == {"EUW1_1", "EUW1_2"}

        calls_before = len(api.calls)
        again = import_player(client, conn, REF, games=20, role="MIDDLE", raw_dir=tmp_path)
    assert again.role_games == 2
    assert again.downloaded == 0
    assert api.calls[calls_before:] == [f"/lol/match/v5/matches/by-puuid/{REF}/ids"]  # all else from cache/db


def test_candidates_interleave_divisions_and_drop_inactive(raw):
    pages = {
        "I": [_entry("a1", "I"), _entry("a2", "I")],
        "II": [_entry("b1", "II"), _entry("b2", "II", inactive=True)],
    }
    api = FakeRiot({}, raw[1], {}, pages)
    with api.client() as client:
        pool = candidates(client, "PLATINUM", ("I", "II"))
    assert [e["rank"] for e in pool] == ["I", "II", "I"]
    assert {e["puuid"] for e in pool} == {"a1", "a2", "b1"}


def test_run_keeps_players_with_enough_role_games(raw, conn, tmp_path):
    match, timeline = raw
    mid_ids = [f"EUW1_{i}" for i in range(1, 4)]
    matches = {i: _variant(match, i) for i in mid_ids}
    db.upsert_player(conn, "puuid-01", "Me#TEST", is_me=True)
    pages = {"I": [_entry(REF, "I"), _entry("puuid-01", "I")], "II": [_entry("puuid-08", "II")]}
    # puuid-08 plays TOP in these games: never kept.
    api = FakeRiot(matches, timeline, {REF: mid_ids, "puuid-08": mid_ids}, pages)
    with api.client() as client:
        summary = run_comparison(
            client, conn, players=5, games=20, divisions=("I", "II"), role="MIDDLE", min_role_games=3,
            raw_dir=tmp_path, log=lambda m: None,
        )
    assert summary.kept == [REF]
    assert summary.skipped == 1
    assert summary.role_games == 3
    assert not any("by-puuid/puuid-01" in c for c in api.calls)  # never import myself as a reference
    row = conn.execute("SELECT tier, division, is_me FROM players WHERE puuid = ?", (REF,)).fetchone()
    assert tuple(row) == ("PLATINUM", "I", 0)
    roles = conn.execute("SELECT role FROM reference_roles WHERE puuid = ?", (REF,)).fetchall()
    assert [r[0] for r in roles] == ["MIDDLE"]
    assert conn.execute("SELECT COUNT(*) FROM players WHERE puuid = 'puuid-08'").fetchone()[0] == 0
