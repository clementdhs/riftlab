"""Champion select help: rank my champions against one enemy lane champion.

Two sources per champion of mine: my own games against that opponent, and the games of the
Platinum reference players (`reference_roles`, same role) on the same champion against it. Every
figure comes with the number of games it rests on.
"""

from __future__ import annotations

import sqlite3

from riftlab.api.queries import _main_role

# The ranking pools both sources, pulled toward 50 % as if PRIOR_GAMES games at 50 % were added,
# so that one lucky game does not put a champion on top.
PRIOR_GAMES = 4


def _my_games(conn: sqlite3.Connection, puuid: str, role: str) -> list[sqlite3.Row]:
    """My games in the role: my champion, the lane opponent's, the result and gold diff at 15."""
    return conn.execute(
        """SELECT f.champion, o.champion AS opponent, f.win, f.gold_diff_15
           FROM features f
           JOIN participants p ON p.match_id = f.match_id AND p.puuid = ?
           LEFT JOIN participants o ON o.match_id = f.match_id AND o.puuid = p.opponent_puuid
           WHERE f.role = ?""",
        (puuid, role),
    ).fetchall()


def _platinum_games(conn: sqlite3.Connection, puuid: str, role: str, tier: str) -> list[sqlite3.Row]:
    """Games of the reference players in the role, my own games left out (as in ml.train_reference)."""
    return conn.execute(
        """SELECT p.champion, o.champion AS opponent, p.win,
                  fm.gold - fo.gold AS gold_diff_15
           FROM participants p
           JOIN reference_roles r ON r.puuid = p.puuid AND r.role = p.role
           JOIN players pl ON pl.puuid = p.puuid AND pl.is_me = 0 AND pl.tier = ?
           JOIN participants o ON o.match_id = p.match_id AND o.puuid = p.opponent_puuid
           LEFT JOIN frames fm ON fm.match_id = p.match_id AND fm.puuid = p.puuid AND fm.minute = 15
           LEFT JOIN frames fo ON fo.match_id = p.match_id AND fo.puuid = o.puuid AND fo.minute = 15
           WHERE p.role = ?
             AND p.match_id NOT IN (SELECT match_id FROM participants WHERE puuid = ?)""",
        (tier, role, puuid),
    ).fetchall()


def _summary(games: list[sqlite3.Row]) -> dict:
    n = len(games)
    wins = sum(g["win"] for g in games)
    golds = [g["gold_diff_15"] for g in games if g["gold_diff_15"] is not None]
    return {
        "games": n,
        "wins": wins,
        "winrate": wins / n if n else None,
        "gold_diff_15": sum(golds) / len(golds) if golds else None,
        "gold_games": len(golds),  # games with a gold figure at 15 min (shorter ones have none)
    }


def counterpick(
    conn: sqlite3.Connection, puuid: str, opponent: str | None = None,
    role: str | None = None, tier: str = "PLATINUM",
) -> dict:
    """My champions in `role` ranked against `opponent`, and the opponents there is data for."""
    role = role or _main_role(conn)
    mine = _my_games(conn, puuid, role)
    plat = _platinum_games(conn, puuid, role, tier)

    seen: dict[str, dict] = {}
    for source, games in (("mine", mine), ("platinum", plat)):
        for g in games:
            if g["opponent"]:
                entry = seen.setdefault(g["opponent"], {"value": g["opponent"], "mine": 0, "platinum": 0})
                entry[source] += 1
    opponents = sorted(seen.values(), key=lambda o: o["value"])

    pool: dict[str, int] = {}
    for g in mine:
        pool[g["champion"]] = pool.get(g["champion"], 0) + 1

    result = {
        "role": role,
        "opponent": opponent,
        "opponents": opponents,
        "prior_games": PRIOR_GAMES,
        "ranked": [],
        "no_data": [],
    }
    if not opponent:
        return result

    for champ, total in pool.items():
        me_vs = _summary([g for g in mine if g["champion"] == champ and g["opponent"] == opponent])
        plat_vs = _summary([g for g in plat if g["champion"] == champ and g["opponent"] == opponent])
        me_all = _summary([g for g in mine if g["champion"] == champ])
        games = me_vs["games"] + plat_vs["games"]
        row = {"champion": champ, "my_games_on_champion": total, "my_winrate_on_champion": me_all["winrate"],
               "mine": me_vs, "platinum": plat_vs, "games": games}
        if not games:
            result["no_data"].append(row)
            continue
        wins = me_vs["wins"] + plat_vs["wins"]
        row["score"] = (wins + PRIOR_GAMES / 2) / (games + PRIOR_GAMES)
        gold = [(s["gold_diff_15"], s["gold_games"]) for s in (me_vs, plat_vs) if s["gold_games"]]
        weight = sum(n for _, n in gold)
        row["gold_diff_15"] = sum(v * n for v, n in gold) / weight if weight else None
        row["gold_games"] = weight
        result["ranked"].append(row)

    result["ranked"].sort(key=lambda r: (-r["score"], -(r["gold_diff_15"] or 0), -r["games"], r["champion"]))
    result["no_data"].sort(key=lambda r: (-r["my_games_on_champion"], r["champion"]))
    return result
