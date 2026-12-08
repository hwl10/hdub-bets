"""Auto-stop: the server stops once every dashboard tab has closed."""
from fastapi.testclient import TestClient

from app import presence as pr


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_stops_after_last_tab_says_bye():
    c = Clock()
    p = pr.Presence(clock=c)
    p.ping("a"); p.ping("b")
    p.bye("a")
    c.t += 60
    assert not p.should_stop()                     # tab b still open
    p.bye("b")
    c.t += pr.GRACE_SECONDS - 1
    assert not p.should_stop()                     # grace: maybe clicking to the next page
    c.t += 2
    assert p.should_stop()


def test_next_page_within_grace_keeps_running():
    c = Clock()
    p = pr.Presence(clock=c)
    p.ping("page1"); p.bye("page1")
    c.t += 3
    p.ping("page2")
    c.t += pr.GRACE_SECONDS + 5
    assert not p.should_stop()


def test_quiet_tab_counts_as_closed():
    c = Clock()
    p = pr.Presence(clock=c)
    p.ping("a")                                     # e.g. Safari quit without a goodbye
    c.t += pr.STALE_SECONDS - 1
    assert not p.should_stop()
    c.t += 2
    assert p.should_stop()


def test_never_opened_waits_for_startup_window():
    c = Clock()
    p = pr.Presence(clock=c)
    c.t += pr.STARTUP_SECONDS - 1
    assert not p.should_stop()
    c.t += 2
    assert p.should_stop()


def test_endpoints(monkeypatch):
    from app.main import app
    fresh = pr.Presence()
    monkeypatch.setattr("app.main.presence", fresh)
    client = TestClient(app)
    assert client.post("/api/presence/ping?tab=x1").json() == {"ok": True}
    assert fresh.open_tabs() == 1
    client.post("/api/presence/bye?tab=x1")
    assert fresh.open_tabs() == 0
    assert client.post("/api/presence/ping").status_code == 422   # tab id required
