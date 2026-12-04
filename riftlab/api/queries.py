"""Read-only queries that build what each screen needs."""

from __future__ import annotations

import sqlite3
from collections import Counter

from riftlab.features import cs_per_min
from riftlab.settings_store import SEASON_START

EARLY_MS = 15 * 60_000
MAP_SIZE = 15_000  # Summoner's Rift coordinates go from 0 to ~14 900
GRID = 8
ROLE_LABELS = {"TOP": "Top", "JUNGLE": "Jungle", "MIDDLE": "Mid", "BOTTOM": "ADC", "UTILITY": "Support"}
QUEUE_LABELS = {420: "Classée solo/duo", 440: "Classée flex"}
OBJECTIVE_LABELS = {
    "BARON_NASHOR": "Baron Nashor",
    "RIFTHERALD": "Héraut de la Faille",
    "ELDER_DRAGON": "Dragon ancestral",
    "AIR_DRAGON": "Dragon des nuages",
    "EARTH_DRAGON": "Dragon de la montagne",
    "FIRE_DRAGON": "Dragon infernal",
    "WATER_DRAGON": "Dragon de l'océan",
    "HEXTECH_DRAGON": "Dragon hextech",
    "CHEMTECH_DRAGON": "Dragon chimtech",
}


def map_zone(x: int | None, y: int | None) -> str:
    """Rough zone of a point on Summoner's Rift (blue base bottom-left)."""
    if x is None or y is None:
        return "position inconnue"
    if x < 3000 and y < 3000:
        return "base bleue"
    if x > 11900 and y > 11900:
        return "base rouge"
    if abs(x - y) < 1300:
        return "lane du milieu"
    if x < 2200 or y > 12700:
        return "lane du haut"
    if y < 2200 or x > 12700:
        return "lane du bas"
    if abs(x + y - 14900) < 1300:
        return "rivière haute" if x < y else "rivière basse"
    return "jungle bleue" if x + y < 14900 else "jungle rouge"


