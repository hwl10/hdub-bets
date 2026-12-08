"""Line source tests: Odds API parsing, consensus, implied %, event matching, snapshots, fallback."""
from datetime import datetime, timezone

from app.config import settings
from app.db.database import get_db
from app.leagues.base import SourceError
from app.lines import odds_api, store
from app.lines.base import american_to_prob, best_price, consensus, implied_over

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)

# Shaped like The Odds API's /events/{id}/odds response.
SAMPLE = {
    "id": "evt1", "home_team": "Detroit Pistons", "away_team": "Denver Nuggets",
    "bookmakers": [
        {"key": "draftkings", "title": "DraftKings", "markets": [
            {"key": "player_points", "last_update": "2026-12-01T11:00:00Z", "outcomes": [
                {"name": "Over", "description": "Nikola Jokic", "price": -115, "point": 25.5},
                {"name": "Under", "description": "Nikola Jokic", "price": -105, "point": 25.5},
                # an alternate line from the same book: only one side → not the main line
                {"name": "Over", "description": "Nikola Jokic", "price": 150, "point": 29.5},
            ]}]},
        {"key": "fanduel", "title": "FanDuel", "markets": [
            {"key": "player_points", "last_update": "2026-12-01T11:30:00Z", "outcomes": [
                {"name": "Over", "description": "Nikola Jokic", "price": -110, "point": 25.5},
                {"name": "Under", "description": "Nikola Jokic", "price": -120, "point": 25.5},
            ]}]},
        {"key": "betmgm", "title": "BetMGM", "markets": [
            {"key": "player_points", "last_update": "2026-12-01T09:00:00Z", "outcomes": [
                {"name": "Over", "description": "Nikola Jokic", "price": -125, "point": 26.5},
                {"name": "Under", "description": "Nikola Jokic", "price": 100, "point": 26.5},
            ]}]},
    ],
}


def test_prices_and_implied_probability():
    assert round(american_to_prob(-110), 3) == 0.524
    assert american_to_prob(150) == 0.4
    assert american_to_prob(None) is None
    assert implied_over(-110, -110) == 50.0                 # vig removed: equal prices → 50/50
    assert implied_over(-150, 120) == 56.9                  # 0.600 / (0.600 + 0.455)
    assert implied_over(-110, None) is None
    assert best_price([-115, -110, None]) == -110            # -110 pays more than -115


def test_parse_props_keeps_each_books_main_line():
    by_player = odds_api.parse_props(SAMPLE, "player_points")
    books = by_player["Nikola Jokic"]
    assert [(b["book"], b["line"], b["over"], b["under"]) for b in books] == [
        ("DraftKings", 25.5, -115, -105), ("FanDuel", 25.5, -110, -120), ("BetMGM", 26.5, -125, 100)]


def test_consensus_line_best_prices_and_age():
    info = consensus(odds_api.parse_props(SAMPLE, "player_points")["Nikola Jokic"], "The Odds API", now=NOW)
    assert info["line"] == 25.5                              # 2 of 3 books
    assert info["over"] == -110 and info["under"] == -105     # best prices AT 25.5 (BetMGM's +100 is at 26.5)
    assert info["updated"] == "2026-12-01T11:30:00Z" and info["age_hours"] == 0.5
    assert info["stale"] is False and info["implied_over"] is not None
    old = consensus([{"book": "DK", "line": 10.5, "over": None, "under": None,
                      "updated": "2026-11-30T08:00Z"}], "ESPN (DraftKings)", now=NOW)
    assert old["stale"] is True and old["implied_over"] is None
    assert consensus([], "x") is None


def test_find_event_by_nickname():
    evts = [{"id": "a", "home_team": "Los Angeles Clippers", "away_team": "Golden State Warriors",
             "commence_time": "2026-12-02T03:30:00Z"},
            {"id": "b", "home_team": "Detroit Pistons", "away_team": "Denver Nuggets",
             "commence_time": "2026-12-01T00:10:00Z"}]
    assert odds_api.find_event(evts, "LA Clippers", "Golden State Warriors", None) == "a"
    assert odds_api.find_event(evts, "Detroit Pistons", "Denver Nuggets", "2026-12-01T00:10Z") == "b"
    assert odds_api.find_event(evts, "Boston Celtics", "Denver Nuggets", None) is None


