"""Load settings from the .env file. The API key never leaves this object."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"

VALID_REGIONS = {"americas", "asia", "europe", "sea"}


class ConfigError(Exception):
    """Missing or invalid setting. The message is shown to the user as is."""


@dataclass(frozen=True)
class Settings:
    # repr=False keeps the key out of any print, log or traceback of Settings.
    api_key: str = field(repr=False)
    game_name: str
    tag_line: str
    platform: str
    region: str

    @property
    def riot_id(self) -> str:
        return f"{self.game_name}#{self.tag_line}"


def parse_riot_id(value: str) -> tuple[str, str]:
    game_name, sep, tag_line = value.strip().rpartition("#")
    if not sep or not game_name or not tag_line:
        raise ConfigError(
            f"RIOT_ID « {value} » est invalide : format attendu NomDeJeu#TAG (ex. Faker#KR1)."
        )
    return game_name, tag_line


def load_settings(env_file: Path | None = ENV_FILE) -> Settings:
    if env_file is not None:
        load_dotenv(env_file, override=False)

    missing = [name for name in ("RIOT_API_KEY", "RIOT_ID") if not os.getenv(name, "").strip()]
    if missing:
        raise ConfigError(
            "Variable(s) manquante(s) dans .env : "
            + ", ".join(missing)
            + ". Copie .env.example en .env et remplis-le."
        )

    riot_id = os.environ["RIOT_ID"]
    if riot_id.strip() == "TonPseudo#EUW":
        raise ConfigError("RIOT_ID vaut encore l'exemple « TonPseudo#EUW » : mets ton vrai Riot ID dans .env.")
    game_name, tag_line = parse_riot_id(riot_id)

    region = os.getenv("REGION", "europe").strip().lower()
    if region not in VALID_REGIONS:
        raise ConfigError(f"REGION « {region} » inconnue : valeurs possibles {sorted(VALID_REGIONS)}.")

    return Settings(
        api_key=os.environ["RIOT_API_KEY"].strip(),
        game_name=game_name,
        tag_line=tag_line,
        platform=os.getenv("PLATFORM", "euw1").strip().lower(),
        region=region,
    )
