import copy
import json
import re

import httpx
import pytest

from riftlab import db
from riftlab.ingest import KEPT_EVENT_TYPES, fetch_match_ids, ingest, parse_match, rebuild
from riftlab.riot_client import RiotClient
from tests.conftest import load_fixture

MATCH_ID = "EUW1_1000000001"
ME = "puuid-01"


@pytest.fixture(scope="module")
def raw():
    return load_fixture("ranked_match.json"), load_fixture("ranked_timeline.json")


@pytest.fixture
def conn():
    connection = db.connect(":memory:")
    yield connection
    connection.close()


# --- parsing ------------------------------------------------------------------------


def test_parse_match_shapes(raw):
    match, timeline = raw
    rows = parse_match(match, timeline)
    n_frames = len(timeline["info"]["frames"])

    assert len(rows["matches"]) == 1
    m = rows["matches"][0]
    assert m["match_id"] == MATCH_ID
    assert m["queue_id"] == 420
    assert re.fullmatch(r"\d+\.\d+", m["patch"])
    assert m["is_remake"] == 0
    assert len(rows["participants"]) == 10
    assert len(rows["frames"]) == 10 * n_frames
    assert {f["minute"] for f in rows["frames"]} == set(range(n_frames))


def test_participant_values_match_raw(raw):
    match, timeline = raw
    rows = parse_match(match, timeline)
    by_puuid = {p["puuid"]: p for p in rows["participants"]}
    for p in match["info"]["participants"]:
        row = by_puuid[p["puuid"]]
        assert row["cs_total"] == p["totalMinionsKilled"] + p["neutralMinionsKilled"]
        assert (row["kills"], row["deaths"], row["assists"]) == (p["kills"], p["deaths"], p["assists"])
        assert row["win"] == int(p["win"])


def test_lane_opponents_are_symmetric(raw):
    rows = parse_match(*raw)
    by_puuid = {p["puuid"]: p for p in rows["participants"]}
    for p in rows["participants"]:
        opponent = by_puuid[p["opponent_puuid"]]
        assert opponent["team_id"] != p["team_id"]
        assert opponent["role"] == p["role"]
        assert opponent["opponent_puuid"] == p["puuid"]


def test_frame_cs_includes_jungle_monsters(raw):
    match, timeline = raw
    rows = parse_match(match, timeline)
    last = len(timeline["info"]["frames"]) - 1
    pf = timeline["info"]["frames"][last]["participantFrames"]["1"]
    row = next(f for f in rows["frames"] if f["puuid"] == ME and f["minute"] == last)
    assert row["cs"] == pf["minionsKilled"] + pf["jungleMinionsKilled"]
    assert row["gold"] == pf["totalGold"]


def test_events_are_filtered_and_numbered(raw):
    rows = parse_match(*raw)
    events = rows["events"]
    assert events
    assert {e["type"] for e in events} <= KEPT_EVENT_TYPES
    assert [e["event_idx"] for e in events] == list(range(len(events)))
    kills = [e for e in events if e["type"] == "CHAMPION_KILL"]
    assert all(e["killer_puuid"] or e["victim_puuid"] for e in kills)


def _timeline_with_events(timeline, events):
    tl = copy.deepcopy(timeline)
    for frame in tl["info"]["frames"]:
        frame["events"] = []
    tl["info"]["frames"][1]["events"] = events
    return tl


def test_event_attribution(raw):
    match, timeline = raw
    team_of_1 = next(p["teamId"] for p in match["info"]["participants"] if p["participantId"] == 1)
    tl = _timeline_with_events(
        timeline,
        [
            {"type": "WARD_PLACED", "timestamp": 1000, "creatorId": 1, "killerId": 0, "wardType": "YELLOW_TRINKET"},
            {"type": "BUILDING_KILL", "timestamp": 2000, "killerId": 0, "teamId": 100,
             "buildingType": "TOWER_BUILDING", "towerType": "OUTER_TURRET", "position": {"x": 1, "y": 2}},
            {"type": "ELITE_MONSTER_KILL", "timestamp": 3000, "killerId": 6, "killerTeamId": 200,
             "monsterType": "DRAGON", "monsterSubType": "FIRE_DRAGON"},
            {"type": "ITEM_PURCHASED", "timestamp": 4000, "participantId": 1, "itemId": 1055},
        ],
    )
    ward, building, dragon = parse_match(match, tl)["events"]

    assert (ward["killer_puuid"], ward["team_id"], ward["detail"]) == (ME, team_of_1, "YELLOW_TRINKET")
    # Riot's teamId on BUILDING_KILL is the team that lost it: the killer team is the other one.
    assert (building["killer_puuid"], building["team_id"], building["x"]) == (None, 200, 1)
    assert (dragon["team_id"], dragon["detail"]) == (200, "FIRE_DRAGON")


