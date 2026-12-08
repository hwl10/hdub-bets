"""How similar players did against tonight's opponent this season, compared with their line that day.

Two ways to pick them:
- style: the NEAREST players by minutes and per-36-minute stats, where the selected stat counts most. In a test on three seasons this said
  a little more about a matchup than how everyone did against the team (a small effect).
- position: everyone with the same PG / SG / SF / PF / C.
"""
from statistics import mean, pstdev

from app.props.nba import NBA_PROPS, prop_sql

NEAREST = 40
PROP_WEIGHT = 10         # split over a combo's stats
MIN_MINUTES, MIN_GAMES = 15, 5
PER_36 = ("pts", "reb", "ast", "fg3a", "fga", "fta", "oreb", "stl", "blk", "tov")


def closest(conn, player_id: int, season: str, prop: str) -> list[int]:
    """Player ids, most similar first."""
    cols = ", ".join(f"36.0 * SUM(COALESCE({c}, 0)) / SUM(minutes) {c}" for c in PER_36)
    rows = [dict(r) for r in conn.execute(
        f"""SELECT pg.player_id, AVG(minutes) minutes, {cols}
            FROM nba_player_games pg JOIN nba_games g ON g.game_id = pg.game_id
            WHERE g.season = ? AND g.season_type = 'regular' AND minutes > 0 GROUP BY pg.player_id
            HAVING (AVG(minutes) >= ? AND COUNT(*) >= ?) OR pg.player_id = ?""",
        (season, MIN_MINUTES, MIN_GAMES, player_id))]
    me = next((r for r in rows if r["player_id"] == player_id), None)
    if not me:
        return []
    spread = {k: pstdev(r[k] for r in rows) or 1 for k in ("minutes", *PER_36)}

    cols = ["fg3a" if c == "fg3m" else c for c in NBA_PROPS[prop]["cols"]]
    weight = {k: 1 + (PROP_WEIGHT - 1) / len(cols) if k in cols else 1 for k in spread}

    def gap(r):
        return sum(weight[k] * ((r[k] - me[k]) / spread[k]) ** 2 for k in spread)
    return [r["player_id"] for r in sorted(rows, key=gap) if r["player_id"] != player_id]


def _summary(rows: list[dict]) -> dict:
    diffs = [r["value"] - r["ref"] for r in rows]
    decided = [d for d in diffs if d]
    return {"diff": round(mean(diffs), 2) if rows else None,
            "diff_pct": round(mean(r["pct"] for r in rows)) if rows else None,
            "overs": sum(d > 0 for d in diffs), "n": len(decided), "rows": rows}


def box(conn, player_id: int, prop: str, opponent: str, season: str, skip_game: str) -> dict | None:
    """None for yes / no props. `ref` is the line that day, or his season average where ESPN has no lines."""
    spec = NBA_PROPS[prop]
    if spec.get("yes_no"):
        return None
    use_line = bool(spec["espn"])
    ref = "l.line" if use_line else f"""(SELECT AVG({prop_sql(prop)}) FROM nba_player_games JOIN nba_games g2 USING (game_id)
                                         WHERE player_id = pg.player_id AND g2.season = g.season)"""
    rows = []
    for r in conn.execute(
            f"""SELECT pg.player_id, g.game_date, p.name, COALESCE(t.nickname, pg.team) team, x.position,
                       {prop_sql(prop)} value, {ref} ref, AVG(pg.minutes) OVER (PARTITION BY pg.player_id) mins
                FROM nba_player_games pg JOIN nba_games g ON g.game_id = pg.game_id
                JOIN nba_players p ON p.player_id = pg.player_id
                LEFT JOIN nba_teams t ON t.abbr = pg.team
                LEFT JOIN nba_positions x ON x.player_id = pg.player_id
                LEFT JOIN nba_past_lines l ON l.game_id = pg.game_id AND l.player_id = pg.player_id AND l.prop = ?
                WHERE pg.opponent = ? AND g.season = ? AND g.status = 'final' AND g.game_id != ? AND pg.player_id != ?
                ORDER BY g.game_date DESC, pg.minutes DESC""", (prop, opponent, season, skip_game, player_id)):
        if r["ref"] and (use_line or r["mins"] >= MIN_MINUTES):
            ref_v = round(r["ref"], 1)
            rows.append({**dict(r), "ref": ref_v, "pct": round(100 * (r["value"] - ref_v) / ref_v)})
    near = closest(conn, player_id, season, prop)[:NEAREST]
    names = {r["player_id"]: r["name"] for r in conn.execute("SELECT player_id, name FROM nba_players")}
    pos = conn.execute("SELECT position FROM nba_positions WHERE player_id = ?", (player_id,)).fetchone()
    pos = pos["position"] if pos else None
    team = conn.execute("SELECT nickname FROM nba_teams WHERE abbr = ?", (opponent,)).fetchone()
    return {"team": team["nickname"] if team else opponent, "ref": "Line" if use_line else "Season avg", "position": pos,
            "closest": [names.get(i) for i in near[:5]],
            "style": _summary([r for r in rows if r["player_id"] in near]),
            "by_position": _summary([r for r in rows if pos and r["position"] == pos])}