def test_snapshots_record_changes_and_open_line():
    a = {"line": 24.5, "over": -110, "under": -110, "books": [{"book": "DK"}]}
    assert store.save_and_open("nba", "g1", "pts", "The Odds API", {1: a}) == {"1": 24.5}
    store.save_and_open("nba", "g1", "pts", "The Odds API", {1: a})                  # unchanged → no row
    moved = store.save_and_open("nba", "g1", "pts", "The Odds API", {1: {**a, "line": 25.5}})
    assert moved == {"1": 24.5}                                                      # open stays first
    with get_db() as c:
        assert c.execute("SELECT COUNT(*) FROM prop_lines").fetchone()[0] == 2


def _seed_nba_game():
    with get_db() as c:
        c.execute("INSERT INTO nba_teams (team_id, abbr, name) VALUES (1, 'DEN', 'Denver Nuggets'), (2, 'DET', 'Detroit Pistons')")
        c.execute("INSERT INTO nba_players (player_id, name, name_search, team_abbr, roster_status) "
                  "VALUES (203999, 'Nikola Jokić', 'nikola jokic', 'DEN', 'active')")
    return {"game_id": "g1", "game_date": "2026-11-30", "game_time_utc": "2026-12-01T00:10Z",
            "home_team": "DET", "away_team": "DEN", "home_name": "Detroit Pistons", "away_name": "Denver Nuggets"}


def test_nba_game_lines_prefers_odds_api(monkeypatch):
    from app.leagues.nba import espn, lines
    game = _seed_nba_game()
    monkeypatch.setattr(settings, "odds_api_key", "test-key")
    monkeypatch.setattr(espn, "find_event_id", lambda *a: None)          # ESPN finds nothing
    monkeypatch.setattr(odds_api, "events", lambda sport: [{"id": "evt1", "home_team": "Detroit Pistons",
                                                            "away_team": "Denver Nuggets",
                                                            "commence_time": "2026-12-01T00:10:00Z"}])
    monkeypatch.setattr(odds_api, "event_props", lambda s, e, m: odds_api.parse_props(SAMPLE, m))
    got = lines.game_lines(game, "pts")
    assert got["source"] == "The Odds API"
    info = got["lines"][203999]                                          # matched despite the accent
    assert info["line"] == 25.5 and len(info["books"]) == 3 and info["open"] == 25.5


def test_nba_game_lines_falls_back_to_espn_when_odds_api_fails(monkeypatch):
    from app.leagues.nba import espn, lines
    game = _seed_nba_game()
    monkeypatch.setattr(settings, "odds_api_key", "test-key")

    def boom(sport):
        raise SourceError("The Odds API: out of credits or rate limited")
    monkeypatch.setattr(odds_api, "events", boom)
    monkeypatch.setattr(espn, "find_event_id", lambda *a: "401")
    monkeypatch.setattr(espn, "roster", lambda abbr: [{"espn_id": "3112335", "name": "Nikola Jokic"}] if abbr == "DEN" else [])
    monkeypatch.setattr(espn, "injuries", lambda e: {})
    monkeypatch.setattr(espn, "prop_lines", lambda e: {"3112335": {"pts": {"line": 26.5, "open": 25.5,
                                                                           "updated": "2026-12-01T10:00Z"}}})
    got = lines.game_lines(game, "pts")
    assert got["source"] == "ESPN (DraftKings)"
    assert got["lines"][203999]["line"] == 26.5 and got["lines"][203999]["open"] == 25.5
    assert any("out of credits" in n for n in got["notes"])


def test_no_key_means_odds_api_is_never_called(monkeypatch):
    from app.leagues.nba import espn, lines
    game = _seed_nba_game()
    monkeypatch.setattr(settings, "odds_api_key", "")

    def never(*a):
        raise AssertionError("The Odds API must not be called without a key")
    monkeypatch.setattr(odds_api, "events", never)
    monkeypatch.setattr(espn, "find_event_id", lambda *a: None)
    got = lines.game_lines(game, "pts")
    assert got["lines"] == {} and got["source"] is None


def test_name_matcher_handles_short_first_names():
    from app.leagues.common import name_matcher
    rows = [{"player_id": 1, "name_search": "herbert jones", "team_abbr": "NOP"},
            {"player_id": 2, "name_search": "cam johnson", "team_abbr": "DEN"},
            {"player_id": 3, "name_search": "cameron johnson", "team_abbr": "BKN"}]
    match = name_matcher(rows, ["NOP", "DEN"])
    assert match("Herb Jones") == 1
    assert match("Cameron Johnson") == 3                 # exact name wins
    assert match("Herb Smith") is None


