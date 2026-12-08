"""NBA data-status endpoints (all under /api/nba). Game endpoints live in nba_games.py."""
from fastapi import APIRouter

from app.api.sync_status import build_status
from app.db.database import get_db
from app.sync.manager import manager

LEAGUE = "nba"
router = APIRouter(prefix="/api/nba", tags=["nba-api"])

DATASET_LABELS = {
    "teams": "Teams",
    "gamelogs": "Player game logs",
    "team_ratings": "Team defense and pace",
    "positions": "Player positions",
    "past_lines": "Past player lines",
    "usage": "Usage rates",
    "tracking": "Passes, touches, rebound chances",
    "players": "Player list (team & position)",
    "schedule": "Schedule",
}


@router.get("/status")
def status():
    return build_status(LEAGUE, DATASET_LABELS, counts)


@router.post("/refresh")
def refresh():
    started = manager.start(LEAGUE)
    return {"started": started, **build_status(LEAGUE, DATASET_LABELS, counts)}


def counts() -> dict:
    with get_db() as conn:
        one = lambda sql: conn.execute(sql).fetchone()[0]
        return {
            "teams": one("SELECT COUNT(*) FROM nba_teams"),
            "players": one("SELECT COUNT(*) FROM nba_players"),
            "active_players": one("SELECT COUNT(*) FROM nba_players WHERE roster_status='active'"),
            "games_played": one("SELECT COUNT(*) FROM nba_games WHERE status='final'"),
            "games_upcoming": one("SELECT COUNT(*) FROM nba_games WHERE status='scheduled'"),
            "player_games": one("SELECT COUNT(*) FROM nba_player_games"),
            "latest_game_date": one(
                "SELECT MAX(g.game_date) FROM nba_games g "
                "JOIN nba_player_games pg ON pg.game_id = g.game_id"),
        }
