"""SQLite schema and access. Raw JSON stays in data/raw/; the database only
holds what the screens and the ML need, and can be rebuilt from the raw files."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from riftlab.config import PROJECT_ROOT

DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "riftlab.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    puuid       TEXT PRIMARY KEY,
    riot_id     TEXT,
    tier        TEXT,
    division    TEXT,
    lp          INTEGER,
    is_me       INTEGER NOT NULL DEFAULT 0,
    updated_at  TEXT
);

-- Roles a reference player was imported for (compare.py); one player can serve several roles.
CREATE TABLE IF NOT EXISTS reference_roles (
    puuid  TEXT NOT NULL REFERENCES players(puuid) ON DELETE CASCADE,
    role   TEXT NOT NULL,                  -- teamPosition: TOP, JUNGLE, MIDDLE, BOTTOM, UTILITY
    PRIMARY KEY (puuid, role)
);

CREATE TABLE IF NOT EXISTS matches (
    match_id    TEXT PRIMARY KEY,
    queue_id    INTEGER NOT NULL,
    game_start  INTEGER NOT NULL,          -- epoch milliseconds
    duration_s  INTEGER NOT NULL,
    patch       TEXT,
    is_remake   INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS participants (
    match_id        TEXT NOT NULL REFERENCES matches(match_id) ON DELETE CASCADE,
    puuid           TEXT NOT NULL,
    participant_id  INTEGER NOT NULL,      -- 1..10, as in the timeline
    riot_id         TEXT,
    champion        TEXT NOT NULL,
    role            TEXT,                  -- teamPosition: TOP, JUNGLE, MIDDLE, BOTTOM, UTILITY
    team_id         INTEGER NOT NULL,
    win             INTEGER NOT NULL,
    kills           INTEGER NOT NULL,
    deaths          INTEGER NOT NULL,
    assists         INTEGER NOT NULL,
    cs_total        INTEGER NOT NULL,
    gold            INTEGER NOT NULL,
    damage_champs   INTEGER NOT NULL,
    vision_score    INTEGER NOT NULL,
    opponent_puuid  TEXT,
    PRIMARY KEY (match_id, puuid)
);

CREATE TABLE IF NOT EXISTS frames (
    match_id  TEXT NOT NULL REFERENCES matches(match_id) ON DELETE CASCADE,
    puuid     TEXT NOT NULL,
    minute    INTEGER NOT NULL,
    gold      INTEGER NOT NULL,            -- total gold earned so far
    xp        INTEGER NOT NULL,
    level     INTEGER NOT NULL,
    cs        INTEGER NOT NULL,            -- minions + jungle monsters
    x         INTEGER,
    y         INTEGER,
    PRIMARY KEY (match_id, puuid, minute)
);

CREATE TABLE IF NOT EXISTS events (
    match_id      TEXT NOT NULL REFERENCES matches(match_id) ON DELETE CASCADE,
    event_idx     INTEGER NOT NULL,        -- order within the match
    timestamp_ms  INTEGER NOT NULL,
    type          TEXT NOT NULL,           -- CHAMPION_KILL, WARD_PLACED, ...
    killer_puuid  TEXT,                    -- killer, or ward owner
    victim_puuid  TEXT,
    team_id       INTEGER,                 -- team of the killer (objectives)
    detail        TEXT,                    -- monster, building or ward type
    x             INTEGER,
    y             INTEGER,
    PRIMARY KEY (match_id, event_idx)
);

-- Skill points (SKILL_LEVEL_UP, `NORMAL` only: evolutions are left out) and level-ups (LEVEL_UP),
-- from the timelines (issue #15). seq = order of the skill point for that player, from 1.
CREATE TABLE IF NOT EXISTS skill_ups (
    match_id      TEXT NOT NULL REFERENCES matches(match_id) ON DELETE CASCADE,
    puuid         TEXT NOT NULL,
    seq           INTEGER NOT NULL,
    timestamp_ms  INTEGER NOT NULL,
    skill_slot    INTEGER NOT NULL,        -- 1 = Q, 2 = W, 3 = E, 4 = R
    PRIMARY KEY (match_id, puuid, seq)
);

CREATE TABLE IF NOT EXISTS level_ups (
    match_id      TEXT NOT NULL REFERENCES matches(match_id) ON DELETE CASCADE,
    puuid         TEXT NOT NULL,
    level         INTEGER NOT NULL,        -- level reached (2..18)
    timestamp_ms  INTEGER NOT NULL,
    PRIMARY KEY (match_id, puuid, level)
);

-- Item purchases (issue #14, riftlab/purchases.py), undone purchases left out.
CREATE TABLE IF NOT EXISTS item_purchases (
    match_id      TEXT NOT NULL REFERENCES matches(match_id) ON DELETE CASCADE,
    purchase_idx  INTEGER NOT NULL,        -- order within the match
    puuid         TEXT NOT NULL,
    timestamp_ms  INTEGER NOT NULL,
    item_id       INTEGER NOT NULL,
    gold          INTEGER,                 -- price paid (components owned deducted); NULL = unknown item
    PRIMARY KEY (match_id, purchase_idx)
);

-- Derived table: rebuilt by features.py, never edited by hand.
CREATE TABLE IF NOT EXISTS features (
    match_id            TEXT PRIMARY KEY REFERENCES matches(match_id) ON DELETE CASCADE,
    role                TEXT,
    champion            TEXT NOT NULL,
    cs_at_10            INTEGER,
    cs_at_15            INTEGER,
    gold_diff_15        INTEGER,           -- me minus lane opponent
    xp_diff_10          INTEGER,           -- me minus lane opponent
    deaths_pre15        INTEGER NOT NULL,
    vision_per_min      REAL NOT NULL,     -- whole game
    kill_participation  REAL,              -- whole game
    dragons_team        INTEGER NOT NULL,  -- whole game, Elder included
    win                 INTEGER NOT NULL,
    -- Before 15:00 only (the ML model must not see end-of-game stats):
    kills_pre15         INTEGER,
    kill_diff_15        INTEGER,           -- my team's kills minus the enemy team's
    wards_pre15         INTEGER,
    dragons_pre15       INTEGER
);

-- One row per training of the win model (ml.py); `result` is the JSON shown on screen.
CREATE TABLE IF NOT EXISTS ml_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    trained_at  TEXT NOT NULL,
    n_games     INTEGER NOT NULL,
    result      TEXT NOT NULL
);

-- Goals I set myself (issue #4): user data, never rebuilt. role NULL = all roles.
CREATE TABLE IF NOT EXISTS goals (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    stat        TEXT NOT NULL,
    direction   TEXT NOT NULL CHECK (direction IN ('at_least', 'at_most')),
    target      REAL NOT NULL,
    role        TEXT,
    created_at  TEXT NOT NULL
);

-- My rank after each sync or import (issue #17): one row per queue I am ranked in, never rebuilt.
CREATE TABLE IF NOT EXISTS rank_history (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    puuid        TEXT NOT NULL,
    queue_id     INTEGER NOT NULL,         -- 420 solo/duo, 440 flex
    recorded_at  TEXT NOT NULL,            -- UTC, ISO 8601
    tier         TEXT NOT NULL,            -- IRON .. CHALLENGER
    division     TEXT,                     -- I..IV; none from Master up
    lp           INTEGER NOT NULL,
    wins         INTEGER,
    losses       INTEGER
);

CREATE INDEX IF NOT EXISTS idx_rank_history ON rank_history(puuid, queue_id, recorded_at);
CREATE INDEX IF NOT EXISTS idx_participants_puuid ON participants(puuid);
CREATE INDEX IF NOT EXISTS idx_events_type ON events(match_id, type);
"""

