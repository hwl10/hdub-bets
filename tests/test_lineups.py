"""Starting lineups (NBA file + ESPN depth chart) and who-guarded-whom filtering."""
from app.leagues.nba import lineups
from app.leagues.nba.matchups import against


def p(pid, pos="", lineup="Expected", roster="Active", name=None):
    return {"personId": pid, "playerName": name or f"P{pid}", "position": pos,
            "lineupStatus": lineup, "rosterStatus": roster}


def test_parse_team_starters_dedup_and_inactive():
    team = {"players": [p(1, "C"), p(2, "PG"), p(3, "SF"), p(4, "SG"), p(5, "PF"),
                        p(1, lineup="Confirmed"), p(6, lineup="Confirmed"),
                        p(7, lineup="Confirmed", roster="Inactive")]}
    t = lineups.parse_team(team)
    assert [s["position"] for s in t["starters"]] == ["PG", "SG", "SF", "PF", "C"]
    assert t["status"] == "Expected"
    assert t["inactive"] == [7] and 6 in t["active"]


def test_status_confirmed_only_when_all_confirmed():
    team = {"players": [p(i, pos, "Confirmed") for i, pos in enumerate(lineups.POSITIONS, 1)]}
    assert lineups.parse_team(team)["status"] == "Confirmed"


def test_for_game_picks_the_game():
    data = {"games": [{"gameId": "X", "awayTeam": {"teamAbbreviation": "BOS", "players": [p(1, "PG")]},
                       "homeTeam": {"teamAbbreviation": "ATL", "players": []}}]}
    got = lineups.for_game(data, "X")
    assert set(got) == {"BOS", "ATL"} and got["BOS"]["starters"][0]["player_id"] == 1
    assert lineups.for_game(data, "Y") == {} and lineups.for_game(None, "X") == {}


DEPTH = [{"player_id": 10, "name": "A", "position": "PG", "depth": 0},
         {"player_id": 11, "name": "B", "position": "SG", "depth": 0},
         {"player_id": 12, "name": "C", "position": "PG", "depth": 1},
         {"player_id": 13, "name": "D", "position": "C", "depth": 1},
         {"player_id": None, "name": "E", "position": "SF", "depth": 2}]


def test_build_official_starters_bench_skips_starters_and_inactive():
    official = {"starters": [{"player_id": 10, "name": "A", "position": "PG", "status": "Confirmed"}],
                "status": "Confirmed", "inactive": [13]}
    c = lineups.build(official, DEPTH, "BOS")
    assert c["source"] == "NBA" and c["status"] == "Confirmed"
    assert [b["player_id"] for b in c["bench"]] == [11, 12, None]


def test_build_projected_from_espn_when_nba_has_nothing():
    c = lineups.build({}, DEPTH, "BOS")
    assert c["status"] == "Projected" and c["source"] == "ESPN"
    assert [s["player_id"] for s in c["starters"]] == [10, 11]
    assert lineups.build({}, [], "BOS")["status"] is None


def test_against_keeps_opponent_defenders_most_time_first():
    rows = [{"def_player_id": 1, "seconds": 60}, {"def_player_id": 2, "seconds": 300},
            {"def_player_id": 3, "seconds": 500}, {"def_player_id": 4, "seconds": 0}]
    got = against(rows, {1: "a", 2: "b", 4: "d"}, {2})
    assert [r["def_player_id"] for r in got] == [2, 1]
    assert got[0]["minutes"] == 5.0 and got[0]["starting"] and not got[1]["starting"]
