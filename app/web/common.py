"""Shared web helpers (templates + static paths). League-agnostic only."""
from pathlib import Path

from fastapi.templating import Jinja2Templates

WEB_DIR = Path(__file__).resolve().parent
STATIC_DIR = WEB_DIR / "static"
templates = Jinja2Templates(directory=WEB_DIR / "templates")


def asset(path: str) -> str:
    """/static URL stamped with the file's last-change time, e.g. /static/js/x.js?v=1733086800.

    Browsers (Safari especially) reuse saved copies of scripts without asking the server,
    so after an update you'd still see the old page. A new stamp forces a fresh download.
    """
    try:
        v = int((STATIC_DIR / path).stat().st_mtime)
    except OSError:
        v = 0
    return f"/static/{path}?v={v}"


templates.env.globals["asset"] = asset
