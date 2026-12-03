"""Goals I set myself (issue #4): one stat per game, followed game after game with a rolling mean."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

from riftlab.api.queries import _selected_games
from riftlab.features import cs_per_min

MAX_GOALS = 2
CURVE_GAMES = 20  # games drawn on each goal's chart
ROLLING_WINDOW = 5  # games in the rolling mean
CHECK_GAMES = 10  # a goal is met when the mean of the last CHECK_GAMES games reaches the target

# key → label, default direction, digits shown, how to read it from a game row of `_selected_games`.
STATS: dict[str, dict] = {
    "cs_per_min": {"label": "CS par minute", "direction": "at_least", "digits": 1,
                   "value": lambda g: cs_per_min(g["cs_total"], g["duration_s"])},
    "deaths_pre15": {"label": "Morts avant 15 min", "direction": "at_most", "digits": 1,
                     "value": lambda g: g["deaths_pre15"]},
    "gold_diff_15": {"label": "Écart d'or à 15 min", "direction": "at_least", "digits": 0,
                     "value": lambda g: g["gold_diff_15"]},
    "cs_at_15": {"label": "CS à 15 min", "direction": "at_least", "digits": 0,
                 "value": lambda g: g["cs_at_15"]},
    "wards_pre15": {"label": "Wards avant 15 min", "direction": "at_least", "digits": 1,
                    "value": lambda g: g["wards_pre15"]},
    "vision_per_min": {"label": "Vision par minute", "direction": "at_least", "digits": 2,
                       "value": lambda g: g["vision_per_min"]},
}
DIRECTIONS = ("at_least", "at_most")


class GoalError(ValueError):
    pass


def stat_choices() -> list[dict]:
    return [{"key": k, "label": s["label"], "direction": s["direction"], "digits": s["digits"]} for k, s in STATS.items()]


def reached(value: float, target: float, direction: str) -> bool:
    return value >= target if direction == "at_least" else value <= target


def rolling_means(values: list[float], window: int = ROLLING_WINDOW) -> list[float]:
    """Mean of each value and the (window - 1) before it; shorter at the start."""
    return [sum(values[max(0, i - window + 1): i + 1]) / len(values[max(0, i - window + 1): i + 1])
            for i in range(len(values))]


def goal_progress(
    conn: sqlite3.Connection, puuid: str, goal: dict, role: str | None = None, queue: int | None = None,
) -> dict:
    """The goal with its points (oldest first), rolling mean and verdict on the last CHECK_GAMES games.
    The goal's own role wins over `role` (the dashboard filter)."""
    stat = STATS[goal["stat"]]
    games = _selected_games(conn, puuid, "all", goal["role"] or role, queue)
    rows = [(g, stat["value"](g)) for g in games]
    rows = [(g, v) for g, v in rows if v is not None]  # e.g. no lane opponent → no gold difference
    # A few older games so that the first drawn point already has a full rolling window.
    window = list(reversed(rows[: CURVE_GAMES + ROLLING_WINDOW - 1]))
    means = rolling_means([v for _, v in window])
    shown = len(window) - min(CURVE_GAMES, len(window))
    points = [
        {"match_id": g["match_id"], "game_start": g["game_start"], "champion": g["champion"],
         "value": round(v, 2), "rolling": round(m, 2), "reached": reached(v, goal["target"], goal["direction"])}
        for (g, v), m in list(zip(window, means))[shown:]
    ]
    last = [v for _, v in rows[:CHECK_GAMES]]
    mean = sum(last) / len(last) if last else None
    return {
        **goal,
        "label": stat["label"],
        "digits": stat["digits"],
        "points": points,
        "check": {
            "games": len(last),
            "mean": mean,
            "hits": sum(reached(v, goal["target"], goal["direction"]) for v in last),
            "reached": mean is not None and reached(mean, goal["target"], goal["direction"]),
        },
    }


def list_goals(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT id, stat, direction, target, role FROM goals ORDER BY id"
    )]


def goals_view(conn: sqlite3.Connection, puuid: str, role: str | None = None, queue: int | None = None) -> dict:
    """`queue` (the dashboard's queue filter) applies to every goal."""
    return {
        "goals": [goal_progress(conn, puuid, g, role, queue) for g in list_goals(conn)],
        "stats": stat_choices(),
        "max_goals": MAX_GOALS,
        "rolling_window": ROLLING_WINDOW,
        "check_games": CHECK_GAMES,
    }


def _validate(stat: str, direction: str) -> None:
    if stat not in STATS:
        raise GoalError(f"Statistique inconnue : {stat}.")
    if direction not in DIRECTIONS:
        raise GoalError(f"Sens inconnu : {direction}.")


def create_goal(conn: sqlite3.Connection, stat: str, direction: str, target: float, role: str | None = None) -> int:
    _validate(stat, direction)
    if conn.execute("SELECT COUNT(*) FROM goals").fetchone()[0] >= MAX_GOALS:
        raise GoalError(f"{MAX_GOALS} objectifs au maximum : supprime-en un d'abord.")
    with conn:
        cur = conn.execute(
            "INSERT INTO goals (stat, direction, target, role, created_at) VALUES (?, ?, ?, ?, ?)",
            (stat, direction, target, role or None, datetime.now(UTC).isoformat(timespec="seconds")),
        )
    return cur.lastrowid


def update_goal(conn: sqlite3.Connection, goal_id: int, stat: str, direction: str, target: float,
                role: str | None = None) -> bool:
    _validate(stat, direction)
    with conn:
        cur = conn.execute(
            "UPDATE goals SET stat = ?, direction = ?, target = ?, role = ? WHERE id = ?",
            (stat, direction, target, role or None, goal_id),
        )
    return cur.rowcount > 0


def delete_goal(conn: sqlite3.Connection, goal_id: int) -> bool:
    with conn:
        return conn.execute("DELETE FROM goals WHERE id = ?", (goal_id,)).rowcount > 0
