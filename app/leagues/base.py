"""Shared building blocks every league's data adapter uses.

Each league (e.g. app/leagues/nba) has its own client + sync code.
They only share these small, league-agnostic pieces.
"""
from dataclasses import dataclass
from typing import Callable

Progress = Callable[[str], None]   # report a human-readable step, e.g. "Downloading…"


class SourceError(Exception):
    """A data source couldn't be reached or returned something unusable."""


@dataclass
class DatasetResult:
    dataset: str
    season: str
    ok: bool
    rows: int = 0
    message: str = ""
    skipped: bool = False   # True when nothing needed fetching (e.g. finished season)
