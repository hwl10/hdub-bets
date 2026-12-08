"""NBA games endpoints: the game list and a game's player props vs lines."""
from datetime import date, timedelta

from fastapi import APIRouter, HTTPException

from app.analysis.hitrate import summarize
from app.analysis.process import build_efficiency, build_volume
from app.db.database import get_db
from app.leagues.nba import lines as nba_lines
from app.leagues.nba import lineups as nba_lineups
from app.leagues.nba import matchups as nba_matchups
from app.leagues.nba.client import NBAStatsClient
from app.leagues.base import SourceError
from app.lines import odds_api
from app.leagues.nba.sync import seasons_to_track
from app.analysis.rotation import rotation_status
from app.leagues.common import injury_report
from app.leagues.nba.espn import espn_abbr
from app.props.nba import NBA_EFFICIENCY, NBA_PROPS, NBA_RECENT_GAMES, NBA_ROTATION, NBA_VOLUME, prop_sql

router = APIRouter(prefix="/api/nba", tags=["nba-api"])


def team_records(conn, season: str) -> dict[str, str]:
    """'BOS' → '14-6' from final regular-season games."""
    rows = conn.execute(
        """SELECT team, SUM(win) w, SUM(1 - win) l FROM (
             SELECT home_team team, home_score > away_score win FROM nba_games
               WHERE season=? AND season_type='regular' AND status='final'
             UNION ALL
             SELECT away_team, away_score > home_score FROM nba_games
               WHERE season=? AND season_type='regular' AND status='final')
           GROUP BY team""", (season, season)).fetchall()
    return {r["team"]: f"{r['w']}-{r['l']}" for r in rows}


@router.get("/games")
def games(days: int = 3):
    start = date.today()
    end = start + timedelta(days=max(1, min(days, 7)) - 1)
    _, current = seasons_to_track(start)
    with get_db() as conn:
        records = team_records(conn, current)
        rows = conn.execute(
            """SELECT g.*, ht.name home_name, at.name away_name,
                      ht.nickname home_nick, at.nickname away_nick FROM nba_games g
               LEFT JOIN nba_teams ht ON ht.team_id = g.home_team_id
               LEFT JOIN nba_teams at ON at.team_id = g.away_team_id
               WHERE g.game_date BETWEEN ? AND ?
               ORDER BY g.game_date, g.game_time_utc, g.game_id""",
            (start.isoformat(), end.isoformat())).fetchall()
    by_day: dict[str, list] = {}
    for r in rows:
        g = dict(r)
        g["home_record"] = records.get(g["home_team"])
        g["away_record"] = records.get(g["away_team"])
        by_day.setdefault(g["game_date"], []).append(g)
    days_out = []
    for i in range((end - start).days + 1):
        d = (start + timedelta(days=i)).isoformat()
        days_out.append({"date": d, "games": by_day.get(d, [])})
    return {"days": days_out}


