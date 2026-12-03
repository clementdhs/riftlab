"""Import reference players of a higher rank: `python -m riftlab.compare`.

Players are drawn at random (fixed seed, so a rerun picks the same ones) from the
first page of each Platinum division. For each one, the last ranked solo/duo games
are read: the detail first, then the timeline only when the player was in the
compared role. Players with too few games in that role are skipped. Everything goes
through the data/raw cache, so a rerun after an interruption costs little.
"""

from __future__ import annotations

import argparse
import random
import sqlite3
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import zip_longest
from pathlib import Path

from riftlab import backup, db
from riftlab.backup import BackupError
from riftlab.config import ConfigError, load_settings
from riftlab.import_lock import ImportBusy, import_lock
from riftlab.ingest import RAW_DIR, _riot_id, load_or_fetch, parse_match
from riftlab.riot_client import (
    QUEUE_RANKED_SOLO,
    RiotApiError,
    RiotAuthError,
    RiotClient,
    RiotNotFoundError,
)

TIER = "PLATINUM"
DIVISIONS = ("I", "II", "III", "IV")
ROLE = "BOTTOM"
ROLES = ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY")
MIN_ROLE_GAMES = 5
SEED = 5


@dataclass
class PlayerResult:
    role_games: int = 0
    downloaded: int = 0
    riot_id: str | None = None


@dataclass
class CompareSummary:
    kept: list[str] = field(default_factory=list)
    skipped: int = 0
    role_games: int = 0
    downloaded: int = 0


def candidates(client: RiotClient, tier: str, divisions: tuple[str, ...], seed: int = SEED) -> list[dict]:
    """Active players of each division, shuffled, then interleaved so every division is represented."""
    rng = random.Random(seed)
    per_division = []
    for division in divisions:
        entries = [e for e in client.get_league_page(tier, division) if e.get("puuid") and not e.get("inactive")]
        entries.sort(key=lambda e: e["puuid"])  # the API order is not guaranteed: sort before shuffling
        rng.shuffle(entries)
        per_division.append(entries)
    return [e for group in zip_longest(*per_division) for e in group if e is not None]


def _known_role(conn: sqlite3.Connection, match_id: str, puuid: str) -> str | None:
    row = conn.execute(
        """SELECT p.role FROM participants p JOIN matches m USING (match_id)
           WHERE p.match_id = ? AND p.puuid = ? AND m.is_remake = 0""",
        (match_id, puuid),
    ).fetchone()
    return row["role"] if row else None


def import_player(
    client: RiotClient,
    conn: sqlite3.Connection,
    puuid: str,
    *,
    games: int,
    role: str = ROLE,
    raw_dir: Path = RAW_DIR,
) -> PlayerResult:
    """Import the player's recent games in `role`; other games cost one detail call and are not stored."""
    result = PlayerResult()
    known = db.known_match_ids(conn)
    for match_id in client.get_match_ids(puuid, queue=QUEUE_RANKED_SOLO, count=games):
        if match_id in known:
            result.role_games += _known_role(conn, match_id, puuid) == role
            continue
        try:
            match, got = load_or_fetch(raw_dir / "matches" / f"{match_id}.json", lambda: client.get_match(match_id))
            result.downloaded += got
            me = next((p for p in match["info"]["participants"] if p["puuid"] == puuid), None)
            if me is None or me.get("teamPosition") != role:
                continue
            result.riot_id = result.riot_id or _riot_id(me)
            timeline, got = load_or_fetch(
                raw_dir / "timelines" / f"{match_id}.json", lambda: client.get_timeline(match_id)
            )
            result.downloaded += got
        except RiotNotFoundError:
            continue
        rows = parse_match(match, timeline)
        db.insert_match(conn, rows)
        result.role_games += not rows["matches"][0]["is_remake"]
    if result.riot_id is None:
        row = conn.execute(
            "SELECT riot_id FROM participants WHERE puuid = ? AND riot_id IS NOT NULL LIMIT 1", (puuid,)
        ).fetchone()
        result.riot_id = row["riot_id"] if row else None
    return result


