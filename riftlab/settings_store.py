"""Read and write the user's settings.

Secrets and account (API key, Riot ID, server) live in .env; non-secret
preferences (queues, history size) live in data/settings.json.
The API key is never returned: only a hint with its last 4 characters.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

from dotenv import dotenv_values

from riftlab.config import ENV_FILE, ConfigError, parse_riot_id
from riftlab.db import DATA_DIR
from riftlab.riot_client import QUEUE_RANKED_FLEX, QUEUE_RANKED_SOLO

PREFS_FILE = DATA_DIR / "settings.json"

# platform -> (label, regional routing value)
PLATFORMS = {
    "euw1": ("Europe Ouest (EUW)", "europe"),
    "eun1": ("Europe Nord et Est (EUNE)", "europe"),
}
QUEUES = {QUEUE_RANKED_SOLO: "Classée solo/duo", QUEUE_RANKED_FLEX: "Classée flex"}
# history choice -> number of recent matches (None = whole season)
HISTORY = {"100": 100, "200": 200, "season": None}
SEASON_MAX_MATCHES = 1000
# The API does not give the season start: adjust it when a new season begins.
SEASON_START = datetime(2026, 1, 8, tzinfo=UTC)
DEV_KEY_LIFETIME = timedelta(hours=24)

DEFAULT_PREFS = {"queues": [QUEUE_RANKED_SOLO, QUEUE_RANKED_FLEX], "history": "200"}


def key_hint(key: str | None) -> str | None:
    if not key:
        return None
    return f"RGAPI-…{key[-4:]}" if len(key) > 8 else "RGAPI-…"


def load_prefs(path: Path = PREFS_FILE) -> dict:
    prefs = dict(DEFAULT_PREFS)
    if path.exists():
        stored = json.loads(path.read_text(encoding="utf-8"))
        prefs.update({k: v for k, v in stored.items() if k in DEFAULT_PREFS})
    return prefs


def public_settings(env_path: Path = ENV_FILE, prefs_path: Path = PREFS_FILE) -> dict:
    env = dotenv_values(env_path) if env_path.exists() else {}
    key = (env.get("RIOT_API_KEY") or "").strip()
    key_type = env.get("RIOT_API_KEY_TYPE") or "dev"
    saved_at = env.get("RIOT_API_KEY_SAVED_AT") or None
    expires_at = None
    if key and saved_at and key_type == "dev":
        expires_at = (datetime.fromisoformat(saved_at) + DEV_KEY_LIFETIME).isoformat()
    return {
        "riot_id": env.get("RIOT_ID") or "",
        "platform": env.get("PLATFORM") or "euw1",
        "platforms": [{"value": k, "label": v[0]} for k, v in PLATFORMS.items()],
        "key_hint": key_hint(key),
        "key_type": key_type,
        "key_saved_at": saved_at,
        "key_expires_at": expires_at,
        "queues_available": [{"value": k, "label": v} for k, v in QUEUES.items()],
        **load_prefs(prefs_path),
    }


def save_settings(
    *,
    riot_id: str,
    platform: str,
    key_type: str,
    queues: list[int],
    history: str,
    api_key: str | None = None,
    env_path: Path = ENV_FILE,
    prefs_path: Path = PREFS_FILE,
) -> None:
    parse_riot_id(riot_id)  # raises ConfigError if invalid
    if platform not in PLATFORMS:
        raise ConfigError(f"Serveur « {platform} » non pris en charge.")
    if key_type not in ("dev", "personal"):
        raise ConfigError("Type de clé inconnu.")
    if not queues or any(q not in QUEUES for q in queues):
        raise ConfigError("Choisis au moins une file d'attente.")
    if history not in HISTORY:
        raise ConfigError("Taille d'historique inconnue.")

    updates = {
        "RIOT_ID": riot_id.strip(),
        "PLATFORM": platform,
        "REGION": PLATFORMS[platform][1],
        "RIOT_API_KEY_TYPE": key_type,
    }
    if api_key and api_key.strip():
        updates["RIOT_API_KEY"] = api_key.strip()
        updates["RIOT_API_KEY_SAVED_AT"] = datetime.now(UTC).isoformat(timespec="seconds")
    update_env_file(env_path, updates)

    prefs_path.parent.mkdir(parents=True, exist_ok=True)
    prefs_path.write_text(json.dumps({"queues": queues, "history": history}), encoding="utf-8")


def update_env_file(path: Path, updates: dict[str, str]) -> None:
    """Set the given keys in the .env file, keeping every other line, then refresh os.environ."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    remaining = dict(updates)
    for i, line in enumerate(lines):
        name = line.split("=", 1)[0].strip()
        if "=" in line and not line.lstrip().startswith("#") and name in remaining:
            lines[i] = f"{name}={_quote(remaining.pop(name))}"
    lines += [f"{name}={_quote(value)}" for name, value in remaining.items()]
    tmp = path.with_suffix(".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    tmp.replace(path)
    os.environ.update(updates)


def _quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
