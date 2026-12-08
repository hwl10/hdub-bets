"""Builds the data-status summary for any league (used by /api/nba/status).

League-specific bits (dataset labels, row counts) are passed in by each league's API module.
"""
from typing import Callable

from app.db.database import sync_entries
from app.sync.manager import manager


def build_status(league: str, labels: dict[str, str], counts: Callable[[], dict]) -> dict:
    run = manager.status(league)
    entries = sync_entries(league)
    for e in entries:
        e["label"] = labels.get(e["dataset"], e["dataset"])

    # "Live" datasets are the ones refreshed from the internet each time. Static/bundled
    # data, finished seasons NBA tracking (only asked for after new games) and NBA positions and past lines (ESPN) don't tell us whether the source is reachable right now.
    live = [e for e in entries if not e["is_complete"] and not (league == "nba" and e["dataset"] in ("teams", "tracking", "positions", "past_lines"))]
    successes = [e["last_success_at"] for e in live if e["last_success_at"]]
    last_success = max(successes) if successes else None
    errors = [e for e in entries if e["status"] == "error"]

    if run["running"]:
        overall = "running"
    elif not entries:
        overall = "never"
    elif errors and all(e["status"] == "error" for e in live):
        overall = "error"
    elif errors:
        overall = "partial"
    else:
        overall = "ok"

    return {
        "league": league,
        "overall": overall,
        "running": run["running"],
        "step": run["step"],
        "crash": run["crash"],
        "last_success_at": last_success,
        "errors": [f"{e['label']} ({e['season'] or 'all'}): {e['message']}" for e in errors],
        "datasets": entries,
        "counts": counts(),
    }
