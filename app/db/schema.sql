-- HDub Bets local database.
-- League data lives in league-prefixed tables (nba_*).
-- Only generic bookkeeping tables (prop_lines, sync_log) are shared, keyed by league.

-- ───────────────────────── NBA ─────────────────────────
CREATE TABLE IF NOT EXISTS nba_teams (
    team_id    INTEGER PRIMARY KEY,
    abbr       TEXT NOT NULL,
    name       TEXT NOT NULL,          -- "Boston Celtics"
    city       TEXT,
    nickname   TEXT
);

CREATE TABLE IF NOT EXISTS nba_players (
    player_id     INTEGER PRIMARY KEY,
    name          TEXT NOT NULL,
    name_search   TEXT NOT NULL,       -- lowercase, accents removed, for search
    position      TEXT,                -- as NBA lists it: G, F, C, G-F, F-C…
    pos_group     TEXT,                -- G / F / C (used for defense vs position)
    team_id       INTEGER,
    team_abbr     TEXT,
    roster_status TEXT,                -- 'active' when on a current roster
    updated_at    TEXT
);
CREATE INDEX IF NOT EXISTS idx_nba_players_search ON nba_players(name_search);

CREATE TABLE IF NOT EXISTS nba_games (
    game_id       TEXT PRIMARY KEY,    -- e.g. 0022600312
    season        TEXT NOT NULL,       -- e.g. 2026-27
    season_type   TEXT NOT NULL,       -- regular / playoffs / playin
    game_date     TEXT NOT NULL,       -- YYYY-MM-DD (US Eastern)
    game_time_utc TEXT,
    home_team_id  INTEGER,
    away_team_id  INTEGER,
    home_team     TEXT,
    away_team     TEXT,
    home_score    INTEGER,
    away_score    INTEGER,
    status        TEXT NOT NULL        -- scheduled / live / final / postponed
);
CREATE INDEX IF NOT EXISTS idx_nba_games_date ON nba_games(game_date);

-- One row per player per game they actually played in.
CREATE TABLE IF NOT EXISTS nba_player_games (
    game_id     TEXT NOT NULL,
    player_id   INTEGER NOT NULL,
    team_id     INTEGER,
    team        TEXT,
    opponent    TEXT,
    is_home     INTEGER,               -- 1 home, 0 away
    minutes     REAL,
    pts INTEGER, reb INTEGER, ast INTEGER, fg3m INTEGER, fg3a INTEGER,
    stl INTEGER, blk INTEGER, tov INTEGER, oreb INTEGER, dreb INTEGER,
    fgm INTEGER, fga INTEGER, ftm INTEGER, fta INTEGER, pf INTEGER,
    plus_minus INTEGER,
    PRIMARY KEY (game_id, player_id)
);
CREATE INDEX IF NOT EXISTS idx_nba_pg_player ON nba_player_games(player_id);
CREATE INDEX IF NOT EXISTS idx_nba_pg_team ON nba_player_games(team, game_id);

-- NBA shot charts: every field-goal attempt, fetched per player on demand (stats.nba.com
-- ShotChartDetail). loc_x / loc_y are in tenths of a foot with the hoop at (0, 0);
-- negative x = the left side as you face the hoop. zone = our 10-zone key (app/analysis/shots.py).
CREATE TABLE IF NOT EXISTS nba_shots (
    game_id       TEXT NOT NULL,
    game_event_id INTEGER NOT NULL,
    player_id     INTEGER NOT NULL,
    season        TEXT NOT NULL,
    game_date     TEXT NOT NULL,
    loc_x         INTEGER,
    loc_y         INTEGER,
    made          INTEGER NOT NULL,
    zone          TEXT,
    distance      INTEGER,
    is_three      INTEGER NOT NULL,
    PRIMARY KEY (game_id, game_event_id, player_id)
);
CREATE INDEX IF NOT EXISTS idx_nba_shots_player ON nba_shots(player_id, season);

-- When each player's shots were last fetched, and the newest game date they covered.
CREATE TABLE IF NOT EXISTS nba_shot_fetches (
    player_id    INTEGER NOT NULL,
    season       TEXT NOT NULL,
    fetched_at   TEXT NOT NULL,
    through_date TEXT,
    PRIMARY KEY (player_id, season)
);