@router.get("/games/{game_id}/props")
def game_props(game_id: str, prop: str = "pts"):
    if prop not in NBA_PROPS:
        raise HTTPException(400, f"Unknown prop '{prop}'")
    _, current = seasons_to_track(date.today())
    last_season = current   # stats use THIS season only; last season stays saved
    expr = prop_sql(prop)

    with get_db() as conn:
        game = conn.execute(
            """SELECT g.*, ht.name home_name, at.name away_name,
                      ht.nickname home_nick, at.nickname away_nick FROM nba_games g
               LEFT JOIN nba_teams ht ON ht.team_id = g.home_team_id
               LEFT JOIN nba_teams at ON at.team_id = g.away_team_id
               WHERE g.game_id = ?""", (game_id,)).fetchone()
        if not game:
            raise HTTPException(404, "Game not found")
        game = dict(game)
        teams = [game["away_team"], game["home_team"]]

        # Players currently on either roster who've played this season, busiest first.
        roster = conn.execute(
            f"""SELECT p.player_id, p.name, p.position, p.team_abbr,
                       AVG(pg.minutes) avg_min, COUNT(*) gp
                FROM nba_players p
                JOIN nba_player_games pg ON pg.player_id = p.player_id
                JOIN nba_games g ON g.game_id = pg.game_id
                WHERE p.team_abbr IN (?, ?) AND p.roster_status = 'active' AND g.season = ?
                GROUP BY p.player_id ORDER BY avg_min DESC""",
            (*teams, current)).fetchall()

    # Lines (The Odds API → ESPN fallback) + ESPN injuries. Failure never breaks the page.
    got = nba_lines.game_lines(game, prop)
    lines_by_player, injuries = got["lines"], got["injuries"]
    lines_note = " ".join(got["notes"]) or None

    with get_db() as conn:
        # The team's last 5 finished games, to tell rotation players from bench / inactive ones.
        recent_games = {t: [x["game_id"] for x in conn.execute(
            """SELECT game_id FROM nba_games WHERE (home_team = ? OR away_team = ?) AND status = 'final'
               ORDER BY game_date DESC LIMIT ?""", (t, t, NBA_ROTATION["games"]))] for t in teams}
        recent_min = {}
        for t, gids in recent_games.items():
            for x in conn.execute(f"""SELECT player_id, game_id, minutes FROM nba_player_games
                                      WHERE team = ? AND game_id IN ({','.join('?' * len(gids)) or "''"})""",
                                  (t, *gids)):
                recent_min[(x["player_id"], x["game_id"])] = x["minutes"]
        players = []
        for r in roster:
            pid, team = r["player_id"], r["team_abbr"]
            opp = teams[1] if team == teams[0] else teams[0]
            logs = conn.execute(
                f"""SELECT g.game_date, pg.opponent, pg.is_home, pg.minutes, {expr} AS value
                    FROM nba_player_games pg JOIN nba_games g ON g.game_id = pg.game_id
                    WHERE pg.player_id = ? AND g.season = ?
                    ORDER BY g.game_date DESC""", (pid, current)).fetchall()
            vs_opp = [x["value"] for x in conn.execute(
                f"""SELECT {expr} AS value FROM nba_player_games pg
                    JOIN nba_games g ON g.game_id = pg.game_id
                    WHERE pg.player_id = ? AND pg.opponent = ? AND g.season IN (?, ?)
                    ORDER BY g.game_date DESC""", (pid, opp, last_season, current))]
            values = [x["value"] for x in logs]
            line_info = lines_by_player.get(pid)
            line = line_info["line"] if line_info else 0.5 if NBA_PROPS[prop].get("yes_no") else None
            summary = summarize(values, line)
            if line is not None:
                summary["windows"]["vs_opp"] = summarize(vs_opp, line)["windows"]["season"]
            players.append({
                "player_id": pid, "name": r["name"], "team": team, "position": r["position"],
                "usage": f"{round(r['avg_min'] or 0, 1)} min", "usage_value": r["avg_min"] or 0,
                "gp": r["gp"],
                **rotation_status([recent_min.get((pid, g)) for g in recent_games[team]], r["avg_min"],
                                  min_games=NBA_ROTATION["min_games"], min_usage=NBA_ROTATION["min_minutes"],
                                  regular_usage=NBA_ROTATION["regular_minutes"]),
                "line": line_info, "injury": injuries.get(pid), **summary,
                "recent": [dict(x) for x in logs[:20]][::-1],   # oldest → newest, for the chart
            })

    return {
        "game": game,
        "prop": {"key": prop, **NBA_PROPS[prop]},
        "props": [{"key": k, "short": v["short"], "label": v["label"]} for k, v in NBA_PROPS.items()],
        "lines_note": lines_note,
        "lines_count": len(lines_by_player),
        "lines_source": got["source"],
        "lines_sources": got.get("sources") or {},
        "credits_left": got["credits_left"],
        "odds_api_enabled": odds_api.enabled(),
        "injuries": {str(k): v for k, v in injuries.items()},
        "injury_report": injury_report(injuries, _names(injuries), teams, espn_abbr),
        "players": players,
    }


def _names(injuries: dict) -> dict:
    """{player_id: {name, team_abbr}} for the injured players, from our DB."""
    if not injuries:
        return {}
    with get_db() as conn:
        return {r["player_id"]: dict(r) for r in conn.execute(
            f"SELECT player_id, name, team_abbr FROM nba_players WHERE player_id IN ({','.join('?' * len(injuries))})",
            [int(k) for k in injuries])}


