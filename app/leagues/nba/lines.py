"""NBA prop lines + injuries for one game.

Line sources, best first, chosen per player (app/lines/merge.py):
  1. The Odds API (many books, live) when HDUB_ODDS_API_KEY is set.
  2. ESPN's free DraftKings feed (one book, can be stale; we show how old each line is).
  3. Underdog (pick'em, free): posts the night before, so it fills in until a book posts.
Injuries always come from ESPN.
"""
from app.db.database import get_db
from app.leagues.base import SourceError
from app.leagues.common import name_matcher
from app.leagues.nba import espn
from app.lines import merge, odds_api, underdog
from app.lines.base import consensus
from app.props.nba import NBA_PROPS, ODDS_API_MARKETS, UNDERDOG_STATS

LEAGUE, SPORT = "nba", "basketball_nba"
ESPN_SOURCE, ODDS_SOURCE = "ESPN (DraftKings)", "The Odds API"


def _our_players(teams: list[str]) -> list[dict]:
    with get_db() as conn:
        return [dict(r) for r in conn.execute(
            f"SELECT player_id, name_search, team_abbr FROM nba_players "
            f"WHERE team_abbr IN ({','.join('?' * len(teams))}) OR roster_status='active'", teams)]


def _from_odds_api(game: dict, prop: str, teams: list[str]) -> tuple[dict, str | None]:
    market = ODDS_API_MARKETS.get(prop)
    if not market:
        return {}, None
    event_id = odds_api.find_event(odds_api.events(SPORT), game.get("home_name") or "",
                                   game.get("away_name") or "", game.get("game_time_utc") or game["game_date"])
    if not event_id:
        return {}, None          # not listed yet (it lists games a day or two ahead)
    by_name = odds_api.event_props(SPORT, event_id, market)
    if not by_name:
        return {}, f"No {NBA_PROPS[prop]['label'].lower()} lines on The Odds API for this game yet."
    match = name_matcher(_our_players(teams), teams)
    lines, unmatched = {}, []
    for name, books in by_name.items():
        pid = match(name)
        info = consensus(books, ODDS_SOURCE)
        if pid and info:
            lines[pid] = info
        elif info:
            unmatched.append(name)
    note = (f"Lines for {', '.join(sorted(unmatched))} couldn't be matched to a player here."
            if unmatched else None)
    return lines, note


def _from_espn(event_id: str, prop: str, id_map: dict) -> dict:
    lines = {}
    for aid, props in espn.prop_lines(event_id).items():
        if aid in id_map and prop in props:
            raw = props[prop]
            info = consensus([{"book": "DraftKings", "line": raw["line"], "over": None, "under": None,
                               "updated": raw.get("updated")}], ESPN_SOURCE)
            info["open"] = raw.get("open")
            lines[id_map[aid]] = info
    return lines


def game_lines(game: dict, prop: str) -> dict:
    """{lines: {player_id: line_info}, injuries: {player_id: {status, detail}}, notes: [..], source}."""
    teams = [game["away_team"], game["home_team"]]
    injuries, notes = {}, []

    # ESPN: event id + id mapping (needed for injuries, and for lines if it's the fallback).
    event_id, id_map = None, {}
    try:
        event_id = espn.find_event_id(game["game_date"], game["home_team"], game["away_team"])
        if event_id:
            id_map = espn.match_to_nba(espn.roster(teams[0]) + espn.roster(teams[1]), teams)
            injuries = {id_map[a]: inj for a, inj in espn.injuries(event_id).items() if a in id_map}
    except SourceError as e:
        notes.append(f"Injuries unavailable ({e}).")

    layers = []
    if odds_api.enabled():
        try:
            got, note = _from_odds_api(game, prop, teams)
            if note:
                notes.append(note)
            layers.append((ODDS_SOURCE, got))
        except SourceError as e:
            notes.append(f"{e}.")

    if NBA_PROPS[prop]["espn"] and event_id:
        try:
            layers.append((ESPN_SOURCE, _from_espn(event_id, prop, id_map)))
        except SourceError as e:
            notes.append(f"ESPN lines unavailable ({e}).")

    if prop in UNDERDOG_STATS:
        try:
            layers.append((underdog.SOURCE, underdog.lines_for(
                "NBA", UNDERDOG_STATS[prop], game.get("game_time_utc") or game["game_date"],
                name_matcher([r for r in _our_players(teams) if r["team_abbr"] in teams], teams))))
        except SourceError as e:
            notes.append(f"{e}.")

    lines, source, counts = merge.combine(LEAGUE, game["game_id"], prop, layers)
    if not lines:
        notes.append(f"No {NBA_PROPS[prop]['label'].lower()} lines posted for this game yet. Underdog usually "
                     "posts NBA props the evening before, sportsbooks on game day."
                     + ("" if NBA_PROPS[prop].get("yes_no") else " You can type a line to compare."))
    if counts.get(underdog.SOURCE) and source != underdog.SOURCE or (source == underdog.SOURCE and len(counts) > 1):
        notes.append("Lines tagged UD are from Underdog, a pick'em app, because no sportsbook has posted them yet. "
                     "They switch to the sportsbook line once it's out.")
    elif source == underdog.SOURCE:
        notes.append("No sportsbook lines yet, so these are from Underdog, a pick'em app (tagged UD). They're close "
                     "to the books' lines but can differ; they switch once a sportsbook posts.")
    stale = sum(1 for i in lines.values() if i["source"] == ESPN_SOURCE and i["stale"])
    if stale and not odds_api.enabled():
        notes.append(f"{stale} ESPN lines are over 12 hours old.")
    return {"lines": lines, "injuries": injuries, "notes": notes, "source": source, "sources": counts,
            "credits_left": odds_api.usage["remaining"] if odds_api.enabled() else None}
