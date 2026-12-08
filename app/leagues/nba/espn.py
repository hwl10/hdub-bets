"""NBA data from ESPN's public endpoints: DraftKings prop lines and injuries.

ESPN uses its own player IDs and some different team codes, so this module also
matches ESPN players to our NBA players (by name, within the team).
"""
from app.db.database import get_db
from app.leagues import espn_common
from app.leagues.common import normalize_name, strip_suffix
from app.props.nba import ESPN_MARKET_TO_PROP

SITE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
CORE = "https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba"

# ESPN team code → NBA team code (only the ones that differ)
ESPN_TO_NBA = {"WSH": "WAS", "GS": "GSW", "NY": "NYK", "SA": "SAS", "NO": "NOP", "UTAH": "UTA"}
NBA_TO_ESPN = {v: k for k, v in ESPN_TO_NBA.items()}


def espn_abbr(nba_abbr: str) -> str:
    return NBA_TO_ESPN.get(nba_abbr, nba_abbr)


def find_event_id(game_date: str, home: str, away: str) -> str | None:
    """Find ESPN's id for our game (same date + same two teams)."""
    data = espn_common.get_json(f"{SITE}/scoreboard", {"dates": game_date.replace("-", "")}) or {}
    want = {espn_abbr(home), espn_abbr(away)}
    for ev in data.get("events", []):
        teams = {c["team"]["abbreviation"] for c in ev["competitions"][0]["competitors"]}
        if teams == want:
            return ev["id"]
    return None


def prop_lines(event_id: str) -> dict[str, dict[str, dict]]:
    return espn_common.prop_lines(CORE, event_id, ESPN_MARKET_TO_PROP)


def past_prop_lines(event_id: str) -> dict[str, dict[str, dict]]:
    return espn_common.prop_lines(CORE, event_id, ESPN_MARKET_TO_PROP, ttl=0)


def events_on(game_date: str) -> dict[frozenset, str]:
    """{the two NBA team codes: ESPN event id} for one day."""
    data = espn_common.get_json(f"{SITE}/scoreboard", {"dates": game_date.replace("-", "")}, ttl=0) or {}
    codes = lambda ev: (c["team"]["abbreviation"] for c in ev["competitions"][0]["competitors"])  # noqa: E731
    return {frozenset(ESPN_TO_NBA.get(t, t) for t in codes(ev)): ev["id"] for ev in data.get("events", [])}


def player_ids(teams: list[str]) -> dict[str, int]:
    """{ESPN id: our player id} for everyone on these teams' rosters."""
    out = {}
    for t in teams:
        out.update(match_to_nba(roster(t), [t]))
    return out


def injuries(event_id: str) -> dict[str, dict]:
    return espn_common.game_injuries(SITE, event_id)


def roster(nba_abbr: str) -> list[dict]:
    """ESPN roster for a team: [{espn_id, name}] (used to match ESPN ids to ours)."""
    data = espn_common.get_json(f"{SITE}/teams/{espn_abbr(nba_abbr).lower()}/roster", ttl=1800) or {}
    return [{"espn_id": str(a["id"]), "name": a.get("fullName") or a.get("displayName")}
            for a in data.get("athletes", [])]


def depth_positions(nba_abbr: str) -> dict[int, str]:
    """{our player id: PG / SG / SF / PF / C} from the team's depth chart. A player listed at
    several positions gets the one where he's highest (ties: the first of PG → C)."""
    data = espn_common.get_json(f"{SITE}/teams/{espn_abbr(nba_abbr).lower()}/depthcharts", ttl=1800) or {}
    best: dict[str, tuple[int, int, str]] = {}
    names: dict[str, str] = {}
    order = ["PG", "SG", "SF", "PF", "C"]
    for chart in data.get("depthchart", []):
        for pos, spot in chart["positions"].items():
            if pos.upper() not in order:
                continue
            for depth, a in enumerate(spot["athletes"]):
                pid, rank = str(a["id"]), (depth, order.index(pos.upper()), pos.upper())
                best[pid], names[pid] = min(rank, best.get(pid, rank)), a["displayName"]
    ours = match_to_nba([{"espn_id": i, "name": n} for i, n in names.items()], [nba_abbr])
    return {ours[i]: best[i][2] for i in best if i in ours}


def match_to_nba(espn_players: list[dict], team_abbrs: list[str]) -> dict[str, int]:
    """Map ESPN ids → our NBA player ids by normalized name (preferring the right team)."""
    with get_db() as conn:
        rows = conn.execute(
            f"SELECT player_id, name_search, team_abbr FROM nba_players "
            f"WHERE team_abbr IN ({','.join('?' * len(team_abbrs))}) OR roster_status='active'",
            team_abbrs).fetchall()
    by_name: dict[str, list] = {}
    by_base: dict[str, list] = {}
    for r in rows:
        by_name.setdefault(r["name_search"], []).append(r)
        by_base.setdefault(strip_suffix(r["name_search"]), []).append(r)
    mapping = {}
    for p in espn_players:
        n = normalize_name(p["name"] or "")
        cands = by_name.get(n) or by_base.get(strip_suffix(n), [])
        if cands:
            best = next((c for c in cands if c["team_abbr"] in team_abbrs), cands[0])
            mapping[p["espn_id"]] = best["player_id"]
    return mapping
