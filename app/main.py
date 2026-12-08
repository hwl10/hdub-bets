"""Entry point: builds the FastAPI app and plugs in each league's section.

Each league has its own routers (app/web/nba.py, app/api/nba.py…), pages and data.
Only the layout, CSS and generic helpers are shared.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api import nba as nba_api
from app.api import nba_games as nba_games_api
from app.api import nba_player as nba_player_api
from app.config import settings
from app.db.database import init_db
from app.leagues.nba.sync import NBASync
from app.presence import presence, start_watchdog
from app.sync.manager import manager
from app.web import nba
from app.web.common import STATIC_DIR

# Each league registers how to run its refresh.
manager.register("nba", lambda: NBASync().run)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    # "Refresh when the app opens": runs in the background so the page loads instantly.
    if settings.sync_on_startup and manager.needs_startup_sync("nba"):
        manager.start("nba")
    if settings.auto_stop:   # close the last tab → the server stops itself
        start_watchdog(lambda: manager.is_running("nba"))
    yield


app = FastAPI(title="HDub Bets", docs_url=None, redoc_url=None, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.middleware("http")
async def no_stale_pages(request: Request, call_next):
    """Make the browser check with the server before reusing a saved page or file,
    so an update always shows up (it still gets a fast "not changed" reply otherwise)."""
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-cache")
    return response

app.include_router(nba.router)
app.include_router(nba_api.router)
app.include_router(nba_games_api.router)
app.include_router(nba_player_api.router)


@app.get("/")
def home():
    return RedirectResponse("/nba")


# Open pages check in so the server knows a tab is still open (see app/presence.py).
@app.post("/api/presence/ping")
def presence_ping(tab: str = Query(..., max_length=64)):
    presence.ping(tab)
    return {"ok": True}


@app.post("/api/presence/bye")
def presence_bye(tab: str = Query(..., max_length=64)):
    presence.bye(tab)
    return {"ok": True}


@app.get("/health")
def health():
    """Used by the launcher to check whether the server is already running."""
    return {"app": "hdub-bets", "ok": True}
