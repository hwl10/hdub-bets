"""Tiny helpers any league can use (no league-specific logic here)."""
import math
import unicodedata

NAME_SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}


def normalize_name(name: str) -> str:
    """'Nikola Jokić' → 'nikola jokic' so search and matching work without accents."""
    plain = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    return " ".join(plain.lower().replace(".", "").replace("'", "").split())


def strip_suffix(normalized: str) -> str:
    """'gary payton ii' → 'gary payton' (for fuzzy-ish matching across sources)."""
    return " ".join(w for w in normalized.split() if w not in NAME_SUFFIXES)


def clean_int(value):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    return int(value)


def name_matcher(rows: list[dict], prefer_teams: list[str]):
    """Build a lookup: source player name → our player id.

    rows: [{player_id, name_search, team_abbr}]. Matches the exact normalized name
    first, then the name without Jr/II-style suffixes; prefers players on prefer_teams.
    """
    by_name: dict[str, list] = {}
    by_base: dict[str, list] = {}
    for r in rows:
        by_name.setdefault(r["name_search"], []).append(r)
        by_base.setdefault(strip_suffix(r["name_search"]), []).append(r)

    def match(name: str):
        n = normalize_name(name or "")
        cands = by_name.get(n) or by_base.get(strip_suffix(n), [])
        if not cands:
            cands = _short_first_name(strip_suffix(n), rows, prefer_teams)
        if not cands:
            return None
        best = next((c for c in cands if c["team_abbr"] in prefer_teams), cands[0])
        return best["player_id"]
    return match


def _short_first_name(base: str, rows: list[dict], prefer_teams: list[str]) -> list[dict]:
    """Last resort for nicknames: 'herb jones' → 'herbert jones'. Same last name, one first
    name starts with the other, on one of this game's teams, and only if exactly one fits."""
    words = base.split()
    if len(words) < 2:
        return []
    first, last = words[0], " ".join(words[1:])
    hits = []
    for r in rows:
        if r["team_abbr"] not in prefer_teams:
            continue
        w = strip_suffix(r["name_search"]).split()
        if len(w) >= 2 and " ".join(w[1:]) == last and (w[0].startswith(first) or first.startswith(w[0])):
            hits.append(r)
    return hits if len(hits) == 1 else []


STATUS_ORDER = {"out": 0, "suspension": 0, "doubtful": 1, "questionable": 2, "day-to-day": 3}


def injury_report(injuries: dict, our: dict, teams: list[str], to_espn=lambda t: t) -> list[dict]:
    """Tonight's injury list for the game page's reference box, both teams.

    injuries: {player_id: {status, detail, name, espn_team}} from ESPN.
    our: {player_id: {name, team_abbr}} from our DB. The team comes from our DB when it's
    one of this game's teams, else from ESPN's team code (handles fresh trades).
    Sorted by team, then Out → Doubtful → Questionable → others.
    """
    rows = []
    for pid, inj in injuries.items():
        mine = our.get(pid) or our.get(str(pid)) or {}
        team = mine.get("team_abbr") if mine.get("team_abbr") in teams else next(
            (t for t in teams if (to_espn(t) or "").upper() == (inj.get("espn_team") or "").upper()), None)
        if not team:
            continue
        status = inj.get("status") or "?"
        rows.append({"player_id": str(pid), "name": mine.get("name") or inj.get("name") or "?", "team": team,
                     "status": status, "detail": inj.get("detail")})
    rows.sort(key=lambda r: (teams.index(r["team"]), STATUS_ORDER.get(r["status"].lower(), 4), r["name"]))
    return rows