@pytest.mark.parametrize("change", ["short", "early_surrender"])
def test_remake_detection(raw, change):
    match, timeline = copy.deepcopy(raw[0]), raw[1]
    if change == "short":
        match["info"]["gameDuration"] = 200
    else:
        for p in match["info"]["participants"]:
            p["gameEndedInEarlySurrender"] = True
    assert parse_match(match, timeline)["matches"][0]["is_remake"] == 1


def test_insert_twice_does_not_duplicate(raw, conn):
    rows = parse_match(*raw)
    db.insert_match(conn, rows)
    db.insert_match(conn, rows)
    assert conn.execute("SELECT COUNT(*) FROM participants").fetchone()[0] == 10
    assert db.count_my_matches(conn, ME, 420) == 1


# --- import with a fake API ---------------------------------------------------------


class FakeRiot:
    """Fake match-v5 API that records every call."""

    def __init__(self, match, timeline, ids=(MATCH_ID,), missing=()):
        self.match, self.timeline, self.ids, self.missing = match, timeline, list(ids), set(missing)
        self.calls: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        path = request.url.path
        if path.endswith("/ids"):
            start, count = int(request.url.params["start"]), int(request.url.params["count"])
            return httpx.Response(200, json=self.ids[start : start + count])
        match_id = path.split("/")[5]
        if match_id in self.missing:
            return httpx.Response(404)
        return httpx.Response(200, json=self.timeline if path.endswith("/timeline") else self.match)

    def detail_calls(self) -> int:
        return sum(not r.url.path.endswith("/ids") for r in self.calls)

    def client(self) -> RiotClient:
        return RiotClient("x", transport=httpx.MockTransport(self.handler), sleep=lambda s: None)


def test_second_run_makes_no_detail_calls(raw, conn, tmp_path):
    api = FakeRiot(*raw)
    with api.client() as client:
        first = ingest(client, conn, ME, raw_dir=tmp_path, log=lambda m: None)
        assert (first.api_ids, first.new, first.downloaded) == (1, 1, 2)
        assert api.detail_calls() == 2

        second = ingest(client, conn, ME, raw_dir=tmp_path, log=lambda m: None)
    assert (second.already, second.new, second.downloaded) == (1, 0, 0)
    assert api.detail_calls() == 2  # unchanged: only the ID list was requested again
    assert db.count_my_matches(conn, ME, 420) == second.api_ids


def test_cached_raw_files_are_reused(raw, tmp_path):
    api = FakeRiot(*raw)
    for name, data in (("matches", raw[0]), ("timelines", raw[1])):
        (tmp_path / name).mkdir()
        (tmp_path / name / f"{MATCH_ID}.json").write_text(json.dumps(data), encoding="utf-8")

    connection = db.connect(":memory:")
    with api.client() as client:
        summary = ingest(client, connection, ME, raw_dir=tmp_path, log=lambda m: None)
    assert (summary.new, summary.downloaded, api.detail_calls()) == (1, 0, 0)


def test_missing_match_is_skipped(raw, conn, tmp_path):
    api = FakeRiot(*raw, ids=("EUW1_404", MATCH_ID), missing={"EUW1_404"})
    with api.client() as client:
        summary = ingest(client, conn, ME, raw_dir=tmp_path, log=lambda m: None)
    assert (summary.not_found, summary.new) == (1, 1)


def test_match_ids_are_paginated(raw):
    api = FakeRiot(*raw, ids=[f"EUW1_{i}" for i in range(250)])
    with api.client() as client:
        ids = fetch_match_ids(client, ME, count=150, queue=420)
    assert len(ids) == 150
    pages = [(r.url.params["start"], r.url.params["count"]) for r in api.calls]
    assert pages == [("0", "100"), ("100", "50")]


def test_rebuild_from_raw_without_api(raw, conn, tmp_path):
    api = FakeRiot(*raw)
    with api.client() as client:
        ingest(client, conn, ME, raw_dir=tmp_path, log=lambda m: None)
    frames_before = conn.execute("SELECT COUNT(*) FROM frames").fetchone()[0]

    assert rebuild(conn, raw_dir=tmp_path, log=lambda m: None) == 1
    assert conn.execute("SELECT COUNT(*) FROM frames").fetchone()[0] == frames_before
