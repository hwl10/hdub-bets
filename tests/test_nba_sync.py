"""NBA sync tests, using a fake client with tiny made-up data (no internet needed)."""
from datetime import date

import pandas as pd
from fastapi.testclient import TestClient

from app.db.database import get_db, sync_entries
from app.leagues.base import SourceError
from app.leagues.nba import sync as nba_sync
from app.leagues.nba.sync import NBASync

TODAY = date(2026, 11, 30)   # → last season 2025-26, current 2026-27


def player_row(pid, name, team, tid, gid, gdate, matchup, mins, pts):
    return {"PLAYER_ID": pid, "PLAYER_NAME": name, "TEAM_ID": tid, "TEAM_ABBREVIATION": team,
            "GAME_ID": gid, "GAME_DATE": gdate, "MATCHUP": matchup, "MIN": mins, "PTS": pts,
            "REB": 5, "AST": 4, "FG3M": 2, "FG3A": 6, "STL": 1, "BLK": 0, "TOV": 2, "OREB": 1,
            "DREB": 4, "FGM": 8, "FGA": 16, "FTM": 3, "FTA": 4, "PF": 2, "PLUS_MINUS": 5}


def team_row(team, tid, gid, gdate, matchup, pts):
    return {"TEAM_ID": tid, "TEAM_ABBREVIATION": team, "GAME_ID": gid, "GAME_DATE": gdate,
            "MATCHUP": matchup, "PTS": pts}


class FakeClient:
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []

    def teams(self):
        return [{"id": 1, "abbreviation": "BOS", "full_name": "Boston Celtics", "city": "Boston", "nickname": "Celtics"},
                {"id": 2, "abbreviation": "NYK", "full_name": "New York Knicks", "city": "New York", "nickname": "Knicks"}]

    def game_log(self, season, season_type, mode, date_from=None):
        self.calls.append(("log", season, season_type, mode, date_from))
        if self.fail:
            raise SourceError("the NBA stats site timed out")
        if season_type != "Regular Season":
            return pd.DataFrame()
        gid = "0022500001" if season == "2025-26" else "0022600001"
        gdate = "2026-03-01" if season == "2025-26" else "2026-11-28"
        if mode == "T":
            return pd.DataFrame([team_row("BOS", 1, gid, gdate, "BOS vs. NYK", 110),
                                 team_row("NYK", 2, gid, gdate, "NYK @ BOS", 101)])
        return pd.DataFrame([player_row(10, "Jayson Tatum", "BOS", 1, gid, gdate, "BOS vs. NYK", 36, 30),
                             player_row(20, "Jalen Brunson", "NYK", 2, gid, gdate, "NYK @ BOS", "34:30", 25)])

    def player_index(self, season):
        self.calls.append(("index", season))
        if self.fail:
            raise SourceError("couldn't connect (are you offline?)")
        return pd.DataFrame([
            {"PERSON_ID": 10, "PLAYER_FIRST_NAME": "Jayson", "PLAYER_LAST_NAME": "Tatum", "TEAM_ID": 1,
             "TEAM_ABBREVIATION": "BOS", "POSITION": "F-G", "ROSTER_STATUS": 1},
            {"PERSON_ID": 20, "PLAYER_FIRST_NAME": "Jalen", "PLAYER_LAST_NAME": "Brunson", "TEAM_ID": 2,
             "TEAM_ABBREVIATION": "NYK", "POSITION": "G", "ROSTER_STATUS": 1},
        ])

    def team_ratings(self, season):
        if self.fail:
            raise SourceError("the NBA stats site timed out")
        return pd.DataFrame([{"TEAM_ID": 1, "DEF_RATING": 109.5, "PACE": 102.0}])

    def team_paint(self, season):
        return pd.DataFrame([{"TEAM_ID": 1, "OPP_PTS_PAINT": 48.5}])

    def depth_positions(self, team):
        self.calls.append(("positions", team))
        if self.fail:
            raise SourceError("ESPN unavailable")
        return {10: "SF"} if team == "BOS" else {20: "PG"}

    def espn_player_ids(self, teams):
        return {"e10": 10}

    def espn_events(self, game_date):
        self.calls.append(("events", game_date))
        if self.fail:
            raise SourceError("ESPN unavailable")
        return {frozenset(("BOS", "NYK")): "ev1"}

    def espn_lines(self, event_id):
        return {"e10": {"pts": {"line": 27.5}}, "e99": {"pts": {"line": 5.5}}}

    def usage(self, season, season_type):
        if self.fail:
            raise SourceError("the NBA stats site timed out")
        return pd.DataFrame([{"GAME_ID": "0022600001", "PLAYER_ID": 10, "USG_PCT": 0.269}])

    def tracking(self, measure, season, season_type, game_date):
        self.calls.append(("tracking", measure, game_date))
        if self.fail:
            raise SourceError("the NBA stats site timed out")
        col = {"Passing": {"POTENTIAL_AST": 16, "PASSES_MADE": 40}, "Possessions": {"TOUCHES": 70},
               "Rebounding": {"REB_CHANCES": 12}, "Hustle": {"DEFLECTIONS": 3, "CONTESTED_SHOTS_2PT": 4}}[measure]
        return pd.DataFrame([{"PLAYER_ID": 10, **col}])

    def schedule(self, season):
        self.calls.append(("schedule", season))
        if self.fail:
            raise SourceError("the NBA stats site timed out")
        return pd.DataFrame([
            {"gameId": "0022600050", "gameStatus": 1, "gameDateEst": "2026-12-02T00:00:00Z",
             "gameDateTimeUTC": "2026-12-03T00:30:00Z", "postponedStatus": "N",
             "homeTeam_teamId": 2, "awayTeam_teamId": 1, "homeTeam_teamTricode": "NYK",
             "awayTeam_teamTricode": "BOS", "homeTeam_score": 0, "awayTeam_score": 0},
            {"gameId": "0012600001", "gameStatus": 3, "gameDateEst": "2026-10-05T00:00:00Z",  # preseason: ignored
             "gameDateTimeUTC": "x", "postponedStatus": "N", "homeTeam_teamId": 1, "awayTeam_teamId": 2,
             "homeTeam_teamTricode": "BOS", "awayTeam_teamTricode": "NYK", "homeTeam_score": 1, "awayTeam_score": 2},
        ])


