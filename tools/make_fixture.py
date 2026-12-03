"""Turn a cached match + timeline into an anonymised, trimmed test fixture.

Usage: python tools/make_fixture.py EUW1_123456789 [name]
Reads data/raw/{matches,timelines}/<id>.json and writes tests/fixtures/<name>_match.json
and <name>_timeline.json. Riot IDs and PUUIDs are replaced by fake values and the
match ID by a fake one, so the fixtures can be committed.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
FIXTURES = ROOT / "tests" / "fixtures"

# Bulky fields that the app does not use.
DROP_PARTICIPANT_KEYS = {"challenges", "perks", "missions"}
DROP_FRAME_KEYS = {"championStats", "damageStats"}
IDENTITY_KEYS = {"riotIdGameName", "riotIdTagline", "summonerName", "summonerId", "profileIcon", "summonerLevel"}


def main(match_id: str, name: str = "match") -> None:
    match = json.loads((RAW / "matches" / f"{match_id}.json").read_text(encoding="utf-8"))
    timeline = json.loads((RAW / "timelines" / f"{match_id}.json").read_text(encoding="utf-8"))

    fake_puuid = {puuid: f"puuid-{i:02d}" for i, puuid in enumerate(match["metadata"]["participants"], start=1)}
    fake_match_id = "EUW1_1000000001"

    for p in match["info"]["participants"]:
        for key in DROP_PARTICIPANT_KEYS | IDENTITY_KEYS:
            p.pop(key, None)
        p["riotIdGameName"] = f"Player{p['participantId']:02d}"
        p["riotIdTagline"] = "TEST"
    for frame in timeline["info"]["frames"]:
        for pf in frame["participantFrames"].values():
            for key in DROP_FRAME_KEYS:
                pf.pop(key, None)

    for data, suffix in ((match, "match"), (timeline, "timeline")):
        text = json.dumps(data, ensure_ascii=False)
        for real, fake in fake_puuid.items():
            text = text.replace(real, fake)
        text = text.replace(match_id, fake_match_id)
        text = text.replace(match_id.split("_")[1], fake_match_id.split("_")[1])  # gameId
        FIXTURES.mkdir(parents=True, exist_ok=True)
        (FIXTURES / f"{name}_{suffix}.json").write_text(text, encoding="utf-8")
    print(f"Fixtures written: {name}_match.json, {name}_timeline.json")


if __name__ == "__main__":
    main(*sys.argv[1:])
