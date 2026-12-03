"""Weekly report (issue #5): this week against last week, Monday to Sunday in local time."""

from __future__ import annotations

import sqlite3
import statistics
from collections import Counter
from datetime import datetime, timedelta

from riftlab.features import cs_per_min

# Same roles as ml.ML_ROLES (not imported: riftlab.ml pulls in scikit-learn).
# Support or jungle games have other CS and gold standards and would blur the comparison.
STAT_ROLES = ("BOTTOM", "MIDDLE")
# Below this many ADC/mid games in either week, no stat is called better or worse.
MIN_GAMES = 3
# A change smaller than this share of the stat's usual spread (standard deviation over all
# my ADC/mid games) is called stable: with 3 to 10 games a week, smaller moves are noise.
MIN_EFFECT = 0.5

STATS = {
    "cs_per_min": {"label": "CS/min", "better": "high", "digits": 1},
    "cs_at_10": {"label": "CS à 10 min", "better": "high", "digits": 0},
    "deaths_pre15": {"label": "Morts avant 15 min", "better": "low", "digits": 1},
    "gold_diff_15": {"label": "Écart d'or à 15 min", "better": "high", "digits": 0},
}


def week_start(now: datetime) -> datetime:
    """Monday 00:00 of the week holding `now`, in now's time zone (the machine's when naive)."""
    local = now if now.tzinfo else now.astimezone()
    return (local - timedelta(days=local.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)


def _games(conn: sqlite3.Connection, puuid: str) -> list[dict]:
    rows = conn.execute(
        """
        SELECT f.match_id, f.role, f.win, f.cs_at_10, f.deaths_pre15, f.gold_diff_15,
               m.game_start, m.duration_s, p.cs_total
        FROM features f
        JOIN matches m USING (match_id)
        JOIN participants p ON p.match_id = f.match_id AND p.puuid = ?
        ORDER BY m.game_start
        """,
        (puuid,),
    ).fetchall()
    return [{**dict(r), "cs_per_min": cs_per_min(r["cs_total"], r["duration_s"])} for r in rows]


def _mean(values: list) -> float | None:
    present = [v for v in values if v is not None]
    return sum(present) / len(present) if present else None


def _loss_types(losses: list[dict], run: dict | None) -> dict:
    """Each loss of the week is given the type the last ML run put it in."""
    types = (run or {}).get("loss_types") or []
    by_match = {m: t for t in types for m in t.get("match_ids", [])}
    counts = Counter(by_match[g["match_id"]]["name"] for g in losses if g["match_id"] in by_match)
    advice = {t["name"]: t["advice"] for t in types}
    ranked = [{"name": n, "advice": advice[n], "count": c} for n, c in counts.most_common()]
    return {
        "types": ranked,
        "top": ranked[0] if ranked else None,
        "unclassified": len(losses) - sum(counts.values()),
    }


def _week(games: list[dict], start: datetime, end: datetime, label: str, run: dict | None) -> dict:
    lo, hi = int(start.timestamp() * 1000), int(end.timestamp() * 1000)
    week = [g for g in games if lo <= g["game_start"] < hi]
    role_games = [g for g in week if g["role"] in STAT_ROLES]
    wins = sum(g["win"] for g in week)
    return {
        "label": label,
        "start": lo,
        "end": hi,
        "games": len(week),
        "wins": wins,
        "winrate": wins / len(week) if week else None,
        "role_games": len(role_games),
        "means": {k: _mean([g[k] for g in role_games]) for k in STATS},
        "losses": _loss_types([g for g in week if not g["win"]], run),
    }


def _verdict(stat: str, current: float | None, previous: float | None, spread: float | None, enough: bool) -> str:
    if current is None or previous is None or not enough:
        return "unknown"
    if not spread or abs(current - previous) < MIN_EFFECT * spread:
        return "stable"
    improved = (current > previous) == (STATS[stat]["better"] == "high")
    return "better" if improved else "worse"


def weekly(conn: sqlite3.Connection, puuid: str, run: dict | None, now: datetime | None = None) -> dict:
    """This week and last week: games, wins, ADC/mid stats compared, and the most frequent loss type.

    `run` is the last ML result (`ml.last_run`); its loss types list the games of each type, so
    the week's losses are labelled without refitting KMeans. A loss missing from it (another
    role, or played after the last training) is counted as unclassified.
    """
    start = week_start(now or datetime.now().astimezone())
    previous_start = start - timedelta(days=7)
    games = _games(conn, puuid)
    current = _week(games, start, start + timedelta(days=7), "Cette semaine", run)
    previous = _week(games, previous_start, start, "Semaine dernière", run)

    all_role_games = [g for g in games if g["role"] in STAT_ROLES]
    enough = current["role_games"] >= MIN_GAMES and previous["role_games"] >= MIN_GAMES
    stats = []
    for key, meta in STATS.items():
        values = [g[key] for g in all_role_games if g[key] is not None]
        spread = statistics.pstdev(values) if len(values) >= 2 else None
        cur, prev = current["means"][key], previous["means"][key]
        stats.append({
            "key": key,
            "label": meta["label"],
            "better": meta["better"],
            "digits": meta["digits"],
            "current": cur,
            "previous": prev,
            "diff": cur - prev if cur is not None and prev is not None else None,
            "threshold": MIN_EFFECT * spread if spread else None,
            "verdict": _verdict(key, cur, prev, spread, enough),
        })
    has_types = bool((run or {}).get("loss_types")) and all(
        "match_ids" in t for t in (run or {}).get("loss_types", [])
    )
    return {
        "weeks": [current, previous],
        "stats": stats,
        "enough": enough,
        "min_games": MIN_GAMES,
        "loss_types_available": has_types,
    }