-- League-wide FG% by zone per season (comes with every shot-chart response).
CREATE TABLE IF NOT EXISTS nba_zone_averages (
    season TEXT NOT NULL,
    zone   TEXT NOT NULL,
    fga    INTEGER NOT NULL,
    fgm    INTEGER NOT NULL,
    PRIMARY KEY (season, zone)
);

-- The line each player had in games already played (ESPN / DraftKings), and which games were asked for.
CREATE TABLE IF NOT EXISTS nba_past_lines (
    game_id   TEXT NOT NULL,
    player_id INTEGER NOT NULL,
    prop      TEXT NOT NULL,
    line      REAL NOT NULL,
    PRIMARY KEY (game_id, player_id, prop)
);
CREATE TABLE IF NOT EXISTS nba_line_fetches (
    game_id    TEXT PRIMARY KEY,
    fetched_at TEXT NOT NULL
);

-- PG / SG / SF / PF / C, from ESPN's depth charts (the NBA itself only says G, F or C).
CREATE TABLE IF NOT EXISTS nba_positions (
    player_id  INTEGER PRIMARY KEY,
    position   TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Official team defense and pace for a season (opponent defense box).
CREATE TABLE IF NOT EXISTS nba_team_ratings (
    season     TEXT NOT NULL,
    team       TEXT NOT NULL,
    def_rating REAL NOT NULL,          -- points allowed per 100 possessions
    pace       REAL NOT NULL,          -- possessions per game
    paint_allowed REAL,                -- opponents' points in the paint per game
    PRIMARY KEY (season, team)
);

-- Usage rate per game: the share of his team's plays he finished while on the court (26.9 = 26.9%).
CREATE TABLE IF NOT EXISTS nba_usage (
    game_id   TEXT NOT NULL,
    player_id INTEGER NOT NULL,
    usg       REAL,
    PRIMARY KEY (game_id, player_id)
);

-- Per-game tracking stats, saved one night at a time (app/leagues/nba/tracking.py).
CREATE TABLE IF NOT EXISTS nba_tracking (
    game_date     TEXT NOT NULL,
    player_id     INTEGER NOT NULL,
    potential_ast INTEGER,             -- passes that led to a shot (made assists included)
    passes        INTEGER,
    touches       INTEGER,
    reb_chances   INTEGER,             -- rebounds he was close enough to grab
    deflections   INTEGER,
    contested_2pt INTEGER,
    PRIMARY KEY (game_date, player_id)
);
CREATE TABLE IF NOT EXISTS nba_tracking_fetches (
    game_date  TEXT PRIMARY KEY,
    fetched_at TEXT NOT NULL
);

-- ───────────────────────── Shared bookkeeping ─────────────────────────
-- Prop line snapshots: a row each time a player's line or prices change (app/lines/store.py).
CREATE TABLE IF NOT EXISTS prop_lines (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    league      TEXT NOT NULL,         -- 'nba'
    player_id   TEXT NOT NULL,
    game_id     TEXT,
    prop_type   TEXT NOT NULL,         -- key from the prop registry, e.g. 'pra'
    line        REAL NOT NULL,
    over_odds   INTEGER,
    under_odds  INTEGER,
    book        TEXT,
    source      TEXT NOT NULL DEFAULT 'manual',
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_prop_lines_player ON prop_lines(league, player_id);
CREATE INDEX IF NOT EXISTS idx_prop_lines_game ON prop_lines(league, game_id, prop_type, source);

-- What was fetched, when, and whether it worked. Drives "only fetch what's new"
-- and the status messages in the UI.
CREATE TABLE IF NOT EXISTS sync_log (
    league          TEXT NOT NULL,
    dataset         TEXT NOT NULL,     -- teams / gamelogs / players / schedule …
    season          TEXT NOT NULL,     -- '' when not season-specific
    last_attempt_at TEXT,
    last_success_at TEXT,
    status          TEXT,              -- ok / error
    message         TEXT,
    rows            INTEGER,
    is_complete     INTEGER NOT NULL DEFAULT 0,   -- 1 = finished season, never refetch
    PRIMARY KEY (league, dataset, season)
);

-- Who guarded whom (NBA matchup data): one JSON list of defenders per player-season.
CREATE TABLE IF NOT EXISTS nba_matchups (
    player_id   INTEGER NOT NULL,
    season      TEXT NOT NULL,
    fetched_at  TEXT NOT NULL,
    body        TEXT NOT NULL,
    PRIMARY KEY (player_id, season)
);
