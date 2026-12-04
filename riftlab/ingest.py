"""Import my ranked matches: `python -m riftlab.ingest`.

Each match costs two API calls (detail + timeline). Raw responses are cached in
data/raw/ and never downloaded twice; matches already in the database are skipped.
`--rebuild` recreates the database from the raw files without any API call.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from riftlab import backup, db
from riftlab.backup import BackupError
from riftlab.config import ConfigError, load_settings
from riftlab.features import rebuild_features
from riftlab.import_lock import ImportBusy, import_lock
from riftlab.riot_client import (
    QUEUE_RANKED_SOLO,
    RiotApiError,
    RiotAuthError,
    RiotClient,
    RiotNotFoundError,
)

RAW_DIR = db.DATA_DIR / "raw"
PAGE_SIZE = 100  # maximum allowed by match-v5
REMAKE_MAX_DURATION_S = 300

KEPT_EVENT_TYPES = {
    "CHAMPION_KILL",
    "WARD_PLACED",
    "WARD_KILL",
    "ELITE_MONSTER_KILL",  # dragons, Baron, Herald, Void grubs
    "BUILDING_KILL",  # towers, inhibitors
}


# --- parsing ------------------------------------------------------------------------


def parse_match(match: dict, timeline: dict) -> dict[str, list[dict]]:
    """Turn the raw match + timeline JSON into rows for each table."""
    info = match["info"]
    match_id = match["metadata"]["matchId"]

    duration_s = info["gameDuration"]
    if "gameEndTimestamp" not in info:  # very old matches reported milliseconds
        duration_s //= 1000
    players = info["participants"]
    is_remake = duration_s < REMAKE_MAX_DURATION_S or any(p.get("gameEndedInEarlySurrender") for p in players)

    match_row = {
        "match_id": match_id,
        "queue_id": info["queueId"],
        "game_start": info.get("gameStartTimestamp") or info["gameCreation"],
        "duration_s": duration_s,
        "patch": ".".join(info.get("gameVersion", "").split(".")[:2]) or None,
        "is_remake": int(is_remake),
    }

    participant_rows = []
    for p in players:
        role = p.get("teamPosition") or None
        participant_rows.append(
            {
                "match_id": match_id,
                "puuid": p["puuid"],
                "participant_id": p["participantId"],
                "riot_id": _riot_id(p),
                "champion": p["championName"],
                "role": role,
                "team_id": p["teamId"],
                "win": int(bool(p["win"])),
                "kills": p["kills"],
                "deaths": p["deaths"],
                "assists": p["assists"],
                "cs_total": p["totalMinionsKilled"] + p["neutralMinionsKilled"],
                "gold": p["goldEarned"],
                "damage_champs": p["totalDamageDealtToChampions"],
                "vision_score": p["visionScore"],
                "opponent_puuid": _lane_opponent(p, players),
            }
        )

    pid_to_puuid = _participant_map(match, timeline)
    pid_to_team = {p["participantId"]: p["teamId"] for p in players}

    frame_rows = []
    event_rows = []
    skill_rows = []
    level_rows = []
    for minute, frame in enumerate(timeline["info"]["frames"]):
        for pid, pf in frame["participantFrames"].items():
            position = pf.get("position") or {}
            frame_rows.append(
                {
                    "match_id": match_id,
                    "puuid": pid_to_puuid[int(pid)],
                    "minute": minute,
                    "gold": pf["totalGold"],
                    "xp": pf["xp"],
                    "level": pf["level"],
                    "cs": pf["minionsKilled"] + pf["jungleMinionsKilled"],
                    "x": position.get("x"),
                    "y": position.get("y"),
                }
            )
        for event in frame.get("events", []):
            if event.get("type") in KEPT_EVENT_TYPES:
                event_rows.append(_event_row(match_id, len(event_rows), event, pid_to_puuid, pid_to_team))
            elif (row := _progress_row(match_id, event, pid_to_puuid, skill_rows)) is not None:
                (skill_rows if "skill_slot" in row else level_rows).append(row)

    return {
        "matches": [match_row], "participants": participant_rows, "frames": frame_rows, "events": event_rows,
        "skill_ups": skill_rows, "level_ups": level_rows,
    }


def _riot_id(p: dict) -> str | None:
    name = p.get("riotIdGameName") or p.get("summonerName")
    tag = p.get("riotIdTagline")
    if not name:
        return None
    return f"{name}#{tag}" if tag else name


def _lane_opponent(p: dict, players: list[dict]) -> str | None:
    role = p.get("teamPosition")
    if not role:
        return None
    candidates = [o for o in players if o["teamId"] != p["teamId"] and o.get("teamPosition") == role]
    return candidates[0]["puuid"] if len(candidates) == 1 else None


def _participant_map(match: dict, timeline: dict) -> dict[int, str]:
    listed = timeline["info"].get("participants")
    if listed:
        return {p["participantId"]: p["puuid"] for p in listed}
    return {p["participantId"]: p["puuid"] for p in match["info"]["participants"]}


def _event_row(match_id: str, idx: int, event: dict, pid_to_puuid: dict, pid_to_team: dict) -> dict:
    kind = event["type"]
    actor_id = event.get("creatorId") if kind == "WARD_PLACED" else event.get("killerId")
    victim_id = event.get("victimId")

    if kind == "ELITE_MONSTER_KILL":
        team_id = event.get("killerTeamId")
        detail = event.get("monsterSubType") or event.get("monsterType")
    elif kind == "BUILDING_KILL":
        # For buildings Riot's teamId is the team that LOST the building.
        team_id = 300 - event["teamId"] if event.get("teamId") in (100, 200) else None
        detail = event.get("towerType") or event.get("buildingType")
    else:
        team_id = pid_to_team.get(actor_id)
        detail = event.get("wardType")

    position = event.get("position") or {}
    return {
        "match_id": match_id,
        "event_idx": idx,
        "timestamp_ms": event["timestamp"],
        "type": kind,
        "killer_puuid": pid_to_puuid.get(actor_id) if actor_id else None,
        "victim_puuid": pid_to_puuid.get(victim_id) if victim_id else None,
        "team_id": team_id,
        "detail": detail,
        "x": position.get("x"),
        "y": position.get("y"),
    }


def _progress_row(match_id: str, event: dict, pid_to_puuid: dict, skill_rows: list[dict]) -> dict | None:
    """A skill point (SKILL_LEVEL_UP, evolutions left out) or a level-up (LEVEL_UP) row, else None."""
    puuid = pid_to_puuid.get(event.get("participantId"))
    if puuid is None:
        return None
    if event.get("type") == "SKILL_LEVEL_UP" and event.get("levelUpType", "NORMAL") == "NORMAL":
        seq = 1 + sum(r["puuid"] == puuid for r in skill_rows)
        return {"match_id": match_id, "puuid": puuid, "seq": seq,
                "timestamp_ms": event["timestamp"], "skill_slot": event["skillSlot"]}
    if event.get("type") == "LEVEL_UP":
        return {"match_id": match_id, "puuid": puuid, "level": event["level"], "timestamp_ms": event["timestamp"]}
    return None


# --- raw cache ----------------------------------------------------------------------


def load_or_fetch(path: Path, fetch: Callable[[], dict]) -> tuple[dict, bool]:
    """Return (json, downloaded). Reads the cache if present, else calls the API and caches."""
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8")), False
    data = fetch()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)  # atomic: a crash never leaves a half-written file
    return data, True


# --- import -------------------------------------------------------------------------


@dataclass
class IngestSummary:
    api_ids: int = 0
    already: int = 0
    new: int = 0
    not_found: int = 0
    downloaded: int = 0


def fetch_match_ids(
    client: RiotClient, puuid: str, count: int, queue: int | None, start_time: int | None = None
) -> list[str]:
    ids: list[str] = []
    while len(ids) < count:
        page = client.get_match_ids(
            puuid, queue=queue, start=len(ids), count=min(PAGE_SIZE, count - len(ids)), start_time=start_time
        )
        ids.extend(page)
        if len(page) < PAGE_SIZE:
            break
    return list(dict.fromkeys(ids))  # drop duplicates, keep order


def ingest(
    client: RiotClient,
    conn: sqlite3.Connection,
    puuid: str,
    *,
    count: int = 200,
    queue: int | None = QUEUE_RANKED_SOLO,
    raw_dir: Path = RAW_DIR,
    log: Callable[[str], None] = print,
    start_time: int | None = None,
    on_progress: Callable[[int, int], None] | None = None,
) -> IngestSummary:
    """on_progress(done, total) is called before the first match and after each one."""
    summary = IngestSummary()
    ids = fetch_match_ids(client, puuid, count, queue, start_time)
    summary.api_ids = len(ids)

    known = db.known_match_ids(conn)
    todo = [match_id for match_id in ids if match_id not in known]
    summary.already = len(ids) - len(todo)
    if todo:
        log(f"{len(todo)} partie(s) à importer (≈ {len(todo) * 2 * 1.2 / 60:.0f} min au maximum).")
    if on_progress:
        on_progress(0, len(todo))

    for i, match_id in enumerate(todo, start=1):
        if on_progress and i > 1:
            on_progress(i - 1, len(todo))
        try:
            match, got_match = load_or_fetch(raw_dir / "matches" / f"{match_id}.json", lambda: client.get_match(match_id))
            timeline, got_tl = load_or_fetch(
                raw_dir / "timelines" / f"{match_id}.json", lambda: client.get_timeline(match_id)
            )
        except RiotNotFoundError:
            summary.not_found += 1
            log(f"[{i}/{len(todo)}] {match_id} : introuvable côté Riot, ignorée.")
            continue
        summary.downloaded += got_match + got_tl
        db.insert_match(conn, parse_match(match, timeline))
        summary.new += 1
        log(f"[{i}/{len(todo)}] {match_id}")
    if on_progress and todo:
        on_progress(len(todo), len(todo))
    return summary


def rebuild(conn: sqlite3.Connection, raw_dir: Path = RAW_DIR, log: Callable[[str], None] = print) -> int:
    """Recreate all match tables from the raw JSON files, without any API call."""
    db.clear_match_data(conn)
    rebuilt = no_timeline = 0
    for match_path in sorted((raw_dir / "matches").glob("*.json")):
        timeline_path = raw_dir / "timelines" / match_path.name
        if not timeline_path.exists():  # e.g. a reference player's game outside the compared role
            no_timeline += 1
            continue
        match = json.loads(match_path.read_text(encoding="utf-8"))
        timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
        db.insert_match(conn, parse_match(match, timeline))
        rebuilt += 1
    if no_timeline:
        log(f"{no_timeline} partie(s) sans timeline ignorée(s).")
    return rebuilt


# --- command line -------------------------------------------------------------------


def _backup(args: argparse.Namespace, reason: str) -> None:
    if not args.no_backup:
        backup.backup_database(db.DB_PATH, reason)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m riftlab.ingest", description="Importe mes parties classées.")
    parser.add_argument("--count", type=int, default=200, help="nombre de parties récentes (défaut : 200)")
    parser.add_argument("--queue", type=int, default=QUEUE_RANKED_SOLO, help="420 = solo/duo, 440 = flex")
    parser.add_argument("--rebuild", action="store_true", help="reconstruit la base depuis data/raw, sans appel API")
    parser.add_argument("--no-backup", action="store_true", help="ne sauvegarde pas la base avant (déconseillé)")
    args = parser.parse_args(argv)

    conn = db.connect(db.DB_PATH)
    try:
        if args.rebuild:  # empties the match tables: never during an import, never without a copy
            with import_lock("riftlab.ingest --rebuild"):
                _backup(args, "rebuild")
                n = rebuild(conn, RAW_DIR)
            print(f"Base reconstruite depuis les JSON bruts : {n} partie(s).")
            if (me := db.my_puuid(conn)) is not None:
                print(f"Stats recalculées : {rebuild_features(conn, me)} partie(s).")
            return 0

        settings = load_settings()
        with import_lock("riftlab.ingest"), RiotClient(settings.api_key, settings.platform, settings.region) as client:
            _backup(args, "ingest")
            account = client.get_account_by_riot_id(settings.game_name, settings.tag_line)
            puuid = account["puuid"]
            solo = next((e for e in client.get_league_entries(puuid) if e.get("queueType") == "RANKED_SOLO_5x5"), {})
            db.upsert_player(
                conn, puuid, settings.riot_id,
                tier=solo.get("tier"), division=solo.get("rank"), lp=solo.get("leaguePoints"), is_me=True,
            )
            summary = ingest(client, conn, puuid, count=args.count, queue=args.queue)

        total = db.count_my_matches(conn, puuid, args.queue)
        n_features = rebuild_features(conn, puuid)
        print()
        print(f"Parties renvoyées par l'API : {summary.api_ids}")
        print(f"Déjà en base                : {summary.already}")
        print(f"Nouvelles parties importées : {summary.new}")
        print(f"Appels détail/timeline      : {summary.downloaded}")
        if summary.not_found:
            print(f"Introuvables (ignorées)     : {summary.not_found}")
        print(f"Total en base (file {args.queue})   : {total}")
        print(f"Stats recalculées           : {n_features} partie(s), remakes exclus")
        return 0
    except ConfigError as exc:
        print(f"Configuration : {exc}", file=sys.stderr)
        return 2
    except BackupError as exc:
        print(f"{exc}\nImport annulé : la base n'a pas été modifiée. Pour importer sans copie : --no-backup.",
              file=sys.stderr)
        return 1
    except ImportBusy as exc:
        print(exc, file=sys.stderr)
        return 1
    except RiotAuthError as exc:
        print(f"Clé API : {exc}\nLes parties déjà importées sont conservées ; relance l'import après avoir changé la clé.",
              file=sys.stderr)
        return 1
    except RiotApiError as exc:
        print(f"API Riot : {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
