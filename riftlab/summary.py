"""A short French summary of one game (issue #19), built from simple rules.

Everything comes from the match detail (`queries.match_detail`) and, when the live model has
been trained, the win-probability cost of my deaths (`live.death_costs`). No language model:
the sentences only quote numbers that are in the database.
"""

from __future__ import annotations

import re

from riftlab.api.queries import map_zone

LANE_GOLD_MARGIN = 500  # gold gap with my lane opponent at 15 min that makes a lane won or lost
VISION_WINDOW_MIN = 3  # a death counts as "without vision" if I placed no ward this long before it
COSTLY_DEATH = -0.05  # a death is a turning point if it costs at least 5 points of win probability
OBJECTIVE_FOLLOW_MS = 120_000  # an objective lost this soon after a death is mentioned with it
SWING_MINUTES = 3  # window for the biggest team gold swing
SWING_MIN_GOLD = 2_000  # smaller swings are not a turning point
COMEBACK_GOLD = 2_000  # a lead (or deficit) this large that ends the other way is worth saying
MAX_SENTENCES = 3
# Same display names as web/src/format.ts `champion()`: Riot's championName has no spaces.
CHAMPION_NAMES = {
    "MonkeyKing": "Wukong", "DrMundo": "Dr. Mundo", "JarvanIV": "Jarvan IV", "Nunu": "Nunu et Willump",
    "KogMaw": "Kog'Maw", "RekSai": "Rek'Sai", "KSante": "K'Sante", "Chogath": "Cho'Gath", "Khazix": "Kha'Zix",
    "Velkoz": "Vel'Koz", "Kaisa": "Kai'Sa", "Belveth": "Bel'Veth", "Leblanc": "LeBlanc", "FiddleSticks": "Fiddlesticks",
}


def champion_name(name: str) -> str:
    return CHAMPION_NAMES.get(name) or re.sub(r"([a-z])([A-Z])", r"\1 \2", name)


def _num(value: float, signed: bool = False) -> str:
    """French number: narrow no-break space between thousands, real minus sign."""
    text = f"{abs(round(value)):,}".replace(",", " ")
    if value < 0 and round(value) != 0:
        return "−" + text
    return ("+" + text) if signed and round(value) != 0 else text


def _clock(ms: int) -> str:
    seconds = ms // 1000
    return f"{seconds // 60}:{seconds % 60:02d}"


def _pct(p: float) -> str:
    return f"{round(p * 100)} %"


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'s' if n > 1 else ''}"


def _versus(detail: dict, label: str) -> tuple[float, float] | None:
    for row in detail.get("versus", []):
        if row["label"] == label and row["me"] is not None and row["opp"] is not None:
            return row["me"], row["opp"]
    return None


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def lane_sentence(detail: dict) -> str | None:
    """Lane phase against my opponent: gold at 15, CS at 10, early deaths and vision."""
    gold = _versus(detail, "Or à 15 min")
    cs = _versus(detail, "CS à 10 min")
    if gold is None and cs is None:
        return None
    opponent = (detail.get("opponent") or {}).get("champion")
    face = f" face à {champion_name(opponent)}" if opponent else ""

    numbers = []
    verdict = "Lane équilibrée"
    if gold is not None:
        gap = gold[0] - gold[1]
        if gap >= LANE_GOLD_MARGIN:
            verdict = "Lane gagnée"
        elif gap <= -LANE_GOLD_MARGIN:
            verdict = "Lane perdue"
        numbers.append(f"{_num(gap, signed=True)} d’or à 15 min")
    if cs is not None and cs[0] != cs[1]:  # a support farms nothing: "0 CS" says nothing
        numbers.append(f"{_num(cs[0] - cs[1], signed=True)} CS à 10 min")

    phase = detail.get("lane_phase") or {}
    deaths = phase.get("deaths", [])
    wards = [w["minute"] for w in phase.get("wards", [])]
    blind = sum(
        1 for d in deaths if not any(d["minute"] - VISION_WINDOW_MIN <= w < d["minute"] for w in wards)
    )
    if deaths:
        when = f" à {int(deaths[0]['minute'])} min" if verdict == "Lane perdue" else ""
        tail = f", après {_plural(len(deaths), 'mort')} avant 15 min"
        if blind == len(deaths):
            tail += " sans ward posée juste avant" if len(deaths) == 1 else ", toutes sans ward posée juste avant"
        elif blind:
            tail += f" ({blind} sans ward posée juste avant)"
        verdict += when
    else:
        tail = ", sans mourir avant 15 min"
    if not numbers:
        return None
    return f"{verdict}{face} : {' et '.join(numbers)}{tail}."


