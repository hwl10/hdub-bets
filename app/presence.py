"""Auto-stop: shut the server down once no browser tab has the dashboard open.

Each open page pings every PING_SECONDS and says "bye" when it closes. A background
watchdog stops the server when:
- every tab has said bye (or gone quiet for STALE_SECONDS) and GRACE_SECONDS have
  passed with none back. The grace covers clicking from one page to the next.
- no page ever opened within STARTUP_SECONDS (e.g. the browser never launched).

It never stops while a data refresh is still writing. Only on when HDUB_AUTO_STOP=true,
which "HDub Bets.app" sets. run.sh, the .command launcher and tests leave it off.
"""
import os
import signal
import threading
import time
from typing import Callable

PING_SECONDS = 20      # the page's ping interval (static/js/shared/presence.js)
STALE_SECONDS = 120    # Safari slows timers in background tabs, so allow plenty
GRACE_SECONDS = 15
STARTUP_SECONDS = 300
CHECK_SECONDS = 5


class Presence:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._tabs: dict[str, float] = {}
        self._lock = threading.Lock()
        self.started_at = clock()
        self.last_activity = self.started_at
        self.ever_seen = False

    def ping(self, tab: str) -> None:
        with self._lock:
            now = self._clock()
            self._tabs[tab] = now
            self.last_activity = now
            self.ever_seen = True

    def bye(self, tab: str) -> None:
        with self._lock:
            if self._tabs.pop(tab, None) is not None:
                self.last_activity = self._clock()

    def open_tabs(self) -> int:
        with self._lock:
            now = self._clock()
            self._tabs = {t: s for t, s in self._tabs.items() if now - s <= STALE_SECONDS}
            return len(self._tabs)

    def should_stop(self) -> bool:
        if self.open_tabs():
            return False
        now = self._clock()
        if not self.ever_seen:
            return now - self.started_at > STARTUP_SECONDS
        return now - self.last_activity > GRACE_SECONDS


presence = Presence()


def start_watchdog(is_busy: Callable[[], bool]) -> None:
    """Background thread: sends ourselves SIGTERM (uvicorn's normal clean shutdown)."""
    def loop():
        while True:
            time.sleep(CHECK_SECONDS)
            if presence.should_stop() and not is_busy():
                os.kill(os.getpid(), signal.SIGTERM)
                return
    threading.Thread(target=loop, daemon=True, name="auto-stop").start()
