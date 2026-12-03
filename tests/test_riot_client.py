import httpx
import pytest

from riftlab.riot_client import (
    MAX_5XX_RETRIES,
    RateLimiter,
    RiotApiError,
    RiotAuthError,
    RiotClient,
    RiotNotFoundError,
)
from tests.conftest import load_fixture

API_KEY = "RGAPI-test-not-a-real-key"


def make_client(handler, fake_time, limits=((1000, 1.0),)):
    return RiotClient(
        API_KEY,
        transport=httpx.MockTransport(handler),
        clock=fake_time.clock,
        sleep=fake_time.sleep,
        limits=limits,
    )


# --- rate limiter -------------------------------------------------------------------


def test_limiter_respects_both_windows(fake_time):
    limiter = RateLimiter(((20, 1.0), (100, 120.0)), clock=fake_time.clock, sleep=fake_time.sleep)
    times = []
    for _ in range(101):
        limiter.acquire()
        times.append(fake_time.now)
    # No more than 20 requests in any 1 s window.
    for i in range(20, len(times)):
        assert times[i] - times[i - 20] >= 1.0
    # The 101st request waits until the 1st is 120 s old.
    assert times[100] - times[0] >= 120.0


def test_limiter_does_not_wait_under_the_limit(fake_time):
    limiter = RateLimiter(((20, 1.0),), clock=fake_time.clock, sleep=fake_time.sleep)
    for _ in range(20):
        limiter.acquire()
    assert fake_time.sleeps == []


# --- requests -----------------------------------------------------------------------


def test_sends_key_in_header_not_url(fake_time):
    seen = {}

    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["token"] = request.headers.get("X-Riot-Token")
        return httpx.Response(200, json=load_fixture("account.json"))

    with make_client(handler, fake_time) as client:
        client.get_account_by_riot_id("Test Mid", "EUW")

    assert seen["token"] == API_KEY
    assert API_KEY not in seen["url"]
    assert seen["url"] == "https://europe.api.riotgames.com/riot/account/v1/accounts/by-riot-id/Test%20Mid/EUW"


def test_league_entries_use_platform_host(fake_time):
    def handler(request: httpx.Request):
        assert request.url.host == "euw1.api.riotgames.com"
        return httpx.Response(200, json=load_fixture("league_entries.json"))

    with make_client(handler, fake_time) as client:
        entries = client.get_league_entries("abc")
    assert len(entries) == 2


def test_league_page_uses_platform_host_and_page(fake_time):
    def handler(request: httpx.Request):
        assert request.url.host == "euw1.api.riotgames.com"
        assert request.url.path == "/lol/league/v4/entries/RANKED_SOLO_5x5/PLATINUM/II"
        assert dict(request.url.params) == {"page": "3"}
        return httpx.Response(200, json=load_fixture("league_entries.json"))

    with make_client(handler, fake_time) as client:
        assert len(client.get_league_page("PLATINUM", "II", page=3)) == 2


def test_match_ids_query_params(fake_time):
    def handler(request: httpx.Request):
        assert request.url.host == "europe.api.riotgames.com"
        assert dict(request.url.params) == {"start": "0", "count": "100", "queue": "420"}
        return httpx.Response(200, json=["EUW1_1", "EUW1_2"])

    with make_client(handler, fake_time) as client:
        assert client.get_match_ids("abc") == ["EUW1_1", "EUW1_2"]


@pytest.mark.parametrize("status", [401, 403])
def test_expired_key_raises_clear_error(fake_time, status):
    with make_client(lambda r: httpx.Response(status), fake_time) as client:
        with pytest.raises(RiotAuthError) as exc_info:
            client.get_league_entries("abc")
    message = str(exc_info.value)
    assert "expiré" in message
    assert API_KEY not in message


def test_not_found(fake_time):
    with make_client(lambda r: httpx.Response(404), fake_time) as client:
        with pytest.raises(RiotNotFoundError):
            client.get_account_by_riot_id("Nobody", "EUW")


def test_429_waits_retry_after_then_succeeds(fake_time):
    responses = iter([httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, json=[])])
    with make_client(lambda r: next(responses), fake_time) as client:
        assert client.get_league_entries("abc") == []
    assert fake_time.sleeps == [7.0]


def test_5xx_retries_with_growing_delay(fake_time):
    responses = iter([httpx.Response(503), httpx.Response(500), httpx.Response(200, json=[])])
    with make_client(lambda r: next(responses), fake_time) as client:
        assert client.get_league_entries("abc") == []
    assert fake_time.sleeps == [1, 2]


def test_5xx_gives_up_after_max_retries(fake_time):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(503)

    with make_client(handler, fake_time) as client:
        with pytest.raises(RiotApiError):
            client.get_league_entries("abc")
    assert len(calls) == MAX_5XX_RETRIES + 1
    assert fake_time.sleeps == [1, 2, 4]
