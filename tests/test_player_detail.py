"""Player detail endpoint tests (filters, windows, teammates-out, defense vs position) on a tiny DB."""
from datetime import date

from fastapi.testclient import TestClient

from app.db.database import get_db

TODAY = date(2026, 11, 30)


def _fix_today(monkeypatch, module):
    class FixedDate(date):
        @classmethod
        def today(cls):
            return TODAY
    monkeypatch.setattr(module, "date", FixedDate)


def test_nba_detail(monkeypatch):
    from app.api import nba_player
    from app.main import app
    _fix_today(monkeypatch, nba_player)
    with get_db() as c:
        c.executemany("INSERT INTO nba_players (player_id, name, name_search, position, pos_group, team_abbr, roster_status) "
                      "VALUES (?, ?, ?, ?, ?, ?, 'active')",
                      [(1, "Star", "star", "C", "C", "DEN"), (2, "Mate", "mate", "G", "G", "DEN"),
                       (3, "Opp Center", "opp center", "C", "C", "BOS"), (4, "Other C", "other c", "C", "C", "LAL")])
        c.execute("INSERT INTO nba_games (game_id, season, season_type, game_date, home_team, away_team, status) "
                  "VALUES ('next', '2026-27', 'regular', '2026-12-01', 'DEN', 'BOS', 'scheduled')")
        # 6 games: alternating home/away, vs BOS twice. Mate misses g2 and g4.
        for i in range(1, 7):
            gid, opp, home = f"g{i}", ("BOS" if i in (1, 4) else "LAL"), i % 2
            c.execute("INSERT INTO nba_games (game_id, season, season_type, game_date, home_team, away_team, status) "
                      "VALUES (?, '2026-27', 'regular', ?, ?, ?, 'final')",
                      (gid, f"2026-11-{i:02d}", "DEN" if home else opp, opp if home else "DEN"))
            c.execute("INSERT INTO nba_player_games (game_id, player_id, team, opponent, is_home, minutes, pts, reb, ast, fg3m, fgm, fga, fg3a) "
                      "VALUES (?, 1, 'DEN', ?, ?, ?, ?, 10, 5, 1, 8, 16, 3)", (gid, opp, home, 34 if i != 3 else 14, 20 + i))
            if i not in (2, 4):
                c.execute("INSERT INTO nba_player_games (game_id, player_id, team, opponent, is_home, minutes, pts) "
                          "VALUES (?, 2, 'DEN', ?, ?, 30, 15)", (gid, opp, home))
            # Opposing centers vs DEN's defense, for DvP: BOS's and LAL's centers.
            c.execute("INSERT INTO nba_player_games (game_id, player_id, team, opponent, is_home, minutes, pts) "
                      "VALUES (?, ?, ?, 'DEN', ?, 30, 12)", (gid, 3 if opp == "BOS" else 4, opp, 1 - home))

    client = TestClient(app)
    d = client.get("/api/nba/games/next/players/1/detail?prop=pts&line=23.5").json()
    assert d["opponent"] == "BOS" and d["total_games"] == 6
    assert d["windows"]["l5"]["hit"] == {"n": 5, "overs": 3, "pushes": 0, "pct": 60}   # 26,25,24 over; 23,22 under
    assert d["windows"]["h2h"]["n"] == 2                                                 # g1, g4 vs BOS
    assert d["games"][0]["game_id"] == "g6" and "min" in d["games"][0]["box"]
    assert d["games"][2]["out_names"] == ["Mate"]                                        # g4
    assert d["games"][2]["out_avg"] == [{"name": "Mate", "avg": 15.0}]
    info = {r["label"]: r["value"] for r in d["games"][0]["info"]}
    assert info["Minutes"] == 34 and info["Points"] == 26 and info["Field goals"] == "8/16"
    assert info["Touches"] is None                                                       # not posted yet
    mate = d["teammates"][0]
    assert (mate["name"], mate["played"], mate["missed"]) == ("Mate", 4, 2)
    assert d["header"][0] == {"label": "PTS", "avg": 23.5}

    home = client.get("/api/nba/games/next/players/1/detail?prop=pts&line=23.5&venue=home").json()
    assert {g["game_id"] for g in home["games"]} == {"g1", "g3", "g5"}
    busy = client.get("/api/nba/games/next/players/1/detail?prop=pts&min_usage=20").json()
    assert "g3" not in {g["game_id"] for g in busy["games"]}                             # 14-minute game
    rng = client.get("/api/nba/games/next/players/1/detail?prop=pts&line=23.5&stats=minutes:20:37,pts:22:25").json()
    assert {g["game_id"] for g in rng["games"]} == {"g2", "g4", "g5"}                    # g3 played 14 min
    assert rng["windows"]["l20"]["n"] == 3 and len(rng["season_stats"]) == 6
    assert next(t for t in rng["teammates"] if t["name"] == "Mate")["if_without"] == 2   # counts follow the slider
    assert client.get("/api/nba/games/next/players/1/detail?stats=usg:1:99").json()["games"] == []   # no USG% on file
    assert client.get("/api/nba/games/next/players/1/detail?stats=nope:1:2").status_code == 400
    # Splits. Games are on 6 nights in a row, and DEN's scores: g2 lost by 25 away, g3 won by 19 at home.
    with get_db() as c:
        c.execute("UPDATE nba_games SET home_score = 125, away_score = 100 WHERE game_id = 'g2'")
        c.execute("UPDATE nba_games SET home_score = 119, away_score = 100 WHERE game_id = 'g3'")
    split = lambda q: {g["game_id"] for g in client.get(f"/api/nba/games/next/players/1/detail?stats={q}").json()["games"]}
    assert split("no_blowout:1:1") == {"g3"}                                             # others have no score on file
    assert split("margin:-30:-20") == {"g2"} and split("total:219:219") == {"g3"}
    assert split("b2b:1:1") == {"g2", "g3", "g4", "g5", "g6"}                            # g1 had no game the night before
    assert split("b2b_first:1:1") == {"g1", "g2", "g3", "g4", "g5"}
    dd = client.get("/api/nba/games/next/players/1/detail?prop=dd&line=0.5").json()     # 20+ pts, 10 reb, 5 ast every game
    assert dd["windows"]["season"]["hit"]["pct"] == 100 and {r["label"]: r["value"] for r in dd["games"][0]["info"]}["Double-double"] == "Yes"
    assert [r["label"] for r in dd["defense"]["rows"]][:3] == ["Points allowed", "Rebounds allowed", "Assists allowed"]
    assert client.get("/api/nba/games/next/players/1/detail?prop=td&line=0.5").json()["windows"]["season"]["hit"]["pct"] == 0
    wo = client.get("/api/nba/games/next/players/1/detail?prop=pts&line=23.5&without=2").json()
    assert {g["game_id"] for g in wo["games"]} == {"g2", "g4"}
    assert wo["split"]["without"]["n"] == 2 and wo["split"]["with"]["n"] == 4
    assert wo["split"]["without"]["low_sample"] is True

    # DvP for the opponent (BOS) vs centers. Points allowed to centers per game:
    # LAL 24.0 (star's 22, 23, 25, 26) · BOS 22.5 (star's 21, 24) · DEN 12.0 → BOS is 2nd of 3.
    assert d["dvp"]["team"] == "BOS" and d["dvp"]["pos"] == "C"
    row = next(r for r in d["defense"]["rows"] if r["label"] == "Defense vs centers")
    assert row["value"] == 22.5 and row["side"] == 0 and row["pct"] == 15      # average of 24, 22.5, 12 is 19.5
    with get_db() as c:                                                                  # exact positions on file: use them
        c.executemany("INSERT INTO nba_positions VALUES (?, ?, '2026-11-30')", [(1, "PF"), (3, "PF"), (4, "C")])
    exact = client.get("/api/nba/games/next/players/1/detail?prop=pts").json()["defense"]["rows"]
    assert next(r for r in exact if r["label"] == "Defense vs power forwards")["value"] == 22.5
    assert d["dvp"]["rank"] == 2 and d["dvp"]["of"] == 3 and d["dvp"]["avg_allowed"] == 22.5
    assert client.get("/api/nba/games/next/players/1/detail?venue=sideways").status_code == 400