def _objective_after(detail: dict, time_ms: int) -> str | None:
    for m in detail.get("moments", []):
        if m.get("objective") and m["kind"] == "bad" and time_ms < m["time_ms"] <= time_ms + OBJECTIVE_FOLLOW_MS:
            return f"{_lower_first(m['title'])} à {_clock(m['time_ms'])}"
    return None


def turning_point_sentence(detail: dict, costs: list[dict]) -> str | None:
    """My most costly death, or else the biggest swing of the team gold gap."""
    worst = min(costs, key=lambda c: c["cost"], default=None)
    if worst is not None and worst["cost"] <= COSTLY_DEATH:
        who = "tes morts" if worst["deaths"] > 1 else "ta mort"
        zone = map_zone(worst["x"], worst["y"])
        text = (f"Le tournant : {who} à {_clock(worst['time_ms'])} ({zone}) "
                f"{'font' if worst['deaths'] > 1 else 'fait'} passer les chances de victoire "
                f"de {_pct(worst['p_before'])} à {_pct(worst['p_after'])}")
        follow = _objective_after(detail, worst["time_ms"])
        return text + (f", puis {follow}." if follow else ".")

    curve = {g["minute"]: g["diff"] for g in detail.get("gold_curve", [])}
    best = None
    for minute, diff in curve.items():
        later = curve.get(minute + SWING_MINUTES)
        if later is not None and (best is None or abs(later - diff) > abs(best[2] - best[1])):
            best = (minute, diff, later)
    if best is None or abs(best[2] - best[1]) < SWING_MIN_GOLD:
        return None
    start, before, after = best
    text = (f"Le moment clé : entre {start} et {start + SWING_MINUTES} min, l’écart d’or de ton équipe "
            f"passe de {_num(before, signed=True)} à {_num(after, signed=True)}")
    window = [m for m in detail.get("moments", [])
              if m.get("objective") and start * 60_000 <= m["time_ms"] <= (start + SWING_MINUTES) * 60_000]
    if window:
        text += f" ({_lower_first(window[0]['title'])} à {_clock(window[0]['time_ms'])})"
    return text + "."


def ending_sentence(detail: dict) -> str:
    """Result, objectives and how the team gold gap ended (or was turned around)."""
    result = "Victoire" if detail["win"] else "Défaite"
    duration = _clock(detail["duration_s"] * 1000)
    curve = detail.get("gold_curve", [])
    objectives = [m for m in detail.get("moments", []) if m.get("objective")]
    ours = sum(1 for m in objectives if m["kind"] == "good")
    taken = f"{ours} objectif{'s' if ours > 1 else ''} sur {len(objectives)} pris par ton équipe" if objectives else ""

    if curve:
        peak = max(curve, key=lambda g: g["diff"])
        low = min(curve, key=lambda g: g["diff"])
        if not detail["win"] and peak["diff"] >= COMEBACK_GOLD:
            lead = f"Défaite en {duration} malgré {_num(peak['diff'], signed=True)} d’or d’avance à {peak['minute']} min"
            return f"{lead} ; {taken}." if taken else f"{lead}."
        if detail["win"] and low["diff"] <= -COMEBACK_GOLD:
            back = f"Victoire en {duration} après avoir été mené de {_num(-low['diff'])} d’or à {low['minute']} min"
            return f"{back} ; {taken}." if taken else f"{back}."
        end = curve[-1]["diff"]
        final = f"{_num(abs(end))} d’or {'d’avance' if end >= 0 else 'de retard'} à la fin"
        parts = [p for p in (taken, final) if p]
        return f"{result} en {duration} : {', '.join(parts)}."
    return f"{result} en {duration}" + (f" : {taken}." if taken else ".")


def summarize(detail: dict, costs: list[dict] | None = None) -> list[str]:
    """Two or three sentences about the game; one for a remake.

    `costs` are this game's rows of `live.death_costs` (empty when the model is not trained)."""
    if detail.get("is_remake"):
        return ["Partie annulée (remake) : rien à en retenir."]
    sentences = [s for s in (lane_sentence(detail), turning_point_sentence(detail, costs or [])) if s]
    sentences.append(ending_sentence(detail))
    if len(sentences) < 2:
        st = detail["stats"]
        sentences.insert(0, f"Ta partie : {st['kills']}/{st['deaths']}/{st['assists']}, "
                            f"{str(st['cs_per_min']).replace('.', ',')} CS/min et un score de vision de {st['vision_score']}.")
    return sentences[:MAX_SENTENCES]
