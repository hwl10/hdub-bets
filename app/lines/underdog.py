"""Underdog Fantasy pick'em lines: an early, free line source (no key).

- Underdog usually posts NBA props the night before, hours ahead of the sportsbooks.
- It's a pick'em app, not a sportsbook: lines are close to the books' but can be shaded,
  so the app only uses them for players no sportsbook has posted yet (tagged "UD").
- Unofficial: it's the public feed Underdog's own app uses, undocumented and subject to
  change. One request returns every sport (~2.6 MB gzipped), cached for 10 minutes.
"""
import time
from datetime import timedelta

import requests

from app.leagues.base import SourceError
from app.lines.base import consensus, parse_time

URL = "https://api.underdogfantasy.com/v1/over_under_lines"
TTL = 600
SOURCE = "Underdog"

_cache: dict[str, tuple[float, dict]] = {}


def _feed() -> dict:
    hit = _cache.get("feed")
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    try:
        r = requests.get(URL, timeout=20, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    except requests.RequestException as e:
        if hit:
            return hit[1]
        raise SourceError(f"Underdog unreachable: {type(e).__name__}") from None
    if not r.ok:
        if hit:
            return hit[1]
        raise SourceError(f"Underdog error {r.status_code}")
    data = r.json()
    _cache["feed"] = (time.time(), data)
    return data


def parse(data: dict, sport: str, stat: str) -> list[dict]:
    """Every main (balanced) line for one stat in one sport:
    [{match_id, scheduled_at, title, name, line, over, under, updated}].
    Prices are American odds as Underdog shows them (None when only one side is offered).
    """
    games = {g["id"]: g for g in data.get("games", []) if g.get("sport_id") == sport}
    apps = {a["id"]: a for a in data.get("appearances", [])}
    players = {p["id"]: p for p in data.get("players", [])}
    out = []
    for ln in data.get("over_under_lines", []):
        if ln.get("status") != "active" or ln.get("line_type", "balanced") != "balanced":
            continue
        st = (ln.get("over_under") or {}).get("appearance_stat") or {}
        if st.get("stat") != stat:
            continue
        app = apps.get(st.get("appearance_id"))
        game = app and games.get(app.get("match_id"))
        player = app and players.get(app.get("player_id"))
        if not (game and player):
            continue
        try:
            line = float(ln["stat_value"])
        except (KeyError, TypeError, ValueError):
            continue
        price = {o.get("choice"): _american(o.get("american_price")) for o in ln.get("options", [])
                 if o.get("status", "active") == "active"}
        out.append({"match_id": game["id"], "scheduled_at": game.get("scheduled_at"),
                    "title": game.get("abbreviated_title") or game.get("title"),
                    "name": f"{player.get('first_name', '')} {player.get('last_name', '')}".strip(),
                    "line": line, "over": price.get("higher"), "under": price.get("lower"),
                    "updated": ln.get("updated_at")})
    return out


def _american(v) -> int | None:
    try:
        return int(str(v).replace("+", ""))
    except (TypeError, ValueError):
        return None


def game_props(sport: str, stat: str, kickoff_iso: str, match) -> dict[str, list[dict]]:
    """Lines for one of our games: {player_name: [{book, line, over, under, updated}]}.

    Underdog's team codes don't always match ours, so we find the game by player names:
    among Underdog games starting within 12 hours of ours, the one where the most
    player names match our two rosters (`match(name) -> player_id or None`).
    """
    rows = parse(_feed(), sport, stat)
    start = parse_time(kickoff_iso)
    window = timedelta(hours=12 if "T" in (kickoff_iso or "") else 36)   # date only: be looser
    by_match: dict[int, list[dict]] = {}
    for r in rows:
        when = parse_time(r["scheduled_at"])
        if start and when and abs(when - start) > window:
            continue
        by_match.setdefault(r["match_id"], []).append(r)
    best, best_hits = None, 0
    for mid, rs in by_match.items():
        hits = sum(1 for r in rs if match(r["name"]))
        if hits > best_hits:
            best, best_hits = mid, hits
    if best is None or best_hits < 2:
        return {}
    return {r["name"]: [{"book": SOURCE, "line": r["line"], "over": r["over"], "under": r["under"],
                         "updated": r["updated"]}] for r in by_match[best]}



def lines_for(sport: str, stat: str, kickoff_iso: str, match) -> dict:
    """{our player_id: line info} for one game, ready to merge with the sportsbook lines."""
    out = {}
    for name, books in game_props(sport, stat, kickoff_iso, match).items():
        pid = match(name)
        info = consensus(books, SOURCE)
        if pid and info:
            out[pid] = info
    return out
