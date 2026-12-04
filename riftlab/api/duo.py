"""My bot lane duo (issue #16): win rate and 15-minute stats by my support's champion, and
against each enemy duo (ADC + support).

Only my BOTTOM games count. The other three bot laners come from `participants` (role and team),
the 15-minute stats from my `features` row. Every figure comes with its number of games.
"""

from __future__ import annotations

import sqlite3

from riftlab.api.queries import CHAMPION_MIN_GAMES

# Below this, a duo's numbers are flagged as unreliable. Enemy duos are all listed, even those met
# once (with few games, most are): the warning says how much to trust them.
DUO_MIN_GAMES = CHAMPION_MIN_GAMES
STATS = ("gold_diff_15", "cs_at_15", "xp_diff_10", "deaths_pre15", "kill_diff_15")


def _games(conn: sqlite3.Connection, puuid: str, queue: int | None) -> list[sqlite3.Row]:
    sql = """
        SELECT f.match_id, f.win, f.gold_diff_15, f.cs_at_15, f.xp_diff_10, f.deaths_pre15, f.kill_diff_15,
               (SELECT champion FROM participants WHERE match_id = f.match_id AND team_id = p.team_id
                  AND role = 'UTILITY' ORDER BY participant_id LIMIT 1) AS support,
               (SELECT champion FROM participants WHERE match_id = f.match_id AND team_id != p.team_id
                  AND role = 'BOTTOM' ORDER BY participant_id LIMIT 1) AS enemy_adc,
               (SELECT champion FROM participants WHERE match_id = f.match_id AND team_id != p.team_id
                  AND role = 'UTILITY' ORDER BY participant_id LIMIT 1) AS enemy_support
        FROM features f
        JOIN matches m USING (match_id)
        JOIN participants p ON p.match_id = f.match_id AND p.puuid = ?
        WHERE f.role = 'BOTTOM'
    """
    params: list = [puuid]
    if queue is not None:
        sql += " AND m.queue_id = ?"
        params.append(queue)
    return conn.execute(sql, params).fetchall()


def _mean(values: list) -> float | None:
    kept = [v for v in values if v is not None]
    return sum(kept) / len(kept) if kept else None


def _row(games: list[sqlite3.Row]) -> dict:
    n = len(games)
    wins = sum(g["win"] for g in games)
    return {
        "games": n,
        "wins": wins,
        "winrate": wins / n if n else None,
        **{s: _mean([g[s] for g in games]) for s in STATS},
        "games_15": sum(g["gold_diff_15"] is not None for g in games),  # games that lasted 15 min
        "low_sample": n < DUO_MIN_GAMES,
    }


def _sort_key(r: dict) -> tuple:
    return (-r["games"], -(r["winrate"] or 0), -(r["gold_diff_15"] or 0))


def duos(conn: sqlite3.Connection, puuid: str, queue: int | None = None) -> dict:
    games = _games(conn, puuid, queue)

    by_support: dict[str, list] = {}
    by_enemy: dict[tuple[str, str], list] = {}
    for g in games:
        if g["support"]:
            by_support.setdefault(g["support"], []).append(g)
        if g["enemy_adc"] and g["enemy_support"]:
            by_enemy.setdefault((g["enemy_adc"], g["enemy_support"]), []).append(g)

    supports = sorted(({"support": s, **_row(gs)} for s, gs in by_support.items()),
                      key=lambda r: (*_sort_key(r), r["support"]))
    enemies = sorted(({"adc": a, "support": s, **_row(gs)} for (a, s), gs in by_enemy.items()),
                     key=lambda r: (*_sort_key(r), r["adc"], r["support"]))
    return {
        "games": len(games),
        "overall": _row(games),
        "min_games": DUO_MIN_GAMES,
        "with_support": supports,
        "against": enemies,
        # Games where Riot gave no support position (role swaps, remakes): left out of the lists.
        "unknown_support": sum(1 for g in games if not g["support"]),
        "unknown_enemy": sum(1 for g in games if not (g["enemy_adc"] and g["enemy_support"])),
    }
