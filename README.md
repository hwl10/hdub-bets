# HDub Bets

A personal, **local-only** research dashboard for NBA **player props**. It runs on your Mac at `http://127.0.0.1:8765` and is never deployed online.

> **Disclaimer.** A personal hobby project for research and learning. It doesn't place bets, take payments or give betting advice, and nothing in it is a prediction: hit rates are past results. Not affiliated with or endorsed by the NBA, ESPN, Underdog, The Odds API or any sportsbook. Their data and images belong to them and are fetched from their public sites at run time; none is included here. Use it at your own risk and follow the laws where you live.


## How it works

1. **Games page.** Today plus the next 2 days.
2. **Click a game.** Pick a stat in the bar at the top; it sets the whole page. On a wide window there are three columns. On a narrower one, the filters open from a **Filters** button. On a phone-size screen you pick a player first, then see that player:
   - **Left: players.** Everyone in the game with their line and last-10 hit rate. You can search, and sort by role, hit rate or line.
     - Once lines are posted, only players **with a line** are listed. Before that (e.g. tomorrow's NBA games), the list shows the **rotation**: players who played 3+ of their team's last 5 games at 14+ minutes (or average 24+). Everyone else is behind **Show N more**, with a grey "bench" tag.
     - Players listed **Out** on the injury report are hidden from the list and named once under their team ("Out: …"). Questionable / doubtful players stay, with a small **Q** / **D** tag.
   - **Center: the selected player.**
     - **The answer:** how often the player went over the line, in plain words. Use **−** and **+** to try another line.
     - **Odds:** when a sportsbook has posted prices, they show next to the line, with **"Odds imply X%"**: a *comparison* point, never an "edge". For stats with no posted line (like turnovers), set your own.
     - **Big chart:** green over, red under, grey push, the dashed line, and a blue line for minutes (or the stat you pick under Stats). Amber dots are games well under the player's usual playing time.
     - **L5, L10, L20, Season, H2H:** pick which games to chart, each with its hit rate and sample size. These are at the top of the filters, or above the chart on narrower windows.
     - **Long seasons:** the chart shows as many games as fit, then scrolls sideways. It opens on the newest games. The empty dashed bar at the end is the upcoming game.
     - **Game details:** click a game in the chart to see its details, and click it again to close them. It shows minutes, the result, fouls, stats that explain the selected prop (e.g. potential assists and passes made for assists), and which rotation teammates didn't play. "—" means the NBA has no data for it.
     - **Stats filters:** pick a stat to draw it as the blue line, then drag its slider to keep only games in that range. You can set ranges on several stats at once. *Average / Median* changes the numbers under the chart and the line's averages; the +/− compares the games shown with the ones filtered out.
     - **Starting lineups:** both starting fives side by side by position (PG vs PG …), from NBA.com's lineup page, tagged **Expected** or **Confirmed** (teams confirm about 30 minutes before tip-off). Before NBA.com posts them (usually game day), the top of ESPN's depth chart shows as **Projected**. Under it, each bench in ESPN's depth-chart order (the NBA doesn't publish depth charts), and NBA.com's inactive list once it's out. Click a name to open that player.
     - **Who guarded him:** from the NBA's player tracking, each defender on tonight's opponent who guarded him: time guarding him, and his points, shots, threes, assists and turnovers on those plays. Only games against this team this season (last season if they haven't met yet), so samples are small; the minutes are always shown. Defenders in tonight's lineup are tagged **Starts**.
     - **Similar players:** how players like him did against tonight's opponent this season, compared with their line that day. *Play style* picks the 40 players closest to him in minutes and stats (the selected stat counts most); *Position* picks everyone at his position. Turnovers use season averages because there are no lines for them, and DD / TD don't have this card.
     - **Double-double / triple-double:** Yes / No bets, so there's no line to beat: green = he got one. Sportsbooks mostly post only a "Yes" price.
     - **Opponent defense:** how much of the selected stat tonight's opponent allows (in total, and to the player's position: PG, SG, SF, PF or C, from ESPN's depth charts), plus its overall defense and pace, and a stat or two that only show for the prop they explain (e.g. points in the paint for Points, steals they get for Turnovers). Green "Helps over" means it's among the 10 teams where that number helps players most; red "Helps under" means the 10 where it helps least.
     - **Shot chart (hidden for now):** a half court with every shot (green dot = made, red ✕ = missed) and a badge per zone with his FG% there. Badges are green when he's 4+ points better than the league in that zone, red when 4+ worse, and grey under 5 shots. It uses **the same games as the bar chart** (window + filters + Without/With), and the **shot mix** table compares where his shots come from (rim / paint / mid-range / 3) against his whole season. Shots load from the NBA stats site the first time you open a player (a few seconds), then from the saved copy; they update after he plays again.
   - **Right: filters and teammates.**
     - Filters: home/away and opponent.
     - **Second click = off:** click any selected filter button again to turn it off. With none of L5 to H2H picked, the chart shows the whole season.
     - **Splits:** *No Blowout* hides games decided by 20+ points. *B2B* keeps the second night of back-to-backs, *B2B 1st Leg* the first. *Win/Loss Margin* and *Game Total Pts* draw the blue line and have a slider, like the stats.
     - **Teammates out:** click *Without* to keep only games a teammate missed, or *With* for games they played. You get a side-by-side with/without comparison, with a warning when the sample is under 5 games. Each button shows how many games it would leave, and is greyed out when that would be 0, so you can't filter yourself into an empty chart. **Nothing is selected for you.** Above the buttons, an **Injury report** box lists who's Out, Doubtful, Questionable or day-to-day tonight for both teams (this player's team first), as a reference. Your Without / With choices stick while you switch props, and reset when you pick another player.

### Where lines come from
Each player gets the best source that has his line, in this order:
1. **The Odds API** (needs a key in `.env`): live lines from many US books. The app shows the most common line and the best over and under prices. Some books mix alternate lines into the feed; the app keeps each book's line priced closest to even. Opening a prop costs 1 credit, and results are cached for 10 minutes. The free plan has 500 credits a month.
2. **ESPN (DraftKings):** free, one book, can be hours old, and currently without prices. Each line shows how old it is.
3. **Underdog** (free, no key): a pick'em app that usually posts NBA props the evening before, hours ahead of the sportsbooks. Its lines are close to the books' but can differ, so they're only used for players no sportsbook has posted yet, with a yellow **UD** tag. They switch to the sportsbook line as soon as one is out. Underdog's feed is unofficial, so it could change without notice.

The game page says which sources its lines came from. **Line history:** every time a line or price changes, it's saved per source (`prop_lines` table), so "opened at" works for all of them.

**To add a key:**
1. Sign up at [the-odds-api.com](https://the-odds-api.com).
2. Copy `.env.example` to `.env`.
3. Set `HDUB_ODDS_API_KEY=your-key`.
4. Restart the app.

### Reading the numbers
- **A hit rate is history, not probability.** It counts what happened under past lineups, matchups and minutes, and the window you pick (L5 vs L20) can change it a lot. Always check the sample size (the small "7/10").
- **Look at volume first, then context, then the box score.** Rising minutes are a sturdier signal than a hot hit rate.

**Notes:**
- **Pushes:** a stat exactly equal to the line is a push. It's shown, but left out of the hit-rate %.
- **This season only:** every number (L5/L10/L20/Season, vs opponent, teammate splits, efficiency, shot chart) uses this season's games only. Last season stays saved but isn't used. Early in a season samples are small, so expect more "too few" notes.
- **When lines appear:** Lines usually post on game day. Before then, the game page shows stats only.
- **NBA turnovers:** ESPN doesn't carry them. Type your own line, or use The Odds API.
- **Teammates out:** a teammate only counts as "out" for games while they were on the team, so a mid-season trade doesn't create fake absences. The app can't tell injury from rest; it only knows the teammate didn't play.
- **Defense vs position:** per game, it adds up the stat for every opposing player at that position (PG / SG / SF / PF / C), then averages per defense. It uses listed positions, not actual roles.

## Setup (one time)

1. Install **uv**, which manages Python and the app's packages for you. No Xcode or Homebrew is needed. Open Terminal and run:

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

   Then close and reopen Terminal.

2. Install the app's dependencies. The first run also downloads Python 3.12:

   ```bash
   cd "path/to/HDub Bets" && uv sync
   ```

3. (Optional) Copy `.env.example` to `.env` to change the port or, later, add API keys.

## Launch

- **Easiest: `HDub Bets.app`.** It isn't in the download, because it holds your folder's location: build it once with `./scripts/make-app.sh`. Click it and the server starts quietly in the background (no Terminal window), then Safari opens the dashboard. Click it again later and it just reopens Safari.
  - Drag `HDub Bets.app` to your Dock for one-click launching.
  - **Closing the dashboard stops it.** Close every HDub Bets tab (or quit Safari) and the server shuts itself down about 15 seconds later. Clicking between pages doesn't count as closing. If Safari is quit abruptly or the Mac sleeps, it stops within about 2 minutes. If a data refresh is running, it waits for it to finish first.
  - If a tab is still open after the server stopped, a yellow bar says so. Click the app to start it again.
  - To stop it right away anyway, run `./scripts/stop.sh` in Terminal.
  - Auto-stop only applies to the app. `run.sh` and the `.command` launcher keep running until you close their Terminal window.
  - Server output goes to `data/server.log`.
  - The app points at this folder. If you move the folder, run `./scripts/make-app.sh` again.
- **Double-click** `Launch HDub Bets.command` in Finder. A Terminal window opens and runs the server, and your browser opens the dashboard. Close that Terminal window to stop the app.
  - The first time, macOS may block it. Right-click the file → **Open** → **Open**.
- **Or from Terminal:** `./run.sh`

If the app is already running, launching again just opens the browser.

## Refresh data

- **Automatic, on open.** When the app starts, it fetches new stats in the background, so pages load right away. It skips this if it refreshed less than 15 minutes ago. To turn this off, set `HDUB_SYNC_ON_STARTUP=false` in `.env`.
- **Manual.** Use the round refresh button (top right). Click "Updated …" next to it to see what was downloaded, when, and any errors.
- **What gets fetched:**
  - The first run downloads last season plus the current season (about 1 minute).
  - Last season is then marked "saved for good" and never fetched again.
  - Refreshes only fetch games since the latest saved game.
- **Lines and injuries** load when you open a game or switch props: lines from The Odds API (cached 10 min) or ESPN (cached 3 min), and injuries from ESPN. If The Odds API fails or runs out of credits, the page falls back to ESPN and says so.
- **If a source is down:** nothing already saved is lost. Pages keep showing cached data, and a yellow banner lists what failed and why.
- **Where the data lives:** `data/hdub.db` (SQLite). Delete it to start fresh; the next launch re-downloads everything.

### Data sources (all free; only The Odds API needs a key)

| Source | Used for |
|---|---|
| stats.nba.com (via `nba_api`) | Player and team game logs, player list (team, position), schedule, shot charts (per player, on demand) |
| ESPN public endpoints | Injury reports, DraftKings prop lines (fallback) |
| The Odds API (needs a key) | Live player prop lines and prices from many books |
| Underdog Fantasy (public, unofficial) | Early pick'em lines (night before), used only until a sportsbook posts |

ESPN's endpoints are unofficial: they're what ESPN's own site uses. If they change, stats keep working, and lines show a "lines unavailable" note.

## Tests

```bash
uv run pytest
```

## Project layout

```
app/
  main.py              app entry point, registers the NBA section
  config.py            settings from .env (always binds to 127.0.0.1)
  db/                  schema.sql (nba_* tables) + helpers
  leagues/nba/         NBA data: client.py (source), sync.py (save), espn.py (ESPN),
                       lines.py (Odds API → ESPN fallback + injuries for a game)
  leagues/espn_common.py, common.py   small shared helpers
  lines/               shared line pieces: odds_api.py (client), base.py (consensus, implied %, age),
                       store.py (line history in prop_lines)
  props/nba.py         prop definitions: stat columns, line markets, volume + efficiency stats
  analysis/            hitrate.py, process.py (volume/efficiency), splits.py (filters, teammates-out),
                       dvp.py (defense vs position ranks)
  api/                 JSON endpoints: nba_games.py (games, props, process),
                       nba_player.py (player detail), + shared sync_status.py
  sync/manager.py      background refresh
  web/                 pages: nba.py, templates/nba/, static/js/{nba,shared}/
data/                  local SQLite cache (gitignored)
tests/
```
