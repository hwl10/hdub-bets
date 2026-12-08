"""NBA shot charts: zone mapping, when we re-fetch, and the endpoint."""
import pandas as pd
from fastapi.testclient import TestClient

from app.analysis.shots import zone_key
from app.db.database import get_db
from app.leagues.base import SourceError
from app.leagues.nba import shots as nba_shots


def test_zone_key():
    assert zone_key("Restricted Area", "Center(C)") == "ra"
    assert zone_key("In The Paint (Non-RA)", "Left Side(L)") == "paint"
    assert zone_key("Mid-Range", "Left Side Center(LC)") == "mid_l"
    assert zone_key("Mid-Range", "Right Side(R)") == "mid_r"
    assert zone_key("Left Corner 3", "Left Side(L)") == "c3_l"
    assert zone_key("Above the Break 3", "Center(C)") == "ab3_c"
    assert zone_key("Above the Break 3", "Back Court(BC)") is None
    assert zone_key("Backcourt", "Back Court(BC)") is None


class FakeClient:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def shot_chart(self, player_id, season, season_type):
        self.calls.append((season, season_type))
        if self.fail:
            raise SourceError("the NBA stats site timed out")
        shots = pd.DataFrame([
            {"GAME_ID": "0022600001", "GAME_EVENT_ID": 7, "GAME_DATE": "20261101", "LOC_X": -230, "LOC_Y": 20,
             "SHOT_MADE_FLAG": 1, "SHOT_ZONE_BASIC": "Left Corner 3", "SHOT_ZONE_AREA": "Left Side(L)",
             "SHOT_DISTANCE": 23, "SHOT_TYPE": "3PT Field Goal"},
            {"GAME_ID": "0022600001", "GAME_EVENT_ID": 9, "GAME_DATE": "20261101", "LOC_X": 2, "LOC_Y": 5,
             "SHOT_MADE_FLAG": 0, "SHOT_ZONE_BASIC": "Restricted Area", "SHOT_ZONE_AREA": "Center(C)",
             "SHOT_DISTANCE": 1, "SHOT_TYPE": "2PT Field Goal"}])
        avgs = pd.DataFrame([
            {"SHOT_ZONE_BASIC": "Restricted Area", "SHOT_ZONE_AREA": "Center(C)", "FGA": 100, "FGM": 66},
            {"SHOT_ZONE_BASIC": "Left Corner 3", "SHOT_ZONE_AREA": "Left Side(L)", "FGA": 50, "FGM": 19}])
        return shots, avgs


def _seed(game_date="2026-11-01"):
    with get_db() as c:
        c.execute("INSERT INTO nba_games (game_id, season, season_type, game_date, home_team, away_team, status) "
                  "VALUES ('0022600001', '2026-27', 'regular', ?, 'OKC', 'BKN', 'final')", (game_date,))
        c.execute("INSERT INTO nba_player_games (game_id, player_id, team, opponent, is_home, minutes, pts) "
                  "VALUES ('0022600001', 5, 'OKC', 'BKN', 1, 34, 30)")


def test_fetch_once_then_only_when_he_has_played_since():
    _seed()
    client = FakeClient()
    nba_shots.ensure(5, ["2025-26", "2026-27"], "2026-27", client)
    assert client.calls == [("2026-27", "Regular Season")]          # didn't play last season: skipped
    shots, league = nba_shots.load(5, ["2025-26", "2026-27"])
    assert {(s["z"], s["m"], s["t"]) for s in shots} == {("c3_l", 1, 1), ("ra", 0, 0)}
    assert league == {"ra": 66.0, "c3_l": 38.0}

    nba_shots.ensure(5, ["2025-26", "2026-27"], "2026-27", client)
    assert len(client.calls) == 1                                     # nothing new: no call

    with get_db() as c:                                               # a newer game, fetched long ago
        c.execute("INSERT INTO nba_games (game_id, season, season_type, game_date, home_team, away_team, status) "
                  "VALUES ('0022600002', '2026-27', 'regular', '2026-11-03', 'OKC', 'NYK', 'final')")
        c.execute("INSERT INTO nba_player_games (game_id, player_id, team, opponent, is_home, minutes, pts) "
                  "VALUES ('0022600002', 5, 'OKC', 'NYK', 1, 34, 30)")
        c.execute("UPDATE nba_shot_fetches SET fetched_at = '2026-11-02T00:00:00+00:00'")
    nba_shots.ensure(5, ["2025-26", "2026-27"], "2026-27", client)
    assert len(client.calls) == 2


def test_failure_keeps_saved_shots_and_says_so():
    _seed()
    nba_shots.ensure(5, ["2026-27"], "2026-27", FakeClient())
    with get_db() as c:
        c.execute("UPDATE nba_shot_fetches SET through_date = '2026-10-01', fetched_at = '2026-10-01T00:00:00+00:00'")
    notes = nba_shots.ensure(5, ["2026-27"], "2026-27", FakeClient(fail=True))
    assert notes and "timed out" in notes[0]
    assert len(nba_shots.load(5, ["2026-27"])[0]) == 2


def test_shots_endpoint(monkeypatch):
    from app.main import app
    _seed()
    monkeypatch.setattr(nba_shots, "NBAStatsClient", lambda **kw: FakeClient())
    d = TestClient(app).get("/api/nba/games/0022600001/players/5/shots").json()
    assert len(d["shots"]) == 2 and d["shots"][0]["g"] == "0022600001" and d["league"]["ra"] == 66.0
