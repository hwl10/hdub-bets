"""NBA player detail for one game: chart games, hit rates, filters, teammates-out and
defense vs position, all for the selected prop and line.

GET /api/nba/games/{game_id}/players/{player_id}/detail
    ?prop=pts&line=25.5&venue=all|home|away&opp=BOS&min_usage=20&without=1,2&with=3
    &stats=minutes:27:37,margin:-5:10,b2b:1:1   (stat and split ranges, both ends included)

Windows (after filters): L5 / L10 / L20 / Season are this season; H2H is vs this
game's opponent over this season and last.
"""
from datetime import date, timedelta
from statistics import mean

from fastapi import APIRouter, HTTPException, Query

from app.analysis.dvp import rank_defense, tier
from app.analysis.splits import attach_teammates, filter_games, summary, teammate_rows, teammate_split
from app.db.database import get_db
from app.leagues.nba import defense as nba_defense
from app.leagues.nba import shots as nba_shots
from app.leagues.nba import similar as nba_similar
from app.leagues.nba.sync import seasons_to_track
from app.props.nba import (NBA_BLOWOUT, NBA_GAME_SPLITS, NBA_HEADER_STATS, NBA_PROPS, NBA_RANGE_KEYS,
                           NBA_SPLIT_FLAGS, NBA_STAT_FILTERS, game_box, prop_sql)

router = APIRouter(prefix="/api/nba", tags=["nba-api"])
TEAMMATES_SHOWN = 10
_dvp_cache: dict[tuple, dict] = {}


def _ids(s: str) -> set[str]:
    return {x.strip() for x in (s or "").split(",") if x.strip()}


def _ranges(s: str) -> dict[str, tuple[float, float]]:
    """'minutes:27:37,fga:10:20' → {'minutes': (27, 37), 'fga': (10, 20)}"""
    out = {}
    for part in filter(None, (s or "").split(",")):
        try:
            key, lo, hi = part.split(":")
            out[key] = (float(lo), float(hi))
        except ValueError:
            raise HTTPException(400, "stats must look like minutes:27:37") from None
        if key not in NBA_RANGE_KEYS:
            raise HTTPException(400, f"Unknown stat '{key}'")
    return out


def attach_game_splits(conn, games: list[dict], season: str) -> None:
    """Adds margin (his team's), total, no_blowout, b2b (2nd night) and b2b_first to each game."""
    plays = set()
    for r in conn.execute("SELECT home_team, away_team, game_date FROM nba_games "
                          "WHERE season = ? AND status != 'postponed'", (season,)):
        plays |= {(r["home_team"], r["game_date"]), (r["away_team"], r["game_date"])}
    for g in games:
        home, away, day = g["home_score"], g["away_score"], date.fromisoformat(g["game_date"])
        known = home is not None and away is not None
        g["margin"] = (home - away) * (1 if g["is_home"] else -1) if known else None
        g["total"] = home + away if known else None
        g["no_blowout"] = int(abs(g["margin"]) < NBA_BLOWOUT) if known else None
        g["b2b"] = int((g["team"], (day - timedelta(days=1)).isoformat()) in plays)
        g["b2b_first"] = int((g["team"], (day + timedelta(days=1)).isoformat()) in plays)


def dvp_table(conn, prop: str, pos_group: str, season: str) -> dict[str, tuple[float, int]]:
    """{defense team: (avg allowed per game to this position, games)} for this season."""
    version = conn.execute("SELECT COUNT(*) FROM nba_player_games").fetchone()[0]
    key = (prop, pos_group, season, version)
    if key not in _dvp_cache:
        rows = conn.execute(
            f"""SELECT def_team, AVG(allowed) avg_allowed, COUNT(*) games FROM (
                  SELECT pg.game_id, pg.opponent def_team, SUM({prop_sql(prop)}) allowed
                  FROM nba_player_games pg
                  JOIN nba_players p ON p.player_id = pg.player_id
                  JOIN nba_games g ON g.game_id = pg.game_id
                  WHERE g.season = ? AND g.season_type = 'regular' AND p.pos_group = ?
                  GROUP BY pg.game_id, pg.opponent)
                GROUP BY def_team""", (season, pos_group)).fetchall()
        _dvp_cache[key] = {r["def_team"]: (r["avg_allowed"], r["games"]) for r in rows}
    return _dvp_cache[key]


def window_stats(games: list[dict], line: float | None) -> dict:
    return summary([g["value"] for g in games], line)


@router.get("/games/{game_id}/players/{player_id}/detail")
def player_detail(game_id: str, player_id: int, prop: str = "pts", line: float | None = None,
                  venue: str = "all", opp: str = "", min_usage: float = 0,
                  without: str = "", with_: str = Query("", alias="with"), stats: str = ""):
    return _detail(game_id, player_id, prop, line, venue, opp, min_usage, _ids(without), _ids(with_),
                   _ranges(stats))


