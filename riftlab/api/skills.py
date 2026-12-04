"""Skill order and level 6 timing per champion (issue #15): me against the Platinum players.

For each of my champions in a role: my most frequent skill order and my average minute of level 6,
next to the same figures for the reference players (`reference_roles`, same role) on that champion.
Every figure comes with the number of games it rests on.

Skill order = the order in which Q, W and E are maxed (5 points): the skill maxed first leads, the
other two follow by number of points, then by their first point. A game where no basic skill reached
5 points (too short) has no order. Opening = the skills of the first three points.
"""

from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict

from riftlab.api.queries import _main_role

KEYS = {1: "Q", 2: "W", 3: "E", 4: "R"}
MAX_POINTS = 5
LEVEL = 6


def skill_order(slots: list[int]) -> str | None:
    """'Q > E > W' from the skill slots in the order they were levelled, or None if nothing was maxed."""
    basics = [s for s in slots if s in (1, 2, 3)]
    count: Counter[int] = Counter()
    maxed_at: dict[int, int] = {}
    first: dict[int, int] = {}
    for i, slot in enumerate(basics):
        count[slot] += 1
        first.setdefault(slot, i)
        if count[slot] == MAX_POINTS:
            maxed_at[slot] = i
    if not maxed_at:
        return None
    ranked = sorted((1, 2, 3), key=lambda s: (maxed_at.get(s, len(basics)), -count[s], first.get(s, len(basics))))
    return " > ".join(KEYS[s] for s in ranked)


def opening(slots: list[int]) -> str | None:
    return " ".join(KEYS[s] for s in slots[:3]) if len(slots) >= 3 else None


def _games(conn: sqlite3.Connection, sql: str, params: tuple) -> dict[str, list[dict]]:
    """champion -> one dict per game: skill slots in order and the level 6 time (ms, or None)."""
    rows = conn.execute(
        f"""WITH g AS ({sql})
            SELECT g.champion, g.match_id, g.puuid, l.timestamp_ms AS level6_ms,
                   (SELECT group_concat(skill_slot, '') FROM
                       (SELECT skill_slot FROM skill_ups s
                        WHERE s.match_id = g.match_id AND s.puuid = g.puuid ORDER BY seq)) AS slots
            FROM g LEFT JOIN level_ups l ON l.match_id = g.match_id AND l.puuid = g.puuid AND l.level = ?""",
        (*params, LEVEL),
    ).fetchall()
    by_champion: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        if r["slots"] is None and r["level6_ms"] is None:
            continue  # imported before issue #15: nothing to count until `--rebuild`
        by_champion[r["champion"]].append(
            {"slots": [int(c) for c in r["slots"] or ""], "level6_ms": r["level6_ms"]}
        )
    return by_champion


def _my_games(conn: sqlite3.Connection, puuid: str, role: str) -> dict[str, list[dict]]:
    return _games(
        conn,
        "SELECT f.champion, f.match_id, ? AS puuid FROM features f WHERE f.role = ?",
        (puuid, role),
    )


def _platinum_games(conn: sqlite3.Connection, puuid: str, role: str, tier: str) -> dict[str, list[dict]]:
    """Games of the reference players in the role, remakes and games I play in left out."""
    return _games(
        conn,
        """SELECT p.champion, p.match_id, p.puuid FROM participants p
           JOIN matches m ON m.match_id = p.match_id AND m.is_remake = 0
           JOIN reference_roles r ON r.puuid = p.puuid AND r.role = p.role
           JOIN players pl ON pl.puuid = p.puuid AND pl.is_me = 0 AND pl.tier = ?
           WHERE p.role = ? AND p.match_id NOT IN (SELECT match_id FROM participants WHERE puuid = ?)""",
        (tier, role, puuid),
    )


def _most_frequent(values: list[str | None]) -> dict:
    known = [v for v in values if v]
    if not known:
        return {"value": None, "count": 0, "games": 0}
    counts = Counter(known)
    value, count = min(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return {"value": value, "count": count, "games": len(known)}


def summarize(games: list[dict]) -> dict:
    """Most frequent order and opening ("count" games out of "games"), average level 6 minute."""
    times = [g["level6_ms"] for g in games if g["level6_ms"] is not None]
    return {
        "games": len(games),
        "order": _most_frequent([skill_order(g["slots"]) for g in games]),
        "opening": _most_frequent([opening(g["slots"]) for g in games]),
        "level6_min": sum(times) / len(times) / 60_000 if times else None,
        "level6_games": len(times),
    }


def skill_orders(conn: sqlite3.Connection, puuid: str, role: str | None = None, tier: str = "PLATINUM") -> dict:
    role = role or _main_role(conn)
    mine = _my_games(conn, puuid, role)
    in_role = conn.execute("SELECT COUNT(*) FROM features WHERE role = ?", (role,)).fetchone()[0]
    plat = _platinum_games(conn, puuid, role, tier)
    champions = [
        {"champion": champ, "mine": summarize(games), "platinum": summarize(plat.get(champ, []))}
        for champ, games in mine.items()
    ]
    champions.sort(key=lambda c: (-c["mine"]["games"], c["champion"]))
    # Games imported before issue #15 have no skill data until `python -m riftlab.ingest --rebuild`.
    missing = in_role - sum(c["mine"]["games"] for c in champions)
    return {"role": role, "tier": tier, "champions": champions, "missing_games": missing}
