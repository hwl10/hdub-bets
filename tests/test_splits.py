"""Filters, teammates-out and defense-vs-position tests (pure math, no internet)."""
from app.analysis.dvp import rank_defense, tier
from app.analysis.splits import attach_teammates, filter_games, summary, teammate_rows, teammate_split


def g(gid, date, value, *, team="DEN", opp="BOS", home=1, usage=30):
    return {"game_id": gid, "game_date": date, "team": team, "opponent": opp, "is_home": home,
            "usage": usage, "value": value}


def games():
    # newest first
    return [g("g5", "2026-11-05", 30, opp="LAL", home=0, usage=36),
            g("g4", "2026-11-04", 20, usage=12),
            g("g3", "2026-11-03", 28, opp="LAL", home=0),
            g("g2", "2026-11-02", 25),
            g("g1", "2026-11-01", 10)]


def test_filters_venue_opponent_and_min_usage():
    gs = games()
    assert [x["game_id"] for x in filter_games(gs, venue="home")] == ["g4", "g2", "g1"]
    assert [x["game_id"] for x in filter_games(gs, venue="away")] == ["g5", "g3"]
    assert [x["game_id"] for x in filter_games(gs, opponent="LAL")] == ["g5", "g3"]
    assert [x["game_id"] for x in filter_games(gs, min_usage=20)] == ["g5", "g3", "g2", "g1"]   # 12-min game out
    gs[0]["usage"] = None
    assert "g5" not in [x["game_id"] for x in filter_games(gs, min_usage=20)]  # unknown usage dropped
    assert len(filter_games(gs)) == 5


def test_teammate_out_only_counts_while_he_was_on_the_team():
    gs = games()
    # T1 played g1, g2, g5 → out for g3, g4 (inside his span g1..g5).
    # T2 arrived by trade: first game for DEN is g4 → g1–g3 are NOT "out", g5 is.
    # T3 played for another team only → never counted.
    mates = {"T1": [{"game_id": x, "game_date": d, "team": "DEN"} for x, d in
                    [("g1", "2026-11-01"), ("g2", "2026-11-02"), ("g5", "2026-11-05")]],
             "T2": [{"game_id": "g4", "game_date": "2026-11-04", "team": "DEN"},
                    {"game_id": "x9", "game_date": "2026-11-06", "team": "DEN"}],
             "T3": [{"game_id": "y1", "game_date": "2026-11-03", "team": "MIA"}]}
    attach_teammates(gs, mates)
    out = {x["game_id"]: x["out"] for x in gs}
    assert out == {"g5": {"T2"}, "g4": {"T1"}, "g3": {"T1"}, "g2": set(), "g1": set()}
    assert gs[1]["with"] == {"T2"}

    assert [x["game_id"] for x in filter_games(gs, without={"T1"})] == ["g4", "g3"]
    assert [x["game_id"] for x in filter_games(gs, with_={"T1"})] == ["g5", "g2", "g1"]
    assert filter_games(gs, without={"T1", "T2"}) == []                 # never both out at once

    rows = teammate_rows(gs, {"T1": {"name": "A", "usage": 30}, "T2": {"name": "B", "usage": 34},
                              "T3": {"name": "C", "usage": 10}})
    assert [(r["player_id"], r["played"], r["missed"]) for r in rows] == [("T2", 1, 1), ("T1", 3, 2), ("T3", 0, 0)]


def test_teammate_split_and_low_sample():
    gs = games()
    attach_teammates(gs, {"T1": [{"game_id": x, "game_date": d, "team": "DEN"} for x, d in
                                 [("g1", "2026-11-01"), ("g2", "2026-11-02"), ("g5", "2026-11-05")]]})
    s = teammate_split(gs, {"T1"}, line=22.5)
    assert s["without"]["n"] == 2 and s["without"]["avg"] == 24.0 and s["without"]["hit"]["overs"] == 1
    assert s["with"]["n"] == 3 and s["with"]["hit"]["overs"] == 2
    assert s["without"]["low_sample"] is True                           # under 5 games
    assert summary([], None) == {"n": 0, "avg": None, "median": None, "low_sample": True}


