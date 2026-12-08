"""NBA data sync: downloads from stats.nba.com and saves into the nba_* tables.

How "only fetch what's new" works:
  • Last season: downloaded once. When every part succeeds it's marked complete
    in sync_log and never fetched again.
  • Current season: game logs are requested from (latest stored game date - 1 day),
    so a normal refresh is a handful of quick requests.
  • Player list (team/position) and the schedule are small and refreshed each time.

Each step is wrapped so one failure (e.g. stats.nba.com timing out) never wipes
or blocks the data we already have. Failures are recorded in sync_log and shown in the UI.
"""
import math
from datetime import date, datetime, timedelta

import pandas as pd

from app.db.database import get_db, is_complete, log_sync, upsert, utcnow
from app.leagues.base import DatasetResult, Progress, SourceError
from app.leagues.common import clean_int, normalize_name  # noqa: F401 (re-exported)
from app.leagues.nba import past_lines, tracking
from app.leagues.nba.client import NBAStatsClient

LEAGUE = "nba"

# stats.nba.com season-type names → what we store
SEASON_TYPES = {"Regular Season": "regular", "PlayIn": "playin", "Playoffs": "playoffs"}

# 3rd digit of an NBA game id tells the game type: 0022600312 → '2' = regular season
GAME_ID_TYPES = {"2": "regular", "4": "playoffs", "5": "playin"}

STAT_COLUMNS = {  # nba_api column → our column
    "PTS": "pts", "REB": "reb", "AST": "ast", "FG3M": "fg3m", "FG3A": "fg3a",
    "STL": "stl", "BLK": "blk", "TOV": "tov", "OREB": "oreb", "DREB": "dreb",
    "FGM": "fgm", "FGA": "fga", "FTM": "ftm", "FTA": "fta", "PF": "pf",
    "PLUS_MINUS": "plus_minus",
}


# ───────────── seasons ─────────────

def season_label(start_year: int) -> str:
    return f"{start_year}-{str(start_year + 1)[-2:]}"   # 2026 → "2026-27"


def current_season_start(today: date) -> int:
    """NBA seasons start in October. From September on, we treat the new season as current."""
    return today.year if today.month >= 9 else today.year - 1


def seasons_to_track(today: date) -> tuple[str, str]:
    """(last season, current season)"""
    cur = current_season_start(today)
    return season_label(cur - 1), season_label(cur)


# ───────────── small parsing helpers ─────────────

def pos_group(position: str | None) -> str | None:
    """NBA lists G, F, C or hybrids like 'G-F'. Hybrids use the first-listed position."""
    if not position or not isinstance(position, str):
        return None
    first = position.strip()[:1].upper()
    return first if first in ("G", "F", "C") else None


def parse_matchup(matchup: str) -> tuple[bool, str]:
    """'BOS vs. NYK' → (home, 'NYK');  'BOS @ NYK' → (away, 'NYK')."""
    if " vs. " in matchup:
        return True, matchup.split(" vs. ")[1].strip()
    return False, matchup.split(" @ ")[1].strip()


