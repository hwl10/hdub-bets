"""Generic helpers for ESPN's public JSON endpoints (any sport).

The endpoints are free and need no key, but they're unofficial (ESPN's own site
uses them), so every call is defensive: timeout, one retry, a short cache, and a
fallback to the last good copy if ESPN is briefly down.

League modules (e.g. app/leagues/nba/espn.py) supply their own
URLs and market names; nothing league-specific lives here.
"""
import time

import requests

from app.leagues.base import SourceError

DRAFTKINGS = 100   # ESPN's provider id for DraftKings

_cache: dict[str, tuple[float, object]] = {}


def get_json(url: str, params: dict | None = None, ttl: int = 300):
    """GET JSON with a small in-memory cache. Returns None on 404 (e.g. no odds posted yet).
    ttl=0 keeps nothing in memory (bulk downloads)."""
    key = url + str(sorted((params or {}).items()))
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    last = None
    for attempt in range(2):
        try:
            r = requests.get(url, params=params, timeout=15,
                             headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
            if r.status_code == 404:
                if ttl:
                    _cache[key] = (time.time(), None)
                return None
            r.raise_for_status()
            data = r.json()
            if ttl:
                _cache[key] = (time.time(), data)
            return data
        except Exception as e:
            last = e
            time.sleep(1 + attempt)
    if hit:                       # source down: fall back to the last copy we had
        return hit[1]
    raise SourceError(f"ESPN unavailable: {type(last).__name__}")


def prop_lines(core_base: str, event_id: str, market_to_prop: dict[str, str],
               ttl: int = 180) -> dict[str, dict[str, dict]]:
    """DraftKings over/under player props for one game.

    Returns {espn_athlete_id: {prop_key: {line, open, odds: [..], updated}}}.
    """
    out: dict[str, dict[str, dict]] = {}
    url = f"{core_base}/events/{event_id}/competitions/{event_id}/odds/{DRAFTKINGS}/propBets"
    page, pages = 1, 1
    while page <= pages:
        data = get_json(url, {"lang": "en", "region": "us", "limit": 1000, "page": page}, ttl=ttl)
        if data is None:          # nothing posted yet
            return out
        pages = data.get("pageCount", 1) or 1
        for item in data.get("items", []):
            prop = market_to_prop.get(item.get("type", {}).get("name"))
            if not prop or "athlete" not in item:
                continue
            # The line lives in odds.total while betting is open. Near kickoff the odds
            # block disappears but current/open targets remain, so read both.
            odds = item.get("odds") or {}
            total = odds.get("total") or {}
            line = (item.get("current") or {}).get("target", {}).get("value") or total.get("value")
            if line is None:
                continue
            opened = (item.get("open") or {}).get("target", {}).get("value") or total.get("open") or line
            aid = item["athlete"]["$ref"].split("/athletes/")[1].split("?")[0]
            entry = out.setdefault(aid, {}).setdefault(prop, {
                "line": float(line),
                "open": float(opened),
                "odds": [],
                "updated": item.get("lastUpdated"),
            })
            price = odds.get("american", {}).get("value")
            if price:
                entry["odds"].append(price)
        page += 1
    return out


def game_injuries(site_base: str, event_id: str) -> dict[str, dict]:
    """Injury report for both teams in one game:
    {espn_athlete_id: {status, detail, name, espn_team}} (espn_team = ESPN's team code)."""
    data = get_json(f"{site_base}/summary", {"event": event_id}, ttl=900) or {}
    out = {}
    for team in data.get("injuries", []):
        abbr = (team.get("team") or {}).get("abbreviation")
        for i in team.get("injuries", []):
            ath = i.get("athlete", {})
            aid = str(ath.get("id", ""))
            if aid:
                out[aid] = {"status": i.get("status"),
                            "detail": (i.get("details") or {}).get("type"),
                            "name": ath.get("displayName") or ath.get("fullName"),
                            "espn_team": abbr}
    return out