@router.get("/games/{game_id}/players/{player_id}/process")
def player_process(game_id: str, player_id: int, prop: str = "pts"):
    """Volume (opportunity) and efficiency vs normal for one player, for the selected prop.

    Volume windows (L5 / L10 / season) are this season. Efficiency compares the last
    10 games to his other games this season, rates from totals.
    """
    if prop not in NBA_PROPS:
        raise HTTPException(400, f"Unknown prop '{prop}'")
    spec = NBA_PROPS[prop]
    _, current = seasons_to_track(date.today())
    last_season = current   # stats use THIS season only; last season stays saved
    with get_db() as conn:
        if not conn.execute("SELECT 1 FROM nba_games WHERE game_id = ?", (game_id,)).fetchone():
            raise HTTPException(404, "Game not found")
        rows = [dict(r) for r in conn.execute(
            """SELECT g.season, g.game_date, pg.minutes, pg.fga, pg.fgm, pg.fg3a, pg.fg3m,
                      pg.fta, pg.reb, pg.ast
               FROM nba_player_games pg JOIN nba_games g ON g.game_id = pg.game_id
               WHERE pg.player_id = ? AND g.season IN (?, ?)
               ORDER BY g.game_date DESC""", (player_id, last_season, current))]
    this_season = [r for r in rows if r["season"] == current]
    recent = this_season[:NBA_RECENT_GAMES]
    base = rows[len(recent):]          # newest-first, so everything after the recent games
    return {
        "player_id": player_id,
        "prop": prop,
        "games": len(this_season),
        "windows_note": "L5, L10 and Season are this season.",
        "volume": build_volume(this_season, len(this_season), {k: NBA_VOLUME[k] for k in spec["volume"]}),
        "efficiency_recent": f"L{NBA_RECENT_GAMES}",
        "efficiency": build_efficiency(recent, base, {k: NBA_EFFICIENCY[k] for k in spec["efficiency"]}),
    }


def _lineups(game: dict) -> tuple[list[dict], str | None]:
    """Both teams' lineup cards (away first) and a note if a source failed."""
    teams, notes = [game["away_team"], game["home_team"]], []
    try:
        official = nba_lineups.for_game(nba_lineups.daily(game["game_date"]), game["game_id"])
    except Exception:
        official = {}
        notes.append("Couldn't reach the NBA's lineup page.")
    cards = []
    for t in teams:
        try:
            depth = nba_lineups.depth_order(t)
        except Exception:
            depth = []
            notes.append(f"Couldn't load ESPN's {t} depth chart.")
        cards.append(nba_lineups.build(official.get(t, {}), depth, t))
    return cards, " ".join(notes) or None


@router.get("/games/{game_id}/lineups")
def game_lineups(game_id: str):
    """Starting fives side by side by position, then each bench in ESPN's depth-chart order."""
    with get_db() as conn:
        game = conn.execute("SELECT * FROM nba_games WHERE game_id = ?", (game_id,)).fetchone()
    if not game:
        raise HTTPException(404, "Game not found")
    cards, note = _lineups(dict(game))
    return {"teams": cards, "note": note}


@router.get("/games/{game_id}/players/{player_id}/matchups")
def player_matchups(game_id: str, player_id: int):
    """Who on tonight's opponent guarded this player, from the NBA's matchup tracking.
    This season; last season only if they haven't met yet this season."""
    last, current = seasons_to_track(date.today())
    with get_db() as conn:
        game = conn.execute("SELECT * FROM nba_games WHERE game_id = ?", (game_id,)).fetchone()
        player = conn.execute("SELECT team_abbr FROM nba_players WHERE player_id = ?", (player_id,)).fetchone()
        if not game or not player:
            raise HTTPException(404, "Game or player not found")
        game = dict(game)
        opp = game["home_team"] if game["away_team"] == player["team_abbr"] else game["away_team"]
        defenders = {r["player_id"]: r["name"] for r in conn.execute(
            "SELECT player_id, name FROM nba_players WHERE team_abbr = ? AND roster_status = 'active'", (opp,))}
    cards, _ = _lineups(game)
    opp_card = next((c for c in cards if c["team"] == opp), {})
    starters = {s["player_id"] for s in opp_card.get("starters", []) if s.get("player_id")}
    client, note, rows, season = NBAStatsClient(retries=2), None, [], current
    try:
        for season in (current, last):
            got, note = nba_matchups.season_matchups(client, player_id, season, current)
            rows = nba_matchups.against(got, defenders, starters)
            if rows:
                break
    except SourceError as e:
        note = f"Couldn't reach the NBA stats site ({e})."
    return {"team": opp, "season": season if rows else current, "this_season": season == current,
            "starters_status": opp_card.get("status"), "rows": rows, "note": note}