def _roles(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """My roles, most played first; on a tie ADC comes first (my main role)."""
    return conn.execute(
        """SELECT role, COUNT(*) n FROM features WHERE role IS NOT NULL
           GROUP BY role ORDER BY n DESC, role = 'BOTTOM' DESC, role"""
    ).fetchall()


def me(conn: sqlite3.Connection) -> dict | None:
    player = conn.execute("SELECT * FROM players WHERE is_me = 1 LIMIT 1").fetchone()
    if player is None:
        return None
    roles = _roles(conn)
    role = roles[0] if roles else None
    return {
        "puuid": player["puuid"],
        "riot_id": player["riot_id"],
        "tier": player["tier"],
        "division": player["division"],
        "lp": player["lp"],
        "main_role": ROLE_LABELS.get(role["role"]) if role else None,
        "main_role_value": role["role"] if role else None,
        "roles": [{"value": r["role"], "label": ROLE_LABELS.get(r["role"], r["role"]), "games": r["n"]} for r in roles],
        "queues": _queues(conn, player["puuid"]),
    }


def _queues(conn: sqlite3.Connection, puuid: str) -> list[dict]:
    """The queues of my games, for the queue filters (solo/duo and flex are never mixed up)."""
    rows = conn.execute(
        """SELECT m.queue_id, COUNT(*) AS n FROM features f JOIN matches m USING (match_id)
           WHERE f.match_id IN (SELECT match_id FROM participants WHERE puuid = ?)
           GROUP BY m.queue_id ORDER BY m.queue_id""",
        (puuid,),
    ).fetchall()
    return [{"value": r["queue_id"], "label": QUEUE_LABELS.get(r["queue_id"], f"File {r['queue_id']}"), "games": r["n"]}
            for r in rows]


def _selected_games(
    conn: sqlite3.Connection, puuid: str, period: str, role: str | None, queue: int | None = None,
) -> list[sqlite3.Row]:
    """My games, newest first. `queue` None = every queue; the period (last 20/50 games) counts
    only the games of the chosen queue."""
    sql = """
        SELECT f.*, m.game_start, m.duration_s, m.queue_id,
               p.kills, p.deaths, p.assists, p.cs_total
        FROM features f
        JOIN matches m USING (match_id)
        JOIN participants p ON p.match_id = f.match_id AND p.puuid = ?
        WHERE 1 = 1
    """
    params: list = [puuid]
    if role:
        sql += " AND f.role = ?"
        params.append(role)
    if queue is not None:
        sql += " AND m.queue_id = ?"
        params.append(queue)
    if period == "season":
        sql += " AND m.game_start >= ?"
        params.append(int(SEASON_START.timestamp() * 1000))
    sql += " ORDER BY m.game_start DESC"
    if period in ("20", "50"):
        sql += " LIMIT ?"
        params.append(int(period))
    return conn.execute(sql, params).fetchall()


def _match_row(g: sqlite3.Row) -> dict:
    """One game of mine as listed on the dashboard and in the history."""
    return {
        "match_id": g["match_id"],
        "champion": g["champion"],
        "role": ROLE_LABELS.get(g["role"], g["role"]),
        "win": bool(g["win"]),
        "kills": g["kills"], "deaths": g["deaths"], "assists": g["assists"],
        "cs_per_min": round(cs_per_min(g["cs_total"], g["duration_s"]), 2),
        "gold_diff_15": g["gold_diff_15"],
        "duration_s": g["duration_s"],
        "game_start": g["game_start"],
        "queue_id": g["queue_id"],
        "queue": QUEUE_LABELS.get(g["queue_id"], f"File {g['queue_id']}"),
    }


def history(
    conn: sqlite3.Connection, puuid: str,
    champion: str | None = None, result: str | None = None, queue: int | None = None,
) -> dict:
    """All my games, newest first, with the choices the filters can offer."""
    games = _selected_games(conn, puuid, "all", None)
    champions = Counter(g["champion"] for g in games)
    queues = Counter(g["queue_id"] for g in games)
    if champion:
        games = [g for g in games if g["champion"] == champion]
    if result in ("win", "loss"):
        games = [g for g in games if bool(g["win"]) == (result == "win")]
    if queue is not None:
        games = [g for g in games if g["queue_id"] == queue]
    wins = sum(g["win"] for g in games)
    return {
        "games": len(games),
        "wins": wins,
        "losses": len(games) - wins,
        "matches": [_match_row(g) for g in games],
        "champions": [{"value": c, "games": n} for c, n in sorted(champions.items())],
        "queues": [{"value": q, "label": QUEUE_LABELS.get(q, f"File {q}"), "games": n}
                   for q, n in sorted(queues.items())],
    }


CHAMPION_MIN_GAMES = 5  # below this, a champion's numbers are flagged as unreliable
MATCHUP_MIN_GAMES = 2  # a matchup seen once is listed but never ranked best or worst
MATCHUPS_SHOWN = 5


def _aggregate(games: list[sqlite3.Row]) -> dict:
    n = len(games)
    wins = sum(g["win"] for g in games)
    kills, deaths, assists = (sum(g[k] for g in games) for k in ("kills", "deaths", "assists"))
    return {
        "games": n,
        "wins": wins,
        "winrate": wins / n if n else None,
        "kills": kills / n if n else None,
        "deaths": deaths / n if n else None,
        "assists": assists / n if n else None,
        "kda": (kills + assists) / max(deaths, 1) if n else None,
        "cs_per_min": _mean([cs_per_min(g["cs_total"], g["duration_s"]) for g in games]),
        "gold_diff_15": _mean([g["gold_diff_15"] for g in games]),
    }


def champions(conn: sqlite3.Connection, puuid: str, role: str | None = None, queue: int | None = None) -> dict:
    """My stats per champion, and my best and worst lane matchups (by opponent's champion)."""
    sql = """
        SELECT f.champion, f.win, f.gold_diff_15, m.duration_s,
               p.kills, p.deaths, p.assists, p.cs_total, o.champion AS opponent
        FROM features f
        JOIN matches m USING (match_id)
        JOIN participants p ON p.match_id = f.match_id AND p.puuid = ?
        LEFT JOIN participants o ON o.match_id = f.match_id AND o.puuid = p.opponent_puuid
    """
    sql += " WHERE 1 = 1"
    params: list = [puuid]
    if role:
        sql += " AND f.role = ?"
        params.append(role)
    if queue is not None:
        sql += " AND m.queue_id = ?"
        params.append(queue)
    games = conn.execute(sql, params).fetchall()

    def grouped(key: str, min_games: int) -> list[dict]:
        groups: dict[str, list[sqlite3.Row]] = {}
        for g in games:
            if g[key]:
                groups.setdefault(g[key], []).append(g)
        rows = [{"champion": c, **_aggregate(gs)} for c, gs in groups.items()]
        for r in rows:
            r["low_sample"] = r["games"] < min_games
        return sorted(rows, key=lambda r: (-r["games"], -(r["winrate"] or 0), r["champion"]))

    per_champion = grouped("champion", CHAMPION_MIN_GAMES)
    matchups = grouped("opponent", CHAMPION_MIN_GAMES)
    ranked = [m for m in matchups if m["games"] >= MATCHUP_MIN_GAMES]

    def strength(m: dict) -> tuple:
        return (m["winrate"], m["gold_diff_15"] or 0, m["games"])

    # A matchup goes to one list only: won at least half the time → best, else worst.
    best = sorted((m for m in ranked if m["winrate"] >= 0.5), key=strength, reverse=True)
    worst = sorted((m for m in ranked if m["winrate"] < 0.5), key=lambda m: (m["winrate"], m["gold_diff_15"] or 0, -m["games"]))
    return {
        "games": len(games),
        "min_games": CHAMPION_MIN_GAMES,
        "matchup_min_games": MATCHUP_MIN_GAMES,
        "champions": per_champion,
        "best_matchups": best[:MATCHUPS_SHOWN],
        "worst_matchups": worst[:MATCHUPS_SHOWN],
        "unranked_matchups": len(matchups) - len(ranked),
    }


def _mean(values: list[float | int | None]) -> float | None:
    present = [v for v in values if v is not None]
    return sum(present) / len(present) if present else None


def dashboard(
    conn: sqlite3.Connection, puuid: str, period: str = "20", role: str | None = None, queue: int | None = None,
) -> dict:
    """`queue` filters my games; the Platinum comparison stays solo/duo (the reference players' queue)."""
    games = _selected_games(conn, puuid, period, role, queue)
    wins = sum(g["win"] for g in games)

    recent = [_match_row(g) for g in games[:5]]
    return {
        "games": len(games),
        "kpis": {
            "wins": wins,
            "losses": len(games) - wins,
            "winrate": wins / len(games) if games else None,
            "cs_per_min": _mean([cs_per_min(g["cs_total"], g["duration_s"]) for g in games]),
            "gold_diff_15": _mean([g["gold_diff_15"] for g in games]),
            "deaths_pre15": _mean([g["deaths_pre15"] for g in games]),
        },
        "recent": recent,
        "deaths_map": _deaths_map(conn, puuid, [g["match_id"] for g in games]),
        "benchmark": benchmark(conn, puuid, period, role or _main_role(conn)),
    }


BENCHMARK_MINUTES = (10, 15)
BENCHMARK_STATS = ("cs", "gold", "level")


def _frame_means(conn: sqlite3.Connection, where: str, params: list) -> dict[int, dict]:
    """Average cs / gold / level at each benchmark minute, over the (match, player) pairs selected by `where`."""
    rows = conn.execute(
        f"""
        SELECT fr.minute, AVG(fr.cs) AS cs, AVG(fr.gold) AS gold, AVG(fr.level) AS level,
               COUNT(*) AS games
        FROM participants p
        JOIN matches m USING (match_id)
        JOIN frames fr ON fr.match_id = p.match_id AND fr.puuid = p.puuid
        WHERE fr.minute IN ({",".join("?" * len(BENCHMARK_MINUTES))}) AND m.is_remake = 0 AND {where}
        GROUP BY fr.minute
        """,
        [*BENCHMARK_MINUTES, *params],
    ).fetchall()
    return {r["minute"]: dict(r) for r in rows}


def _main_role(conn: sqlite3.Connection) -> str:
    roles = _roles(conn)
    return roles[0]["role"] if roles else "BOTTOM"


def benchmark(
    conn: sqlite3.Connection, puuid: str, period: str = "20", role: str = "BOTTOM", tier: str = "PLATINUM"
) -> dict:
    """Me vs the reference players of `tier`, at 10 and 15 min, in the same role and ranked solo/duo."""
    my_ids = [g["match_id"] for g in _selected_games(conn, puuid, period, role) if g["queue_id"] == 420]
    mine = _frame_means(
        conn, f"p.puuid = ? AND p.match_id IN ({','.join('?' * len(my_ids)) or 'NULL'})", [puuid, *my_ids]
    )
    ref_where = """p.role = ? AND m.queue_id = 420 AND p.puuid IN (
        SELECT pl.puuid FROM players pl JOIN reference_roles r USING (puuid)
        WHERE pl.is_me = 0 AND pl.tier = ? AND r.role = ?)"""
    ref = _frame_means(conn, ref_where, [role, tier, role])
    ref_players = conn.execute(
        f"SELECT COUNT(DISTINCT p.puuid) FROM participants p JOIN matches m USING (match_id) WHERE {ref_where}",
        [role, tier, role],
    ).fetchone()[0]

    minutes = []
    for minute in BENCHMARK_MINUTES:
        me_m, ref_m = mine.get(minute), ref.get(minute)
        stats = {}
        for stat in BENCHMARK_STATS:
            a = me_m[stat] if me_m else None
            b = ref_m[stat] if ref_m else None
            stats[stat] = {"me": a, "ref": b, "diff": a - b if a is not None and b is not None else None}
        minutes.append({
            "minute": minute,
            "my_games": me_m["games"] if me_m else 0,
            "ref_games": ref_m["games"] if ref_m else 0,
            **stats,
        })
    return {"tier": tier, "role": role, "ref_players": ref_players, "minutes": minutes}


CHAMPION_REF_MIN_GAMES = 10  # below this many reference games on a champion, its average is flagged


def _compare_minutes(mine: dict[int, dict], ref: dict[int, dict]) -> list[dict]:
    minutes = []
    for minute in BENCHMARK_MINUTES:
        me_m, ref_m = mine.get(minute), ref.get(minute)
        stats = {}
        for stat in BENCHMARK_STATS:
            a = me_m[stat] if me_m else None
            b = ref_m[stat] if ref_m else None
            stats[stat] = {"me": a, "ref": b, "diff": a - b if a is not None and b is not None else None}
        minutes.append({"minute": minute, **stats})
    return minutes


def champion_benchmark(conn: sqlite3.Connection, puuid: str, role: str, tier: str = "PLATINUM") -> dict:
    """Per champion I played in `role` (ranked solo/duo): me vs the reference players of `tier` on that champion."""
    by_champion: dict[str, list[str]] = {}
    for g in _selected_games(conn, puuid, "all", role):
        if g["queue_id"] == 420:
            by_champion.setdefault(g["champion"], []).append(g["match_id"])

    ref_where = """p.role = ? AND m.queue_id = 420 AND p.puuid IN (
        SELECT pl.puuid FROM players pl JOIN reference_roles r USING (puuid)
        WHERE pl.is_me = 0 AND pl.tier = ? AND r.role = ?)"""
    ref_players = conn.execute(
        f"SELECT COUNT(DISTINCT p.puuid) FROM participants p JOIN matches m USING (match_id) WHERE {ref_where}",
        [role, tier, role],
    ).fetchone()[0]

    champions = []
    for champ, ids in by_champion.items():
        mine = _frame_means(conn, f"p.puuid = ? AND p.match_id IN ({','.join('?' * len(ids))})", [puuid, *ids])
        ref = _frame_means(conn, f"{ref_where} AND p.champion = ?", [role, tier, role, champ])
        my_games = max((m["games"] for m in mine.values()), default=0)
        ref_games = max((m["games"] for m in ref.values()), default=0)
        champions.append({
            "champion": champ,
            "my_games": my_games,
            "ref_games": ref_games,
            "my_low_sample": my_games < CHAMPION_MIN_GAMES,
            "ref_low_sample": ref_games < CHAMPION_REF_MIN_GAMES,
            "minutes": _compare_minutes(mine, ref),
        })
    champions.sort(key=lambda c: (-c["my_games"], -c["ref_games"], c["champion"]))
    return {
        "tier": tier,
        "role": role,
        "ref_players": ref_players,
        "min_games": CHAMPION_MIN_GAMES,
        "ref_min_games": CHAMPION_REF_MIN_GAMES,
        "champions": champions,
    }


def _deaths_map(conn: sqlite3.Connection, puuid: str, match_ids: list[str]) -> dict:
    grid = [[0] * GRID for _ in range(GRID)]
    if not match_ids:
        return {"grid": grid, "total": 0, "hotspot": None}
    marks = ",".join("?" * len(match_ids))
    deaths = conn.execute(
        f"SELECT timestamp_ms, x, y FROM events WHERE type = 'CHAMPION_KILL' AND victim_puuid = ? "
        f"AND timestamp_ms < ? AND match_id IN ({marks})",
        [puuid, EARLY_MS, *match_ids],
    ).fetchall()

    zones: Counter[str] = Counter()
    minutes: dict[str, list[float]] = {}
    for d in deaths:
        if d["x"] is None or d["y"] is None:
            continue
        col = min(GRID - 1, max(0, d["x"] * GRID // MAP_SIZE))
        row = min(GRID - 1, max(0, GRID - 1 - d["y"] * GRID // MAP_SIZE))  # row 0 = top of the map
        grid[row][col] += 1
        zone = map_zone(d["x"], d["y"])
        zones[zone] += 1
        minutes.setdefault(zone, []).append(d["timestamp_ms"] / 60_000)

    hotspot = None
    if zones:
        zone, count = zones.most_common(1)[0]
        times = sorted(minutes[zone])
        # Middle half of the deaths in that zone, so one outlier does not stretch the range.
        hotspot = {"zone": zone, "count": count,
                   "from_min": int(times[len(times) // 4]), "to_min": int(times[(3 * len(times)) // 4]) + 1}
    return {"grid": grid, "total": len(deaths), "hotspot": hotspot}


# --- lane phase map -----------------------------------------------------------------

LANE_PHASE_MINUTES = 15
# Real wards only: UNDEFINED and Teemo mushrooms are not vision I placed.
WARD_TYPES = {"YELLOW_TRINKET": "Totem", "SIGHT_WARD": "Balise", "CONTROL_WARD": "Balise de contrôle",
              "BLUE_TRINKET": "Altération"}


def lane_phase(conn: sqlite3.Connection, puuid: str, match_id: str) -> dict:
    """My minute-by-minute positions, deaths and wards over the first 15 minutes.

    Riot gives no position for wards, so they come back as times only."""
    track = [
        {"minute": r["minute"], "x": r["x"], "y": r["y"], "zone": map_zone(r["x"], r["y"])}
        for r in conn.execute(
            "SELECT minute, x, y FROM frames WHERE match_id = ? AND puuid = ? AND minute <= ? "
            "AND x IS NOT NULL AND y IS NOT NULL ORDER BY minute",
            (match_id, puuid, LANE_PHASE_MINUTES),
        )
    ]
    deaths = [
        {"minute": round(r["timestamp_ms"] / 60_000, 2), "x": r["x"], "y": r["y"], "zone": map_zone(r["x"], r["y"])}
        for r in conn.execute(
            "SELECT timestamp_ms, x, y FROM events WHERE match_id = ? AND type = 'CHAMPION_KILL' "
            "AND victim_puuid = ? AND timestamp_ms < ? ORDER BY timestamp_ms",
            (match_id, puuid, EARLY_MS),
        )
    ]
    marks = ",".join("?" * len(WARD_TYPES))
    wards = [
        {"minute": round(r["timestamp_ms"] / 60_000, 2), "type": r["detail"], "label": WARD_TYPES[r["detail"]]}
        for r in conn.execute(
            f"SELECT timestamp_ms, detail FROM events WHERE match_id = ? AND type = 'WARD_PLACED' "
            f"AND killer_puuid = ? AND timestamp_ms < ? AND detail IN ({marks}) ORDER BY timestamp_ms",
            (match_id, puuid, EARLY_MS, *WARD_TYPES),
        )
    ]
    return {"minutes": LANE_PHASE_MINUTES, "map_size": MAP_SIZE, "track": track, "deaths": deaths, "wards": wards}


# --- match detail -------------------------------------------------------------------


def _frame(conn, match_id, puuid, minute):
    if puuid is None:
        return None
    return conn.execute(
        "SELECT gold, xp, level, cs FROM frames WHERE match_id = ? AND puuid = ? AND minute = ?",
        (match_id, puuid, minute),
    ).fetchone()


def _kill_participation(conn, match_id, participant) -> float | None:
    team_kills = conn.execute(
        "SELECT SUM(kills) FROM participants WHERE match_id = ? AND team_id = ?",
        (match_id, participant["team_id"]),
    ).fetchone()[0]
    return (participant["kills"] + participant["assists"]) / team_kills if team_kills else None


def _versus_row(label, mine, theirs, higher_is_better=True, unit=""):
    if mine is None or theirs is None or mine == theirs:
        verdict = "neutral"
    else:
        verdict = "good" if (mine > theirs) == higher_is_better else "bad"
    return {"label": label, "me": mine, "opp": theirs, "verdict": verdict, "unit": unit}


def match_detail(conn: sqlite3.Connection, puuid: str, match_id: str) -> dict | None:
    m = conn.execute("SELECT * FROM matches WHERE match_id = ?", (match_id,)).fetchone()
    mine = conn.execute(
        "SELECT * FROM participants WHERE match_id = ? AND puuid = ?", (match_id, puuid)
    ).fetchone()
    if m is None or mine is None:
        return None
    opp = None
    if mine["opponent_puuid"]:
        opp = conn.execute(
            "SELECT * FROM participants WHERE match_id = ? AND puuid = ?", (match_id, mine["opponent_puuid"])
        ).fetchone()
    champions = {
        r["puuid"]: r["champion"]
        for r in conn.execute("SELECT puuid, champion FROM participants WHERE match_id = ?", (match_id,))
    }
    my_team = mine["team_id"]

    # Team gold difference per minute (my team minus the enemy team).
    gold_curve = [
        {"minute": r["minute"], "diff": r["diff"]}
        for r in conn.execute(
            """
            SELECT f.minute, SUM(CASE WHEN p.team_id = ? THEN f.gold ELSE -f.gold END) AS diff
            FROM frames f JOIN participants p ON p.match_id = f.match_id AND p.puuid = f.puuid
            WHERE f.match_id = ? GROUP BY f.minute ORDER BY f.minute
            """,
            (my_team, match_id),
        )
    ]

    my_deaths = []
    moments = []
    for e in conn.execute(
        """
        SELECT * FROM events WHERE match_id = ? AND (
            (type = 'CHAMPION_KILL' AND victim_puuid = ?)
            OR (type = 'ELITE_MONSTER_KILL' AND detail != 'HORDE')
        ) ORDER BY timestamp_ms
        """,
        (match_id, puuid),
    ):
        minute = e["timestamp_ms"] / 60_000
        if e["type"] == "CHAMPION_KILL":
            my_deaths.append({"minute": round(minute, 2), "x": e["x"], "y": e["y"]})
            killer = champions.get(e["killer_puuid"])
            moments.append({
                "time_ms": e["timestamp_ms"], "kind": "bad",
                "title": f"Mort — {map_zone(e['x'], e['y'])}",
                "text": f"Tué par {killer}." if killer else "Tué par une tourelle ou un monstre.",
                "objective": None,
            })
        else:
            ours = e["team_id"] == my_team
            label = OBJECTIVE_LABELS.get(e["detail"], e["detail"] or "Objectif")
            moments.append({
                "time_ms": e["timestamp_ms"], "kind": "good" if ours else "bad",
                "title": f"{label} {'pris par ton équipe' if ours else 'pris par l’équipe adverse'}",
                "text": "",
                "objective": e["detail"],
            })

    me10, me15 = _frame(conn, match_id, puuid, 10), _frame(conn, match_id, puuid, 15)
    opp_puuid = opp["puuid"] if opp else None
    op10, op15 = _frame(conn, match_id, opp_puuid, 10), _frame(conn, match_id, opp_puuid, 15)
    versus = []
    if opp:
        kp_me, kp_opp = _kill_participation(conn, match_id, mine), _kill_participation(conn, match_id, opp)
        versus = [
            _versus_row("CS à 10 min", me10 and me10["cs"], op10 and op10["cs"]),
            _versus_row("Or à 15 min", me15 and me15["gold"], op15 and op15["gold"]),
            _versus_row("Niveau à 10 min", me10 and me10["level"], op10 and op10["level"]),
            _versus_row("Score de vision", mine["vision_score"], opp["vision_score"]),
            _versus_row("Participation aux kills",
                        round(kp_me * 100) if kp_me is not None else None,
                        round(kp_opp * 100) if kp_opp is not None else None, unit="%"),
            _versus_row("Dégâts aux champions", mine["damage_champs"], opp["damage_champs"]),
        ]

    return {
        "match_id": match_id,
        "queue": QUEUE_LABELS.get(m["queue_id"], f"File {m['queue_id']}"),
        "game_start": m["game_start"],
        "duration_s": m["duration_s"],
        "is_remake": bool(m["is_remake"]),
        "patch": m["patch"],
        "champion": mine["champion"],
        "role": ROLE_LABELS.get(mine["role"], mine["role"]),
        "win": bool(mine["win"]),
        "opponent": {"champion": opp["champion"], "riot_id": opp["riot_id"]} if opp else None,
        "stats": {
            "kills": mine["kills"], "deaths": mine["deaths"], "assists": mine["assists"],
            "cs_per_min": round(cs_per_min(mine["cs_total"], m["duration_s"]), 2),
            "vision_score": mine["vision_score"],
            "damage_champs": mine["damage_champs"],
        },
        "gold_curve": gold_curve,
        "my_deaths": my_deaths,
        "moments": moments,
        "versus": versus,
        "lane_phase": lane_phase(conn, puuid, match_id),
    }


def costly_deaths(costs: list[dict], role: str | None = None, limit: int = 10) -> dict:
    """My deaths that cost the most win probability (from live.death_costs), worst first."""
    if role:
        costs = [c for c in costs if c["role"] == role]
    worst = sorted(costs, key=lambda c: (c["cost"], -c["game_start"]))[:limit]
    return {
        "deaths": [
            {**c, "zone": map_zone(c["x"], c["y"]), "role": ROLE_LABELS.get(c["role"], c["role"])} for c in worst
        ],
        "counted": sum(c["deaths"] for c in costs),
        "avg_cost": round(sum(c["cost"] for c in costs) / len(costs), 4) if costs else None,
    }