def _detail(game_id, player_id, prop, line, venue, opp, min_usage, without, with_, ranges):
    if prop not in NBA_PROPS:
        raise HTTPException(400, f"Unknown prop '{prop}'")
    if venue not in ("all", "home", "away"):
        raise HTTPException(400, "venue must be all, home or away")
    _, current = seasons_to_track(date.today())
    last_season = current   # stats use THIS season only; last season stays saved
    expr = prop_sql(prop)
    mate_expr = prop_sql("pts") if NBA_PROPS[prop].get("yes_no") else expr     # teammates' averages in the game box
    with get_db() as conn:
        game = conn.execute("SELECT * FROM nba_games WHERE game_id = ?", (game_id,)).fetchone()
        player = conn.execute("SELECT * FROM nba_players WHERE player_id = ?", (player_id,)).fetchone()
        if not game or not player:
            raise HTTPException(404, "Game or player not found")
        game, player = dict(game), dict(player)
        team = player["team_abbr"]
        game_opp = game["home_team"] if game["away_team"] == team else game["away_team"]

        games = [dict(r) for r in conn.execute(
            f"""SELECT pg.game_id, g.game_date, g.season, pg.team, pg.opponent, pg.is_home,
                       pg.minutes AS usage, {expr} AS value, pg.minutes, pg.pts, pg.reb, pg.ast,
                       pg.fg3m, pg.fgm, pg.fga, pg.fg3a, pg.ftm, pg.fta, pg.oreb, pg.dreb, pg.pf, pg.stl, pg.blk,
                       g.home_score, g.away_score, t.potential_ast, t.passes, t.touches,
                       t.reb_chances, t.deflections, t.contested_2pt, u.usg
                FROM nba_player_games pg JOIN nba_games g ON g.game_id = pg.game_id
                LEFT JOIN nba_tracking t ON t.game_date = g.game_date AND t.player_id = pg.player_id
                LEFT JOIN nba_usage u ON u.game_id = pg.game_id AND u.player_id = pg.player_id
                WHERE pg.player_id = ? AND g.season IN (?, ?) AND g.status = 'final'
                ORDER BY g.game_date DESC""", (player_id, last_season, current))]

        # Teammates: current roster, biggest roles first (includes long-term injured players,
        # whose minutes come from earlier games for this team).
        mates = conn.execute(
            f"""SELECT p.player_id, p.name, p.position, AVG(pg.minutes) usage, AVG({mate_expr}) avg_value, COUNT(*) gp
               FROM nba_players p
               JOIN nba_player_games pg ON pg.player_id = p.player_id AND pg.team = p.team_abbr
               JOIN nba_games g ON g.game_id = pg.game_id
               WHERE p.team_abbr = ? AND p.roster_status = 'active' AND p.player_id != ?
                 AND g.season IN (?, ?)
               GROUP BY p.player_id HAVING gp >= 3 ORDER BY usage DESC LIMIT ?""",
            (team, player_id, last_season, current, TEAMMATES_SHOWN)).fetchall()
        mate_info = {str(m["player_id"]): {"name": m["name"], "position": m["position"],
                                           "usage": round(m["usage"] or 0, 1)} for m in mates}
        mate_avg = {str(m["player_id"]): round(m["avg_value"], 1) for m in mates}
        mate_games: dict[str, list[dict]] = {tid: [] for tid in mate_info}
        if mate_info:
            for r in conn.execute(
                    f"""SELECT pg.player_id, pg.game_id, g.game_date, pg.team
                        FROM nba_player_games pg JOIN nba_games g ON g.game_id = pg.game_id
                        WHERE pg.player_id IN ({','.join('?' * len(mate_info))}) AND g.season IN (?, ?)""",
                    (*[int(t) for t in mate_info], last_season, current)):
                mate_games[str(r["player_id"])].append(dict(r))

        attach_game_splits(conn, games, current)
        vs_pos = dvp_table(conn, prop, player["pos_group"], current) if player.get("pos_group") else {}
        exact = conn.execute("SELECT position FROM nba_positions WHERE player_id = ?", (player_id,)).fetchone()
        pos, allowed = (exact["position"], nba_defense.vs_position(conn, prop, exact["position"], current)) if exact \
            else (player["pos_group"], {t: avg for t, (avg, _) in vs_pos.items()})
        defense = nba_defense.box(conn, prop, game_opp, current, pos, allowed)
        dvp = rank_defense(vs_pos, game_opp)

    attach_teammates(games, mate_games, current_team=team)
    for g in games:
        g["fg_pct"] = round(100 * g["fgm"] / g["fga"], 1) if g["fga"] else None
        if g["minutes"] is not None:
            g["minutes"] = round(g["minutes"])
    base_filters = dict(venue=venue, opponent=opp or None, min_usage=min_usage or None, ranges=ranges)
    filtered = filter_games(games, **base_filters, without=without, with_=with_)

    cur = [g for g in filtered if g["season"] == current]
    h2h = [g for g in filtered if g["opponent"] == game_opp]
    windows = {"l5": cur[:5], "l10": cur[:10], "l20": cur[:20], "season": cur, "h2h": h2h}

    season_games = [g for g in games if g["season"] == current]
    header = [{"label": lbl,
               "avg": round(mean(g[col] or 0 for g in season_games), 1) if season_games else None}
              for col, lbl in NBA_HEADER_STATS]

    for g in filtered:
        g["out_names"] = [mate_info[t]["name"] for t in mate_info if t in g["out"]]
        g["out_avg"] = sorted(({"name": mate_info[t]["name"], "avg": mate_avg[t]} for t in mate_info if t in g["out"]),
                              key=lambda m: -m["avg"])
        g["info"] = game_box(prop, g)
        g["label"] = g["game_date"][5:].replace("-", "/")
        g["box"] = (f"{round(g['minutes'] or 0)} min · {g['pts']} pts · {g['reb']} reb · {g['ast']} ast · "
                    f"{g['fg3m']}/{g['fg3a']} 3PT · {g['fgm']}/{g['fga']} FG")

    split = None
    if without or with_:
        ids = without or with_
        pool = filter_games(games, **base_filters)
        split = {"ids": sorted(ids), "names": [mate_info.get(t, {}).get("name", t) for t in sorted(ids)],
                 **teammate_split(pool, set(ids), line)}

    return {
        "player": {"player_id": player_id, "name": player["name"], "team": team,
                   "position": player["position"], "pos_group": player["pos_group"]},
        "prop": {"key": prop, "label": NBA_PROPS[prop]["label"], "short": NBA_PROPS[prop]["short"]},
        "line": line,
        "opponent": game_opp,
        "header": header,
        "windows": {k: window_stats(v, line) for k, v in windows.items()},
        "window_games": {k: [g["game_id"] for g in v] for k, v in windows.items()},
        "games": [{k: g[k] for k in ("game_id", "game_date", "label", "season", "opponent", "is_home",
                                     "value", "minutes", "box", "out_names", "out_avg", "info", *NBA_RANGE_KEYS)} for g in filtered],
        "total_games": len(games),
        "stat_filters": [{"key": k, "label": lbl, "split": k in NBA_GAME_SPLITS}
                         for k, lbl in (NBA_GAME_SPLITS | NBA_STAT_FILTERS).items()],
        "split_flags": [{"key": k, "label": lbl, "tip": tip} for k, (lbl, tip) in NBA_SPLIT_FLAGS.items()],
        # Every game this season, before filters: for the slider limits and season averages.
        "season_stats": [{"game_id": g["game_id"], **{k: g[k] for k in NBA_RANGE_KEYS}} for g in season_games],
        "opponents": sorted({g["opponent"] for g in games}),
        "teammates": teammate_rows(games, mate_info, base_filters=base_filters, without=without, with_=with_),
        "split": split,
        "without": sorted(without),
        "with": sorted(with_),
        "defense": defense,
        "dvp": dvp and {**dvp, "pos": player["pos_group"], "tier": tier(dvp["rank"], dvp["of"]),
                        "season": current},
        "usage": {"key": "minutes", "label": "Minutes", "unit": "min"},
        "notes": {"windows": "All windows use this season's games only.",
                  "dvp": "Per game, the stat added up for every opposing player at this position "
                         "(G / F / C), averaged per defense. Rank 1 allows the most."},
    }


