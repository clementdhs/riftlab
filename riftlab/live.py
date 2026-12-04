"""In-game win probability, minute by minute (match detail curve).

At each minute of a game we compare the two teams: gold, XP, kills, dragons, towers,
inhibitors and barons taken so far. A logistic regression learns how those gaps translate
into a probability of winning. Each gap is also multiplied by the minute, so the model can
learn that the same gap weighs more late in the game than early on.

It learns from the reference (Platinum) players' games only, never from mine: the curve
shown on one of my games is always a prediction on a game the model has never seen.
The model is stored as plain numbers (weights) in the ML run JSON.
"""

from __future__ import annotations

import sqlite3
import warnings

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

GAPS = ["gold_k", "xp_k", "kills", "dragons", "towers", "inhibitors", "barons"]
COLUMNS = GAPS + [f"{g}_x_min" for g in GAPS]
MIN_MATCHES = 100
TEST_SHARE = 0.2
CHECK_MINUTES = (10, 15, 20)

EVENT_KIND = """
    CASE
        WHEN type = 'CHAMPION_KILL' THEN 'kills'
        WHEN type = 'ELITE_MONSTER_KILL' AND detail LIKE '%DRAGON' THEN 'dragons'
        WHEN type = 'ELITE_MONSTER_KILL' AND detail = 'BARON_NASHOR' THEN 'barons'
        WHEN type = 'BUILDING_KILL' AND detail LIKE '%TURRET' THEN 'towers'
        WHEN type = 'BUILDING_KILL' AND detail = 'INHIBITOR_BUILDING' THEN 'inhibitors'
    END
"""


def team_minutes(conn: sqlite3.Connection, match_ids: list[str] | None = None) -> pd.DataFrame:
    """One row per (game, minute >= 1): gaps seen from team 100 (team 100 minus team 200)."""
    where, params = "", []
    if match_ids is not None:
        where = f"AND m.match_id IN ({', '.join('?' * len(match_ids))})"
        params = list(match_ids)

    frames = pd.read_sql_query(
        f"""
        SELECT f.match_id, f.minute,
               SUM(CASE WHEN p.team_id = 100 THEN f.gold ELSE -f.gold END) / 1000.0 AS gold_k,
               SUM(CASE WHEN p.team_id = 100 THEN f.xp ELSE -f.xp END) / 1000.0 AS xp_k,
               MAX(CASE WHEN p.team_id = 100 THEN p.win END) AS win_100,
               m.game_start
        FROM frames f
        JOIN participants p ON p.match_id = f.match_id AND p.puuid = f.puuid
        JOIN matches m ON m.match_id = f.match_id
        WHERE m.is_remake = 0 AND f.minute >= 1 {where}
        GROUP BY f.match_id, f.minute
        """,
        conn,
        params=params,
    )
    if frames.empty:
        return frames

    events = pd.read_sql_query(
        f"""
        SELECT e.match_id, (e.timestamp_ms + 59999) / 60000 AS minute, {EVENT_KIND} AS kind,
               SUM(CASE WHEN e.team_id = 100 THEN 1 ELSE -1 END) AS gap
        FROM events e JOIN matches m ON m.match_id = e.match_id
        WHERE e.team_id IN (100, 200) AND kind IS NOT NULL AND m.is_remake = 0 {where}
        GROUP BY e.match_id, minute, kind
        """,
        conn,
        params=params,
    )
    per_minute = events.pivot_table(index=["match_id", "minute"], columns="kind", values="gap", aggfunc="sum")
    per_minute = per_minute.reindex(columns=GAPS[2:], fill_value=0)

    # Gaps so far = running total of the per-minute gaps, read at each frame's minute.
    grid = frames.set_index(["match_id", "minute"])[[]]
    totals = (
        pd.concat([per_minute, grid]).groupby(level=[0, 1]).sum()
        .groupby(level=0).cumsum()
        .reindex(grid.index)
        .fillna(0)
    )
    return frames.join(totals, on=["match_id", "minute"])


def design(rows: pd.DataFrame, sign: np.ndarray | float = 1.0) -> np.ndarray:
    """Model inputs; `sign` = -1 flips the point of view to team 200."""
    gaps = rows[GAPS].to_numpy(dtype=float) * np.reshape(sign, (-1, 1))
    minute = rows["minute"].to_numpy(dtype=float).reshape(-1, 1) / 10
    return np.hstack([gaps, gaps * minute])


