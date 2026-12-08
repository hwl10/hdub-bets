"""Starting lineups, from the NBA's own "Today's Lineups" data (the file nba.com uses),
with ESPN's depth chart for the bench order (the NBA doesn't publish a depth chart).

The NBA file has, per game and team:
- five starters with a position (PG / SG / SF / PF / C), each "Expected" or "Confirmed";
- once the team files its game-day roster, everyone again with no position, marked
  Active or Inactive.
Lineups usually appear on game day. Past days stay available.
"""
import time

import requests

from app.leagues import espn_common
from app.leagues.nba.espn import SITE, espn_abbr, match_to_nba

URL = "https://stats.nba.com/js/data/leaders/00_daily_lineups_{day}.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Safari/605.1.15",
           "Referer": "https://www.nba.com/", "Origin": "https://www.nba.com", "Accept": "application/json"}
POSITIONS = ["PG", "SG", "SF", "PF", "C"]
TTL = 120
_cache: dict[str, tuple[float, dict | None]] = {}


def daily(game_date: str) -> dict | None:
    """The NBA's lineup file for one day (YYYY-MM-DD). None if it isn't posted.
    Raises on a network error with nothing cached."""
    hit = _cache.get(game_date)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    try:
        r = requests.get(URL.format(day=game_date.replace("-", "")), headers=HEADERS, timeout=15)
        data = r.json() if r.status_code == 200 and r.content.strip() else None
    except (requests.RequestException, ValueError):
        if hit:
            return hit[1]
        raise
    _cache[game_date] = (time.time(), data)
    return data


def parse_team(team: dict) -> dict:
    """One team from the NBA file → {starters, status, active, inactive}."""
    starters, active, inactive, seen = [], [], [], set()
    for p in team.get("players", []):
        pid = int(p["personId"])
        if p.get("position"):
            if pid not in seen:
                seen.add(pid)
                starters.append({"player_id": pid, "name": p.get("playerName"), "position": p["position"],
                                 "status": p.get("lineupStatus")})
        elif p.get("rosterStatus") == "Inactive":
            inactive.append(pid)
        elif p.get("rosterStatus") == "Active":
            active.append(pid)
    starters.sort(key=lambda s: POSITIONS.index(s["position"]) if s["position"] in POSITIONS else 9)
    status = None
    if starters:
        status = "Confirmed" if all(s["status"] == "Confirmed" for s in starters) else "Expected"
    return {"starters": starters, "status": status,
            "active": sorted(set(active)), "inactive": sorted(set(inactive))}


def for_game(data: dict | None, game_id: str) -> dict[str, dict]:
    """{team abbr: parse_team(...)} for one game, or {} if it isn't in the file."""
    for g in (data or {}).get("games", []):
        if g.get("gameId") == game_id:
            return {g[side]["teamAbbreviation"]: parse_team(g[side]) for side in ("awayTeam", "homeTeam")}
    return {}


def depth_order(nba_abbr: str) -> list[dict]:
    """ESPN's depth chart, one entry per player at his highest spot:
    [{player_id, name, position, depth}] (depth 0 = top), best spots first."""
    data = espn_common.get_json(f"{SITE}/teams/{espn_abbr(nba_abbr).lower()}/depthcharts", ttl=1800) or {}
    best: dict[str, tuple] = {}
    names: dict[str, str] = {}
    for chart in data.get("depthchart", []):
        for pos, spot in chart.get("positions", {}).items():
            pos = pos.upper()
            if pos not in POSITIONS:
                continue
            for depth, a in enumerate(spot.get("athletes", [])):
                aid, rank = str(a["id"]), (depth, POSITIONS.index(pos), pos)
                best[aid], names[aid] = min(rank, best.get(aid, rank)), a.get("displayName")
    ours = match_to_nba([{"espn_id": i, "name": n} for i, n in names.items()], [nba_abbr])
    rows = [{"player_id": ours.get(i), "name": names[i], "position": best[i][2], "depth": best[i][0]}
            for i in best]
    rows.sort(key=lambda r: (r["depth"], POSITIONS.index(r["position"])))
    return rows


def build(official: dict, depth: list[dict], team: str) -> dict:
    """One team's card data. Starters: the NBA's, else ESPN's top spot at each position
    ("Projected"). Bench: ESPN's order, minus starters and the NBA's inactive list."""
    if official.get("starters"):
        starters = official["starters"]
        source, status = "NBA", official["status"]
    else:
        top = {}
        for r in depth:
            if r["depth"] == 0 and r["position"] not in top:
                top[r["position"]] = r
        starters = [{**top[p], "status": "Projected"} for p in POSITIONS if p in top]
        source, status = ("ESPN", "Projected") if starters else (None, None)
    taken = {s["player_id"] for s in starters if s.get("player_id")} | {s["name"] for s in starters}
    out = set(official.get("inactive", []))
    bench = [{"player_id": r["player_id"], "name": r["name"], "position": r["position"]}
             for r in depth if r["player_id"] not in taken and r["name"] not in taken and r["player_id"] not in out]
    return {"team": team, "status": status, "source": source,
            "starters": [{"player_id": s.get("player_id"), "name": s["name"], "position": s["position"]} for s in starters],
            "bench": bench, "inactive": sorted(out)}
