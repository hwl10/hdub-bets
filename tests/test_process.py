"""Tests for the Process panel math (volume, trend, efficiency) and its endpoints."""
from datetime import date

from fastapi.testclient import TestClient

from app.analysis.process import (avg_of, build_efficiency, build_volume, efficiency_flag,
                                  trend, volume_windows)
from app.db.database import connect, get_db, init_db

TODAY = date(2026, 11, 30)   # seasons 2025-26 / 2026-27


# ───────────── volume averages ─────────────

def test_volume_windows_averages_and_counts():
    vals = [40, 38, 36, 34, 32, 30, 30, 30, 30, 30, 20, 20]       # newest first
    v = volume_windows(vals, season_n=12, min_change=2)
    assert v["l5"] == {"avg": 36.0, "n": 5}
    assert v["l10"] == {"avg": 33.0, "n": 10}
    assert v["season"] == {"avg": 30.83, "n": 12}                   # 370 / 12
    assert v["spark"] == vals[:10][::-1]                            # last 10, oldest → newest


def test_volume_windows_season_cut_and_missing_values():
    vals = [80, None, 70, 60, 50, 90, 90]
    v = volume_windows(vals, season_n=3, min_change=5)
    assert v["season"] == {"avg": 75.0, "n": 2}                     # None skipped
    assert v["l5"] == {"avg": 65.0, "n": 4}
    assert v["trend"] is None                                       # < 5 games this season
    assert avg_of([None, None]) is None


# ───────────── trend ─────────────

def test_trend_needs_both_relative_and_absolute_change():
    assert trend(36, 32, min_change=2) == "up"          # +4 min, +12.5%
    assert trend(28, 32, min_change=2) == "down"
    assert trend(33, 32, min_change=2) == "flat"        # +1 min: below min_change
    assert trend(4.5, 3.0, min_change=2) == "flat"      # +50% but only 1.5 (below 2)
    assert trend(91, 85, min_change=5) == "flat"        # +6 pts but only 7%
    assert trend(None, 30, min_change=2) is None


def test_volume_trend_arrow_from_l5_vs_season():
    up = volume_windows([40] * 5 + [30] * 10, season_n=15, min_change=2)
    assert up["trend"] == "up"
    flat = volume_windows([31] * 5 + [30] * 10, season_n=15, min_change=2)
    assert flat["trend"] == "flat"


def test_build_volume_scales_shares_to_percent():
    rows = [{"usg": 0.25}, {"usg": None}, {"usg": 0.35}]
    out = build_volume(rows, 3, {"ts": {"label": "Usage share", "col": "usg",
                                        "min_change": 3, "unit": "%", "scale": 100}})
    assert out[0]["label"] == "Usage share" and out[0]["unit"] == "%"
    assert out[0]["season"] == {"avg": 30.0, "n": 2}


# ───────────── efficiency flag ─────────────

def test_efficiency_hot_cold_normal():
    kw = dict(min_recent=50, min_base=150, gap=5)
    hot = efficiency_flag(56, 100, 98, 200, **kw)        # 56% vs 49%
    assert hot["status"] == "hot" and hot["recent"] == 56.0 and hot["normal"] == 49.0
    assert efficiency_flag(40, 100, 98, 200, **kw)["status"] == "cold"
    assert efficiency_flag(51, 100, 98, 200, **kw)["status"] == "normal"


def test_efficiency_small_sample_is_not_judged():
    kw = dict(min_recent=25, min_base=75, gap=7)
    small = efficiency_flag(8, 12, 30, 80, **kw)          # 66.7% on 12 3PA: hot-looking, but too few
    assert small["status"] == "small" and small["recent_att"] == 12
    assert efficiency_flag(10, 30, 20, 40, **kw)["status"] == "small"     # normal sample too small
    assert efficiency_flag(0, 0, 0, 0, **kw)["recent"] is None


def test_efficiency_rate_from_totals_not_average_of_games():
    # Game A: 2/2 (100%), game B: 5/20 (25%). Average of % = 62.5; from totals = 7/22 = 31.8.
    recent = [{"m": 2, "a": 2}, {"m": 5, "a": 20}]
    base = [{"m": 30, "a": 100}]
    out = build_efficiency(recent, base, {"x": {"label": "FG%", "made": "m", "att": "a",
                                                "att_label": "FGA", "gap": 5,
                                                "min_recent": 1, "min_base": 1}})
    assert out[0]["recent"] == 31.8 and out[0]["normal"] == 30.0 and out[0]["status"] == "normal"


