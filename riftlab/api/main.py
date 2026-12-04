"""FastAPI app: JSON API under /api, and the built Vue app (web/dist) if present."""

from __future__ import annotations

import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from riftlab import db, settings_store
from riftlab.api import counterpick, duo, queries, rank, skills, wards
from riftlab.api import builds as item_builds
from riftlab.api.sync import SyncJob
from riftlab.config import ConfigError, load_settings
from riftlab.import_lock import ImportBusy
from riftlab.riot_client import RiotApiError, RiotAuthError, RiotClient, RiotNotFoundError
from riftlab.webbuild import WEB_DIST

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    try:  # opening the app imports new games, within the guards of SyncJob
        app.state.sync.auto_start()
    except Exception:  # a broken settings file must not keep the app from starting
        pass
    yield


app = FastAPI(title="RiftLab", docs_url="/api/docs", openapi_url="/api/openapi.json", lifespan=lifespan)
app.add_middleware(  # Vite dev server
    CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"], allow_headers=["*"],
)
app.state.sync = SyncJob()


def get_conn() -> Iterator[sqlite3.Connection]:
    conn = db.connect(check_same_thread=False)
    try:
        yield conn
    finally:
        conn.close()


def _require_me(conn: sqlite3.Connection) -> dict:
    me = queries.me(conn)
    if me is None:
        raise HTTPException(404, "Aucune partie importée : lance une synchronisation depuis la page Clé API.")
    return me


