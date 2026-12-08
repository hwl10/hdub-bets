"""Per-game NBA tracking stats (potential assists, passes, touches, rebound chances,
deflections, contested shots), for the box that opens when you click a game in the chart.

stats.nba.com only gives totals for a date range, so we ask for one night at a time:
4 quick requests return every player who played that night. Each night is saved once.
It's asked for again only if it was fetched before the next morning (late games, stat
corrections), or if a game was still missing and the night is under 3 days old.
"""
from datetime import datetime, timedelta, timezone

from app.db.database import get_db, upsert, utcnow

# our column → (client measure, stats.nba.com column)
COLUMNS = {
    "potential_ast": ("Passing", "POTENTIAL_AST"),
    "passes": ("Passing", "PASSES_MADE"),
    "touches": ("Possessions", "TOUCHES"),
    "reb_chances": ("Rebounding", "REB_CHANCES"),
    "deflections": ("Hustle", "DEFLECTIONS"),
    "contested_2pt": ("Hustle", "CONTESTED_SHOTS_2PT"),
}
MEASURES = ("Passing", "Possessions", "Rebounding", "Hustle")


def due_nights(season: str, now: datetime | None = None) -> list[tuple[str, str]]:
    """[(game_date, season_type)] still to fetch, newest first."""
    now = now or datetime.now(timezone.utc)
    with get_db() as conn:
        rows = conn.execute(
            """SELECT g.game_date, g.season_type, f.fetched_at, COUNT(*) games,
                      SUM(EXISTS (SELECT 1 FROM nba_player_games pg JOIN nba_tracking t
                                  ON t.player_id = pg.player_id AND t.game_date = g.game_date
                                  WHERE pg.game_id = g.game_id)) tracked
               FROM nba_games g LEFT JOIN nba_tracking_fetches f ON f.game_date = g.game_date
               WHERE g.season = ? AND g.status = 'final'
               GROUP BY g.game_date ORDER BY g.game_date DESC""", (season,)).fetchall()
    out = []
    for r in rows:
        if r["fetched_at"]:
            fetched = datetime.fromisoformat(r["fetched_at"])
            night = datetime.fromisoformat(r["game_date"]).replace(tzinfo=timezone.utc)
            settled = fetched >= night + timedelta(days=1, hours=12)      # the next morning, US time
            gave_up = fetched >= night + timedelta(days=3)
            if settled and (r["tracked"] == r["games"] or gave_up):
                continue
        out.append((r["game_date"], r["season_type"]))
    return out


def fetch_night(client, season: str, season_type: str, game_date: str) -> int:
    """Download and save one night. `season_type` is stats.nba.com's name ("Regular Season")."""
    players: dict[int, dict] = {}
    for measure in MEASURES:
        cols = {ours: theirs for ours, (m, theirs) in COLUMNS.items() if m == measure}
        for r in client.tracking(measure, season, season_type, game_date).to_dict("records"):
            pid = int(r["PLAYER_ID"])
            row = players.setdefault(pid, {"game_date": game_date, "player_id": pid, **dict.fromkeys(COLUMNS)})
            for ours, theirs in cols.items():
                v = r.get(theirs)
                row[ours] = int(v) if v is not None and v == v else None      # v != v means NaN
    with get_db() as conn:
        upsert(conn, "nba_tracking", list(players.values()), ["game_date", "player_id"])
        upsert(conn, "nba_tracking_fetches", [{"game_date": game_date, "fetched_at": utcnow()}], ["game_date"])
    return len(players)
