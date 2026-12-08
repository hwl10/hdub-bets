"""The line each player had in games already played, from ESPN (DraftKings, free).

About 15 players per game. It's the last line ESPN saved, usually but not always the exact
closing line. Each game is downloaded once, as part of a refresh.
"""
from datetime import date, timedelta

from app.db.database import get_db, upsert, utcnow

RETRY_DAYS = 3      # a game with no lines is tried again for this long, then left alone


def due_games(season: str) -> list[dict]:
    with get_db() as conn:
        return [dict(r) for r in conn.execute(
            """SELECT game_id, game_date, home_team, away_team FROM nba_games
               WHERE season = ? AND status = 'final' AND game_id NOT IN (SELECT game_id FROM nba_line_fetches)
               ORDER BY game_date DESC""", (season,))]


def fetch(client, games: list[dict], progress, today: date) -> int:
    with get_db() as conn:
        teams = [r["abbr"] for r in conn.execute("SELECT abbr FROM nba_teams")]
    ids = client.espn_player_ids(teams)
    events: dict[str, dict] = {}
    total = 0
    for i, g in enumerate(games, 1):
        progress(f"Downloading past player lines… game {i} of {len(games)}")
        day = g["game_date"]
        if day not in events:
            events = {day: client.espn_events(day)}         # games are in date order: keep one day at a time
        event = events[day].get(frozenset((g["home_team"], g["away_team"])))
        lines = client.espn_lines(event) if event else {}
        rows = {(ids[a], prop): info["line"] for a, props in lines.items() if a in ids for prop, info in props.items()}
        with get_db() as conn:
            upsert(conn, "nba_past_lines", [{"game_id": g["game_id"], "player_id": p, "prop": prop, "line": v}
                                            for (p, prop), v in rows.items()], ["game_id", "player_id", "prop"])
            if rows or date.fromisoformat(day) < today - timedelta(days=RETRY_DAYS):
                upsert(conn, "nba_line_fetches", [{"game_id": g["game_id"], "fetched_at": utcnow()}], ["game_id"])
        total += len(rows)
    return total