def run_comparison(
    client: RiotClient,
    conn: sqlite3.Connection,
    *,
    players: int = 25,
    games: int = 20,
    tier: str = TIER,
    divisions: tuple[str, ...] = DIVISIONS,
    role: str = ROLE,
    min_role_games: int = MIN_ROLE_GAMES,
    raw_dir: Path = RAW_DIR,
    seed: int = SEED,
    log: Callable[[str], None] = print,
) -> CompareSummary:
    summary = CompareSummary()
    me = db.my_puuid(conn)
    pool = [e for e in candidates(client, tier, divisions, seed) if e["puuid"] != me]
    log(f"{len(pool)} joueurs {tier.title()} candidats ; objectif : {players} joueurs avec "
        f"au moins {min_role_games} parties en {role}.")
    for entry in pool:
        if len(summary.kept) >= players:
            break
        puuid = entry["puuid"]
        result = import_player(client, conn, puuid, games=games, role=role, raw_dir=raw_dir)
        summary.downloaded += result.downloaded
        label = f"{entry['tier']} {entry['rank']}"
        if result.role_games < min_role_games:
            summary.skipped += 1
            log(f"  écarté ({label}) : {result.role_games} partie(s) en {role}")
            continue
        db.upsert_player(
            conn, puuid, result.riot_id,
            tier=entry["tier"], division=entry["rank"], lp=entry.get("leaguePoints"), ref_role=role,
        )
        summary.kept.append(puuid)
        summary.role_games += result.role_games
        log(f"[{len(summary.kept)}/{players}] {result.riot_id or puuid[:8]} ({label}) : "
            f"{result.role_games} partie(s) en {role}")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m riftlab.compare", description="Importe des joueurs Platine d'un rôle pour la comparaison."
    )
    parser.add_argument("--players", type=int, default=25, help="nombre de joueurs à garder (défaut : 25)")
    parser.add_argument("--games", type=int, default=20, help="parties récentes lues par joueur (défaut : 20)")
    parser.add_argument("--role", choices=ROLES, default=ROLE, help=f"rôle comparé (défaut : {ROLE}, l'ADC)")
    parser.add_argument("--no-backup", action="store_true", help="ne sauvegarde pas la base avant (déconseillé)")
    args = parser.parse_args(argv)

    conn = db.connect(db.DB_PATH)
    try:
        settings = load_settings()
        print("Durée estimée : 40 minutes environ, moins si on relance (limite de 100 requêtes toutes les 2 minutes).")
        with import_lock("riftlab.compare"), RiotClient(settings.api_key, settings.platform, settings.region) as client:
            if not args.no_backup:
                backup.backup_database(db.DB_PATH, "compare")
            summary = run_comparison(client, conn, players=args.players, games=args.games, role=args.role)
        print()
        print(f"Joueurs gardés       : {len(summary.kept)}")
        print(f"Joueurs écartés      : {summary.skipped}")
        print(f"Parties {args.role} en base : {summary.role_games}")
        print(f"Appels détail/timeline : {summary.downloaded}")
        return 0
    except ConfigError as exc:
        print(f"Configuration : {exc}", file=sys.stderr)
        return 2
    except BackupError as exc:
        print(f"{exc}\nImport annulé : la base n'a pas été modifiée. Pour importer sans copie : --no-backup.",
              file=sys.stderr)
        return 1
    except ImportBusy as exc:
        print(exc, file=sys.stderr)
        return 1
    except RiotAuthError as exc:
        print(f"Clé API : {exc}\nLes joueurs déjà importés sont conservés ; relance après avoir changé la clé.",
              file=sys.stderr)
        return 1
    except RiotApiError as exc:
        print(f"API Riot : {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