def q(sql, *args):
    with get_db() as conn:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]


def test_helpers():
    assert nba_sync.seasons_to_track(TODAY) == ("2025-26", "2026-27")
    assert nba_sync.seasons_to_track(date(2027, 5, 1)) == ("2025-26", "2026-27")
    assert nba_sync.parse_matchup("BOS @ NYK") == (False, "NYK")
    assert nba_sync.parse_matchup("BOS vs. NYK") == (True, "NYK")
    assert nba_sync.parse_minutes("34:30") == 34.5
    assert nba_sync.pos_group("F-C") == "F" and nba_sync.pos_group(None) is None
    assert nba_sync.normalize_name("Nikola Jokić") == "nikola jokic"


def test_full_sync_populates_tables():
    results = NBASync(client=FakeClient(), today=TODAY).run()
    assert all(r.ok for r in results)

    tatum = q("SELECT * FROM nba_players WHERE player_id=10")[0]
    assert tatum["position"] == "F-G" and tatum["pos_group"] == "F" and tatum["roster_status"] == "active"

    games = {g["game_id"]: g for g in q("SELECT * FROM nba_games")}
    assert games["0022600001"]["home_team"] == "BOS" and games["0022600001"]["home_score"] == 110
    assert games["0022600050"]["status"] == "scheduled"       # upcoming game from the schedule
    assert "0012600001" not in games                          # preseason skipped

    assert q("SELECT team, def_rating, pace, paint_allowed p FROM nba_team_ratings") == [{"team": "BOS", "def_rating": 109.5, "pace": 102.0, "p": 48.5}]
    assert {r["player_id"]: r["position"] for r in q("SELECT * FROM nba_positions")} == {10: "SF", 20: "PG"}
    assert q("SELECT player_id, prop, line FROM nba_past_lines") == [{"player_id": 10, "prop": "pts", "line": 27.5}]
    assert q("SELECT usg FROM nba_usage WHERE player_id=10")[0]["usg"] == 26.9
    brunson = q("SELECT * FROM nba_player_games WHERE player_id=20 AND game_id='0022600001'")[0]
    assert brunson["is_home"] == 0 and brunson["opponent"] == "BOS" and brunson["minutes"] == 34.5