UD_SAMPLE = {
    "games": [{"id": 7, "sport_id": "NBA", "abbreviated_title": "DEN @ DET", "scheduled_at": "2026-12-01T00:10:00Z"},
              {"id": 8, "sport_id": "NBA", "abbreviated_title": "BOS @ NYK", "scheduled_at": "2026-12-01T00:30:00Z"}],
    "appearances": [{"id": "a1", "match_id": 7, "player_id": "p1"}, {"id": "a2", "match_id": 7, "player_id": "p2"},
                    {"id": "a3", "match_id": 8, "player_id": "p3"}],
    "players": [{"id": "p1", "first_name": "Nikola", "last_name": "Jokic"},
                {"id": "p2", "first_name": "Jamal", "last_name": "Murray"},
                {"id": "p3", "first_name": "Jalen", "last_name": "Brunson"}],
    "over_under_lines": [
        {"status": "active", "line_type": "balanced", "stat_value": "27.5", "updated_at": "2026-11-30T20:00:00Z",
         "over_under": {"appearance_stat": {"appearance_id": "a1", "stat": "points"}},
         "options": [{"choice": "higher", "american_price": "+100"}, {"choice": "lower", "american_price": "-122"}]},
        {"status": "active", "line_type": "balanced", "stat_value": "21.5", "updated_at": "2026-11-30T20:00:00Z",
         "over_under": {"appearance_stat": {"appearance_id": "a2", "stat": "points"}},
         "options": [{"choice": "higher", "american_price": "-110"}]},
        {"status": "active", "line_type": "balanced", "stat_value": "11.5", "updated_at": "2026-11-30T20:00:00Z",
         "over_under": {"appearance_stat": {"appearance_id": "a1", "stat": "rebounds"}}, "options": []},
        {"status": "active", "line_type": "balanced", "stat_value": "26.5", "updated_at": "2026-11-30T20:00:00Z",
         "over_under": {"appearance_stat": {"appearance_id": "a3", "stat": "points"}}, "options": []},
    ],
}


def test_underdog_parse_keeps_one_stat_with_prices():
    from app.lines import underdog
    rows = underdog.parse(UD_SAMPLE, "NBA", "points")
    jokic = next(r for r in rows if r["name"] == "Nikola Jokic")
    assert (jokic["line"], jokic["over"], jokic["under"], jokic["match_id"]) == (27.5, 100, -122, 7)
    murray = next(r for r in rows if r["name"] == "Jamal Murray")
    assert murray["under"] is None                                       # one-sided line
    assert len(rows) == 3                                                # rebounds left out


def _seed_murray():
    with get_db() as c:
        c.execute("INSERT INTO nba_players (player_id, name, name_search, team_abbr, roster_status) "
                  "VALUES (1627750, 'Jamal Murray', 'jamal murray', 'DEN', 'active')")


def test_underdog_fills_players_the_sportsbooks_havent_posted(monkeypatch):
    """Sportsbook first per player; Underdog only fills gaps, and is kept as a comparison."""
    from app.leagues.nba import espn, lines
    from app.lines import underdog
    game = _seed_nba_game()
    _seed_murray()
    monkeypatch.setattr(underdog, "_feed", lambda: UD_SAMPLE)
    monkeypatch.setattr(settings, "odds_api_key", "test-key")
    monkeypatch.setattr(espn, "find_event_id", lambda *a: None)
    monkeypatch.setattr(odds_api, "events", lambda sport: [{"id": "evt1", "home_team": "Detroit Pistons",
                                                            "away_team": "Denver Nuggets",
                                                            "commence_time": "2026-12-01T00:10:00Z"}])
    monkeypatch.setattr(odds_api, "event_props", lambda s, e, m: odds_api.parse_props(SAMPLE, m))   # Jokic only
    got = lines.game_lines(game, "pts")
    jokic, murray = got["lines"][203999], got["lines"][1627750]
    assert jokic["source"] == "The Odds API" and jokic["line"] == 25.5
    assert jokic["others"][0]["source"] == "Underdog" and jokic["others"][0]["line"] == 27.5
    assert murray["source"] == "Underdog" and murray["line"] == 21.5
    assert got["sources"] == {"The Odds API": 1, "Underdog": 1}
    assert any("Underdog" in n for n in got["notes"])


