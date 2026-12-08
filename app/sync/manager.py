"""Runs each league's data refresh in a background thread.

- One refresh per league at a time (clicking Refresh twice does nothing extra).
- The web pages ask `status(league)` to show progress and messages.
"""
import threading
from datetime import datetime, timedelta, timezone
from typing import Callable

from app.db.database import sync_entries, utcnow
from app.leagues.base import DatasetResult, Progress

Runner = Callable[[Progress], list[DatasetResult]]


class SyncManager:
    def __init__(self):
        self._runners: dict[str, Callable[[], Runner]] = {}
        self._threads: dict[str, threading.Thread] = {}
        self._state: dict[str, dict] = {}
        self._lock = threading.Lock()

    def register(self, league: str, make_runner: Callable[[], Runner]) -> None:
        """make_runner builds a fresh sync object each run (so dates stay current)."""
        self._runners[league] = make_runner
        self._state[league] = {"running": False, "step": "", "started_at": None,
                               "finished_at": None, "crash": None}

    def is_running(self, league: str) -> bool:
        t = self._threads.get(league)
        return bool(t and t.is_alive())

    def start(self, league: str) -> bool:
        """Kick off a refresh. Returns False if one is already running."""
        with self._lock:
            if self.is_running(league):
                return False
            st = self._state[league]
            st.update(running=True, step="Starting…", started_at=utcnow(), crash=None)
            t = threading.Thread(target=self._run, args=(league,), daemon=True,
                                 name=f"sync-{league}")
            self._threads[league] = t
            t.start()
            return True

    def _run(self, league: str) -> None:
        st = self._state[league]
        try:
            runner = self._runners[league]()
            runner(lambda msg: st.update(step=msg))
        except Exception as e:   # last-resort safety net: never crash the app
            st["crash"] = f"{type(e).__name__}: {e}"[:200]
        finally:
            st.update(running=False, step="", finished_at=utcnow())

    def needs_startup_sync(self, league: str, min_age_minutes: int = 15) -> bool:
        """Skip the on-open refresh if we refreshed very recently (e.g. quick relaunch)."""
        times = [e["last_success_at"] for e in sync_entries(league) if e["last_success_at"]]
        if not times:
            return True
        latest = datetime.fromisoformat(max(times))
        return datetime.now(timezone.utc) - latest > timedelta(minutes=min_age_minutes)

    def status(self, league: str) -> dict:
        st = dict(self._state[league])
        st["running"] = self.is_running(league)
        return st


manager = SyncManager()