def test_nba_defense_box():
    from app.leagues.nba import defense
    with get_db() as c:
        for i, (opp, pts, tov) in enumerate([("AAA", 120, 10), ("BBB", 110, 12), ("CCC", 100, 14)]):
            c.execute("INSERT INTO nba_games (game_id, season, season_type, game_date, status) "
                      "VALUES (?, '2026-27', 'regular', '2026-11-01', 'final')", (f"d{i}",))
            c.executemany("INSERT INTO nba_player_games (game_id, player_id, team, opponent, pts, tov, reb, ast) "
                          "VALUES (?, ?, 'ZZZ', ?, ?, ?, 5, 5)", [(f"d{i}", 1, opp, pts - 20, tov), (f"d{i}", 2, opp, 20, 0)])
        c.executemany("INSERT INTO nba_team_ratings (season, team, def_rating, pace) VALUES ('2026-27', ?, ?, ?)",
                      [("AAA", 105, 98), ("BBB", 110, 100), ("CCC", 115, 102)])
        rows = {r["label"]: r for r in defense.box(c, "pts", "AAA", "2026-27")["rows"]}
        assert rows["Points allowed"]["value"] == 120 and rows["Points allowed"]["avg"] == 110
        assert [rows[k]["side"] for k in ("Points allowed", "Overall defense", "Pace")] == [1, -1, -1]
        assert defense.box(c, "pts", "BBB", "2026-27")["rows"][0]["side"] == 0
        assert [r["label"] for r in defense.box(c, "tov", "CCC", "2026-27")["rows"]] == ["Turnovers forced", "Pace"]
        assert defense.box(c, "pra", "AAA", "2026-27")["rows"][0]["value"] == 140
        assert defense.box(c, "pts", "NEW", "2026-27") == {"team": "NEW", "rows": []}      # no games yet


