"""NBA prop types: the one place that defines each prop.

- `cols`: stat columns in nba_player_games that are added up (PRA = pts + reb + ast).
- `espn`: the market name in ESPN's DraftKings feed (None = not offered there, type it in).
- `volume`: which opportunity stats the Process panel shows (keys of NBA_VOLUME).
- `efficiency`: which "running hot / cold" checks apply (keys of NBA_EFFICIENCY).

Adding a prop = adding one line here.
`yes_no` props (double-double, triple-double) are 1 / 0 per game, always against 0.5.
"""
def _tens(n: int) -> str:
    """1 when at least n of points, rebounds, assists, steals and blocks are 10+."""
    hits = " + ".join(f"(COALESCE({c}, 0) >= 10)" for c in ("pts", "reb", "ast", "stl", "blk"))
    return f"(CASE WHEN {hits} >= {n} THEN 1 ELSE 0 END)"


NBA_PROPS: dict[str, dict] = {
    "pts":  {"label": "Points",          "short": "PTS", "cols": ["pts"],               "espn": "Total Points",
             "volume": ["minutes", "fga", "fg3a", "fta"],               "efficiency": ["fg_pct", "fg3_pct"]},
    "reb":  {"label": "Rebounds",        "short": "REB", "cols": ["reb"],               "espn": "Total Rebounds",
             "volume": ["minutes", "reb"],                              "efficiency": []},
    "ast":  {"label": "Assists",         "short": "AST", "cols": ["ast"],               "espn": "Total Assists",
             "volume": ["minutes", "ast"],                              "efficiency": []},
    "fg3m": {"label": "Threes",          "short": "3PM", "cols": ["fg3m"],              "espn": "Total 3-Point Field Goals",
             "volume": ["minutes", "fg3a"],                             "efficiency": ["fg3_pct"]},
    "pra":  {"label": "Pts + Reb + Ast", "short": "PRA", "cols": ["pts", "reb", "ast"], "espn": "Total Points, Rebounds, and Assists",
             "volume": ["minutes", "fga", "fta", "reb", "ast"],         "efficiency": ["fg_pct"]},
    "pr":   {"label": "Pts + Reb",       "short": "P+R", "cols": ["pts", "reb"],        "espn": "Total Points and Rebounds",
             "volume": ["minutes", "fga", "fta", "reb"],                "efficiency": ["fg_pct"]},
    "pa":   {"label": "Pts + Ast",       "short": "P+A", "cols": ["pts", "ast"],        "espn": "Total Points and Assists",
             "volume": ["minutes", "fga", "fta", "ast"],                "efficiency": ["fg_pct"]},
    "ra":   {"label": "Reb + Ast",       "short": "R+A", "cols": ["reb", "ast"],        "espn": "Total Assists and Rebounds",
             "volume": ["minutes", "reb", "ast"],                       "efficiency": []},
    "stl":  {"label": "Steals",          "short": "STL", "cols": ["stl"],               "espn": "Total Steals",
             "volume": ["minutes"],                                     "efficiency": []},
    "blk":  {"label": "Blocks",          "short": "BLK", "cols": ["blk"],               "espn": "Total Blocks",
             "volume": ["minutes"],                                     "efficiency": []},
    "tov":  {"label": "Turnovers",       "short": "TOV", "cols": ["tov"],               "espn": None,
             "volume": ["minutes"],                                     "efficiency": []},
    "dd":   {"label": "Double-double",   "short": "DD",  "sql": _tens(2), "yes_no": True, "espn": None,
             "volume": ["minutes", "reb", "ast"],                       "efficiency": []},
    "td":   {"label": "Triple-double",   "short": "TD",  "sql": _tens(3), "yes_no": True, "espn": None,
             "volume": ["minutes", "reb", "ast"],                       "efficiency": []},
}

# Volume = opportunity. min_change is the smallest L5-vs-season gap that earns a trend arrow
# (the gap must also be at least 10%; see app/analysis/process.py).
NBA_VOLUME: dict[str, dict] = {
    "minutes": {"label": "Minutes",  "col": "minutes", "min_change": 2},
    "fga":     {"label": "FGA",      "col": "fga",     "min_change": 1},
    "fg3a":    {"label": "3PA",      "col": "fg3a",    "min_change": 1},
    "fta":     {"label": "FTA",      "col": "fta",     "min_change": 1},
    "reb":     {"label": "Rebounds", "col": "reb",     "min_change": 1},
    "ast":     {"label": "Assists",  "col": "ast",     "min_change": 1},
}

# Efficiency = conversion. "Recent" is the last 10 games; "normal" is his other games
# this season. No flag below the minimum attempts in either sample.
NBA_RECENT_GAMES = 10
NBA_EFFICIENCY: dict[str, dict] = {
    "fg_pct":  {"label": "FG%", "made": "fgm",  "att": "fga",  "att_label": "FGA", "pct": True,
                "gap": 5, "min_recent": 50, "min_base": 150},
    "fg3_pct": {"label": "3P%", "made": "fg3m", "att": "fg3a", "att_label": "3PA", "pct": True,
                "gap": 7, "min_recent": 25, "min_base": 75},
}

# The Odds API market key for each prop (https://the-odds-api.com/sports-odds-data/betting-markets.html).
ODDS_API_MARKETS: dict[str, str] = {
    "pts": "player_points", "reb": "player_rebounds", "ast": "player_assists",
    "fg3m": "player_threes", "pra": "player_points_rebounds_assists",
    "pr": "player_points_rebounds", "pa": "player_points_assists", "ra": "player_rebounds_assists",
    "stl": "player_steals", "blk": "player_blocks", "tov": "player_turnovers",
    "dd": "player_double_double", "td": "player_triple_double",
}

