import copy

import pytest

from riftlab import db, summary
from riftlab.api import queries
from riftlab.ingest import parse_match
from tests.conftest import load_fixture

ME = "puuid-01"
MATCH_ID = "EUW1_1000000001"


@pytest.fixture(scope="module")
def detail(tmp_path_factory):
    """The recorded game: Dr. Mundo top, lane lost badly against Mordekaiser, game won."""
    conn = db.connect(tmp_path_factory.mktemp("summary") / "riftlab.db")
    db.insert_match(conn, parse_match(load_fixture("ranked_match.json"), load_fixture("ranked_timeline.json")))
    d = queries.match_detail(conn, ME, MATCH_ID)
    conn.close()
    return d


def _cost(time_ms, cost, p_before=0.6, deaths=1, x=12000, y=1500):
    return {"match_id": MATCH_ID, "time_ms": time_ms, "cost": cost, "p_before": p_before,
            "p_after": p_before + cost, "deaths": deaths, "x": x, "y": y}


def test_recorded_game_gives_three_sentences(detail):
    lane, moment, ending = summary.summarize(detail)
    # -2 333 gold at 15 and -27 CS at 10 against Mordekaiser; first death at 5:48.
    assert lane == ("Lane perdue à 5 min face à Mordekaiser : −2 333 d’or à 15 min et −27 CS à 10 min, "
                    "après 3 morts avant 15 min (1 sans ward posée juste avant).")
    # No trained model: the turning point falls back on the team gold curve.
    assert moment.startswith("Le moment clé : entre 15 et 18 min, l’écart d’or de ton équipe passe de +3 117 à +6 454")
    assert "héraut de la Faille pris par ton équipe à 16:03" in moment
    assert ending == "Victoire en 21:39 : 2 objectifs sur 3 pris par ton équipe, 5 707 d’or d’avance à la fin."


def test_costly_death_is_the_turning_point(detail):
    # The 14:36 death followed by the enemy dragon one minute later.
    d = copy.deepcopy(detail)
    d["moments"].append({"time_ms": 940_000, "kind": "bad", "title": "Dragon infernal pris par l’équipe adverse",
                         "text": "", "objective": "FIRE_DRAGON"})
    costs = [_cost(348_856, -0.02), _cost(876_828, -0.18, p_before=0.62, x=1140, y=9964)]
    moment = summary.summarize(d, costs)[1]
    assert moment == ("Le tournant : ta mort à 14:36 (lane du haut) fait passer les chances de victoire "
                      "de 62 % à 44 %, puis dragon infernal pris par l’équipe adverse à 15:40.")


def test_small_death_costs_are_not_a_turning_point(detail):
    moment = summary.summarize(detail, [_cost(348_856, -0.03, deaths=2)])[1]
    assert moment.startswith("Le moment clé")


def test_lost_lead(detail):
    d = copy.deepcopy(detail)
    d["win"] = False
    ending = summary.summarize(d)[-1]
    assert ending == "Défaite en 21:39 malgré +6 755 d’or d’avance à 19 min ; 2 objectifs sur 3 pris par ton équipe."


def test_won_lane_without_dying(detail):
    d = copy.deepcopy(detail)
    for row in d["versus"]:
        row["me"], row["opp"] = row["opp"], row["me"]
    d["lane_phase"]["deaths"] = []
    lane = summary.summarize(d)[0]
    assert lane == ("Lane gagnée face à Mordekaiser : +2 333 d’or à 15 min et +27 CS à 10 min, "
                    "sans mourir avant 15 min.")


def test_comeback_and_singular_objective(detail):
    d = copy.deepcopy(detail)
    d["gold_curve"].append({"minute": 21, "diff": -3_750})
    d["gold_curve"].append({"minute": 22, "diff": 500})
    d["moments"] = [m for m in d["moments"] if m["objective"] != "FIRE_DRAGON"]
    assert summary.summarize(d)[-1] == ("Victoire en 21:39 après avoir été mené de 3 750 d’or à 21 min ; "
                                        "1 objectif sur 2 pris par ton équipe.")


def test_support_without_cs_gap(detail):
    d = copy.deepcopy(detail)
    for row in d["versus"]:
        if row["label"] == "CS à 10 min":
            row["me"] = row["opp"] = 0
    assert "CS" not in summary.summarize(d)[0]


def test_all_deaths_without_vision(detail):
    d = copy.deepcopy(detail)
    d["lane_phase"]["wards"] = []
    assert summary.summarize(d)[0].endswith("après 3 morts avant 15 min, toutes sans ward posée juste avant.")


def test_without_opponent_still_two_sentences(detail):
    d = copy.deepcopy(detail)
    d["versus"], d["opponent"], d["gold_curve"], d["moments"] = [], None, [], []
    assert summary.summarize(d) == ["Ta partie : 2/4/0, 6,24 CS/min et un score de vision de 9.", "Victoire en 21:39."]


def test_remake(detail):
    d = copy.deepcopy(detail)
    d["is_remake"] = True
    assert summary.summarize(d) == ["Partie annulée (remake) : rien à en retenir."]


def test_champion_names():
    assert summary.champion_name("MonkeyKing") == "Wukong"
    assert summary.champion_name("TwistedFate") == "Twisted Fate"


def test_french_numbers():
    assert summary._num(-2333) == "−2 333"
    assert summary._num(1500, signed=True) == "+1 500"
    assert summary._num(0, signed=True) == "0"