# Latest `PRAGMA user_version` (see _migrate); a database below it is backed up before migrating.
SCHEMA_VERSION = 3
EARLY_FEATURE_COLUMNS = ("kills_pre15", "kill_diff_15", "wards_pre15", "dragons_pre15")
DATA_TABLES = ("features", "skill_ups", "level_ups", "events", "frames", "participants", "matches")


def connect(path: Path | str = DB_PATH, *, check_same_thread: bool = True) -> sqlite3.Connection:
    """check_same_thread=False is for the API, where FastAPI may open and close a
    request's connection in different worker threads (never shared between requests)."""
    existed = path != ":memory:" and Path(path).is_file() and Path(path).stat().st_size > 0
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=check_same_thread)
    if existed and conn.execute("PRAGMA user_version").fetchone()[0] < SCHEMA_VERSION:
        from riftlab import backup  # BackupError stops here: no migration without a copy

        try:
            backup.backup_database(path, "migration")
        except backup.BackupError:
            conn.close()
            raise
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    _migrate(conn)
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(players)")}
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version < 1:
        with conn:
            if "ref_role" in columns:  # older schema: a single reference role per player
                conn.execute(
                    "INSERT OR IGNORE INTO reference_roles (puuid, role) "
                    "SELECT puuid, ref_role FROM players WHERE ref_role IS NOT NULL"
                )
            conn.execute("PRAGMA user_version = 1")
    if version < 2:
        with conn:  # the dashboard's former fixed objective becomes the first goal
            conn.execute(
                "INSERT INTO goals (stat, direction, target, role, created_at) VALUES ('cs_per_min', 'at_least', 7.0, NULL, ?)",
                (datetime.now(UTC).isoformat(timespec="seconds"),),
            )
            conn.execute("PRAGMA user_version = 2")
    if version < 3:
        with conn:  # the rank kept in `players` so far becomes the first solo/duo point
            conn.execute(
                "INSERT INTO rank_history (puuid, queue_id, recorded_at, tier, division, lp) "
                "SELECT puuid, 420, updated_at, tier, division, lp FROM players "
                "WHERE is_me = 1 AND tier IS NOT NULL AND lp IS NOT NULL AND updated_at IS NOT NULL"
            )
            conn.execute("PRAGMA user_version = 3")
    if "ref_role" in columns:
        # Dropped once copied. A process still running older code may add it back: it is ignored then,
        # never copied again (its values would be wrong).
        with conn:
            conn.execute("ALTER TABLE players DROP COLUMN ref_role")
    feature_columns = {row["name"] for row in conn.execute("PRAGMA table_info(features)")}
    with conn:
        for column in EARLY_FEATURE_COLUMNS:
            if column not in feature_columns:
                # Empty until `python -m riftlab.features` rebuilds the table.
                conn.execute(f"ALTER TABLE features ADD COLUMN {column} INTEGER")