def test_second_run_only_fetches_whats_new():
    NBASync(client=FakeClient(), today=TODAY).run()
    client = FakeClient()
    NBASync(client=client, today=TODAY).run()
    log_calls = [c for c in client.calls if c[0] == "log"]
    assert all(c[1] == "2026-27" for c in log_calls)           # finished season not refetched
    assert all(c[4] == "11/27/2026" for c in log_calls)        # resumes 1 day before latest game
    assert ("index", "2025-26") not in client.calls
    assert ("positions", "BOS") not in client.calls            # once a day
    assert not [c for c in client.calls if c[0] == "events"]   # past lines: each game once


def test_depth_chart_positions(monkeypatch):
    from app.leagues.nba import espn
    NBASync(client=FakeClient(), today=TODAY).run()
    man = lambda i, n: {"id": i, "displayName": n}
    chart = {"depthchart": [{"positions": {"pf": {"athletes": [man("1", "X"), man("9", "Jayson Tatum")]},
                                           "sf": {"athletes": [man("9", "Jayson Tatum")]}}}]}
    monkeypatch.setattr(espn.espn_common, "get_json", lambda *a, **k: chart)
    assert espn.depth_positions("BOS") == {10: "SF"}           # his highest spot; X isn't one of our players


def test_failure_keeps_cached_data_and_reports_it():
    NBASync(client=FakeClient(), today=TODAY).run()
    before = q("SELECT COUNT(*) AS n FROM nba_player_games")[0]["n"]

    results = NBASync(client=FakeClient(fail=True), today=TODAY).run()
    assert any(not r.ok for r in results)
    assert q("SELECT COUNT(*) AS n FROM nba_player_games")[0]["n"] == before   # nothing lost

    current = [e for e in sync_entries("nba") if e["dataset"] == "gamelogs" and e["season"] == "2026-27"][0]
    assert current["status"] == "error" and "timed out" in current["message"]
    assert current["last_success_at"] is not None                # still remembers the last good sync


def test_status_api_reports_source_down():
    from app.main import app
    NBASync(client=FakeClient(), today=TODAY).run()
    NBASync(client=FakeClient(fail=True), today=TODAY).run()
    s = TestClient(app).get("/api/nba/status").json()
    assert s["overall"] == "error"          # every live dataset failed
    assert s["last_success_at"] is not None   # but we still know when data was last good
    assert s["counts"]["player_games"] == 4
    assert any("timed out" in e for e in s["errors"])


def test_tracking_saved_per_night_and_not_refetched():
    from datetime import datetime, timezone
    from app.leagues.nba import tracking
    NBASync(client=FakeClient(), today=TODAY).run()
    t = q("SELECT * FROM nba_tracking")
    assert len(t) == 1 and t[0]["game_date"] == "2026-11-28"
    assert (t[0]["potential_ast"], t[0]["passes"], t[0]["reb_chances"], t[0]["deflections"]) == (16, 40, 12, 3)

    def fetched(at):
        with get_db() as c:
            c.execute("UPDATE nba_tracking_fetches SET fetched_at = ?", (at,))
        return tracking.due_nights("2026-27", datetime(2026, 12, 5, tzinfo=timezone.utc))
    assert fetched("2026-11-29T04:00:00+00:00") == [("2026-11-28", "regular")]    # same night: ask again
    assert fetched("2026-11-29T15:00:00+00:00") == []                             # next morning: settled
    with get_db() as c:
        c.execute("DELETE FROM nba_tracking")                                     # stats weren't posted yet
    assert fetched("2026-11-29T15:00:00+00:00") == [("2026-11-28", "regular")]
    assert fetched("2026-12-02T00:00:00+00:00") == []                             # 3+ days later: stop asking
