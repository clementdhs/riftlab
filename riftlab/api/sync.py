"""Background import, started from the UI ("Actualiser mes parties") or when the app opens."""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from riftlab import backup, db, import_lock, settings_store
from riftlab.config import ConfigError, load_settings
from riftlab.features import rebuild_features
from riftlab.ingest import RAW_DIR, ingest
from riftlab.riot_client import RiotApiError, RiotAuthError, RiotClient
from riftlab.settings_store import HISTORY, QUEUES, SEASON_MAX_MATCHES, SEASON_START, load_prefs

# The automatic sync is skipped if the last successful one is more recent than this.
AUTO_SYNC_MIN_INTERVAL = timedelta(minutes=30)

KEY_SKIP_MESSAGES = {
    "missing": "Synchro automatique non lancée : aucune clé API. Ajoute-la dans l'écran Clé API.",
    "expired": "Synchro automatique non lancée : la clé API a expiré. Colle une nouvelle clé dans l'écran Clé API.",
}


class SyncJob:
    """One import at a time; its state is polled by the UI."""

    def __init__(
        self,
        client_factory: Callable[..., RiotClient] = RiotClient,
        db_path=db.DB_PATH,
        raw_dir=RAW_DIR,
        prefs_path: Path | None = None,
        env_path: Path | None = None,
    ):
        self._client_factory = client_factory
        self._db_path = db_path
        self._raw_dir = raw_dir
        self._prefs_path = prefs_path
        self._env_path = env_path
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self.state = self._initial_state()

    @staticmethod
    def _initial_state() -> dict:
        return {"status": "idle", "auto": False, "queue": None, "done": 0, "total": 0, "new": 0,
                "message": None, "started_at": None, "finished_at": None}

    @property
    def running(self) -> bool:
        return self.state["status"] == "running"

    def start(self, auto: bool = False) -> bool:
        """Start an import; False if this job already runs, ImportBusy if another process imports."""
        with self._lock:
            if self.running:
                return False
            if (info := import_lock.holder()) is not None:
                raise import_lock.ImportBusy(import_lock.busy_message(info))
            self.state = {**self._initial_state(), "status": "running", "auto": auto,
                          "started_at": datetime.now(UTC).isoformat(timespec="seconds")}
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()
            return True

    def auto_start(self, now: datetime | None = None) -> str | None:
        """Start the import when the app opens, unless a guard says no; return why it did not start.

        Disabled option and recent sync are silent; a missing or expired key and a running import
        are shown next to the sync button (status "skipped").
        """
        now = now or datetime.now(UTC)
        prefs = self._prefs()
        if not prefs["auto_sync"]:
            return "disabled"
        last = prefs["last_sync_at"]
        if last and now - datetime.fromisoformat(last) < AUTO_SYNC_MIN_INTERVAL:
            return "recent"
        status = settings_store.key_status(self._env_path or settings_store.ENV_FILE, now=now)
        if status != "ok":
            self._skip(KEY_SKIP_MESSAGES[status])
            return f"key_{status}"
        try:
            if not self.start(auto=True):
                return "running"
        except import_lock.ImportBusy as exc:
            self._skip(f"Synchro automatique non lancée. {exc}")
            return "busy"
        return None

    def join(self, timeout: float | None = None) -> None:
        if self._thread:
            self._thread.join(timeout)

    def _prefs(self) -> dict:
        return load_prefs(self._prefs_path or settings_store.PREFS_FILE)

    def _skip(self, message: str) -> None:
        now = datetime.now(UTC).isoformat(timespec="seconds")
        self.state = {**self._initial_state(), "status": "skipped", "auto": True, "message": message,
                      "started_at": now, "finished_at": now}

    def _progress(self, done: int, total: int) -> None:
        self.state.update(done=done, total=total)

    def _run(self) -> None:
        conn = db.connect(self._db_path)
        try:
            with import_lock.import_lock("synchro de l'appli"):
                backup.backup_database(self._db_path, "sync")  # no copy, no import
                settings = load_settings()
                prefs = self._prefs()
                count = HISTORY.get(prefs["history"]) or SEASON_MAX_MATCHES
                start_time = int(SEASON_START.timestamp()) if prefs["history"] == "season" else None
                with self._client_factory(settings.api_key, settings.platform, settings.region) as client:
                    account = client.get_account_by_riot_id(settings.game_name, settings.tag_line)
                    puuid = account["puuid"]
                    solo = next(
                        (e for e in client.get_league_entries(puuid) if e.get("queueType") == "RANKED_SOLO_5x5"),
                        {},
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
            retrained = _retrain(conn)
            settings_store.record_sync(self._prefs_path or settings_store.PREFS_FILE)
            self.state.update(status="done", message=f"{new} nouvelle(s) partie(s) importée(s).{retrained}")
        except backup.BackupError as exc:
            self.state.update(status="error", message=f"{exc} Synchro annulée : la base n'a pas été modifiée.")
        except (ConfigError, RiotAuthError, RiotApiError, import_lock.ImportBusy) as exc:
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