@app.get("/api/ml")
def get_ml(conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    from riftlab import ml

    _require_me(conn)
    return {"run": ml.last_run(conn), "min_games": ml.MIN_GAMES, "warn_games": ml.WARN_GAMES}


@app.post("/api/ml/train")
def post_ml_train(conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    from riftlab import ml

    _require_me(conn)
    try:
        return {"run": ml.train_and_save(conn), "min_games": ml.MIN_GAMES, "warn_games": ml.WARN_GAMES}
    except ml.NotEnoughGames as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/api/me")
def get_me(conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    return _require_me(conn)


@app.get("/api/dashboard")
def get_dashboard(
    period: Literal["20", "50", "season"] = "20",
    role: str | None = None,
    queue: int | None = None,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict:
    me = _require_me(conn)
    return queries.dashboard(conn, me["puuid"], period, role or None, queue)


@app.get("/api/matches")
def get_matches(
    champion: str | None = None,
    result: Literal["win", "loss"] | None = None,
    queue: int | None = None,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict:
    me = _require_me(conn)
    return queries.history(conn, me["puuid"], champion or None, result, queue)


@app.get("/api/champions")
def get_champions(
    role: str | None = None, queue: int | None = None, conn: sqlite3.Connection = Depends(get_conn),
) -> dict:
    me = _require_me(conn)
    return queries.champions(conn, me["puuid"], role or None, queue)


@app.get("/api/champions/benchmark")
def get_champion_benchmark(role: str | None = None, conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    me = _require_me(conn)
    return queries.champion_benchmark(conn, me["puuid"], role or queries._main_role(conn))


@app.get("/api/counterpick")
def get_counterpick(
    opponent: str | None = None, role: str | None = None, conn: sqlite3.Connection = Depends(get_conn),
) -> dict:
    me = _require_me(conn)
    return counterpick.counterpick(conn, me["puuid"], opponent or None, role or None)


@app.get("/api/skill-order")
def get_skill_order(role: str | None = None, conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    me = _require_me(conn)
    return skills.skill_orders(conn, me["puuid"], role or None)


@app.get("/api/duos")
def get_duos(queue: int | None = None, conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    me = _require_me(conn)
    return duo.duos(conn, me["puuid"], queue)


@app.get("/api/wards")
def get_wards(
    period: Literal["20", "50", "season"] = "20",
    role: str | None = None,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict:
    me = _require_me(conn)
    return wards.ward_benchmark(conn, me["puuid"], period, role or None)


@app.get("/api/matches/{match_id}")
def get_match(match_id: str, conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    me = _require_me(conn)
    from riftlab import live, ml, summary

    detail = queries.match_detail(conn, me["puuid"], match_id)
    if detail is None:
        raise HTTPException(404, "Partie introuvable.")
    run = ml.last_run(conn)
    model = run.get("live_model") if run else None
    costs = live.death_costs(conn, model, me["puuid"], match_id) if model else []
    return {**detail, "summary": summary.summarize(detail, costs)}


@app.get("/api/matches/{match_id}/win-curve")
def get_win_curve(match_id: str, conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    """My team's win probability minute by minute; empty until the model has been trained."""
    from riftlab import live, ml

    me = _require_me(conn)
    team = conn.execute("SELECT team_id FROM participants WHERE match_id = ? AND puuid = ?",
                        (match_id, me["puuid"])).fetchone()
    if team is None:
        raise HTTPException(404, "Partie introuvable.")
    run = ml.last_run(conn)
    model = run.get("live_model") if run else None
    if not model:
        return {"curve": [], "model": None}
    info = {k: model[k] for k in ("train_games", "test_games", "test", "my_games")}
    return {"curve": live.win_curve(conn, model, match_id, team[0]), "model": info}


@app.get("/api/matches/{match_id}/purchases")
def get_match_purchases(match_id: str, conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    me = _require_me(conn)
    found = item_builds.match_purchases(conn, match_id, me["puuid"])
    if found is None:
        raise HTTPException(404, "Partie introuvable.")
    return found


@app.get("/api/builds")
def get_builds(
    role: str | None = None, champion: str | None = None, conn: sqlite3.Connection = Depends(get_conn),
) -> dict:
    me = _require_me(conn)
    return item_builds.builds(conn, me["puuid"], role or None, champion or None)


@app.get("/api/deaths/costly")
def get_costly_deaths(
    role: str | None = None, limit: int = 10, conn: sqlite3.Connection = Depends(get_conn)
) -> dict:
    """My deaths that cost my team the most win probability; empty until the model has been trained."""
    from riftlab import live, ml

    me = _require_me(conn)
    run = ml.last_run(conn)
    model = run.get("live_model") if run else None
    if not model:
        return {"deaths": [], "counted": 0, "avg_cost": None, "model": False}
    costs = live.death_costs(conn, model, me["puuid"])
    return {**queries.costly_deaths(costs, role or None, max(1, min(limit, 50))), "model": True}


@app.get("/api/week")
def get_week(conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    """This week against last week (issue #5)."""
    from riftlab import ml
    from riftlab.api import weekly

    me = _require_me(conn)
    return weekly.weekly(conn, me["puuid"], ml.last_run(conn))


@app.get("/api/rank")
def get_rank(conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    """My rank and LP after each sync, per ranked queue (issue #17)."""
    puuid = db.my_puuid(conn)
    return rank.rank_history(conn, puuid) if puuid else {"queues": []}


# --- goals (issue #4) ----------------------------------------------------------------


class GoalIn(BaseModel):
    stat: str
    direction: Literal["at_least", "at_most"]
    target: float
    role: str | None = None  # None = all roles (then the dashboard's role filter applies)


@app.get("/api/goals")
def get_goals(
    role: str | None = None, queue: int | None = None, conn: sqlite3.Connection = Depends(get_conn),
) -> dict:
    from riftlab.api import goals

    me = _require_me(conn)
    return goals.goals_view(conn, me["puuid"], role or None, queue)


@app.post("/api/goals", status_code=201)
def post_goal(payload: GoalIn, conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    from riftlab.api import goals

    try:
        return {"id": goals.create_goal(conn, payload.stat, payload.direction, payload.target, payload.role)}
    except goals.GoalError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.put("/api/goals/{goal_id}")
def put_goal(goal_id: int, payload: GoalIn, conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    from riftlab.api import goals

    try:
        found = goals.update_goal(conn, goal_id, payload.stat, payload.direction, payload.target, payload.role)
    except goals.GoalError as exc:
        raise HTTPException(422, str(exc)) from exc
    if not found:
        raise HTTPException(404, "Objectif introuvable.")
    return {"id": goal_id}


@app.delete("/api/goals/{goal_id}")
def delete_goal(goal_id: int, conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    from riftlab.api import goals

    if not goals.delete_goal(conn, goal_id):
        raise HTTPException(404, "Objectif introuvable.")
    return {"id": goal_id}


# --- settings -----------------------------------------------------------------------


class SettingsIn(BaseModel):
    riot_id: str
    platform: str
    key_type: Literal["dev", "personal"] = "dev"
    queues: list[int]
    history: Literal["100", "200", "season"]
    auto_sync: bool = True
    api_key: str | None = None  # only sent when the user types a new key


@app.get("/api/settings")
def get_settings() -> dict:
    return settings_store.public_settings()


@app.put("/api/settings")
def put_settings(payload: SettingsIn) -> dict:
    try:
        settings_store.save_settings(**payload.model_dump())
    except ConfigError as exc:
        raise HTTPException(422, str(exc)) from exc
    return settings_store.public_settings()


@app.post("/api/settings/test")
def test_connection() -> dict:
    try:
        settings = load_settings()
        with RiotClient(settings.api_key, settings.platform, settings.region) as client:
            account = client.get_account_by_riot_id(settings.game_name, settings.tag_line)
            entries = client.get_league_entries(account["puuid"])
    except ConfigError as exc:
        return {"ok": False, "message": str(exc)}
    except RiotAuthError as exc:
        return {"ok": False, "message": str(exc)}
    except RiotNotFoundError:
        return {"ok": False, "message": "Riot ID introuvable sur ce serveur."}
    except RiotApiError as exc:
        return {"ok": False, "message": str(exc)}
    solo = next((e for e in entries if e.get("queueType") == "RANKED_SOLO_5x5"), None)
    rank = f"{solo['tier'].capitalize()} {solo['rank']} · {solo['leaguePoints']} LP" if solo else "non classé"
    return {"ok": True, "message": f"Connexion réussie : {account['gameName']}#{account['tagLine']}, {rank}."}


# --- sync ---------------------------------------------------------------------------


@app.post("/api/sync", status_code=202)
def start_sync() -> dict:
    try:
        started = app.state.sync.start()
    except ImportBusy as exc:
        raise HTTPException(409, str(exc)) from exc
    if not started:
        raise HTTPException(409, "Une synchronisation est déjà en cours.")
    return app.state.sync.state


@app.get("/api/sync/status")
def sync_status() -> dict:
    return app.state.sync.state


# --- built front-end ----------------------------------------------------------------

if WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        file = (WEB_DIST / path).resolve()
        if path and file.is_file() and WEB_DIST.resolve() in file.parents:
            return FileResponse(file)
        return FileResponse(WEB_DIST / "index.html")
