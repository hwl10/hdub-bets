"""Smoke test: the app starts and the NBA section loads."""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    assert client.get("/health").json()["app"] == "hdub-bets"


def test_pages_load():
    assert "NBA games" in client.get("/nba").text and client.get("/nba/data").status_code == 200
    assert client.get("/", follow_redirects=False).headers["location"] == "/nba"
