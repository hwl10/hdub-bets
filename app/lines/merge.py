"""Combine line sources per player: the best source that has a player's line wins.

Sources come in priority order (The Odds API, then ESPN/DraftKings, then Underdog).
Each player gets the first source that has him; the others are kept in `others` so
the Line card can show them side by side ("DraftKings 17.5 · Underdog 18.5").
Every source's snapshot is saved, so "opened at" works per source.
"""
from collections import Counter

from app.lines import store


def combine(league: str, game_id: str, prop: str,
            layers: list[tuple[str, dict]]) -> tuple[dict, str | None, dict]:
    """layers: [(source name, {player_id: line info})], best first.
    Returns (lines, main source, {source: players it supplied})."""
    for source, lines in layers:
        if lines:
            opened = store.save_and_open(league, game_id, prop, source, lines)
            for pid, info in lines.items():
                if info.get("open") is None:
                    info["open"] = opened.get(str(pid), info["line"])

    merged: dict = {}
    for source, lines in layers:
        for pid, info in lines.items():
            merged.setdefault(pid, dict(info))
    for pid, info in merged.items():
        info["others"] = [
            {"source": src, "line": ls[pid]["line"], "over": ls[pid].get("over"),
             "under": ls[pid].get("under"), "age_hours": ls[pid].get("age_hours"),
             "stale": ls[pid].get("stale")}
            for src, ls in layers if pid in ls and src != info["source"]]
    counts = Counter(i["source"] for i in merged.values())
    main = counts.most_common(1)[0][0] if counts else None
    return merged, main, dict(counts)
