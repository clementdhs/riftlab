"""Per-game stats: `python -m riftlab.features` rebuilds the features table (my games).

`compute_features` works for any player: ml.py also uses it, in memory, on the Platinum
reference players' games.

`--show N` prints my last N games (KDA, CS/min...) to compare with OP.GG.
Values that cannot be computed (game shorter than 15 min, no lane opponent)
are left empty (NULL) rather than guessed.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime

from riftlab import db

MS_PER_MIN = 60_000
EARLY_GAME_MIN = 15


def _frame(conn: sqlite3.Connection, match_id: str, puuid: str | None, minute: int) -> sqlite3.Row | None:
    if puuid is None:
        return None
    return conn.execute(
        "SELECT gold, xp, cs FROM frames WHERE match_id = ? AND puuid = ? AND minute = ?",
        (match_id, puuid, minute),
    ).fetchone()


def _diff(mine: sqlite3.Row | None, theirs: sqlite3.Row | None, column: str) -> int | None:
    if mine is None or theirs is None:
        return None
    return mine[column] - theirs[column]


def compute_features(conn: sqlite3.Connection, puuid: str, role: str | None = None) -> list[dict]:
    """One row per non-remake game of this player, oldest first; `role` keeps only games in that role."""
    games = conn.execute(
        """
        SELECT p.*, m.duration_s
        FROM participants p JOIN matches m USING (match_id)
        WHERE p.puuid = :puuid AND m.is_remake = 0 AND (:role IS NULL OR p.role = :role)
        ORDER BY m.game_start
        """,
        {"puuid": puuid, "role": role},
    ).fetchall()

    rows = []
    for g in games:
        match_id, opponent = g["match_id"], g["opponent_puuid"]
        me10, me15 = _frame(conn, match_id, puuid, 10), _frame(conn, match_id, puuid, 15)
        opp10, opp15 = _frame(conn, match_id, opponent, 10), _frame(conn, match_id, opponent, 15)

        deaths_pre15 = conn.execute(
            "SELECT COUNT(*) FROM events WHERE match_id = ? AND type = 'CHAMPION_KILL' "
            "AND victim_puuid = ? AND timestamp_ms < ?",
            (match_id, puuid, EARLY_GAME_MIN * MS_PER_MIN),
        ).fetchone()[0]
        team_kills = conn.execute(
            "SELECT SUM(kills) FROM participants WHERE match_id = ? AND team_id = ?",
            (match_id, g["team_id"]),
        ).fetchone()[0]
        dragons = conn.execute(
            "SELECT COUNT(*) FROM events WHERE match_id = ? AND type = 'ELITE_MONSTER_KILL' "
            "AND team_id = ? AND detail LIKE '%DRAGON'",
            (match_id, g["team_id"]),
        ).fetchone()[0]
        early = _early_game(conn, match_id, puuid, g["team_id"])

        rows.append(
            {
                "match_id": match_id,
                "role": g["role"],
                "champion": g["champion"],
                "cs_at_10": me10["cs"] if me10 else None,
                "cs_at_15": me15["cs"] if me15 else None,
                "gold_diff_15": _diff(me15, opp15, "gold"),
                "xp_diff_10": _diff(me10, opp10, "xp"),
                "deaths_pre15": deaths_pre15,
                "vision_per_min": g["vision_score"] / (g["duration_s"] / 60),
                "kill_participation": (g["kills"] + g["assists"]) / team_kills if team_kills else None,
                "dragons_team": dragons,
                **early,
                "win": g["win"],
            }
        )
    return rows


def _early_game(conn: sqlite3.Connection, match_id: str, puuid: str, team_id: int) -> dict:
    """Stats measured before 15:00 only, so the ML model never sees the outcome.

    Assists are not stored in `events`, so kill participation before 15 min cannot
    be computed; my kills and the team kill difference stand in for it.
    """
    row = conn.execute(
        """
        SELECT
            SUM(type = 'CHAMPION_KILL' AND killer_puuid = :me),
            SUM(type = 'CHAMPION_KILL' AND team_id = :team) - SUM(type = 'CHAMPION_KILL' AND team_id = 300 - :team),
            SUM(type = 'WARD_PLACED' AND killer_puuid = :me),
            SUM(type = 'ELITE_MONSTER_KILL' AND team_id = :team AND detail LIKE '%DRAGON')
        FROM events WHERE match_id = :match AND timestamp_ms < :limit
        """,
        {"me": puuid, "team": team_id, "match": match_id, "limit": EARLY_GAME_MIN * MS_PER_MIN},
    ).fetchone()
    kills, kill_diff, wards, dragons = (value or 0 for value in row)
    return {"kills_pre15": kills, "kill_diff_15": kill_diff, "wards_pre15": wards, "dragons_pre15": dragons}


def rebuild_features(conn: sqlite3.Connection, puuid: str) -> int:
    rows = compute_features(conn, puuid)
    with conn:
        conn.execute("DELETE FROM features")
        if rows:
            columns = list(rows[0])
            conn.executemany(
                f"INSERT INTO features ({', '.join(columns)}) VALUES ({', '.join(':' + c for c in columns)})",
                rows,
            )
    return len(rows)


# --- display ------------------------------------------------------------------------


def kda(kills: int, deaths: int, assists: int) -> float | None:
    """(kills + assists) / deaths, as on OP.GG. None means 'Perfect' (no death)."""
    return (kills + assists) / deaths if deaths else None


def cs_per_min(cs_total: int, duration_s: int) -> float:
    return cs_total / (duration_s / 60)


def last_games(conn: sqlite3.Connection, puuid: str, n: int) -> list[str]:
    games = conn.execute(
        """
        SELECT m.game_start, m.duration_s, m.is_remake, p.champion, p.role, p.win,
               p.kills, p.deaths, p.assists, p.cs_total
        FROM participants p JOIN matches m USING (match_id)
        WHERE p.puuid = ? ORDER BY m.game_start DESC LIMIT ?
        """,
        (puuid, n),
    ).fetchall()
    lines = [f"{'Date':16}  {'Champion':12} {'Rôle':8} {'Rés.':8} {'K/D/A':9} {'KDA':>6} {'CS/min':>6}  Durée"]
    for g in games:
        result = "Remake" if g["is_remake"] else ("Victoire" if g["win"] else "Défaite")
        ratio = kda(g["kills"], g["deaths"], g["assists"])
        ratio_text = "-" if g["is_remake"] else ("Parfait" if ratio is None else f"{ratio:.2f}")
        kda_text = f"{g['kills']}/{g['deaths']}/{g['assists']}"
        lines.append(
            f"{datetime.fromtimestamp(g['game_start'] / 1000):%d/%m/%Y %H:%M}  "
            f"{g['champion']:12} {(g['role'] or '-'):8} {result:8} "
            f"{kda_text:9} {ratio_text:>6} "
            f"{cs_per_min(g['cs_total'], g['duration_s']):6.1f}  "
            f"{g['duration_s'] // 60}:{g['duration_s'] % 60:02d}"
        )
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m riftlab.features", description="Recalcule mes stats par partie.")
    parser.add_argument("--show", type=int, metavar="N", help="affiche mes N dernières parties (comparaison OP.GG)")
    args = parser.parse_args(argv)

    conn = db.connect()
    try:
        puuid = db.my_puuid(conn)
        if puuid is None:
            print("Aucun joueur en base : lance d'abord python -m riftlab.ingest.", file=sys.stderr)
            return 1
        n = rebuild_features(conn, puuid)
        print(f"Table features recalculée : {n} partie(s) (remakes exclus).")
        if args.show:
            print()
            print("\n".join(last_games(conn, puuid, args.show)))
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
