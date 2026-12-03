import httpx
import pytest

from riftlab.check import run
from riftlab.config import ConfigError, Settings, load_settings, parse_riot_id
from riftlab.riot_client import RiotClient
from tests.conftest import load_fixture

ENV_VARS = ("RIOT_API_KEY", "RIOT_ID", "PLATFORM", "REGION")


@pytest.fixture
def clean_env(monkeypatch):
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_missing_variables(clean_env):
    with pytest.raises(ConfigError, match="RIOT_API_KEY, RIOT_ID"):
        load_settings(env_file=None)


def test_placeholder_riot_id_rejected(clean_env):
    clean_env.setenv("RIOT_API_KEY", "x")
    clean_env.setenv("RIOT_ID", "TonPseudo#EUW")
    with pytest.raises(ConfigError, match="exemple"):
        load_settings(env_file=None)


def test_settings_loaded_and_key_hidden(clean_env):
    clean_env.setenv("RIOT_API_KEY", "RGAPI-secret")
    clean_env.setenv("RIOT_ID", "Mon Pseudo#EUW")
    settings = load_settings(env_file=None)
    assert (settings.game_name, settings.tag_line) == ("Mon Pseudo", "EUW")
    assert (settings.platform, settings.region) == ("euw1", "europe")
    assert "RGAPI-secret" not in repr(settings)


@pytest.mark.parametrize("value", ["SansTag", "#EUW", "Pseudo#"])
def test_invalid_riot_id(value):
    with pytest.raises(ConfigError):
        parse_riot_id(value)


def test_check_prints_puuid_and_solo_rank_first():
    def handler(request: httpx.Request):
        if request.url.path.startswith("/riot/account"):
            return httpx.Response(200, json=load_fixture("account.json"))
        return httpx.Response(200, json=load_fixture("league_entries.json"))

    settings = Settings(api_key="x", game_name="TestMid", tag_line="EUW", platform="euw1", region="europe")
    with RiotClient("x", transport=httpx.MockTransport(handler), sleep=lambda s: None) as client:
        lines = run(settings, client)

    assert lines[0] == "Joueur : TestMid#EUW"
    assert lines[1].startswith("PUUID  : test-puuid-")
    assert lines[2] == "Rang   : Classée solo/duo : Gold II – 47 LP (54 V / 46 D, 54 %)"
    assert lines[3].startswith("Rang   : Classée flex : Silver I")


def test_check_unranked():
    def handler(request: httpx.Request):
        if request.url.path.startswith("/riot/account"):
            return httpx.Response(200, json=load_fixture("account.json"))
        return httpx.Response(200, json=[])

    settings = Settings(api_key="x", game_name="TestMid", tag_line="EUW", platform="euw1", region="europe")
    with RiotClient("x", transport=httpx.MockTransport(handler), sleep=lambda s: None) as client:
        assert run(settings, client)[-1] == "Rang   : non classé cette saison"
