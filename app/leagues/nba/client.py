"""Talks to stats.nba.com (through the nba_api library). Nothing else does.

stats.nba.com is free but touchy: it can be slow, throttle, or briefly refuse
scripts. So every call has a timeout, a few retries with growing waits, and a
short pause between calls so we don't hammer it.
"""
import time

import pandas as pd
from nba_api.stats.endpoints import (leaguedashptstats, leagueseasonmatchups, leaguedashteamstats, leaguegamelog, leaguehustlestatsplayer, playergamelogs,
                                     playerindex, scheduleleaguev2, shotchartdetail)
from nba_api.stats.static import teams as static_teams

from app.leagues.base import SourceError
from app.leagues.nba import espn


class NBAStatsClient:
    def __init__(self, timeout: int = 30, retries: int = 3, pause: float = 0.6):
        self.timeout = timeout
        self.retries = retries
        self.pause = pause

    def _call(self, label: str, make_request) -> pd.DataFrame:
        last_error = None
        for attempt in range(self.retries):
            try:
                df = make_request().get_data_frames()[0]
                time.sleep(self.pause)
                return df
            except Exception as e:  # network errors, timeouts, bad JSON…
                last_error = e
                if attempt < self.retries - 1:
                    time.sleep(2 * (attempt + 1))
        raise SourceError(f"{label}: {_short(last_error)}")

    # ───── endpoints ─────

    def teams(self) -> list[dict]:
        """Bundled with nba_api, so this works offline."""
        return static_teams.get_teams()

    def game_log(self, season: str, season_type: str, mode: str,
                 date_from: str | None = None) -> pd.DataFrame:
        """mode 'P' = one row per player-game, 'T' = one row per team-game.
        date_from is MM/DD/YYYY (only fetch games on/after that date)."""
        return self._call(
            f"{season} {season_type} {'player' if mode == 'P' else 'team'} game log",
            lambda: leaguegamelog.LeagueGameLog(
                season=season,
                season_type_all_star=season_type,
                player_or_team_abbreviation=mode,
                date_from_nullable=date_from or "",
                timeout=self.timeout,
            ),
        )

    def player_index(self, season: str) -> pd.DataFrame:
        return self._call(
            f"{season} player list",
            lambda: playerindex.PlayerIndex(season=season, timeout=self.timeout),
        )

    def shot_chart(self, player_id: int, season: str, season_type: str) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Every field-goal attempt for one player-season, plus league averages by zone."""
        last_error = None
        for attempt in range(self.retries):
            try:
                r = shotchartdetail.ShotChartDetail(
                    team_id=0, player_id=player_id, season_nullable=season,
                    season_type_all_star=season_type, context_measure_simple="FGA", timeout=self.timeout)
                frames = r.get_data_frames()
                time.sleep(self.pause)
                return frames[0], frames[1]
            except Exception as e:
                last_error = e
                if attempt < self.retries - 1:
                    time.sleep(2 * (attempt + 1))
        raise SourceError(f"{season} shot chart: {_short(last_error)}")

    def team_ratings(self, season: str) -> pd.DataFrame:
        """Defensive rating and pace for all 30 teams, regular season."""
        return self._call(
            f"{season} team ratings",
            lambda: leaguedashteamstats.LeagueDashTeamStats(
                season=season, measure_type_detailed_defense="Advanced", timeout=self.timeout),
        )

    def team_paint(self, season: str) -> pd.DataFrame:
        """OPP_PTS_PAINT: points in the paint allowed per game, regular season."""
        return self._call(
            f"{season} points in the paint",
            lambda: leaguedashteamstats.LeagueDashTeamStats(
                season=season, measure_type_detailed_defense="Misc", per_mode_detailed="PerGame", timeout=self.timeout),
        )

    def depth_positions(self, team: str) -> dict[int, str]:
        """{player id: PG / SG / SF / PF / C} for one team. From ESPN, not the NBA."""
        return espn.depth_positions(team)

    # Past player lines, also from ESPN (see past_lines.py).
    def espn_player_ids(self, teams: list[str]) -> dict[str, int]:
        return espn.player_ids(teams)

    def espn_events(self, game_date: str) -> dict[frozenset, str]:
        return espn.events_on(game_date)

    def espn_lines(self, event_id: str) -> dict[str, dict[str, dict]]:
        return espn.past_prop_lines(event_id)

    def usage(self, season: str, season_type: str) -> pd.DataFrame:
        """USG% for every player-game of a season (one request)."""
        return self._call(
            f"{season} usage",
            lambda: playergamelogs.PlayerGameLogs(
                season_nullable=season, season_type_nullable=season_type,
                measure_type_player_game_logs_nullable="Advanced", timeout=self.timeout),
        )

    def tracking(self, measure: str, season: str, season_type: str, game_date: str) -> pd.DataFrame:
        """One night of tracking stats, one row per player. measure: Passing, Possessions,
        Rebounding or Hustle. game_date is YYYY-MM-DD."""
        y, m, d = game_date.split("-")
        day = f"{m}/{d}/{y}"
        common = dict(season=season, season_type_all_star=season_type,
                      date_from_nullable=day, date_to_nullable=day, timeout=self.timeout)
        if measure == "Hustle":
            make = lambda: leaguehustlestatsplayer.LeagueHustleStatsPlayer(per_mode_time="Totals", **common)  # noqa: E731
        else:
            make = lambda: leaguedashptstats.LeagueDashPtStats(  # noqa: E731
                player_or_team="Player", pt_measure_type=measure, per_mode_simple="Totals", **common)
        return self._call(f"{game_date} {measure.lower()} stats", make)

    def matchups(self, player_id: int, season: str) -> pd.DataFrame:
        """Every defender who guarded this player in a regular season, with totals."""
        return self._call(
            f"{season} matchups",
            lambda: leagueseasonmatchups.LeagueSeasonMatchups(
                season=season, off_player_id_nullable=player_id, per_mode_simple="Totals", timeout=self.timeout),
        )

    def schedule(self, season: str) -> pd.DataFrame:
        return self._call(
            f"{season} schedule",
            lambda: scheduleleaguev2.ScheduleLeagueV2(season=season, timeout=self.timeout),
        )


def _short(err: Exception | None) -> str:
    """Turn a long technical error into something readable in the UI."""
    if err is None:
        return "unknown error"
    text = str(err)
    if "timed out" in text.lower() or "timeout" in type(err).__name__.lower():
        return "the NBA stats site timed out"
    if "Max retries" in text or "ConnectionError" in type(err).__name__ or "NameResolution" in text:
        return "couldn't connect (are you offline?)"
    if "Expecting value" in text:
        return "the NBA stats site returned an empty/blocked response"
    return text[:160]
