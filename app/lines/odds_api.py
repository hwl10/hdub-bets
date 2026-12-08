"""The Odds API client (https://the-odds-api.com), used for player prop lines.

- Needs HDUB_ODDS_API_KEY in .env. Without a key, the app falls back to ESPN.
- Cost: listing events is free; each event's props call costs 1 credit per market
  (we ask for one market, US books). Results are cached for 10 minutes to save credits.
- League adapters (app/leagues/nba/lines.py) choose the sport and market keys.
"""
import time

import requests

from app.config import settings
from app.leagues.base import SourceError
from app.lines.base import implied_over

BASE = "https://api.the-odds-api.com/v4/sports"
EVENTS_TTL = 1800
PROPS_TTL = 600

_cache: dict[str, tuple[float, object]] = {}
usage: dict[str, str | None] = {"remaining": None, "used": None}   # from response headers


def enabled() -> bool:
    return bool(settings.odds_api_key.strip())


def _get(path: str, params: dict, ttl: int):
    key = path + str(sorted(params.items()))
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    try:
        r = requests.get(f"{BASE}/{path}", params={**params, "apiKey": settings.odds_api_key.strip()},
                         timeout=15)
    except requests.RequestException as e:
        if hit:
            return hit[1]
        raise SourceError(f"The Odds API unreachable: {type(e).__name__}") from None
    usage["remaining"] = r.headers.get("x-requests-remaining", usage["remaining"])
    usage["used"] = r.headers.get("x-requests-used", usage["used"])
    if r.status_code == 401:
        raise SourceError("The Odds API rejected the key (check HDUB_ODDS_API_KEY in .env)")
    if r.status_code == 429:
        raise SourceError("The Odds API: out of credits or rate limited")
    if r.status_code == 404:
        _cache[key] = (time.time(), None)
        return None
    if not r.ok:
        if hit:
            return hit[1]
        raise SourceError(f"The Odds API error {r.status_code}")
    data = r.json()
    _cache[key] = (time.time(), data)
    return data


def events(sport: str) -> list[dict]:
    """Upcoming events for a sport (free call): [{id, home_team, away_team, commence_time}]."""
    return _get(f"{sport}/events", {}, EVENTS_TTL) or []


def event_props(sport: str, event_id: str, market: str) -> dict[str, list[dict]]:
    """One market for one event, grouped by player name:
    {player_name: [{book, line, over, under, updated}]}.
    """
    data = _get(f"{sport}/events/{event_id}/odds",
                {"regions": "us", "markets": market, "oddsFormat": "american"}, PROPS_TTL)
    return parse_props(data or {}, market)


def parse_props(data: dict, market: str) -> dict[str, list[dict]]:
    """Turn The Odds API's bookmaker → market → outcomes shape into per-player book lines.

    Some books (e.g. Bovada) mix alternate lines into the main market, like 14.5 at -250
    next to the real 17.5 at -110. We keep each book's main line: of the points with both
    an Over and an Under price, the one priced closest to even (50/50 after the vig).
    """
    out: dict[str, list[dict]] = {}
    for bm in data.get("bookmakers", []):
        for m in bm.get("markets", []):
            if m.get("key") != market:
                continue
            per_player: dict[str, dict[float, dict]] = {}
            for o in m.get("outcomes", []):
                name, point, side = o.get("description"), o.get("point"), (o.get("name") or "").lower()
                if side in ("yes", "no"):          # double-double etc.: "Yes" is over 0.5
                    side, point = ("over" if side == "yes" else "under"), 0.5
                if not name or point is None or side not in ("over", "under"):
                    continue
                slot = per_player.setdefault(name, {}).setdefault(point, {})
                slot.setdefault(side, o.get("price"))
            for name, by_point in per_player.items():
                both = [p for p, s in by_point.items() if "over" in s and "under" in s]
                point = (min(both, key=lambda p: abs((implied_over(by_point[p]["over"], by_point[p]["under"]) or 0) - 50))
                         if both else next(iter(by_point)))
                s = by_point[point]
                out.setdefault(name, []).append({
                    "book": bm.get("title") or bm.get("key"), "line": float(point),
                    "over": s.get("over"), "under": s.get("under"),
                    "updated": m.get("last_update") or bm.get("last_update"),
                })
    return out


def nickname(team_name: str) -> str:
    """'Los Angeles Clippers' → 'clippers', 'Portland Trail Blazers' → 'blazers'.
    Nicknames are unique within the NBA, so they match teams
    even when the city is written differently ('LA Clippers')."""
    return (team_name or "").strip().split(" ")[-1].lower()


def find_event(evts: list[dict], home_name: str, away_name: str, date_iso: str | None) -> str | None:
    """Match our game to an Odds API event by team nicknames (and date if several)."""
    want = (nickname(home_name), nickname(away_name))
    hits = [e for e in evts if (nickname(e.get("home_team")), nickname(e.get("away_team"))) == want]
    if date_iso and len(hits) > 1:
        same_day = [e for e in hits if (e.get("commence_time") or "").startswith(date_iso[:10])]
        hits = same_day or hits
    if not hits:
        return None
    return sorted(hits, key=lambda e: e.get("commence_time") or "")[0]["id"]
