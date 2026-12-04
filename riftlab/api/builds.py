"""Item builds (issue #14): my first back and core items vs the Platinum players on the same champion.

Rules in riftlab/purchases.py. Platinum games = the reference players of the role
(`reference_roles`, my own games left out, as in counterpick); remakes left out on both sides.
Every figure comes with the number of games it rests on.
"""

from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict

from riftlab import purchases
from riftlab.api.queries import _main_role

TOP_ITEMS = 3  # items listed per core slot


def _games(conn: sqlite3.Connection, puuid: str, role: str, tier: str) -> list[sqlite3.Row]:
    """(source, match_id, puuid, champion) of my games and the Platinum games in the role."""
    return conn.execute(
        """SELECT 'mine' AS source, p.match_id, p.puuid, p.champion
           FROM participants p JOIN matches m ON m.match_id = p.match_id AND m.is_remake = 0
           WHERE p.puuid = :me AND p.role = :role
           UNION ALL
           SELECT 'platinum', p.match_id, p.puuid, p.champion
           FROM participants p
           JOIN matches m ON m.match_id = p.match_id AND m.is_remake = 0
           JOIN reference_roles r ON r.puuid = p.puuid AND r.role = p.role
           JOIN players pl ON pl.puuid = p.puuid AND pl.is_me = 0 AND pl.tier = :tier
           WHERE p.role = :role
             AND p.match_id NOT IN (SELECT match_id FROM participants WHERE puuid = :me)""",
        {"me": puuid, "role": role, "tier": tier},
    ).fetchall()


def _purchases(conn: sqlite3.Connection, games: list[sqlite3.Row]) -> dict[tuple[str, str], list[dict]]:
    """Purchases of each (match_id, puuid), in order. Games without any were imported before #14."""
    found: dict[tuple[str, str], list[dict]] = defaultdict(list)
    match_ids = sorted({g["match_id"] for g in games})
    for start in range(0, len(match_ids), 500):
        chunk = match_ids[start : start + 500]
        for row in conn.execute(
            f"""SELECT match_id, puuid, timestamp_ms, item_id, gold FROM item_purchases
                WHERE match_id IN ({",".join("?" * len(chunk))}) ORDER BY match_id, purchase_idx""",
            chunk,
        ):
            found[(row["match_id"], row["puuid"])].append(dict(row))
    return found


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def summarize(games: list[list[dict]]) -> dict:
    """Figures for a list of games, each given as one player's purchases in order."""
    backs = [b for b in (purchases.first_back(g) for g in games) if b]
    cores = [purchases.core_items(g) for g in games]
    slots = []
    for slot in range(purchases.CORE_SLOTS):
        reached = [c[slot] for c in cores if len(c) > slot]
        counts = Counter(p["item_id"] for p in reached)
        items = [
            {
                "item_id": item_id,
                "name": purchases.item_name(item_id),
                "games": n,
                "share": n / len(reached),
                "minute": _mean([p["timestamp_ms"] / 60_000 for p in reached if p["item_id"] == item_id]),
            }
            for item_id, n in counts.most_common(TOP_ITEMS)
        ]
        slots.append({"slot": slot + 1, "games": len(reached), "items": items})
    done = sum(purchases.completed_by_15(g) for g in games)
    return {
        "games": len(games),
        "first_back": {
            "games": len(backs),
            "minute": _mean([b["timestamp_ms"] / 60_000 for b in backs]),
            "gold": _mean([b["gold"] for b in backs]),
        },
        "completed_15": {"games": len(games), "count": done, "rate": done / len(games) if games else None},
        "core_slots": slots,
    }


def builds(
    conn: sqlite3.Connection, puuid: str, role: str | None = None, champion: str | None = None,
    tier: str = "PLATINUM",
) -> dict:
    role = role or _main_role(conn)
    games = _games(conn, puuid, role, tier)
    bought = _purchases(conn, games)
    with_data = [g for g in games if bought.get((g["match_id"], g["puuid"]))]

    counts: dict[str, dict] = {}
    for g in with_data:
        entry = counts.setdefault(g["champion"], {"value": g["champion"], "mine": 0, "platinum": 0})
        entry[g["source"]] += 1
    champions = sorted((c for c in counts.values() if c["mine"]), key=lambda c: (-c["mine"], c["value"]))
    if champion is None and champions:
        champion = champions[0]["value"]

    sides = {
        source: summarize([bought[(g["match_id"], g["puuid"])] for g in with_data
                           if g["source"] == source and g["champion"] == champion])
        for source in ("mine", "platinum")
    }
    return {
        "role": role,
        "champion": champion,
        "champions": champions,
        "missing_purchases": len(games) - len(with_data),  # games imported before purchases were
        "rules": {
            "first_back_after_s": purchases.FIRST_BACK_AFTER_MS // 1000,
            "group_gap_s": purchases.GROUP_GAP_MS // 1000,
            "core_min_gold": purchases.CORE_MIN_GOLD,
            "completed_by_min": purchases.COMPLETED_BY_MS // 60_000,
        },
        **sides,
    }


def match_purchases(conn: sqlite3.Connection, match_id: str, puuid: str) -> dict | None:
    """My purchases in one game, with the first back and the kind of each item."""
    if not conn.execute("SELECT 1 FROM participants WHERE match_id = ? AND puuid = ?", (match_id, puuid)).fetchone():
        return None
    rows = [
        dict(r) for r in conn.execute(
            "SELECT timestamp_ms, item_id, gold FROM item_purchases WHERE match_id = ? AND puuid = ? ORDER BY purchase_idx",
            (match_id, puuid),
        )
    ]
    back = purchases.first_back(rows)
    visits = []
    for group in purchases.shop_visits(rows):
        visits.append({
            "timestamp_ms": group[0]["timestamp_ms"],
            "gold": sum(p["gold"] or 0 for p in group),
            "first_back": back is not None and group[0]["timestamp_ms"] == back["timestamp_ms"],
            "items": [
                {**p, "name": purchases.item_name(p["item_id"]), "kind": purchases.item_kind(p["item_id"])}
                for p in group
            ],
        })
    return {
        "match_id": match_id,
        "visits": visits,
        "first_back": back,
        "core": [{"item_id": p["item_id"], "name": purchases.item_name(p["item_id"]), "timestamp_ms": p["timestamp_ms"]}
                 for p in purchases.core_items(rows)],
        "completed_15": purchases.completed_by_15(rows),
        "rules": {"first_back_after_s": purchases.FIRST_BACK_AFTER_MS // 1000,
                  "group_gap_s": purchases.GROUP_GAP_MS // 1000},
    }