def test_underdog_alone_and_wrong_game_ignored(monkeypatch):
    """No sportsbook lines: Underdog's are used. Brunson (another game) never leaks in."""
    from app.leagues.nba import espn, lines
    from app.lines import underdog
    game = _seed_nba_game()
    monkeypatch.setattr(underdog, "_feed", lambda: UD_SAMPLE)
    monkeypatch.setattr(settings, "odds_api_key", "")
    monkeypatch.setattr(espn, "find_event_id", lambda *a: None)
    with get_db() as c:
        c.execute("INSERT INTO nba_players (player_id, name, name_search, team_abbr, roster_status) "
                  "VALUES (1628973, 'Jalen Brunson', 'jalen brunson', 'NYK', 'active')")
    _seed_murray()
    got = lines.game_lines(game, "pts")
    assert got["source"] == "Underdog" and set(got["lines"]) == {203999, 1627750}


def test_underdog_picks_the_right_game_not_any_game_with_known_names(monkeypatch):
    """Brunson is a known NBA player, but on neither team: his game must not be chosen."""
    from app.leagues.nba import espn, lines
    from app.lines import underdog
    game = _seed_nba_game()
    sample = {**UD_SAMPLE, "appearances": UD_SAMPLE["appearances"] + [
        {"id": "a4", "match_id": 8, "player_id": "p4"}, {"id": "a5", "match_id": 8, "player_id": "p5"}],
        "players": UD_SAMPLE["players"] + [{"id": "p4", "first_name": "Josh", "last_name": "Hart"},
                                           {"id": "p5", "first_name": "Mikal", "last_name": "Bridges"}],
        "over_under_lines": UD_SAMPLE["over_under_lines"] + [
            {"status": "active", "stat_value": "9.5", "over_under": {"appearance_stat": {"appearance_id": a, "stat": "points"}},
             "options": []} for a in ("a4", "a5")]}
    monkeypatch.setattr(underdog, "_feed", lambda: sample)
    monkeypatch.setattr(settings, "odds_api_key", "")
    monkeypatch.setattr(espn, "find_event_id", lambda *a: None)
    with get_db() as c:
        c.executemany("INSERT INTO nba_players (player_id, name, name_search, team_abbr, roster_status) "
                      "VALUES (?, ?, ?, 'NYK', 'active')",
                      [(1, "Jalen Brunson", "jalen brunson"), (2, "Josh Hart", "josh hart"), (3, "Mikal Bridges", "mikal bridges")])
    _seed_murray()
    got = lines.game_lines(game, "pts")
    assert set(got["lines"]) == {203999, 1627750}


def test_parse_props_skips_alternate_lines_mixed_into_the_main_market():
    """Bovada-style feed: alt lines (14.5 at -250, 20.5 at +190) listed before the main 17.5."""
    data = {"bookmakers": [{"key": "bovada", "title": "Bovada", "markets": [{"key": "player_points", "outcomes": [
        {"name": "Over", "description": "Dylan Harper", "price": -250, "point": 14.5},
        {"name": "Under", "description": "Dylan Harper", "price": 185, "point": 14.5},
        {"name": "Over", "description": "Dylan Harper", "price": -112, "point": 17.5},
        {"name": "Under", "description": "Dylan Harper", "price": -108, "point": 17.5},
        {"name": "Over", "description": "Dylan Harper", "price": 190, "point": 20.5},
        {"name": "Under", "description": "Dylan Harper", "price": -240, "point": 20.5}]}]}]}
    (b,) = odds_api.parse_props(data, "player_points")["Dylan Harper"]
    assert (b["line"], b["over"], b["under"]) == (17.5, -112, -108)


def test_parse_props_yes_no_market():
    from app.lines.odds_api import parse_props
    data = {"bookmakers": [{"title": "FanDuel", "markets": [{"key": "player_double_double", "outcomes": [
        {"name": "Yes", "description": "Jayson Tatum", "price": 140}]}]}]}
    got = parse_props(data, "player_double_double")["Jayson Tatum"][0]
    assert (got["line"], got["over"], got["under"]) == (0.5, 140, None)
