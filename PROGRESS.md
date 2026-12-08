# HDub Bets: progress report (as of Dec 1, 2026, steps 1–6 done)

## What it is
A personal, local-only web dashboard for **NBA player props**. It covers props only, with no moneylines, spreads or totals.
- Runs on a Mac at `http://127.0.0.1:8765` and is never deployed.
- **Games-first:** you pick a game, then see every player's history compared to that game's prop lines.

## Tech stack
- Python 3.12 (managed by `uv`), FastAPI + Uvicorn, bound to localhost only.
- SQLite cache at `data/hdub.db`, so pages load offline from saved data.
- Jinja2 templates + vanilla JS + hand-drawn SVG charts, dark theme. No Node or build step.
- Config comes from `.env` (prefix `HDUB_`). `.env.example` is committed; `.env` is gitignored.
- Launch: click `HDub Bets.app` (Dock-friendly). It starts the server in the background, opens Safari, and the server stops itself when the last dashboard tab closes (`app/presence.py`, `static/js/shared/presence.js`, on only via `HDUB_AUTO_STOP=true` set in `scripts/start.sh`). `scripts/stop.sh` is the manual stop. `./run.sh` and `Launch HDub Bets.command` still work (no auto-stop).

## Data sources
| Source | Used for |
|---|---|
| stats.nba.com via `nba_api` (free) | Player/team game logs, player list, schedule |
| ESPN public (unofficial) endpoints (free) | Injury reports; DraftKings prop lines as the fallback |
| The Odds API (key in `.env`) | Live multi-book prop lines + prices. **Live since Dec 2** |
| Underdog Fantasy (public, unofficial, no key) | Early pick'em lines, used per player only until a sportsbook posts (tagged UD) |

Seasons stored: 2025-26 + 2026-27.

## Done
**Milestone 0, setup:**
- uv project and launchers.
- `.env` pattern, README, and a pytest suite (12 tests passing).

**Milestone 1, NBA data sync:**
- Two seasons of game logs, players, teams and the schedule.
- Incremental refresh: only games since the last saved date are fetched.


**Refresh system:**
- Data refreshes in a background thread when the app opens (skipped if it ran in the last 15 minutes), plus a Refresh button.
- A `sync_log` table tracks each dataset.
- A status pill shows when data last updated; a yellow banner lists failures and keeps showing cached data.
- An **Updates** page (click "Updated …") with row counts and errors.

**Games pages:**
- Today plus the next 2 days, in day tabs.
- Each game card shows teams, time and records.

**Game page (per game):**
- Both rosters, sorted by minutes.
- A prop selector:
  - NBA: PTS, REB, AST, 3PM, PRA, P+R, P+A, R+A, STL, BLK, TOV.
- Each player shows:
  - The DraftKings line (current and open, via ESPN) and an ESPN injury tag.
  - Hit rates over the line: L5, L10, L20, season and vs this opponent.
  - Season average and a mini chart.
- Columns are sortable. Clicking a player opens a full bar chart vs the line (green over, red under, grey push), with average and median.
- Rules:
  - Over means stat > line. A push (stat equals line) is shown but left out of the %.
  - All windows (L5/L10/L20/Season, H2H, teammate splits, efficiency, shot chart) use this season only (changed Dec 2). Last season stays saved in the DB but isn't used.

**"Process over results" milestone (Dec 1):** a hit rate is history, not probability, so the player detail now shows what drove it. It uses only data we already store.
- **Process panel** (no longer on the page; the NBA endpoint is still there): the volume stats relevant to the selected prop, with L5, L10 and season averages, a trend arrow and a last-10 sparkline.
  - NBA: minutes, FGA, 3PA, FTA, plus REB/AST for those props.
  - Trend arrow: L5 vs season must differ by at least 10% **and** a minimum amount (2 min, 1 attempt). There's no arrow before 5 games this season.