def test_efficiency_per_unit_rate():
    out = efficiency_flag(150, 20, 300, 40, min_recent=20, min_base=40, gap=2.0, pct=False)
    assert out["recent"] == 7.5 and out["normal"] == 7.5 and out["status"] == "normal"


# ───────────── migration ─────────────

def test_migration_adds_missing_column_and_refills_it():
    conn = connect()
    conn.executescript("""
        ALTER TABLE nba_team_ratings DROP COLUMN paint_allowed;
        INSERT INTO sync_log (league, dataset, season, status, is_complete) VALUES
          ('nba', 'team_ratings', '2025-26', 'ok', 1), ('nba', 'gamelogs', '2025-26', 'ok', 1);
    """)
    conn.commit(); conn.close()
    init_db()
    with get_db() as c:
        cols = {r["name"] for r in c.execute("PRAGMA table_info(nba_team_ratings)")}
        flags = {r["dataset"]: r["is_complete"] for r in c.execute("SELECT * FROM sync_log")}
    assert "paint_allowed" in cols
    assert flags == {"team_ratings": 0, "gamelogs": 1}   # only the table that changed refills
    init_db()                                      # running again is a no-op


# ───────────── endpoints (tiny seeded DB) ─────────────

def _fix_today(monkeypatch, module):
    class FixedDate(date):
        @classmethod
        def today(cls):
            return TODAY
    monkeypatch.setattr(module, "date", FixedDate)


def test_nba_process_endpoint(monkeypatch):
    from app.api import nba_games
    from app.main import app
    _fix_today(monkeypatch, nba_games)
    with get_db() as c:
        c.execute("INSERT INTO nba_games (game_id, season, season_type, game_date, home_team, away_team, status) "
                  "VALUES ('next', '2026-27', 'regular', '2026-12-01', 'BOS', 'NYK', 'scheduled')")
        # 12 games this season: last 10 shoot 60/100 FGA (60%), 2 earlier ones + 10 last season shoot 45%.
        for i in range(12):
            gid = f"cur{i:02d}"
            c.execute("INSERT INTO nba_games (game_id, season, season_type, game_date, home_team, away_team, status) "
                      "VALUES (?, '2026-27', 'regular', ?, 'BOS', 'NYK', 'final')", (gid, f"2026-11-{i + 1:02d}"))
            fgm = 6 if i >= 2 else 9
            c.execute("INSERT INTO nba_player_games (game_id, player_id, minutes, fga, fgm, fg3a, fg3m, fta, reb, ast, pts) "
                      "VALUES (?, 1, ?, 10, ?, 3, 1, 4, 5, 5, 20)", (gid, 38 if i >= 7 else 30, fgm if i < 2 else 6))
        for i in range(10):
            gid = f"old{i:02d}"
            c.execute("INSERT INTO nba_games (game_id, season, season_type, game_date, home_team, away_team, status) "
                      "VALUES (?, '2025-26', 'regular', ?, 'BOS', 'NYK', 'final')", (gid, f"2026-03-{i + 1:02d}"))
            c.execute("INSERT INTO nba_player_games (game_id, player_id, minutes, fga, fgm, fg3a, fg3m, fta, reb, ast, pts) "
                      "VALUES (?, 1, 30, 20, 9, 3, 1, 4, 5, 5, 20)", (gid,))

    d = TestClient(app).get("/api/nba/games/next/players/1/process?prop=pts").json()
    assert d["games"] == 12
    assert [v["key"] for v in d["volume"]] == ["minutes", "fga", "fg3a", "fta"]
    mins = d["volume"][0]
    assert mins["l5"]["avg"] == 38.0 and mins["season"]["n"] == 12 and mins["trend"] == "up"
    fg = d["efficiency"][0]
    # recent: last 10 games = 60/100 = 60%. normal: only the 2 older games THIS season (18/20);
    # last season's games are ignored, so 20 FGA is too few to judge.
    assert fg["key"] == "fg_pct" and fg["recent"] == 60.0 and fg["normal"] == 90.0 and fg["status"] == "small"
    assert d["efficiency"][1]["status"] == "small"

    reb = TestClient(app).get("/api/nba/games/next/players/1/process?prop=reb").json()
    assert [v["key"] for v in reb["volume"]] == ["minutes", "reb"] and reb["efficiency"] == []
    assert TestClient(app).get("/api/nba/games/nope/players/1/process").status_code == 404
