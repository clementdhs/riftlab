"""Connection check: `python -m riftlab.check` prints my PUUID and current rank."""

from __future__ import annotations

import sys

from riftlab.config import ConfigError, Settings, load_settings
from riftlab.riot_client import RiotApiError, RiotAuthError, RiotClient, RiotNotFoundError

QUEUE_LABELS = {"RANKED_SOLO_5x5": "Classée solo/duo", "RANKED_FLEX_SR": "Classée flex"}


def format_entry(entry: dict) -> str:
    label = QUEUE_LABELS.get(entry.get("queueType", ""), entry.get("queueType", "?"))
    wins, losses = entry.get("wins", 0), entry.get("losses", 0)
    games = wins + losses
    winrate = f"{100 * wins / games:.0f} %" if games else "-"
    return (
        f"{label} : {entry['tier'].capitalize()} {entry['rank']} – {entry['leaguePoints']} LP "
        f"({wins} V / {losses} D, {winrate})"
    )


def run(settings: Settings, client: RiotClient) -> list[str]:
    account = client.get_account_by_riot_id(settings.game_name, settings.tag_line)
    puuid = account["puuid"]
    lines = [
        f"Joueur : {account.get('gameName', settings.game_name)}#{account.get('tagLine', settings.tag_line)}",
        f"PUUID  : {puuid}",
    ]
    entries = [e for e in client.get_league_entries(puuid) if e.get("queueType") in QUEUE_LABELS]
    if not entries:
        lines.append("Rang   : non classé cette saison")
    for entry in sorted(entries, key=lambda e: e["queueType"] != "RANKED_SOLO_5x5"):
        lines.append("Rang   : " + format_entry(entry))
    return lines


def main() -> int:
    try:
        settings = load_settings()
        with RiotClient(settings.api_key, settings.platform, settings.region) as client:
            lines = run(settings, client)
    except ConfigError as exc:
        print(f"Configuration : {exc}", file=sys.stderr)
        return 2
    except RiotAuthError as exc:
        print(f"Clé API : {exc}", file=sys.stderr)
        return 1
    except RiotNotFoundError:
        print(f"Riot ID introuvable : vérifie RIOT_ID dans .env ({settings.riot_id}).", file=sys.stderr)
        return 1
    except RiotApiError as exc:
        print(f"API Riot : {exc}", file=sys.stderr)
        return 1
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
