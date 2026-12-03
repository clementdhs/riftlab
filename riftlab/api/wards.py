"""My wards before 15 min vs the reference players of my role.

Riot gives no position for wards (no x/y in the timeline), so only counts, pace and ward types are compared.
"""

import sqlite3

from riftlab.api.queries import CHAMPION_MIN_GAMES, _main_role, _selected_games

CUTOFF_MIN = 15
# Ward types that are comparable between players. TEEMO_MUSHROOM is a champion ability and
# UNDEFINED events have no known source (absent from my games, frequent in older reference games).
WARD_TYPES = ("YELLOW_TRINKET", "SIGHT_WARD", "CONTROL_WARD", "BLUE_TRINKET")


def _ward_stats(conn: sqlite3.Connection, pairs_sql: str, params: list) -> dict:
    """Per-game averages over the (match_id, puuid) pairs selected by `pairs_sql`; games without wards count as 0."""
    games = conn.execute(f"SELECT COUNT(*) FROM ({pairs_sql})", params).fetchone()[0]
    rows = conn.execute(
        f"""
        WITH g AS ({pairs_sql})
        SELECT e.type, e.detail, e.timestamp_ms / 60000 AS minute, COUNT(*) AS n
        FROM g JOIN events e ON e.match_id = g.match_id AND e.killer_puuid = g.puuid
        WHERE e.type IN ('WARD_PLACED', 'WARD_KILL') AND e.timestamp_ms < ?
          AND e.detail IN ({",".join("?" * len(WARD_TYPES))})
        GROUP BY 1, 2, 3
        """,
        [*params, CUTOFF_MIN * 60_000, *WARD_TYPES],
    ).fetchall()

    placed_by_type = dict.fromkeys(WARD_TYPES, 0)
    placed_by_minute = [0] * CUTOFF_MIN
    killed = 0
    for r in rows:
        if r["type"] == "WARD_PLACED":
            placed_by_type[r["detail"]] += r["n"]
            placed_by_minute[r["minute"]] += r["n"]
        else:
            killed += r["n"]

    def avg(total: int) -> float | None:
        return total / games if games else None

    cumulative, pace = 0, []
    for minute in range(1, CUTOFF_MIN + 1):
        cumulative += placed_by_minute[minute - 1]
        pace.append(avg(cumulative))
    return {
        "games": games,
        "placed": avg(sum(placed_by_type.values())),
        "by_type": {t: avg(n) for t, n in placed_by_type.items()},
        "killed": avg(killed),
        "pace": pace,  # cumulative wards placed at the end of minutes 1..15
    }


def _compare(me: float | None, ref: float | None) -> dict:
    return {"me": me, "ref": ref, "diff": me - ref if me is not None and ref is not None else None}


def ward_benchmark(
    conn: sqlite3.Connection, puuid: str, period: str = "20", role: str | None = None, tier: str = "PLATINUM"
) -> dict:
    """Wards placed and destroyed before 15 min: me vs the `tier` reference players of `role`, ranked solo/duo."""
    role = role or _main_role(conn)
    my_ids = [g["match_id"] for g in _selected_games(conn, puuid, period, role) if g["queue_id"] == 420]
    mine = _ward_stats(
        conn,
        f"SELECT match_id, ? AS puuid FROM matches WHERE is_remake = 0 "
        f"AND match_id IN ({','.join('?' * len(my_ids)) or 'NULL'})",
        [puuid, *my_ids],
    )
    ref_pairs = """
        SELECT p.match_id, p.puuid FROM participants p JOIN matches m USING (match_id)
        WHERE p.role = ? AND m.queue_id = 420 AND m.is_remake = 0 AND p.puuid IN (
            SELECT pl.puuid FROM players pl JOIN reference_roles r USING (puuid)
            WHERE pl.is_me = 0 AND pl.tier = ? AND r.role = ?)"""
    ref = _ward_stats(conn, ref_pairs, [role, tier, role])
    ref_players = conn.execute(f"SELECT COUNT(DISTINCT puuid) FROM ({ref_pairs})", [role, tier, role]).fetchone()[0]

    return {
        "tier": tier,
        "role": role,
        "ref_players": ref_players,
        "my_games": mine["games"],
        "ref_games": ref["games"],
        "min_games": CHAMPION_MIN_GAMES,
        "low_sample": mine["games"] < CHAMPION_MIN_GAMES,
        "placed": _compare(mine["placed"], ref["placed"]),
        "by_type": [{"type": t, **_compare(mine["by_type"][t], ref["by_type"][t])} for t in WARD_TYPES],
        "killed": _compare(mine["killed"], ref["killed"]),
        "pace": [
            {"minute": i + 1, "me": a, "ref": b} for i, (a, b) in enumerate(zip(mine["pace"], ref["pace"]))
        ],
    }