- **Minutes overlay** on the full chart. Dots turn amber when a game was below 75% of the player's average, so short games stand out.
- **Efficiency "running hot / cold" tag:** recent efficiency vs normal, with rates computed from totals. "Normal" is every other game on file, this season plus last.

  | Check | Recent window | Flag when the gap is at least | Minimum attempts (recent / normal) |
  |---|---|---|---|
  | NBA FG% | L10 | 5 pts | 50 / 150 FGA |
  | NBA 3P% | L10 | 7 pts | 25 / 75 3PA |

  Below the minimum it shows "too few attempts to judge" instead of a flag.
- **Hit-rate framing:** an ⓘ on the hit-rate header says "History, not probability. Check volume and context." The detail view shows hit rates with sample sizes ("7/10").
- **Tests:** 24 passing, including new tests for the volume, trend and efficiency math, the migration, and both endpoints.
- **New code:**
  - `app/analysis/process.py` (the math).
  - `volume` and `efficiency` fields in `app/props/nba.py`.
  - `/api/nba/games/{id}/players/{pid}/process`.
  - The `overlay` option in `chart.js`.

  These are built to drop straight into the planned game-page redesign.

**Steps 1–6 (Dec 1), built in one pass:**
1. **Line source:**
   - `app/lines/odds_api.py` is The Odds API client. It matches events by team nickname, makes one market call per prop (1 credit), caches for 10 min, and tracks remaining credits.
   - `app/lines/base.py` holds the shared line math:
     - the consensus line (most common across books)
     - the best over and under prices
     - the vig-free implied % (a comparison, never an edge)
     - line age, with "stale" after 12h
   - `app/lines/store.py` writes line history to `prop_lines` whenever a line or price changes, so "opened at" works for every source.
   - Per-league adapters (`app/leagues/nba/lines.py`) try The Odds API, fall back to ESPN, and always get injuries from ESPN.
   - Without a key, nothing calls The Odds API. **Not yet tested live**, because there's no key; unit tests use sample API responses.
2. **Game page redesign** (PropsMadness-style, three columns):
   - Left: player list with line, O/U prices and L10 hit rate. Search and sort.
   - Center:
     - prop tabs
     - player header: line, hit rate with sample size, "Odds imply X% over · comparison", season averages, and a "Your line" override
     - big chart with the minutes overlay and a hover box score that lists teammates out
     - L5/L10/L20/Season/H2H window tabs and a hit-rate strip
   - Right: filters and teammates.
   - Endpoint: `/api/nba/games/{id}/players/{pid}/detail` in `app/api/nba_player.py`.
3. **Defense vs position** (`app/analysis/dvp.py`): per game, the stat summed for opposing players at the position, then averaged per defense. Rank 1 allows the most. Tiers: soft = top third, tough = bottom third. Groups are G/F/C. This season only.
4. **Filters** (`app/analysis/splits.py`): home/away, opponent, and minimum minutes. The window tabs act as "last N". Every hit rate keeps its sample size.
5. **Teammates out:**
   - For each teammate (current roster, top 10 by role), choose Without or With. The page shows a with/without comparison across this season, warning when there are under 5 games.
   - "Without injured" applies everyone listed Out or Doubtful in one click. They're not pre-selected, so the default view stays unfiltered.
   - A teammate only counts as out for games between his first and last game for that team.