def parse_minutes(value) -> float | None:
    """Minutes come as a number, or sometimes 'MM:SS'."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if isinstance(value, str):
        if ":" in value:
            m, s = value.split(":")
            return round(int(m) + int(s) / 60, 2)
        return float(value) if value.strip() else None
    return float(value)


# ───────────── row builders ─────────────

def player_game_rows(df: pd.DataFrame) -> list[dict]:
    rows = []
    for r in df.to_dict("records"):
        is_home, opp = parse_matchup(r["MATCHUP"])
        row = {
            "game_id": str(r["GAME_ID"]),
            "player_id": int(r["PLAYER_ID"]),
            "team_id": int(r["TEAM_ID"]),
            "team": r["TEAM_ABBREVIATION"],
            "opponent": opp,
            "is_home": int(is_home),
            "minutes": parse_minutes(r.get("MIN")),
        }
        for src, dst in STAT_COLUMNS.items():
            row[dst] = clean_int(r.get(src))
        rows.append(row)
    return rows


def players_from_log(df: pd.DataFrame) -> list[dict]:
    """Basic player rows (name + team of their latest game) so every logged player exists."""
    latest = df.sort_values("GAME_DATE").drop_duplicates("PLAYER_ID", keep="last")
    return [
        {
            "player_id": int(r["PLAYER_ID"]),
            "name": r["PLAYER_NAME"],
            "name_search": normalize_name(r["PLAYER_NAME"]),
            "team_id": int(r["TEAM_ID"]),
            "team_abbr": r["TEAM_ABBREVIATION"],
            "updated_at": utcnow(),
        }
        for r in latest.to_dict("records")
    ]


def game_rows_from_team_log(df: pd.DataFrame, season: str, season_type: str) -> list[dict]:
    """The team log has 2 rows per game (one per team). Combine into one game row."""
    games = {}
    for r in df.to_dict("records"):
        gid = str(r["GAME_ID"])
        is_home, _ = parse_matchup(r["MATCHUP"])
        g = games.setdefault(gid, {
            "game_id": gid, "season": season, "season_type": season_type,
            "game_date": str(r["GAME_DATE"])[:10], "game_time_utc": None,
            "home_team_id": None, "away_team_id": None, "home_team": None, "away_team": None,
            "home_score": None, "away_score": None, "status": "final",
        })
        side = "home" if is_home else "away"
        g[f"{side}_team_id"] = int(r["TEAM_ID"])
        g[f"{side}_team"] = r["TEAM_ABBREVIATION"]
        g[f"{side}_score"] = clean_int(r.get("PTS"))
    return list(games.values())


def game_rows_from_schedule(df: pd.DataFrame, season: str) -> list[dict]:
    status_map = {1: "scheduled", 2: "live", 3: "final"}
    rows = []
    for r in df.to_dict("records"):
        gid = str(r["gameId"])
        season_type = GAME_ID_TYPES.get(gid[2:3])
        if not season_type:   # preseason, All-Star, etc.
            continue
        status = status_map.get(int(r["gameStatus"]), "scheduled")
        if str(r.get("postponedStatus", "N")).upper() == "Y":
            status = "postponed"
        has_score = status in ("live", "final")
        rows.append({
            "game_id": gid, "season": season, "season_type": season_type,
            "game_date": str(r["gameDateEst"])[:10],
            "game_time_utc": r.get("gameDateTimeUTC"),
            "home_team_id": clean_int(r["homeTeam_teamId"]),
            "away_team_id": clean_int(r["awayTeam_teamId"]),
            "home_team": r["homeTeam_teamTricode"], "away_team": r["awayTeam_teamTricode"],
            "home_score": clean_int(r["homeTeam_score"]) if has_score else None,
            "away_score": clean_int(r["awayTeam_score"]) if has_score else None,
            "status": status,
        })
    return rows


def player_index_rows(df: pd.DataFrame) -> list[dict]:
    rows = []
    for r in df.to_dict("records"):
        name = f"{r['PLAYER_FIRST_NAME']} {r['PLAYER_LAST_NAME']}".strip()
        team_id = clean_int(r.get("TEAM_ID"))
        rows.append({
            "player_id": int(r["PERSON_ID"]),
            "name": name,
            "name_search": normalize_name(name),
            "position": r.get("POSITION") or None,
            "pos_group": pos_group(r.get("POSITION")),
            "team_id": team_id or None,
            "team_abbr": r.get("TEAM_ABBREVIATION") or None,
            "roster_status": "active" if r.get("ROSTER_STATUS") in (1, 1.0, "1") else None,
            "updated_at": utcnow(),
        })
    return rows


# ───────────── the sync itself ─────────────

class NBASync:
    def __init__(self, client: NBAStatsClient | None = None, today: date | None = None):
        self.client = client or NBAStatsClient()
        self.today = today or date.today()
        self.last_season, self.current_season = seasons_to_track(self.today)

    def run(self, progress: Progress = lambda msg: None) -> list[DatasetResult]:
        results = [self._teams()]

        # Last season (once), then current season (incremental).
        if is_complete(LEAGUE, "gamelogs", self.last_season):
            results.append(DatasetResult("gamelogs", self.last_season, ok=True, skipped=True,
                                         message="Finished season, already saved"))
        else:
            results.append(self._game_logs(self.last_season, progress, incremental=False))
        results.append(self._game_logs(self.current_season, progress, incremental=True))

        # Player list: last season only until it has worked once, then current season each time.
        if not is_complete(LEAGUE, "players", self.last_season):
            results.append(self._players(self.last_season, progress, mark_complete=True))
        results.append(self._players(self.current_season, progress))

        results.append(self._schedule(self.current_season, progress))
        results.append(self._team_ratings(self.current_season, progress))
        results.append(self._positions(progress))
        results.append(self._usage(self.current_season, progress))
        results.append(self._past_lines(self.current_season, progress))
        results.append(self._tracking(self.current_season, progress))
        return results

    # Each step: fetch → save → log. Errors are caught here, never raised.
    def _step(self, dataset: str, season: str, work, complete: bool = False) -> DatasetResult:
        try:
            rows, note = work()
            log_sync(LEAGUE, dataset, season, ok=True, rows=rows, message=note, complete=complete)
            return DatasetResult(dataset, season, ok=True, rows=rows, message=note)
        except SourceError as e:
            msg = str(e)
        except Exception as e:  # unexpected data shape etc. Keep going, but report it.
            msg = f"Unexpected error: {type(e).__name__}: {e}"[:200]
        log_sync(LEAGUE, dataset, season, ok=False, message=msg)
        return DatasetResult(dataset, season, ok=False, message=msg)

    def _teams(self) -> DatasetResult:
        def work():
            rows = [{"team_id": t["id"], "abbr": t["abbreviation"], "name": t["full_name"],
                     "city": t["city"], "nickname": t["nickname"]} for t in self.client.teams()]
            with get_db() as conn:
                upsert(conn, "nba_teams", rows, ["team_id"])
            return len(rows), ""
        return self._step("teams", "", work)

    def _season_types_for(self, season: str) -> list[str]:
        """Skip play-in/playoff requests for the current season until April."""
        if season == self.last_season:
            return list(SEASON_TYPES)
        end_year = int(season[:4]) + 1
        if self.today >= date(end_year, 4, 1):
            return list(SEASON_TYPES)
        return ["Regular Season"]

    def _game_logs(self, season: str, progress: Progress, incremental: bool) -> DatasetResult:
        def work():
            date_from = self._resume_date(season) if incremental else None
            total = 0
            for st_name in self._season_types_for(season):
                st = SEASON_TYPES[st_name]
                progress(f"Downloading {season} {st_name.lower()} games…")
                team_df = self.client.game_log(season, st_name, "T", date_from)
                player_df = self.client.game_log(season, st_name, "P", date_from)
                with get_db() as conn:
                    if not team_df.empty:
                        upsert(conn, "nba_games",
                               game_rows_from_team_log(team_df, season, st), ["game_id"])
                    if not player_df.empty:
                        upsert(conn, "nba_players", players_from_log(player_df), ["player_id"],
                               update_cols=["name", "name_search"])
                        total += upsert(conn, "nba_player_games",
                                        player_game_rows(player_df), ["game_id", "player_id"])
            note = f"new/updated since {date_from}" if date_from else "full season"
            return total, note
        return self._step("gamelogs", season, work, complete=not incremental)

    def _resume_date(self, season: str) -> str | None:
        """Latest saved game date for this season, minus a day (catches late stat corrections)."""
        with get_db() as conn:
            row = conn.execute(
                """SELECT MAX(g.game_date) AS d FROM nba_games g
                   JOIN nba_player_games pg ON pg.game_id = g.game_id
                   WHERE g.season = ?""", (season,)).fetchone()
        if not row or not row["d"]:
            return None
        d = datetime.strptime(row["d"], "%Y-%m-%d").date() - timedelta(days=1)
        return d.strftime("%m/%d/%Y")

    def _players(self, season: str, progress: Progress, mark_complete: bool = False) -> DatasetResult:
        def work():
            progress(f"Updating {season} player list (teams & positions)…")
            rows = player_index_rows(self.client.player_index(season))
            with get_db() as conn:
                if season == self.current_season:
                    # Only current rosters count as "active"; reset before re-marking.
                    conn.execute("UPDATE nba_players SET roster_status = NULL")
                upsert(conn, "nba_players", rows, ["player_id"])
            return len(rows), ""
        return self._step("players", season, work, complete=mark_complete)

    def _team_ratings(self, season: str, progress: Progress) -> DatasetResult:
        def work():
            progress(f"Updating {season} team defense and pace…")
            with get_db() as conn:
                abbr = {r["team_id"]: r["abbr"] for r in conn.execute("SELECT team_id, abbr FROM nba_teams")}
            paint = {int(r["TEAM_ID"]): r["OPP_PTS_PAINT"] for r in self.client.team_paint(season).to_dict("records")}
            rows = [{"season": season, "team": abbr[int(r["TEAM_ID"])], "def_rating": r["DEF_RATING"], "pace": r["PACE"],
                     "paint_allowed": paint.get(int(r["TEAM_ID"]))}
                    for r in self.client.team_ratings(season).to_dict("records") if int(r["TEAM_ID"]) in abbr]
            with get_db() as conn:
                upsert(conn, "nba_team_ratings", rows, ["season", "team"])
            return len(rows), ""
        return self._step("team_ratings", season, work)

    def _positions(self, progress: Progress) -> DatasetResult:
        """Once a day: it's one request per team and depth charts rarely change."""
        with get_db() as conn:
            last = conn.execute("SELECT MAX(updated_at) d FROM nba_positions").fetchone()["d"]
            teams = [r["abbr"] for r in conn.execute("SELECT abbr FROM nba_teams")]
        if last and last[:10] == utcnow()[:10]:
            return DatasetResult("positions", "", ok=True, skipped=True, message="Up to date")

        def work():
            progress("Updating player positions…")
            found = {}
            for t in teams:
                found.update(self.client.depth_positions(t))
            with get_db() as conn:
                upsert(conn, "nba_positions", [{"player_id": i, "position": p, "updated_at": utcnow()}
                                               for i, p in found.items()], ["player_id"])
            return len(found), ""
        return self._step("positions", "", work)

    def _past_lines(self, season: str, progress: Progress) -> DatasetResult:
        games = past_lines.due_games(season)
        if not games:
            return DatasetResult("past_lines", season, ok=True, skipped=True, message="Up to date")

        def work():
            return past_lines.fetch(self.client, games, progress, self.today), f"{len(games)} games"
        return self._step("past_lines", season, work)

    def _usage(self, season: str, progress: Progress) -> DatasetResult:
        def work():
            progress(f"Updating {season} usage rates…")
            rows = []
            for st_name in self._season_types_for(season):
                for r in self.client.usage(season, st_name).to_dict("records"):
                    usg = r.get("USG_PCT")
                    rows.append({"game_id": str(r["GAME_ID"]), "player_id": int(r["PLAYER_ID"]),
                                 "usg": None if usg is None or usg != usg else round(usg * 100, 1)})
            with get_db() as conn:
                upsert(conn, "nba_usage", rows, ["game_id", "player_id"])
            return len(rows), ""
        return self._step("usage", season, work)

    def _tracking(self, season: str, progress: Progress) -> DatasetResult:
        """Last step, because the first run covers every night so far (a few minutes)."""
        api_names = {ours: theirs for theirs, ours in SEASON_TYPES.items()}
        nights = tracking.due_nights(season)
        if not nights:      # nothing asked for, so leave the last logged result as it is
            return DatasetResult("tracking", season, ok=True, skipped=True, message="Up to date")

        def work():
            total = 0
            for i, (game_date, season_type) in enumerate(nights, 1):
                progress(f"Downloading passes, touches and rebound chances… night {i} of {len(nights)}")
                total += tracking.fetch_night(self.client, season, api_names[season_type], game_date)
            return total, f"{len(nights)} night{'' if len(nights) == 1 else 's'} updated"
        return self._step("tracking", season, work)

    def _schedule(self, season: str, progress: Progress) -> DatasetResult:
        def work():
            progress(f"Updating {season} schedule…")
            rows = game_rows_from_schedule(self.client.schedule(season), season)
            with get_db() as conn:
                upsert(conn, "nba_games", rows, ["game_id"])
            return len(rows), ""
        return self._step("schedule", season, work)
