"""Win model, factors, "what if" simulator and loss types: `python -m riftlab.ml`.

The goal is to find things to work on, not to make impressive predictions:
- only stats measured before 15:00 go into the model (end-of-game stats give the result away);
- the model is always tested on games played AFTER the ones it learnt from;
- its accuracy is shown next to a naive model that always predicts the most frequent result.

The same model is also trained on the Platinum reference players' games of one role (ADC),
far more numerous than mine, to show next to my factors what makes a Platinum ADC win.

Each training is saved in `ml_runs` (date, number of games, results as JSON) and read by the API.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import warnings
from datetime import UTC, datetime

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from riftlab import db, live
from riftlab.features import compute_features

# Model inputs: all measured before 15:00. `better` tells whether a higher value is good for me.
FEATURES = {
    "cs_at_10": {"label": "CS à 10 min", "better": "high"},
    "cs_at_15": {"label": "CS à 15 min", "better": "high"},
    "gold_diff_15": {"label": "Écart d'or à 15 min", "better": "high"},
    "xp_diff_10": {"label": "Écart d'XP à 10 min", "better": "high"},
    "deaths_pre15": {"label": "Morts avant 15 min", "better": "low"},
    "kills_pre15": {"label": "Kills avant 15 min", "better": "high"},
    "kill_diff_15": {"label": "Écart de kills d'équipe à 15 min", "better": "high"},
    "wards_pre15": {"label": "Wards posées avant 15 min", "better": "high"},
    "dragons_pre15": {"label": "Dragons pris avant 15 min", "better": "high"},
}
COLUMNS = list(FEATURES)

# Name and advice for a loss type, from the stat where it is furthest behind my average.
LOSS_TYPES = {
    "cs_at_10": ("Farm en retard", "Travailler le last-hit sous la tourelle et ne pas laisser passer de vague avant 10 min."),
    "cs_at_15": ("Farm en retard", "Garder la lane poussée et récupérer les vagues de côté entre 10 et 15 min."),
    "gold_diff_15": ("Lane perdue à l'or", "Repérer les échanges perdants et revenir en lane avec un objet complet plutôt que tard."),
    "xp_diff_10": ("Retard d'expérience", "Rester à portée d'XP des sbires et éviter les retours à la base mal placés."),
    "deaths_pre15": ("Morts en début de partie", "Jouer plus prudemment avant 15 min : surveiller la mini-carte et le jungler adverse."),
    "kills_pre15": ("Peu d'impact en kills", "Chercher les fenêtres d'engage avec son support ou son jungler quand les sorts adverses sont tombés."),
    "kill_diff_15": ("Équipe distancée tôt", "Se grouper pour les escarmouches autour des objectifs plutôt que farmer seul."),
    "wards_pre15": ("Peu de vision", "Utiliser son trinket à chaque recharge et poser une ward avant de pousser."),
    "dragons_pre15": ("Dragons abandonnés", "Pousser sa vague et préparer la vision une minute avant chaque dragon."),
}

# My roles (ADC first, mid second). Support or jungle games have other CS and gold
# standards and would blur both the model and the loss types.
ML_ROLES = ("BOTTOM", "MIDDLE")
# A loss type less than this many standard deviations behind my average on every stat
# was not lost before 15 min.
BEHIND_MIN = 0.3
LATE_LOSS = ("Perdue après 15 min", "À 15 min la partie était à niveau : revoir le placement en combat d'équipe "
             "et les décisions autour des objectifs de mi-partie.")
# Role of the Platinum model (step 5 imported ADC players first).
REFERENCE_ROLE = "BOTTOM"
MIN_GAMES = 20          # below this the model is not trained at all
WARN_GAMES = 100        # below this the screen shows a warning (brief)
N_CLUSTERS = 3
SIM_DEATHS_MAX = 6
SIM_CS_STEP = 5


# --- data ----------------------------------------------------------------------------


def load_games(conn: sqlite3.Connection) -> pd.DataFrame:
    """My ADC and mid games with early-game stats, oldest first (the order matters for validation).
    Solo/duo and flex games together (issue #8): flex adds games and is played much the same way at 15 min."""
    rows = conn.execute(
        f"""
        SELECT f.match_id, m.game_start, m.queue_id, f.role, f.champion, f.win, {', '.join('f.' + c for c in COLUMNS)}
        FROM features f JOIN matches m USING (match_id)
        WHERE f.kills_pre15 IS NOT NULL AND f.role IN ({', '.join('?' * len(ML_ROLES))})
        ORDER BY m.game_start
        """,
        ML_ROLES,
    ).fetchall()
    frame = pd.DataFrame([dict(r) for r in rows],
                         columns=["match_id", "game_start", "queue_id", "role", "champion", "win", *COLUMNS])
    frame[COLUMNS] = frame[COLUMNS].astype(float)
    return frame


def load_reference_games(conn: sqlite3.Connection, role: str = REFERENCE_ROLE) -> pd.DataFrame:
    """Platinum reference players' games in `role`, with the same early-game stats as mine, oldest first.

    Computed in memory from frames and events (the features table holds my games only).
    A game is kept once even if two reference players are in it: with two opposing ADCs the
    same game would count as a win and as a loss with mirrored differences. My own games are
    left out so this model learns from other players only.
    """
    puuids = [r[0] for r in conn.execute(
        """SELECT p.puuid FROM players p JOIN reference_roles r USING (puuid)
           WHERE p.is_me = 0 AND p.tier IS NOT NULL AND r.role = ? ORDER BY p.puuid""",
        (role,),
    )]
    me = db.my_puuid(conn)
    mine = {r[0] for r in conn.execute("SELECT match_id FROM participants WHERE puuid = ?", (me,))}
    starts = dict(conn.execute("SELECT match_id, game_start FROM matches").fetchall())
    rows, seen = [], set(mine)
    for puuid in puuids:
        for game in compute_features(conn, puuid, role):
            if game["match_id"] in seen:
                continue
            seen.add(game["match_id"])
            rows.append({"puuid": puuid, "game_start": starts[game["match_id"]],
                         **{k: game[k] for k in ("match_id", "role", "champion", "win", *COLUMNS)}})
    frame = pd.DataFrame(rows, columns=["match_id", "game_start", "puuid", "role", "champion", "win", *COLUMNS])
    frame = frame.sort_values("game_start", kind="stable").reset_index(drop=True)
    frame[COLUMNS] = frame[COLUMNS].astype(float)
    return frame


def _logistic():
    # Missing values (short game, no lane opponent) take the median; variables are put on the
    # same scale so their weights can be compared; C < 1 keeps the weights small (few games).
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=0.5))


