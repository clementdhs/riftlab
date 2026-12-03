"""Background import started from the UI ("Actualiser mes parties")."""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import UTC, datetime

from riftlab import db
from riftlab.config import ConfigError, load_settings
from riftlab.features import rebuild_features
from riftlab.ingest import RAW_DIR, ingest
from riftlab.riot_client import RiotApiError, RiotAuthError, RiotClient
from riftlab.settings_store import HISTORY, QUEUES, SEASON_MAX_MATCHES, SEASON_START, load_prefs


class SyncJob:
    """One import at a time; its state is polled by the UI."""

    def __init__(
        self, client_factory: Callable[..., RiotClient] = RiotClient, db_path=db.DB_PATH, raw_dir=RAW_DIR
    ):
        self._client_factory = client_factory
        self._db_path = db_path
        self._raw_dir = raw_dir
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self.state = self._initial_state()

    @staticmethod
    def _initial_state() -> dict:
        return {"status": "idle", "queue": None, "done": 0, "total": 0, "new": 0,
                "message": None, "started_at": None, "finished_at": None}

    @property
    def running(self) -> bool:
        return self.state["status"] == "running"

    def start(self) -> bool:
        with self._lock:
            if self.running:
                return False
            self.state = {**self._initial_state(), "status": "running",
                          "started_at": datetime.now(UTC).isoformat(timespec="seconds")}
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()
            return True

    def join(self, timeout: float | None = None) -> None:
        if self._thread:
            self._thread.join(timeout)

    def _progress(self, done: int, total: int) -> None:
        self.state.update(done=done, total=total)

    def _run(self) -> None:
        conn = db.connect(self._db_path)
        try:
            settings = load_settings()
            prefs = load_prefs()
            count = HISTORY.get(prefs["history"]) or SEASON_MAX_MATCHES
            start_time = int(SEASON_START.timestamp()) if prefs["history"] == "season" else None
            with self._client_factory(settings.api_key, settings.platform, settings.region) as client:
                account = client.get_account_by_riot_id(settings.game_name, settings.tag_line)
                puuid = account["puuid"]
                solo = next(
                    (e for e in client.get_league_entries(puuid) if e.get("queueType") == "RANKED_SOLO_5x5"), {}
                )
                db.upsert_player(conn, puuid, settings.riot_id, tier=solo.get("tier"),
                                 division=solo.get("rank"), lp=solo.get("leaguePoints"), is_me=True)
                for queue in prefs["queues"]:
                    self.state.update(queue=QUEUES.get(queue, str(queue)), done=0, total=0)
                    summary = ingest(client, conn, puuid, count=count, queue=queue, start_time=start_time,
                                     raw_dir=self._raw_dir, log=lambda m: None, on_progress=self._progress)
                    self.state["new"] += summary.new
            rebuild_features(conn, puuid)
            new = self.state["new"]
            self.state.update(status="done", message=f"{new} nouvelle(s) partie(s) importée(s).{_retrain(conn)}")
        except (ConfigError, RiotAuthError, RiotApiError) as exc:
            self.state.update(status="error", message=str(exc))
        except Exception as exc:  # keep the server alive and tell the user
            self.state.update(status="error", message=f"Erreur inattendue : {type(exc).__name__}.")
        finally:
            self.state["finished_at"] = datetime.now(UTC).isoformat(timespec="seconds")
            conn.close()


def _retrain(conn) -> str:
    """Retrain the win model after each import (brief); a failure must not fail the import."""
    from riftlab import ml

    try:
        ml.train_and_save(conn)
    except ml.NotEnoughGames:
        return ""
    return " Modèle de victoire réentraîné."
