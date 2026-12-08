import pytest

from app.config import settings
from app.db.database import init_db


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    """Every test gets its own empty database file and no automatic startup sync."""
    monkeypatch.setattr(settings, "db_path", tmp_path / "test.db")
    monkeypatch.setattr(settings, "sync_on_startup", False)
    init_db()
    yield


@pytest.fixture(autouse=True)
def no_underdog_network(monkeypatch):
    """Tests never reach Underdog's real feed; a test can swap in sample data."""
    from app.lines import underdog
    monkeypatch.setattr(underdog, "_feed", lambda: {})
