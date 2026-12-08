"""NBA section: every NBA page lives under /nba."""
from fastapi import APIRouter, Request

from app.web.common import templates

router = APIRouter(prefix="/nba", tags=["nba"])


@router.get("")
def nba_games(request: Request):
    """Main NBA page: games for today and the next couple of days."""
    return templates.TemplateResponse(request, "nba/index.html", {"league": "nba", "nav": "games"})


@router.get("/game/{game_id}")
def nba_game(request: Request, game_id: str):
    return templates.TemplateResponse(request, "nba/game.html",
                                      {"league": "nba", "nav": "games", "game_id": game_id})


@router.get("/data")
def nba_data(request: Request):
    """Data status: what's downloaded, when, and any errors."""
    return templates.TemplateResponse(request, "nba/data.html", {"league": "nba", "nav": "data"})