6. **Polish:**
   - empty states (no line, no games match the filters, ESPN doesn't carry the prop)
   - a stale-line banner
   - errors that never break the page
   - responsive layout
   - README and `.env.example` updated
   - **38 tests passing** (43 after the auto-stop launcher)

**Fixes (Dec 1, after steps 1–6):**
- Teammates: Without/With buttons show the games they'd leave and turn off at 0; "Apply: without injured" skips teammates who never missed a game with the player (no more empty charts). NBA L-windows include last season while a teammate filter is on.
- Teammates: **manual only** (Dec 2). The auto-pressed Without and the "Without injured" button were removed; an Injury report box (both teams, from ESPN, `injury_report` in the props response) is shown as a reference instead.
- Static files carry a version stamp (`asset()` in `app/web/common.py`) plus `Cache-Control: no-cache`, because Safari kept running old scripts after updates.
- Left list shows only players with a line once lines exist; before that, rotation players (`app/analysis/rotation.py`, thresholds `NBA_ROTATION`). The rest sit behind "Show N more".
- Left player list hides confirmed-Out players (listed once per team) and shows short Q / D / DTD tags.
- One-click launcher `HDub Bets.app` with auto-stop when the last tab closes.
- **Underdog** added as a third line source (`app/lines/underdog.py`), merged per player by `app/lines/merge.py`: The Odds API → ESPN → Underdog. Game matched by player names on this game's two teams.
- **Alternate-line bug fixed:** Bovada mixes alt lines into The Odds API's main market; `parse_props` now keeps each book's most even-priced line (was: first seen, e.g. Barnes 20.5 at -290 instead of 24.5).
- **NBA shot chart** (Dec 2): `nba_shots` / `nba_shot_fetches` / `nba_zone_averages` tables, fetched per player on open via ShotChartDetail (`app/leagues/nba/shots.py`; last season once, this season again only after a new game, max every 10 min). 10 zones (`app/analysis/shots.py`). The page filters shots to the bar chart's games (`window_games`) and draws court, dots, zone FG% vs league and a shot-mix table (`static/js/nba/shot-chart.js`).
- **58 tests passing.**

## Known issues / data limitations
- **Lines:** The Odds API is live (verified Dec 2: NBA 7–16 players per game from 3–6 books, all names matched after adding a nickname fallback, e.g. Herb → Herbert Jones). Unmatched names are listed in the page's lines note. Free plan = 500 credits/month, 1 per game+prop (10-min cache). ESPN is the fallback (no prices).
- **NBA positions are coarse** (G/F/C only), and defense vs position uses listed positions, not actual roles.
- **"Teammate out" is inferred** from missing game logs. The app can't tell injury from rest. The teammate list is the current roster only.
- **stats.nba.com sometimes throttles scripts.** Requests use retries, and the cache covers failures.
- Git: see the GitHub repository.

## Next steps
1. Watch Underdog's early lines over a few evenings (they post the night before) and confirm game matching on a full slate.
2. Optional: `git init` for checkpoints.
3. Then the "Later" list below.

## Later (parked, not scheduled)
- **NBA tracking stats:** potential assists, rebound chances, shot location (rim/mid/3). These need extra nba_api endpoints, and stats.nba.com already throttles us.
- **A simple projection** (volume × efficiency, adjusted for context) to compare against the line.
- **PropsMadness extras that need new data:** play types, similar-player comparisons, opponent pace/defensive rating. (Shooting zones: done, see shot chart.)
- **Defense vs position over the last 10 games** (currently season-long only).

## Working agreements
- One milestone at a time, with test steps, then wait for the go-ahead.
- Plain-language explanations and labels.
- Verify in the real app (browser) before handing off.
- **Hit rates are history, not probability.** Every hit rate shows its sample size. If an implied probability from odds is added later, label it a **comparison**. Never compute or show an "edge" from hit rate vs odds.

**Game details box (Dec 3, NBA):** click a game in the big chart (click only, not hover).
- Rows per prop are defined in `NBA_GAME_BOX` (`app/props/nba.py`); drawn by `static/js/nba/game-box.js`.
- Potential assists, passes, touches, rebound chances, deflections and contested shots come from stats.nba.com, one night at a time (`app/leagues/nba/tracking.py`, table `nba_tracking`), as the last step of a refresh.
- NBA teammates who are out right now count as missed for games since their last appearance (`attach_teammates(..., current_team=)`).

**Chart scroll + next game (Dec 3, NBA):** `perView` and `next` options in `static/js/shared/chart.js`, set in `renderChart()`.

**Similar players card (Dec 3, NBA):** `app/leagues/nba/similar.py` + `static/js/nba/similar-box.js`, endpoint `/players/{pid}/similar`. Past lines come from ESPN (`past_lines.py`, `nba_past_lines`, each game once, part of a refresh); usually but not always the exact closing line. Tested on 2023-24 to 2025-26: similar players add a little beyond how everyone did against a team (a small effect), and weighting the selected stat 10x did as well or better.

**Prop-specific defense rows (Dec 3, NBA):** PTS = paint points allowed; AST = shots made against them; STL = turnovers they commit; TOV = steals they get; combos and DD/TD = their parts. Chosen from a test on 2023-24 to 2025-26 (29k player games): the stat allowed itself predicts best and the extra rows add almost nothing on top (3PA allowed for threes is the exception). 3P% allowed, fouls and blocks didn't matter. REB, BLK and 3PM got nothing new.

**Double-double / triple-double props (Dec 3, NBA):** `yes_no` props in `app/props/nba.py` (1 / 0 against 0.5). Lines from The Odds API (Yes price only) and Underdog.

**Stats filters (Dec 3, NBA):** `static/js/nba/stat-filter.js`, list in `NBA_STAT_FILTERS` (`app/props/nba.py`), sent to the detail endpoint as `stats=minutes:27:37`. Replaces "Min minutes" on NBA. USG% comes from stats.nba.com (`nba_usage`, refreshed each time).
- **Splits (Dec 3, NBA):** No Blowout (20+), B2B, B2B 1st Leg, Win/Loss Margin, Game Total Pts. Defined in `app/props/nba.py` (`NBA_GAME_SPLITS`, `NBA_SPLIT_FLAGS`), computed in `attach_game_splits()`, sent through the same `stats=` parameter. The L5–H2H hit-rate strip moved here from under the chart. Left out on purpose: CL Spread, CL Total Pts, CL Pts, Regular Season and Playoffs.
- Next NBA filters, proposed but not built: teammate cards.

**Opponent defense box (Dec 4, NBA):** `app/leagues/nba/defense.py` + `static/js/nba/defense-box.js`, under the chart. Plain labels, no rankings (a full set of opponent rankings was too much). Stats chosen from a test on 2025-26 games: stat allowed, DefRtg and pace matter; defense vs position did no better than the team-wide number; 3PT attempts allowed only matters for threes. A defense vs position row was added Dec 3, shown as a % against the average team. It uses PG/SG/SF/PF/C from ESPN's depth charts (`nba_positions`, refreshed daily; a player's highest spot, and his current one for the whole season).

**Redesign (Dec 4):** new look, plain wording and layouts for every window size.
- One stylesheet (`static/css/app.css`). Layout switches at 1180px (filters become a panel) and 760px (one thing at a time); `game-page.js` uses the same sizes.
- `static/js/shared/ui.js`: player photos and team logos (from cdn.nba.com, initials if offline) and the ⓘ tips.
- Hit rates are worked out in the page, so changing the line updates right away.
- The chart draws at its real pixel size and redraws when its space changes.
- The version before the redesign is in `data/backup-before-redesign.tgz`.

**Lineups and matchups (Dec 8):**
- `leagues/nba/lineups.py`: NBA.com's daily lineup file (`stats.nba.com/js/data/leaders/00_daily_lineups_YYYYMMDD.json`, cached 2 min): starters with position and Expected / Confirmed, plus Active / Inactive once rosters are filed. ESPN's depth chart for the bench order and for projected starters before NBA.com posts.
- `leagues/nba/matchups.py`: `LeagueSeasonMatchups` per player-season, saved in the `nba_matchups` table and refetched at most every 6 hours.
- Endpoints `/api/nba/games/{id}/lineups` and `/players/{pid}/matchups`; front end `static/js/nba/lineups-box.js`.