def _both_sides(rows: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Each minute twice, once per team: the model then gives 50 % to a perfectly even game."""
    X = np.vstack([design(rows, 1.0), design(rows, -1.0)])
    y = np.concatenate([rows["win_100"].to_numpy(), 1 - rows["win_100"].to_numpy()])
    return X, y


def _fit(rows: pd.DataFrame) -> dict:
    X, y = _both_sides(rows)
    scale = X.std(axis=0)
    scale[scale == 0] = 1.0
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = LogisticRegression(fit_intercept=False, max_iter=2000).fit(X / scale, y)
    return {"columns": COLUMNS, "scale": scale.tolist(), "coef": model.coef_[0].tolist()}


def predict(model: dict, X: np.ndarray) -> np.ndarray:
    z = (X / np.asarray(model["scale"])) @ np.asarray(model["coef"])
    return 1 / (1 + np.exp(-z))


def _accuracy_at(model: dict, rows: pd.DataFrame, minute: int) -> dict | None:
    at = rows[rows["minute"] == minute]
    if at.empty:
        return None
    predicted = predict(model, design(at)) >= 0.5
    return {"minute": minute, "games": len(at), "accuracy": float((predicted == at["win_100"].astype(bool)).mean())}


def train(conn: sqlite3.Connection, my_puuid: str | None) -> dict | None:
    """Learn on the reference players' games: oldest 80 % to fit, most recent 20 % to test,
    then fit again on all of them. My own games are only used to check the result."""
    mine = {r[0] for r in conn.execute("SELECT match_id FROM participants WHERE puuid = ?", (my_puuid,))}
    rows = team_minutes(conn)
    if rows.empty:
        return None
    is_mine = rows["match_id"].isin(mine)
    reference, my_rows = rows[~is_mine], rows[is_mine]
    order = reference.groupby("match_id")["game_start"].first().sort_values().index
    if len(order) < MIN_MATCHES:
        return None
    cut = int(len(order) * (1 - TEST_SHARE))
    old, recent = reference[reference["match_id"].isin(order[:cut])], reference[reference["match_id"].isin(order[cut:])]

    held_out = _fit(old)
    model = _fit(reference)
    return {
        **model,
        "train_games": len(order),
        "test_games": len(order) - cut,
        "test": [a for m in CHECK_MINUTES if (a := _accuracy_at(held_out, recent, m))],
        "my_games": [a for m in CHECK_MINUTES if (a := _accuracy_at(model, my_rows, m))],
    }


def win_curve(conn: sqlite3.Connection, model: dict, match_id: str, team_id: int) -> list[dict]:
    """My team's estimated chance of winning at each minute of one game."""
    rows = team_minutes(conn, [match_id]).sort_values("minute")
    if rows.empty:
        return []
    sign = 1.0 if team_id == 100 else -1.0
    proba = predict(model, design(rows, sign))
    return [{"minute": 0, "p": 0.5}] + [
        {"minute": int(m), "p": round(float(p), 4)} for m, p in zip(rows["minute"], proba, strict=True)
    ]


def death_minutes(timestamp_ms: int) -> tuple[int, int]:
    """Frames just before and just after a death.

    The frame of minute m is the state of the game at m:00, and the model counts an event in
    the first frame that follows it: a death at 7:23 shows up at minute 8. So "before" is the
    frame of 7:00 and "after" the frame of 8:00. Anything else that happens in that minute
    (another kill, a dragon) is counted in the gap too.
    """
    after = (timestamp_ms + 59_999) // 60_000
    return after - 1, after


def death_costs(conn: sqlite3.Connection, model: dict, puuid: str, match_id: str | None = None) -> list[dict]:
    """Each of my deaths with my team's chance of winning just before and just after it.

    Deaths within the same minute of a game share one before/after, so they make one row
    (`deaths` = 2 or more) instead of counting the same drop twice. A death in the last
    minute of a game has no frame after it and is left out. `match_id` limits it to one game.
    """
    deaths = pd.read_sql_query(
        """
        SELECT e.match_id, e.timestamp_ms, e.x, e.y, p.team_id, p.champion, p.role, m.game_start
        FROM events e
        JOIN participants p ON p.match_id = e.match_id AND p.puuid = e.victim_puuid
        JOIN matches m ON m.match_id = e.match_id
        WHERE e.type = 'CHAMPION_KILL' AND e.victim_puuid = ? AND m.is_remake = 0
          AND (? IS NULL OR e.match_id = ?)
        ORDER BY e.match_id, e.timestamp_ms
        """,
        conn,
        params=[puuid, match_id, match_id],
    )
    if deaths.empty:
        return []

    rows = team_minutes(conn, deaths["match_id"].unique().tolist())
    p_100 = dict(zip(zip(rows["match_id"], rows["minute"]), predict(model, design(rows)), strict=True))

    def p_mine(match_id: str, minute: int, team_id: int) -> float | None:
        p = 0.5 if minute == 0 else p_100.get((match_id, minute))  # minute 0: nothing has happened yet
        if p is None:
            return None
        return float(p) if team_id == 100 else 1 - float(p)

    out: dict[tuple[str, int], dict] = {}
    for d in deaths.itertuples(index=False):
        before, after = death_minutes(int(d.timestamp_ms))
        key = (d.match_id, after)
        if key in out:
            out[key]["deaths"] += 1
            continue
        p_before, p_after = p_mine(d.match_id, before, d.team_id), p_mine(d.match_id, after, d.team_id)
        if p_before is None or p_after is None:
            continue
        out[key] = {
            "match_id": d.match_id,
            "game_start": int(d.game_start),
            "champion": d.champion,
            "role": d.role,
            "time_ms": int(d.timestamp_ms),
            "minute_before": before,
            "minute_after": after,
            "x": None if pd.isna(d.x) else int(d.x),
            "y": None if pd.isna(d.y) else int(d.y),
            "p_before": round(p_before, 4),
            "p_after": round(p_after, 4),
            "cost": round(p_after - p_before, 4),
            "deaths": 1,
        }
    return list(out.values())