def _lightgbm():
    from lightgbm import LGBMClassifier

    model = LGBMClassifier(n_estimators=60, learning_rate=0.1, max_depth=2, num_leaves=4,
                           min_child_samples=5, verbose=-1, random_state=0)
    return make_pipeline(SimpleImputer(strategy="median"), model)


# --- validation ----------------------------------------------------------------------


def time_splits(n: int) -> list[tuple[np.ndarray, np.ndarray]]:
    """Expanding window: learn on the first half at least, then test on the next block of
    games, add it to the training set, and so on. Never test on games older than the training ones."""
    n_splits = 4
    min_train = max(10, n // 2)
    test_size = max(1, (n - min_train) // n_splits)
    splitter = TimeSeriesSplit(n_splits=n_splits, test_size=test_size)
    return list(splitter.split(np.arange(n)))


def cross_validate(frame: pd.DataFrame) -> dict:
    X, y = frame[COLUMNS], frame["win"].to_numpy()
    correct = {"logistic": 0, "lightgbm": 0, "baseline": 0}
    tested = 0
    folds = []
    for train, test in time_splits(len(frame)):
        y_train, y_test = y[train], y[test]
        majority = int(y_train.mean() >= 0.5)
        fold = {"train": len(train), "test": len(test), "baseline": int((y_test == majority).sum())}
        for name, factory in (("logistic", _logistic), ("lightgbm", _lightgbm)):
            if len(set(y_train)) < 2:  # a single result in the training set: nothing to learn
                predicted = np.full(len(test), majority)
            else:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    predicted = factory().fit(X.iloc[train], y_train).predict(X.iloc[test])
            fold[name] = int((predicted == y_test).sum())
        for key in correct:
            correct[key] += fold[key]
        tested += len(test)
        folds.append(fold)
    return {
        "tested": tested,
        "accuracy": correct["logistic"] / tested,
        "lightgbm_accuracy": correct["lightgbm"] / tested,
        "baseline_accuracy": correct["baseline"] / tested,
        "folds": folds,
    }


# --- explanation and simulator -------------------------------------------------------


def factors(model, frame: pd.DataFrame) -> list[dict]:
    """Mean SHAP value of each variable: how much it moves the prediction on average, and which way.

    For this linear model, SHAP gives each game's prediction as the average prediction plus one
    contribution per variable; we average the size of those contributions over my games.
    """
    import shap

    imputer, scaler, logistic = model.steps[0][1], model.steps[1][1], model.steps[2][1]
    X = scaler.transform(imputer.transform(frame[COLUMNS]))
    # every game as background (the default subsamples 100 of them)
    values = shap.LinearExplainer(logistic, shap.maskers.Independent(X, max_samples=len(X))).shap_values(X)
    strength = np.abs(values).mean(axis=0)
    total = strength.sum() or 1.0
    result = []
    for i, column in enumerate(COLUMNS):
        coef = float(logistic.coef_[0][i])
        result.append({
            "feature": column,
            "label": FEATURES[column]["label"],
            "importance": float(strength[i] / total),            # share of the total, 0..1
            "direction": "win" if coef > 0 else "loss",          # what a HIGHER value does
            # e.g. "more deaths -> more wins": most likely noise from too few games
            "unexpected": (coef > 0) != (FEATURES[column]["better"] == "high"),
            "mean_shap": float(strength[i]),
        })
    return sorted(result, key=lambda f: f["importance"], reverse=True)


def simulator(model, frame: pd.DataFrame) -> dict:
    """Estimated win rate for each (deaths before 15 min, CS at 15 min) pair, every other
    variable at my average. Precomputed so the sliders answer instantly."""
    means = frame[COLUMNS].mean()
    cs_values = frame["cs_at_15"].dropna()
    cs_min = int(max(0, (cs_values.min() // SIM_CS_STEP) * SIM_CS_STEP - 10))
    cs_max = int(-(-cs_values.max() // SIM_CS_STEP) * SIM_CS_STEP + 20)
    deaths = list(range(SIM_DEATHS_MAX + 1))
    cs = list(range(cs_min, cs_max + 1, SIM_CS_STEP))
    grid = pd.DataFrame([{**means.to_dict(), "deaths_pre15": d, "cs_at_15": c} for d in deaths for c in cs])
    proba = model.predict_proba(grid[COLUMNS])[:, 1]
    return {
        "deaths": deaths,
        "cs": cs,
        "win_rate": [[round(float(p), 4) for p in proba[i * len(cs):(i + 1) * len(cs)]] for i in range(len(deaths))],
        "my_mean": {"deaths_pre15": float(means["deaths_pre15"]), "cs_at_15": float(means["cs_at_15"])},
    }


# --- loss types ----------------------------------------------------------------------


def loss_types(frame: pd.DataFrame) -> list[dict]:
    """KMeans groups my losses into 3 types of games that look alike. Each type is named after
    the stat where it is furthest behind my average over all games."""
    losses = frame[frame["win"] == 0]
    if len(losses) < N_CLUSTERS * 2:
        return []
    imputer = SimpleImputer(strategy="median").fit(frame[COLUMNS])
    all_games = pd.DataFrame(imputer.transform(frame[COLUMNS]), columns=COLUMNS)
    lost = pd.DataFrame(imputer.transform(losses[COLUMNS]), columns=COLUMNS)
    mean, std = all_games.mean(), all_games.std(ddof=0).replace(0, 1)
    scaled = StandardScaler().fit_transform(lost)
    labels = KMeans(n_clusters=N_CLUSTERS, n_init=10, random_state=0).fit_predict(scaled)

    types, used = [], set()
    for k in range(N_CLUSTERS):
        group = lost[labels == k]
        z = (group.mean() - mean) / std
        # "behind" is positive when the group does worse than my average on that stat
        behind = {c: (-z[c] if FEATURES[c]["better"] == "high" else z[c]) for c in COLUMNS}
        ranked = sorted(behind, key=behind.get, reverse=True)
        key = next((c for c in ranked if LOSS_TYPES[c][0] not in used), ranked[0])
        name, advice = LOSS_TYPES[key] if behind[ranked[0]] >= BEHIND_MIN else LATE_LOSS
        used.add(name)
        types.append({
            "name": name,
            "advice": advice,
            "count": int(len(group)),
            "share": len(group) / len(lost),
            # Lets the weekly report tell each recent loss's type without refitting KMeans.
            "match_ids": [str(m) for m in losses["match_id"].to_numpy()[labels == k]],
            "profile": [
                {"feature": c, "label": FEATURES[c]["label"], "value": float(group[c].mean()),
                 "my_mean": float(mean[c]), "behind": float(behind[c])}
                for c in ranked[:3]
            ],
        })
    return sorted(types, key=lambda t: t["count"], reverse=True)


# --- training ------------------------------------------------------------------------


class NotEnoughGames(Exception):
    pass


def _enough(frame: pd.DataFrame) -> bool:
    wins = int(frame["win"].sum()) if len(frame) else 0
    return len(frame) >= MIN_GAMES and 0 < wins < len(frame)


def _fit_logistic(frame: pd.DataFrame):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return _logistic().fit(frame[COLUMNS], frame["win"])


def train_reference(conn: sqlite3.Connection, role: str = REFERENCE_ROLE) -> dict | None:
    """Same model, same validation and same factors, on the Platinum players' games of `role`.
    None when there are too few of them (step 5 not run)."""
    frame = load_reference_games(conn, role)
    if not _enough(frame):
        return None
    model = _fit_logistic(frame)
    return {
        "role": role,
        "n_games": len(frame),
        "n_wins": int(frame["win"].sum()),
        "n_players": int(frame["puuid"].nunique()),
        "period": {"first": int(frame["game_start"].iloc[0]), "last": int(frame["game_start"].iloc[-1])},
        "small_sample": len(frame) < WARN_GAMES,
        "validation": cross_validate(frame),
        "factors": factors(model, frame),
    }


def train(conn: sqlite3.Connection) -> dict:
    frame = load_games(conn)
    n, wins = len(frame), int(frame["win"].sum()) if len(frame) else 0
    if not _enough(frame):
        raise NotEnoughGames(
            f"{n} partie(s) avec les stats à 15 min : il en faut au moins {MIN_GAMES}, avec des victoires "
            "et des défaites. Lance python -m riftlab.features si la table features date d'avant l'étape 6."
        )
    cv = cross_validate(frame)
    model = _fit_logistic(frame)
    first, last = frame["game_start"].iloc[0], frame["game_start"].iloc[-1]
    return {
        "trained_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "model": "Régression logistique",
        "n_games": n,
        "n_wins": wins,
        "roles": frame["role"].fillna("?").value_counts().to_dict(),
        "queues": {str(q): int(c) for q, c in frame["queue_id"].value_counts().sort_index().items()},
        "period": {"first": int(first), "last": int(last)},
        "small_sample": n < WARN_GAMES,
        "validation": cv,
        "factors": factors(model, frame),
        "simulator": simulator(model, frame),
        "loss_types": loss_types(frame),
        "platinum": train_reference(conn),
        "live_model": live.train(conn, db.my_puuid(conn)),
    }


def save_run(conn: sqlite3.Connection, result: dict) -> None:
    with conn:
        conn.execute("INSERT INTO ml_runs (trained_at, n_games, result) VALUES (?, ?, ?)",
                     (result["trained_at"], result["n_games"], json.dumps(result, ensure_ascii=False)))


def last_run(conn: sqlite3.Connection) -> dict | None:
    row = conn.execute("SELECT result FROM ml_runs ORDER BY id DESC LIMIT 1").fetchone()
    return json.loads(row[0]) if row else None


def train_and_save(conn: sqlite3.Connection) -> dict:
    result = train(conn)
    save_run(conn, result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m riftlab.ml", description="Réentraîne le modèle de victoire.")
    parser.parse_args(argv)
    conn = db.connect()
    try:
        result = train_and_save(conn)
    except NotEnoughGames as exc:
        print(exc, file=sys.stderr)
        return 1
    finally:
        conn.close()
    cv = result["validation"]
    flex = result["queues"].get("440", 0)
    print(f"{result['n_games']} parties ({result['n_wins']} victoires, dont {flex} en flex), "
          f"{cv['tested']} testées dans l'ordre des dates.")
    print(f"Précision : {cv['accuracy']:.0%} (LightGBM {cv['lightgbm_accuracy']:.0%}, "
          f"modèle naïf {cv['baseline_accuracy']:.0%}).")
    for f in result["factors"][:5]:
        print(f"  {f['label']:34} {f['importance']:5.0%}  plus élevé = {'victoire' if f['direction'] == 'win' else 'défaite'}")
    plat = result["platinum"]
    if plat:
        pcv = plat["validation"]
        print(f"Modèle ADC Platine : {plat['n_games']} parties de {plat['n_players']} joueurs, précision "
              f"{pcv['accuracy']:.0%} (modèle naïf {pcv['baseline_accuracy']:.0%}).")
        for f in plat["factors"][:5]:
            print(f"  {f['label']:34} {f['importance']:5.0%}  plus élevé = {'victoire' if f['direction'] == 'win' else 'défaite'}")
    for t in result["loss_types"]:
        print(f"  Défaites « {t['name']} » : {t['count']} ({t['share']:.0%})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