@router.get("/games/{game_id}/players/{player_id}/similar")
def similar_players(game_id: str, player_id: int, prop: str = "pts"):
    """How similar players did against this game's opponent this season."""
    if prop not in NBA_PROPS:
        raise HTTPException(400, f"Unknown prop '{prop}'")
    _, current = seasons_to_track(date.today())
    with get_db() as conn:
        game = conn.execute("SELECT home_team, away_team FROM nba_games WHERE game_id = ?", (game_id,)).fetchone()
        player = conn.execute("SELECT team_abbr FROM nba_players WHERE player_id = ?", (player_id,)).fetchone()
        if not game or not player:
            raise HTTPException(404, "Game or player not found")
        opp = game["home_team"] if game["away_team"] == player["team_abbr"] else game["away_team"]
        return {"similar": nba_similar.box(conn, player_id, prop, opp, current, game_id)}


@router.get("/games/{game_id}/players/{player_id}/shots")
def player_shots(game_id: str, player_id: int):
    """Every shot this player took (this season only), for the shot chart.

    The page keeps only the shots from the games in the selected window / filters
    (the same games as the bar chart), so this returns them all with their game id.
    Fetched from stats.nba.com the first time and when he has played since; saved after.
    """
    _, current = seasons_to_track(date.today())
    last_season = current   # stats use THIS season only; last season stays saved
    seasons = [current]
    notes = nba_shots.ensure(player_id, seasons, current)
    shots, league = nba_shots.load(player_id, seasons)
    return {"shots": shots, "league": league, "notes": notes}