def known_match_ids(conn: sqlite3.Connection) -> set[str]:
    return {row[0] for row in conn.execute("SELECT match_id FROM matches")}


def insert_match(conn: sqlite3.Connection, rows: dict[str, list[dict]]) -> None:
    """Insert one parsed match (see ingest.parse_match) in a single transaction."""
    with conn:
        for table in ("matches", "participants", "frames", "events", "item_purchases", "skill_ups", "level_ups"):
            records = rows.get(table)
            if not records:
                continue
            columns = list(records[0])
            sql = (
                f"INSERT OR REPLACE INTO {table} ({', '.join(columns)}) "
                f"VALUES ({', '.join(':' + c for c in columns)})"
            )
            conn.executemany(sql, records)


def clear_match_data(conn: sqlite3.Connection) -> None:
    with conn:
        for table in DATA_TABLES:
            conn.execute(f"DELETE FROM {table}")


def upsert_player(
    conn: sqlite3.Connection,
    puuid: str,
    riot_id: str,
    *,
    tier: str | None = None,
    division: str | None = None,
    lp: int | None = None,
    is_me: bool = False,
    ref_role: str | None = None,
) -> None:
    with conn:
        conn.execute(
            """
            INSERT INTO players (puuid, riot_id, tier, division, lp, is_me, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(puuid) DO UPDATE SET
                riot_id = excluded.riot_id, tier = excluded.tier, division = excluded.division,
                lp = excluded.lp, is_me = MAX(players.is_me, excluded.is_me),
                updated_at = excluded.updated_at
            """,
            (puuid, riot_id, tier, division, lp, int(is_me), datetime.now(UTC).isoformat(timespec="seconds")),
        )
        if ref_role:  # adds a role, keeps the ones already recorded
            conn.execute("INSERT OR IGNORE INTO reference_roles (puuid, role) VALUES (?, ?)", (puuid, ref_role))


# League entry queue types kept in rank_history, by match queue id.
RANKED_QUEUES = {"RANKED_SOLO_5x5": 420, "RANKED_FLEX_SR": 440}


def save_my_rank(conn: sqlite3.Connection, puuid: str, riot_id: str, entries: list[dict]) -> None:
    """Store my current rank (from league/v4 entries/by-puuid) after a sync or import: solo/duo in
    `players`, and one rank_history point per ranked queue. An unranked queue adds no point."""
    solo = next((e for e in entries if e.get("queueType") == "RANKED_SOLO_5x5"), {})
    upsert_player(conn, puuid, riot_id, tier=solo.get("tier"), division=solo.get("rank"),
                  lp=solo.get("leaguePoints"), is_me=True)
    now = datetime.now(UTC).isoformat(timespec="seconds")
    points = [
        (puuid, RANKED_QUEUES[e["queueType"]], now, e["tier"], e.get("rank"), e["leaguePoints"],
         e.get("wins"), e.get("losses"))
        for e in entries
        if e.get("queueType") in RANKED_QUEUES and e.get("tier") and e.get("leaguePoints") is not None
    ]
    with conn:
        conn.executemany(
            "INSERT INTO rank_history (puuid, queue_id, recorded_at, tier, division, lp, wins, losses) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            points,
        )


def my_puuid(conn: sqlite3.Connection) -> str | None:
    row = conn.execute("SELECT puuid FROM players WHERE is_me = 1 LIMIT 1").fetchone()
    return row[0] if row else None


def count_my_matches(conn: sqlite3.Connection, puuid: str, queue_id: int | None = None) -> int:
    sql = "SELECT COUNT(*) FROM matches m JOIN participants p USING (match_id) WHERE p.puuid = ?"
    params: list = [puuid]
    if queue_id is not None:
        sql += " AND m.queue_id = ?"
        params.append(queue_id)
    return conn.execute(sql, params).fetchone()[0]
