"""NBA shot charts: fetched per player when you open him, then saved in SQLite.

- One stats.nba.com request per season (plus last season's playoffs, once). Last season
  is fetched once and kept for good.
- This season is fetched again only when the player has a newer game in our game logs
  than the newest shot we saved, and at most every 10 minutes (stats.nba.com throttles).
- If the NBA site fails, whatever is saved is still shown, with a note.
"""
from datetime import datetime, timedelta, timezone

from app.analysis.shots import zone_key
from app.db.database import get_db, utcnow
from app.leagues.base import SourceError
from app.leagues.nba.client import NBAStatsClient

REFETCH_MINUTES = 10


def _types(season: str, current: str) -> list[str]:
    return ["Regular Season"] if season == current else ["Regular Season", "Playoffs"]


def _fetch(client: NBAStatsClient, player_id: int, season: str, current: str) -> str | None:
    """Download and replace one player-season of shots. Returns the newest shot date."""
    rows, league = [], {}
    for st in _types(season, current):
        shots, avgs = client.shot_chart(player_id, season, st)
        for r in shots.to_dict("records"):
            d = str(r["GAME_DATE"])
            rows.append((str(r["GAME_ID"]), int(r["GAME_EVENT_ID"]), player_id, season,
                         f"{d[:4]}-{d[4:6]}-{d[6:8]}", int(r["LOC_X"]), int(r["LOC_Y"]),
                         int(r["SHOT_MADE_FLAG"]), zone_key(r["SHOT_ZONE_BASIC"], r["SHOT_ZONE_AREA"]),
                         int(r["SHOT_DISTANCE"]), 1 if str(r["SHOT_TYPE"]).startswith("3") else 0))
        if st == "Regular Season":
            for r in avgs.to_dict("records"):
                z = zone_key(r["SHOT_ZONE_BASIC"], r["SHOT_ZONE_AREA"])
                if z:
                    a = league.setdefault(z, [0, 0])
                    a[0] += int(r["FGA"])
                    a[1] += int(r["FGM"])
    with get_db() as conn:
        conn.execute("DELETE FROM nba_shots WHERE player_id = ? AND season = ?", (player_id, season))
        conn.executemany("INSERT OR REPLACE INTO nba_shots VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
        for z, (fga, fgm) in league.items():
            conn.execute("INSERT OR REPLACE INTO nba_zone_averages VALUES (?, ?, ?, ?)", (season, z, fga, fgm))
        through = max((r[4] for r in rows), default=None)
        conn.execute("INSERT OR REPLACE INTO nba_shot_fetches VALUES (?, ?, ?, ?)",
                     (player_id, season, utcnow(), through))
    return through


def ensure(player_id: int, seasons: list[str], current: str, client: NBAStatsClient | None = None) -> list[str]:
    """Make sure saved shots are up to date for these seasons. Returns notes for the page."""
    notes = []
    with get_db() as conn:
        fetched = {r["season"]: dict(r) for r in conn.execute(
            "SELECT * FROM nba_shot_fetches WHERE player_id = ?", (player_id,))}
        latest = {r["season"]: r["d"] for r in conn.execute(
            """SELECT g.season, MAX(g.game_date) d FROM nba_player_games pg
               JOIN nba_games g ON g.game_id = pg.game_id WHERE pg.player_id = ? GROUP BY g.season""",
            (player_id,))}
    now = datetime.now(timezone.utc)
    for season in seasons:
        f = fetched.get(season)
        if f is None:
            need = season in latest                      # he played that season
        elif season != current:
            need = False                                 # last season: saved for good
        else:
            newer = latest.get(season) and (f["through_date"] or "") < latest[season]
            recent = now - datetime.fromisoformat(f["fetched_at"]) < timedelta(minutes=REFETCH_MINUTES)
            need = bool(newer) and not recent
        if not need:
            continue
        try:
            _fetch(client or NBAStatsClient(retries=2), player_id, season, current)
        except SourceError as e:
            notes.append(f"Couldn't update shots from the NBA stats site ({e}). Showing saved shots.")
    return notes


def load(player_id: int, seasons: list[str]) -> tuple[list[dict], dict]:
    """Saved shots (compact) and league FG% by zone for the newest season we have."""
    marks = ",".join("?" * len(seasons))
    with get_db() as conn:
        shots = [{"g": r["game_id"], "x": r["loc_x"], "y": r["loc_y"], "m": r["made"], "z": r["zone"],
                  "t": r["is_three"]} for r in conn.execute(
            f"SELECT game_id, loc_x, loc_y, made, zone, is_three FROM nba_shots "
            f"WHERE player_id = ? AND season IN ({marks}) ORDER BY game_date DESC", (player_id, *seasons))]
        league = {}
        for season in sorted(seasons, reverse=True):
            league = {r["zone"]: round(100 * r["fgm"] / r["fga"], 1) for r in conn.execute(
                "SELECT zone, fga, fgm FROM nba_zone_averages WHERE season = ? AND fga > 0", (season,))}
            if league:
                break
    return shots, league
