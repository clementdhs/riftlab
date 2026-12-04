"""Rank and LP over time (issue #17), from the points saved by db.save_my_rank at each sync."""

from __future__ import annotations

import sqlite3

QUEUE_LABELS = {420: "Solo/duo", 440: "Flex"}
TIERS = ("IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "EMERALD", "DIAMOND")
APEX = ("MASTER", "GRANDMASTER", "CHALLENGER")
DIVISIONS = ("IV", "III", "II", "I")
# Master, Grandmaster and Challenger share one LP ladder that starts above Diamond I.
APEX_START = len(TIERS) * 400


def score(tier: str, division: str | None, lp: int) -> int:
    """One number to plot: 100 per division, 400 per tier (Iron IV 0 LP = 0)."""
    if tier in APEX:
        return APEX_START + lp
    if tier not in TIERS:
        raise ValueError(f"unknown tier {tier!r}")
    step = DIVISIONS.index(division) if division in DIVISIONS else 0
    return TIERS.index(tier) * 400 + step * 100 + lp


def rank_history(conn: sqlite3.Connection, puuid: str) -> dict:
    rows = conn.execute(
        "SELECT queue_id, recorded_at, tier, division, lp, wins, losses FROM rank_history "
        "WHERE puuid = ? ORDER BY queue_id, recorded_at, id",
        (puuid,),
    ).fetchall()
    queues: dict[int, list[dict]] = {}
    for r in rows:
        if r["tier"] not in TIERS and r["tier"] not in APEX:
            continue  # a tier Riot may add later: left out rather than plotted at a wrong height
        queues.setdefault(r["queue_id"], []).append(
            {**dict(r), "score": score(r["tier"], r["division"], r["lp"])}
        )
    result = []
    for queue_id in sorted(queues, key=lambda q: (q != 420, q)):  # solo/duo first
        points = queues[queue_id]
        for p in points:
            del p["queue_id"]
        result.append({
            "queue_id": queue_id,
            "label": QUEUE_LABELS.get(queue_id, str(queue_id)),
            "points": points,
            "current": points[-1],
            "change": points[-1]["score"] - points[0]["score"],
        })
    return {"queues": result}