# Underdog (pick'em) stat names, the early line source. Underdog has no turnovers.
UNDERDOG_STATS: dict[str, str] = {
    "pts": "points", "reb": "rebounds", "ast": "assists", "fg3m": "three_points_made",
    "pra": "pts_rebs_asts", "pr": "pts_rebs", "pa": "pts_asts", "ra": "rebs_asts",
    "stl": "steals", "blk": "blocks", "dd": "double_doubles", "td": "triple_doubles",
}

# Box-score stats shown in the player header and chart tooltips.
NBA_HEADER_STATS = [("pts", "PTS"), ("reb", "REB"), ("ast", "AST"), ("fg3m", "3PM")]

# The box that opens when you click a game in the chart. Each stat is (label, column), or
# (label, first, second, separator) for pairs like "8/16". The selected prop's own total is
# added after minutes, and fouls always come last.
NBA_GAME_STATS: dict[str, tuple] = {
    "pts": ("Points", "pts"), "reb": ("Rebounds", "reb"), "ast": ("Assists", "ast"),
    "fg": ("Field goals", "fgm", "fga", "/"), "fg3": ("Threes", "fg3m", "fg3a", "/"),
    "ft": ("Free throws", "ftm", "fta", "/"), "fg3a": ("3PT attempts", "fg3a"), "fga": ("Shot attempts", "fga"),
    "stl": ("Steals", "stl"), "blk": ("Blocks", "blk"),
    "od": ("Off / def rebounds", "oreb", "dreb", " / "),
    # From nba_tracking:
    "potential_ast": ("Potential assists", "potential_ast"), "passes": ("Passes made", "passes"),
    "touches": ("Touches", "touches"), "reb_chances": ("Rebound chances", "reb_chances"),
    "deflections": ("Deflections", "deflections"), "contested_2pt": ("2PT shots contested", "contested_2pt"),
}
NBA_GAME_BOX: dict[str, list[str]] = {
    "pts": ["fg", "fg3", "ft", "touches"],
    "reb": ["reb_chances", "od"],
    "ast": ["potential_ast", "passes"],
    "fg3m": ["fg3a", "fga", "touches"],
    "pra": ["pts", "reb", "ast", "fga", "reb_chances", "potential_ast"],
    "pr": ["pts", "reb", "fga", "reb_chances"],
    "pa": ["pts", "ast", "fga", "potential_ast"],
    "ra": ["reb", "ast", "reb_chances", "potential_ast"],
    "stl": ["deflections"],
    "blk": ["contested_2pt"],
    "tov": ["touches", "passes"],
    "dd": ["pts", "reb", "ast", "stl", "blk"],
    "td": ["pts", "reb", "ast", "stl", "blk"],
}


# The Stats filters: each one can be drawn as the line on the chart and narrowed with a slider.
NBA_STAT_FILTERS: dict[str, str] = {
    "minutes": "Minutes", "pts": "Points", "ast": "Assists", "reb": "Rebounds", "usg": "USG%", "fg_pct": "FG%",
    "fga": "FGA", "fg3a": "3PA", "fg3m": "3PM", "fta": "FTA", "pf": "Fouls",
}

# Splits: facts about the game itself. The first two get the same line + slider as the stats
# above; the others are on/off buttons (1 = the game counts).
NBA_BLOWOUT = 20        # decided by this many points or more
NBA_GAME_SPLITS: dict[str, str] = {"margin": "Win/Loss Margin", "total": "Game Total Pts"}
NBA_SPLIT_FLAGS: dict[str, tuple[str, str]] = {
    "no_blowout": ("No Blowout", f"Hides games decided by {NBA_BLOWOUT}+ points"),
    "b2b": ("B2B", "Only games where his team also played the night before"),
    "b2b_first": ("B2B 1st Leg", "Only games where his team also plays the next night"),
}
NBA_RANGE_KEYS = (*NBA_STAT_FILTERS, *NBA_GAME_SPLITS, *NBA_SPLIT_FLAGS)


def game_box(prop: str, g: dict) -> list[dict]:
    """Rows for one game: [{label, value, main}]. value is None when the NBA has no data for it
    (game too recent, or rebound chances in a game with 0 rebounds)."""
    def row(label, a, b=None, sep=""):
        if g.get(a) is None or (b and g.get(b) is None):
            return {"label": label, "value": None}
        return {"label": label, "value": f"{g[a]}{sep}{g[b]}" if b else g[a]}
    return [{"label": "Minutes", "value": None if g.get("minutes") is None else round(g["minutes"])},
            {"label": NBA_PROPS[prop]["label"], "main": True,
             "value": ("Yes" if g["value"] else "No") if NBA_PROPS[prop].get("yes_no") else g["value"]},
            *(row(*NBA_GAME_STATS[k]) for k in NBA_GAME_BOX[prop]),
            row("Fouls", "pf")]


ESPN_MARKET_TO_PROP = {p["espn"]: key for key, p in NBA_PROPS.items() if p["espn"]}


def prop_sql(prop: str) -> str:
    """SQL expression for a prop's value, e.g. '(pts + reb + ast)'. Keys are whitelisted."""
    if "sql" in NBA_PROPS[prop]:
        return NBA_PROPS[prop]["sql"]
    cols = NBA_PROPS[prop]["cols"]
    return "(" + " + ".join(f"COALESCE({c}, 0)" for c in cols) + ")"


# Rotation check (game page hides bench / inactive players who have no line):
# played 3+ of the team's last 5 games at 14+ min, or averages 24+ min this season.
NBA_ROTATION = {"games": 5, "min_games": 3, "min_minutes": 14, "regular_minutes": 24}
