"""Saves line snapshots in prop_lines so we know where a line opened and when it moved.

A new row is written only when a player's consensus line or prices change, so the
table stays small. The first row for a player + game + prop is the "open" line.
"""
from app.db.database import get_db, utcnow


def save_and_open(league: str, game_id: str, prop: str, source: str,
                  lines: dict[str, dict]) -> dict[str, float]:
    """Record changed lines; return {player_id: first line we saw} for this game + prop."""
    if not lines:
        return {}
    pids = [str(p) for p in lines]
    marks = ",".join("?" * len(pids))
    with get_db() as conn:
        latest = {r["player_id"]: r for r in conn.execute(
            f"""SELECT player_id, line, over_odds, under_odds FROM prop_lines
                WHERE id IN (SELECT MAX(id) FROM prop_lines
                             WHERE league=? AND game_id=? AND prop_type=? AND source=? AND player_id IN ({marks})
                             GROUP BY player_id)""",
            (league, game_id, prop, source, *pids))}
        now = utcnow()
        for pid, info in lines.items():
            pid = str(pid)
            prev = latest.get(pid)
            cur = (info["line"], info.get("over"), info.get("under"))
            if prev and (prev["line"], prev["over_odds"], prev["under_odds"]) == cur:
                continue
            conn.execute(
                """INSERT INTO prop_lines (league, player_id, game_id, prop_type, line, over_odds,
                                          under_odds, book, source, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (league, pid, game_id, prop, info["line"], info.get("over"), info.get("under"),
                 "consensus" if len(info.get("books", [])) > 1 else (info.get("books") or [{}])[0].get("book"),
                 source, now))
        opened = {r["player_id"]: r["line"] for r in conn.execute(
            f"""SELECT player_id, line FROM prop_lines
                WHERE id IN (SELECT MIN(id) FROM prop_lines
                             WHERE league=? AND game_id=? AND prop_type=? AND source=? AND player_id IN ({marks})
                             GROUP BY player_id)""",
            (league, game_id, prop, source, *pids))}
    return opened