def test_nba_similar_players(monkeypatch):
    from app.api import nba_player
    from app.main import app
    _fix_today(monkeypatch, nba_player)
    with get_db() as c:
        c.executemany("INSERT INTO nba_players (player_id, name, name_search, team_abbr) VALUES (?, ?, ?, ?)",
                      [(1, "Me", "me", "DEN"), (2, "Twin", "twin", "LAL"), (3, "No Line", "no line", "LAL")])
        c.executemany("INSERT INTO nba_positions VALUES (?, ?, '2026-11-30')", [(1, "PF"), (2, "PF"), (3, "C")])
        c.execute("INSERT INTO nba_games (game_id, season, season_type, game_date, home_team, away_team, status) "
                  "VALUES ('next', '2026-27', 'regular', '2026-12-01', 'DEN', 'BOS', 'scheduled')")
        for i in range(1, 7):                       # everyone plays BOS six times
            c.execute("INSERT INTO nba_games (game_id, season, season_type, game_date, home_team, away_team, status) "
                      "VALUES (?, '2026-27', 'regular', ?, 'LAL', 'BOS', 'final')", (f"s{i}", f"2026-11-{i:02d}"))
            c.executemany("INSERT INTO nba_player_games (game_id, player_id, team, opponent, is_home, minutes, pts, tov) "
                          "VALUES (?, ?, ?, 'BOS', 1, 30, ?, 2)",
                          [(f"s{i}", 1, "DEN", 20), (f"s{i}", 2, "LAL", 22), (f"s{i}", 3, "LAL", 9)])
        c.executemany("INSERT INTO nba_past_lines VALUES (?, 2, 'pts', ?)", [("s1", 20.0), ("s2", 22.0), ("s3", 27.5)])
    get = lambda prop: TestClient(app).get(f"/api/nba/games/next/players/1/similar?prop={prop}").json()["similar"]
    d = get("pts")
    assert d["closest"][0] == "Twin" and d["position"] == "PF"
    assert (d["style"]["overs"], d["style"]["n"], len(d["style"]["rows"])) == (1, 2, 3)      # 22 vs 22 is a push
    assert d["style"]["diff"] == -1.17 and d["by_position"]["diff"] == -1.17
    assert get("tov")["ref"] == "Season avg" and get("dd") is None                           # no turnover lines on ESPN
