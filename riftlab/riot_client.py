"""Riot API client: rate limiting, retries and clear errors.

Riot counts rate limits separately for each routing host (europe, euw1...),
so each host gets its own limiter.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

import httpx

# Development key limits: 20 requests / 1 s and 100 requests / 120 s.
DEV_KEY_LIMITS: tuple[tuple[int, float], ...] = ((20, 1.0), (100, 120.0))

MAX_5XX_RETRIES = 3
MAX_429_RETRIES = 5
DEFAULT_RETRY_AFTER_S = 1.0

QUEUE_RANKED_SOLO = 420
QUEUE_RANKED_FLEX = 440


class RiotApiError(Exception):
    """Unexpected API error. The message is in French, for the user."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class RiotAuthError(RiotApiError):
    """401/403: the key is missing, invalid or (most often) expired."""


class RiotNotFoundError(RiotApiError):
    """404: the requested resource does not exist."""


class RateLimiter:
    """Sliding-window limiter that respects several windows at once."""

    def __init__(
        self,
        limits: tuple[tuple[int, float], ...] = DEV_KEY_LIMITS,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self._limits = limits
        self._clock = clock
        self._sleep = sleep
        longest = max(count for count, _ in limits)
        self._sent: deque[float] = deque(maxlen=longest)

    def acquire(self) -> None:
        """Block until one more request fits in every window, then record it."""
        while True:
            now = self._clock()
            wait = 0.0
            for count, window in self._limits:
                if len(self._sent) >= count:
                    # The count-th most recent request must be older than the window.
                    oldest_in_window = self._sent[-count]
                    wait = max(wait, oldest_in_window + window - now)
            if wait <= 0:
                self._sent.append(now)
                return
            self._sleep(wait)

    def pause(self, seconds: float) -> None:
        self._sleep(seconds)


class RiotClient:
    def __init__(
        self,
        api_key: str,
        platform: str = "euw1",
        region: str = "europe",
        *,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        limits: tuple[tuple[int, float], ...] = DEV_KEY_LIMITS,
    ):
        self.platform = platform
        self.region = region
        self._sleep = sleep
        self._http = httpx.Client(
            headers={"X-Riot-Token": api_key},
            timeout=15.0,
            transport=transport,
        )
        self._limiters = {
            host: RateLimiter(limits, clock=clock, sleep=sleep) for host in (platform, region)
        }

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> RiotClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # --- low level -----------------------------------------------------------------

    def get(self, host: str, path: str, params: dict[str, Any] | None = None) -> Any:
        """GET https://{host}.api.riotgames.com{path} and return the decoded JSON."""
        url = f"https://{host}.api.riotgames.com{path}"
        limiter = self._limiters[host]
        server_errors = 0
        rate_limited = 0

        while True:
            limiter.acquire()
            try:
                response = self._http.get(url, params=params)
            except httpx.TransportError as exc:
                server_errors += 1
                if server_errors > MAX_5XX_RETRIES:
                    raise RiotApiError(f"Impossible de joindre l'API Riot ({type(exc).__name__}).") from exc
                self._sleep(2 ** (server_errors - 1))
                continue

            status = response.status_code
            if status == 200:
                return response.json()
            if status in (401, 403):
                raise RiotAuthError(
                    "Clé API refusée (HTTP %d) : elle a sans doute expiré. "
                    "Régénère-la sur https://developer.riotgames.com/ puis mets à jour RIOT_API_KEY dans .env."
                    % status,
                    status,
                )
            if status == 404:
                raise RiotNotFoundError(f"Introuvable : {path}", status)
            if status == 429:
                rate_limited += 1
                if rate_limited > MAX_429_RETRIES:
                    raise RiotApiError("Limite de débit dépassée trop de fois de suite.", status)
                limiter.pause(_retry_after(response))
                continue
            if status >= 500:
                server_errors += 1
                if server_errors > MAX_5XX_RETRIES:
                    raise RiotApiError(f"Erreur serveur Riot (HTTP {status}) après {MAX_5XX_RETRIES} essais.", status)
                self._sleep(2 ** (server_errors - 1))  # 1 s, 2 s, 4 s
                continue
            raise RiotApiError(f"Réponse inattendue de l'API Riot (HTTP {status}) pour {path}.", status)

    # --- endpoints -----------------------------------------------------------------

    def get_account_by_riot_id(self, game_name: str, tag_line: str) -> dict:
        path = f"/riot/account/v1/accounts/by-riot-id/{quote(game_name, safe='')}/{quote(tag_line, safe='')}"
        return self.get(self.region, path)

    def get_league_entries(self, puuid: str) -> list[dict]:
        return self.get(self.platform, f"/lol/league/v4/entries/by-puuid/{puuid}")

    def get_league_page(self, tier: str, division: str, page: int = 1, queue: str = "RANKED_SOLO_5x5") -> list[dict]:
        """One page (up to 205 entries) of the players in a tier and division."""
        return self.get(self.platform, f"/lol/league/v4/entries/{queue}/{tier}/{division}", {"page": page})

    def get_match_ids(
        self,
        puuid: str,
        *,
        queue: int | None = QUEUE_RANKED_SOLO,
        start: int = 0,
        count: int = 100,
        start_time: int | None = None,
    ) -> list[str]:
        """start_time is in epoch seconds: only matches played after it are returned."""
        params: dict[str, Any] = {"start": start, "count": count}
        if queue is not None:
            params["queue"] = queue
        if start_time is not None:
            params["startTime"] = start_time
        return self.get(self.region, f"/lol/match/v5/matches/by-puuid/{puuid}/ids", params)

    def get_match(self, match_id: str) -> dict:
        return self.get(self.region, f"/lol/match/v5/matches/{match_id}")

    def get_timeline(self, match_id: str) -> dict:
        return self.get(self.region, f"/lol/match/v5/matches/{match_id}/timeline")


def _retry_after(response: httpx.Response) -> float:
    try:
        return max(float(response.headers.get("Retry-After", DEFAULT_RETRY_AFTER_S)), 0.0)
    except ValueError:
        return DEFAULT_RETRY_AFTER_S
