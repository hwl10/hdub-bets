"""Situational filters and teammates-out splits. League-agnostic: works on game dicts.

A player's game dict has at least: game_id, game_date, team, opponent, is_home,
usage (minutes), value (the prop's stat). `attach_teammates` adds:
  out  = teammates who were on the team then but didn't play that game
  with = teammates who played that game

"On the team then" means between the teammate's first and last game for that team,
so a player traded in mid-season doesn't count as "out" for games before he arrived.
With `current_team`, teammates are still on that team today, so games since their last
appearance count as missed too (someone who's injured right now).
Missing from the box score = didn't play.
"""
from statistics import mean, median

from app.analysis.hitrate import window

LOW_SAMPLE = 5          # fewer games than this gets a low-sample warning


def attach_teammates(games: list[dict], teammate_games: dict[str, list[dict]],
                     current_team: str | None = None) -> None:
    """teammate_games: {teammate_id: [{game_id, game_date, team}]} (their own appearances)."""
    played: dict[str, set] = {}
    spans: dict[tuple, tuple[str, str]] = {}
    for tid, rows in teammate_games.items():
        played[tid] = {(r["game_id"], r["team"]) for r in rows}
        for r in rows:
            key, d = (tid, r["team"]), r["game_date"]
            lo, hi = spans.get(key, (d, d))
            spans[key] = (min(lo, d), max(hi, d))
    for g in games:
        g["out"], g["with"] = set(), set()
        for tid in teammate_games:
            if (g["game_id"], g["team"]) in played[tid]:
                g["with"].add(tid)
            else:
                span = spans.get((tid, g["team"]))
                if span and span[0] <= g["game_date"] and (g["team"] == current_team or g["game_date"] <= span[1]):
                    g["out"].add(tid)


def filter_games(games: list[dict], *, venue: str = "all", opponent: str | None = None,
                 min_usage: float | None = None, without: set | frozenset = frozenset(),
                 with_: set | frozenset = frozenset(),
                 ranges: dict[str, tuple[float, float]] | None = None) -> list[dict]:
    """Keep games matching every filter. Order is preserved (newest first stays newest first).

    venue: 'home' / 'away' / 'all'. min_usage: minimum minutes;
    games with unknown usage are dropped when it's set. without / with_: teammate ids
    that must all be out / all have played. ranges: {stat: (low, high)}, both ends included;
    games without that stat are dropped.
    """
    out = []
    for g in games:
        if venue == "home" and not g["is_home"]:
            continue
        if venue == "away" and g["is_home"]:
            continue
        if opponent and g["opponent"] != opponent:
            continue
        if min_usage and (g.get("usage") is None or g["usage"] < min_usage):
            continue
        if without and not set(without) <= g.get("out", set()):
            continue
        if with_ and not set(with_) <= g.get("with", set()):
            continue
        if ranges and not all(g.get(k) is not None and lo <= g[k] <= hi for k, (lo, hi) in ranges.items()):
            continue
        out.append(g)
    return out


def summary(values: list[float], line: float | None) -> dict:
    """n, average, median and (if there's a line) the hit rate for one group of games."""
    out = {"n": len(values),
           "avg": round(mean(values), 1) if values else None,
           "median": median(values) if values else None,
           "low_sample": len(values) < LOW_SAMPLE}
    if line is not None:
        out["hit"] = window(values, line)
    return out


def teammate_split(games: list[dict], ids: set, line: float | None) -> dict:
    """Compare games with ALL of `ids` out vs games where ALL of them played."""
    without = [g["value"] for g in games if ids and ids <= g.get("out", set())]
    with_ = [g["value"] for g in games if ids and ids <= g.get("with", set())]
    return {"without": summary(without, line), "with": summary(with_, line)}


def teammate_rows(games: list[dict], teammates: dict[str, dict], *, base_filters: dict | None = None,
                  without: set | frozenset = frozenset(), with_: set | frozenset = frozenset()) -> list[dict]:
    """Per teammate: games he played in / missed overall, plus how many games would be left
    if you picked Without / With for him on top of the other active filters (if_without,
    if_with). The page disables a button that would leave 0 games.

    teammates: {id: {name, position, usage}}; sorted by usage (biggest role first).
    """
    base_filters = base_filters or {}
    rows = []
    for tid, t in teammates.items():
        pool = filter_games(games, **base_filters, without=set(without) - {tid}, with_=set(with_) - {tid})
        rows.append({**t, "player_id": tid,
                     "played": sum(tid in g.get("with", ()) for g in games),
                     "missed": sum(tid in g.get("out", ()) for g in games),
                     "if_without": sum(tid in g.get("out", ()) for g in pool),
                     "if_with": sum(tid in g.get("with", ()) for g in pool)})
    return sorted(rows, key=lambda r: -(r.get("usage") or 0))

