"""Who guarded whom: the NBA's player-tracking matchup data (stats.nba.com).

For one player, every defender who guarded him in a season: time guarding him and what he
did against them. One request per player-season, saved in SQLite and asked for again at
most every 6 hours (it only changes after he plays).
"""
import json
from datetime import datetime, timedelta, timezone

from app.db.database import get_db, utcnow
from app.leagues.base import SourceError

REFETCH = timedelta(hours=6)


def _rows(df) -> list[dict]:
    out = []
    for r in df.to_dict("records"):
        num = lambda k: float(r.get(k) or 0)  # noqa: E731
        out.append({"def_player_id": int(r["DEF_PLAYER_ID"]), "def_name": r["DEF_PLAYER_NAME"],
                    "gp": int(r.get("GP") or 0), "seconds": num("MATCHUP_TIME_SEC"),
                    "poss": num("PARTIAL_POSS"), "pts": num("PLAYER_PTS"),
                    "fgm": num("MATCHUP_FGM"), "fga": num("MATCHUP_FGA"),
                    "fg3m": num("MATCHUP_FG3M"), "fg3a": num("MATCHUP_FG3A"),
                    "ast": num("MATCHUP_AST"), "tov": num("MATCHUP_TOV"),
                    "ftm": num("MATCHUP_FTM"), "fta": num("MATCHUP_FTA")})
    return out


def season_matchups(client, player_id: int, season: str, current: str) -> tuple[list[dict], str | None]:
    """(rows, note). A finished season is fetched once. If the NBA site fails, the saved
    copy is used with a note."""
    with get_db() as conn:
        hit = conn.execute("SELECT fetched_at, body FROM nba_matchups WHERE player_id = ? AND season = ?",
                           (player_id, season)).fetchone()
    if hit:
        age = datetime.now(timezone.utc) - datetime.fromisoformat(hit["fetched_at"])
        if season != current or age < REFETCH:
            return json.loads(hit["body"]), None
    try:
        rows = _rows(client.matchups(player_id, season))
    except SourceError as e:
        if hit:
            return json.loads(hit["body"]), f"Couldn't update from the NBA site ({e}). Showing the saved copy."
        raise
    with get_db() as conn:
        conn.execute("INSERT OR REPLACE INTO nba_matchups (player_id, season, fetched_at, body) VALUES (?, ?, ?, ?)",
                     (player_id, season, utcnow(), json.dumps(rows)))
    return rows, None


def against(rows: list[dict], defenders: dict[int, str], starters: set[int]) -> list[dict]:
    """Keep the defenders on tonight's opponent, most time guarding him first."""
    out = []
    for r in rows:
        if r["def_player_id"] in defenders and r["seconds"] > 0:
            out.append({**r, "minutes": round(r["seconds"] / 60, 1), "starting": r["def_player_id"] in starters})
    out.sort(key=lambda r: -r["seconds"])
    return out