def test_defense_rank_1_allows_the_most():
    per_team = {"BOS": (20.0, 10), "LAL": (30.0, 10), "MIA": (25.0, 9)}
    lal = rank_defense(per_team, "LAL")
    assert lal["rank"] == 1 and lal["of"] == 3 and lal["league_avg"] == 25.0 and lal["diff_pct"] == 20
    assert rank_defense(per_team, "BOS")["rank"] == 3
    assert rank_defense(per_team, "NYK") is None
    assert tier(1, 30) == "soft" and tier(15, 30) == "neutral" and tier(28, 30) == "tough"


def _mates_games():
    """5 games. Edwards (E) missed g1, g2. Ball (B) never missed. Gobert (G) missed g2, g5."""
    games = [{"game_id": f"g{i}", "game_date": f"2026-11-0{i}", "team": "MIN", "opponent": "X",
              "is_home": 1, "usage": 30, "value": 20} for i in range(1, 6)]
    for g in games:
        g["out"] = {t for t, missed in (("E", {"g1", "g2"}), ("B", set()), ("G", {"g2", "g5"}))
                    if g["game_id"] in missed}
        g["with"] = {"E", "B", "G"} - g["out"]
    return games


def test_teammate_rows_counts_what_each_button_leaves():
    from app.analysis.splits import teammate_rows
    games = _mates_games()
    info = {"E": {"name": "E", "usage": 34}, "B": {"name": "B", "usage": 28}, "G": {"name": "G", "usage": 30}}
    rows = {r["player_id"]: r for r in teammate_rows(games, info, without={"E"})}
    assert rows["B"]["if_without"] == 0                  # never missed → button off
    assert rows["G"]["if_without"] == 1                  # only g2 has E and G both out
    assert rows["G"]["if_with"] == 1                     # g1: E out, G played
    assert rows["E"]["if_without"] == 2                  # his own count ignores his own pick
    assert rows["E"]["missed"] == 2



def test_injury_report_groups_by_team_and_status():
    from app.leagues.common import injury_report
    injuries = {1: {"status": "Questionable", "name": "Rudy Gobert", "espn_team": "MIN"},
                2: {"status": "Out", "name": "Anthony Edwards", "espn_team": "MIN"},
                3: {"status": "Out", "name": "Donte DiVincenzo", "espn_team": "MIN"},   # our DB has him elsewhere
                4: {"status": "Doubtful", "name": "Deni Avdija", "espn_team": "POR"},
                5: {"status": "Out", "name": "Someone Else", "espn_team": "BOS"}}       # not in this game
    ours = {1: {"name": "Rudy Gobert", "team_abbr": "MIN"}, 2: {"name": "Anthony Edwards", "team_abbr": "MIN"},
            3: {"name": "Donte DiVincenzo", "team_abbr": "NYK"}, 4: {"name": "Deni Avdija", "team_abbr": "POR"}}
    rows = injury_report(injuries, ours, ["MIN", "POR"])
    assert [(r["team"], r["status"], r["name"]) for r in rows] == [
        ("MIN", "Out", "Anthony Edwards"), ("MIN", "Out", "Donte DiVincenzo"),
        ("MIN", "Questionable", "Rudy Gobert"), ("POR", "Doubtful", "Deni Avdija")]


def test_current_teammate_still_out_counts_as_missed():
    mates = {"T": [{"game_id": "a", "game_date": "2026-11-01", "team": "DEN"}]}
    games = [{"game_id": x, "game_date": f"2026-11-{n:02d}", "team": "DEN"} for x, n in (("z", 0), ("a", 1), ("b", 3))]
    attach_teammates(games, mates)
    assert [g["out"] for g in games] == [set(), set(), set()]
    attach_teammates(games, mates, current_team="DEN")
    assert [g["out"] for g in games] == [set(), set(), {"T"}]
