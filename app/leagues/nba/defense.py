"""The opponent defense box: a few numbers about tonight's opponent, each with a plain label.

- How much of the selected stat they allow per game, from our own box scores.
- Defense vs position: the part of that put up by players at the selected player's position.
- A few more that explain the selected prop (combos are split into their `PARTS`), picked from a test on three seasons.
- Overall defense (points allowed per 100 possessions) and pace, the NBA's official numbers.

side: 1 = helps the over (among the third of teams where it helps players most),
     -1 = helps the under (the third where it helps least), 0 = average.
"""
from app.props.nba import NBA_PROPS, prop_sql

NO_RATING = {"stl", "blk", "tov"}       # points allowed says little about these
POSITIONS = {"PG": "point guards", "SG": "shooting guards", "SF": "small forwards", "PF": "power forwards",
             "C": "centers", "G": "guards", "F": "forwards"}      # G / F only when ESPN has no exact position
LABELS = {"fg3m": "Threes allowed", "tov": "Turnovers forced"}


PARTS = {"pra": ("pts", "reb", "ast"), "pr": ("pts", "reb"), "pa": ("pts", "ast"), "ra": ("reb", "ast"),
         "dd": ("pts", "reb", "ast"), "td": ("pts", "reb", "ast")}


def side(values: dict[str, float], team: str) -> int:
    """Higher is always better for the over."""
    order = sorted(values, key=lambda t: -values[t])
    i, third = order.index(team), len(order) / 3
    return 1 if i < third else -1 if i >= len(order) - third else 0


def _row(label: str, values: dict[str, float], team: str, note: str = "") -> list[dict]:
    if values.get(team) is None:
        return []
    return [{"label": label, "note": note, "value": round(values[team], 1),
             "avg": round(sum(values.values()) / len(values), 1), "side": side(values, team)}]


def _allowed(conn, expr: str, season: str) -> dict[str, float]:
    """{team: total its opponents put up per game} this regular season."""
    return {r["team"]: r["v"] for r in conn.execute(
        f"""SELECT pg.opponent team, 1.0 * SUM({expr}) / COUNT(DISTINCT pg.game_id) v
            FROM nba_player_games pg JOIN nba_games g ON g.game_id = pg.game_id
            WHERE g.season = ? AND g.season_type = 'regular' AND g.status = 'final'
            GROUP BY pg.opponent""", (season,)) if r["v"] is not None}


def _own(conn, col: str, season: str) -> dict[str, float]:
    """{team: its own total per game} this regular season."""
    return {r["team"]: r["v"] for r in conn.execute(
        f"""SELECT pg.team team, 1.0 * SUM(COALESCE(pg.{col}, 0)) / COUNT(DISTINCT pg.game_id) v
            FROM nba_player_games pg JOIN nba_games g ON g.game_id = pg.game_id
            WHERE g.season = ? AND g.season_type = 'regular' AND g.status = 'final'
            GROUP BY pg.team""", (season,))}


def _allowed_row(conn, prop: str, team: str, season: str) -> list[dict]:
    return _row(LABELS.get(prop, f"{NBA_PROPS[prop]['label']} allowed"), _allowed(conn, prop_sql(prop), season), team)


def vs_position(conn, prop: str, pos: str, season: str) -> dict[str, float]:
    """{team: the stat it allows per game to PG / SG / SF / PF / C}, by players' current positions."""
    return _allowed(conn, f"CASE WHEN (SELECT position FROM nba_positions x WHERE x.player_id = pg.player_id) = '{pos}' "
                          f"THEN {prop_sql(prop)} ELSE 0 END", season)


def box(conn, prop: str, team: str, season: str, pos: str | None = None, vs_pos: dict | None = None) -> dict:
    """pos: a key of POSITIONS. vs_pos: {team: allowed per game to that position}."""
    yes_no = NBA_PROPS[prop].get("yes_no")      # too rare per team to compare, so only its parts are shown
    rows = [] if yes_no else _allowed_row(conn, prop, team, season)
    for part in PARTS.get(prop, ()):
        rows += _allowed_row(conn, part, team, season)
    if not yes_no and pos in POSITIONS and vs_pos and any(vs_pos.values()):
        # Shown as a % against the average team: the total for a whole position means little on its own.
        league = sum(vs_pos.values()) / len(vs_pos)
        rows += [{**r, "pct": round(100 * (vs_pos[team] / league - 1))}
                 for r in _row(f"Defense vs {POSITIONS[pos]}", vs_pos, team, "how much they allow vs the average team")]
    if prop == "fg3m":
        rows += _row("3PT attempts allowed", _allowed(conn, "COALESCE(pg.fg3a, 0)", season), team)
    ratings = conn.execute("SELECT team, def_rating, pace, paint_allowed FROM nba_team_ratings WHERE season = ?", (season,)).fetchall()
    if prop == "pts":
        rows += _row("Points in the paint allowed", {r["team"]: r["paint_allowed"] for r in ratings if r["paint_allowed"]}, team)
    if prop == "ast":
        rows += _row("Shots made against them", _allowed(conn, "COALESCE(pg.fgm, 0)", season), team)
    if prop == "stl":
        rows += _row("Turnovers they commit", _own(conn, "tov", season), team)
    if prop == "tov":
        rows += _row("Steals they get", _own(conn, "stl", season), team)
    if prop not in NO_RATING:
        rows += _row("Overall defense", {r["team"]: r["def_rating"] for r in ratings}, team,
                     "points allowed per 100 possessions")
    rows += _row("Pace", {r["team"]: r["pace"] for r in ratings}, team, "possessions per game")
    name = conn.execute("SELECT nickname FROM nba_teams WHERE abbr = ?", (team,)).fetchone()
    return {"team": name["nickname"] if name and name["nickname"] else team, "rows": rows}
