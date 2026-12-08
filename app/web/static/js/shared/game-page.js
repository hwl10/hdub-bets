// Game page: players on the left, the selected player in the middle, filters on the right.
// Smaller screens: the filters slide in as a panel. Phones: the player list first, then one player.
// The league comes from data-league on #game-page; only that league's API is called.
(function () {
  const root = document.getElementById("game-page");
  const gameId = root.dataset.gameId;
  const league = root.dataset.league;
  const $ = (id) => document.getElementById(id);
  const { esc, photo, logo } = HDubUI;
  const SF = window.HDubStatFilter;          // the Splits and Stats filters
  const api = (path) => `/api/${league}/games/${encodeURIComponent(gameId)}${path}`;
  async function getJSON(url) {
    const res = await fetch(url);
    if (!res.ok) {
      let msg = res.statusText;
      try { msg = (await res.json()).detail || msg; } catch (_) { /* not JSON */ }
      throw new Error(msg);
    }
    return res.json();
  }

  const HIT_TIP = "This is what happened in past games, not the chance it happens again. Check minutes and who's playing too.";
  const IMPLIED_TIP = "What the over and under prices suggest, with the bookmaker's cut removed. Only a comparison, not a prediction.";
  const WINDOWS = [["l5", "Last 5"], ["l10", "Last 10"], ["l20", "Last 20"], ["season", "Season"], ["h2h", "H2H"]];
  const POSITIONS = { G: "Guard", F: "Forward", C: "Center" };
  const phone = matchMedia("(max-width: 759px)"), drawer = matchMedia("(max-width: 1179px)");   // same sizes as app.css

  // ── state ──
  const params = new URLSearchParams(location.search);
  const state = {
    prop: params.get("prop") || root.dataset.defaultProp,
    pid: params.get("player"),
    view: params.get("player") ? "player" : "list",      // phones only: which of the two is showing
    win: "l20",
    venue: "all", opp: "",
    without: new Set(), with: new Set(),
    manualLine: null,           // a line you set yourself, for the selected player + stat
    sort: "usage", search: "",
    showAll: false,        // left list: also show bench / no-line players
    allMates: false,       // teammates: also show the ones who haven't missed a game
  };
  let game = null, detail = null, gameSeq = 0, detailSeq = 0, lineTimer = null, listScroll = 0;

  // ── helpers ──
  // A second click on a filter button turns it off. No window picked = every game this season.
  const win = () => state.win || "season";
  const fmtPrice = (p) => (p > 0 ? `+${p}` : `${p}`).replace("-", "−");
  const pctClass = (p) => (p == null ? "" : p >= 60 ? "good" : p <= 40 ? "bad" : "mid");
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  const UD = "Underdog";
  const udTag = (ln) => (ln && ln.source === UD ? `<span class="ud-tag" title="From Underdog. No sportsbook has posted this one yet.">UD</span>` : "");
  const isOut = (inj) => !!inj && /^out|susp/i.test(inj.status);          // confirmed out: hidden from the list
  const injTag = (inj) => (inj ? `<span class="inj ${isOut(inj) ? "out" : "q"}" title="${esc(inj.detail || "")}">${esc(inj.status)}</span>` : "");
  const selected = () => game && game.players.find((p) => String(p.player_id) === String(state.pid));
  const yesNo = () => !!(game && game.prop.yes_no);          // double-double / triple-double
  const lineFor = (p) => (yesNo() ? 0.5 : state.manualLine != null ? state.manualLine : p && p.line ? p.line.line : null);
  const prices = (ln) => {
    const [o, u] = yesNo() ? ["Yes", "No"] : ["Over", "Under"];
    return [[o, ln.over], [u, ln.under]].filter(([, v]) => v != null).map(([k, v]) => `<span>${k} <b>${fmtPrice(v)}</b></span>`).join("");
  };
  const position = (s) => String(s || "").split("-").map((x) => POSITIONS[x] || x).filter(Boolean).join(" / ");
  const teamOf = (abbr) => { const g = game.game, side = g.home_team === abbr ? "home" : "away"; return { id: g[`${side}_team_id`], nick: g[`${side}_nick`] || abbr }; };

  // Hit rate for a list of games, worked out here so changing the line updates it right away.
  function hitRate(values, line) {
    if (line == null) return null;
    const overs = values.filter((v) => v > line).length, pushes = values.filter((v) => v === line).length, n = values.length - pushes;
    const x = n ? (100 * overs) / n : null, r = Math.round(x);
    return { overs, pushes, n, pct: x == null ? null : x % 1 === 0.5 && r % 2 ? r - 1 : r };   // rounds like the server
  }
  function windowHit(key) {
    const ids = new Set(detail.window_games[key]);
    return { total: ids.size, ...hitRate(detail.games.filter((g) => ids.has(g.game_id)).map((g) => g.value), lineFor(selected())) };
  }

  function syncUrl() {
    const q = new URLSearchParams({ prop: state.prop });
    if (state.pid && !(phone.matches && state.view === "list")) q.set("player", state.pid);
    history.replaceState(history.state, "", `?${q}`);
  }
  function setView(v) { state.view = root.dataset.view = v; }
  setView(state.view);

  // ── game header + stat bar ──
  function renderGame() {
    const g = game.game, final = g.status === "final";
    const day = new Date(g.game_date + "T12:00:00").toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" });
    const when = final ? `Final, ${day}` : g.status === "live" ? "Live now" : g.game_time_utc
      ? new Date(g.game_time_utc).toLocaleString([], { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : day;
    const team = (side) => `<span class="mu-team">${logo(g[`${side}_team_id`], g[`${side}_team`])}<span class="mu-name">${esc(g[`${side}_nick`] || g[`${side}_team`])}</span>${final ? `<b>${g[`${side}_score`]}</b>` : ""}</span>`;
    $("game-header").innerHTML = `${team("away")}<span class="muted">at</span>${team("home")}<span class="mu-when">${esc(when)}</span>`;
    document.title = `${g.away_nick || g.away_team} at ${g.home_nick || g.home_team} · HDub Bets`;

    const srcs = Object.keys(game.lines_sources || {});
    $("lines-source").innerHTML = `${srcs.length ? `<p>Lines from ${srcs.map(esc).join(", ")}.${game.credits_left != null ? ` ${esc(game.credits_left)} line lookups left this month.` : ""}</p>` : ""}${game.lines_note ? `<p>${esc(game.lines_note)}</p>` : ""}`;
    renderProps();
  }
  function renderProps() {
    $("prop-chips").innerHTML = game.props.map((p) =>
      `<button class="ptab ${p.key === state.prop ? "active" : ""}" aria-pressed="${p.key === state.prop}" data-prop="${p.key}">${esc(p.label)}</button>`).join("");
    centerProp();
  }
  function centerProp() {          // keep the selected stat in view when the bar scrolls
    const bar = $("prop-chips"), on = bar.querySelector(".active");
    if (on) bar.scrollLeft = on.offsetLeft - (bar.clientWidth - on.offsetWidth) / 2;
  }

  // ── left: player list ──
  function sortKey(p) {
    const w = p.windows && p.windows.l10;
    switch (state.sort) {
      case "l10": return w && w.pct != null ? -w.pct : 999;
      case "line": return p.line ? -p.line.line : 999;
      case "name": return p.name;
      default: return -p.usage_value;
    }
  }
  function renderList() {
    const q = state.search.trim().toLowerCase();
    const teams = [game.game.away_team, game.game.home_team];
    // Once lines are posted, list only players with a line. Before that, list the rotation
    // (players getting real minutes lately). Everyone else sits behind "Show more".
    const hasLines = game.players.some((p) => p.line);
    const isSel = (p) => String(p.player_id) === String(state.pid);
    const main = (p) => isSel(p) || (hasLines ? !!p.line : p.in_rotation);
    let hiddenCount = 0;
    const html = teams.map((t, i) => {
      const outs = game.players.filter((p) => p.team === t && isOut(p.injury));
      const outNote = outs.length ? `<div class="pl-out">Out: ${outs.map((p) => esc(p.name)).join(", ")}</div>` : "";
      const pool = game.players.filter((p) => p.team === t && !isOut(p.injury));
      if (!q && !state.showAll) hiddenCount += pool.filter((p) => !main(p)).length;
      const ps = pool.filter((p) => (q ? p.name.toLowerCase().includes(q) : state.showAll || main(p)))
        .sort((a, b) => { const ka = sortKey(a), kb = sortKey(b); return ka < kb ? -1 : ka > kb ? 1 : b.usage_value - a.usage_value; });
      const head = `<div class="pl-team">${logo(teamOf(t).id, t)}<span>${esc(teamOf(t).nick)}</span>${i && !q ? "" : `<small>Line</small><small title="${esc(HIT_TIP)}">Last 10</small>`}</div>`;
      if (!ps.length) return q ? "" : head + outNote;
      return head + ps.map((p) => {
        const w = p.windows && p.windows.l10, ln = p.line;
        const tag = p.injury ? injTag(p.injury) : p.in_rotation === false ? `<span class="inj bench" title="Played ${p.recent_played} of the last ${p.recent_of} team games">Bench</span>` : "";
        return `<button class="pl-row ${isSel(p) ? "active" : ""}" ${isSel(p) ? 'aria-current="true"' : ""} data-pid="${esc(p.player_id)}">
          ${photo(p.player_id, p.name)}
          <span class="pl-main"><span class="pl-name" title="${esc(p.name)}">${esc(p.name)}</span><span class="pl-meta">${Math.round(p.usage_value)} min ${udTag(ln)} ${tag}</span></span>
          <span class="pl-line">${!ln ? `<span class="muted">—</span>` : yesNo() ? (ln.over != null ? fmtPrice(ln.over) : "Yes") : `${ln.line}`}</span>
          <span class="pl-hit ${pctClass(w && w.pct)}" title="${w && w.n ? `${w.overs} of ${w.n - w.pushes}` : ""}">${w && w.pct != null ? `${w.pct}%` : "—"}</span>
        </button>`;
      }).join("") + (q ? "" : outNote);
    }).join("");
    const note = !hasLines && !yesNo() && game.game.status !== "final" ? `<p class="hint">No lines yet. Sportsbooks usually post them on game day. You can set your own line for any player.</p>` : "";
    const more = q ? "" : state.showAll ? `<button class="link-btn pl-more" id="pl-toggle">Show fewer players</button>`
      : hiddenCount ? `<button class="link-btn pl-more" id="pl-toggle">Show ${hiddenCount} more</button>` : "";
    $("player-list").innerHTML = note + (html || `<div class="empty">${q ? "No player by that name in this game." : "No players found for this game."}</div>`) + more;
  }

  // ── center: the player and the answer ──
  function renderHead(p) {
    const line = lineFor(p), ln = p.line, label = game.prop.label, focus = document.activeElement && document.activeElement.id;
    const hit = detail && line != null ? windowHit(win()) : null;
    const opp = teamOf(game.game.home_team === p.team ? game.game.away_team : game.game.home_team).nick;
    const span = win() === "season" ? `of ${plural(hit && hit.n, "game")} this season` : win() === "h2h" ? `of ${plural(hit && hit.n, "game")} against the ${esc(opp)}` : `of the last ${plural(hit && hit.n, "game")}`;
    const what = yesNo() ? esc(label) : `Over ${line} ${esc(label.toLowerCase())}`;
    const answer = line == null ? `<div class="ans-text"><b>Set a line</b><span>to see how often this player beats it.</span></div>`
      : !hit ? `<div class="ans-text muted">Loading…</div>`
      : !hit.n ? `<div class="ans-text"><b>${what}</b><span>No games to count yet.</span></div>`
      : `<div class="ans-pct ${pctClass(hit.pct)}">${hit.pct}%</div><div class="ans-text"><b>${what}</b>
          <span>${hit.overs} ${span}${filterChips().length ? " that match" : ""}${hit.pushes ? `, ${plural(hit.pushes, "tie")}` : ""} <i class="tip-i" tabindex="0" data-tip="${esc(HIT_TIP)}">ⓘ</i></span>
          ${hit.n < 5 ? `<span class="warn">Small sample</span>` : ""}</div>`;
    const implied = ln && state.manualLine == null ? ln.implied_over : null;
    const postedPrices = ln && state.manualLine == null ? prices(ln) : "";
    $("player-head").innerHTML = `
      ${photo(p.player_id, p.name, "big")}
      <div class="ph-who"><h2>${esc(p.name)}</h2><div class="muted">${esc(position(p.position))}${p.position ? ", " : ""}${esc(teamOf(p.team).nick)} ${injTag(p.injury)}</div></div>
      <div class="answer">${answer}</div>
      <div class="ph-line">
        ${yesNo() ? "" : `<div class="stepper" role="group" aria-label="Line"><button id="line-down" type="button" aria-label="Lower the line">−</button>
          <input id="manual-line" type="number" inputmode="decimal" step="0.5" min="0" value="${line ?? ""}" placeholder="Line" aria-label="Line">
          <button id="line-up" type="button" aria-label="Raise the line">+</button></div>`}
        ${state.manualLine == null ? udTag(ln) : ln ? `<button class="link-btn" id="clear-line" type="button">Back to ${ln.line}</button>` : `<button class="link-btn" id="clear-line" type="button">Clear</button>`}
        ${postedPrices ? `<span class="prices">${postedPrices}</span>` : ""}
        ${implied != null ? `<span class="muted">Odds imply ${implied}% (comparison) <i class="tip-i" tabindex="0" data-tip="${esc(IMPLIED_TIP)}">ⓘ</i></span>` : ""}
      </div>`;
    if (focus && $("player-head").contains($(focus))) $(focus).focus();
  }

  function chartGames() {
    if (!detail) return [];
    const ids = new Set(detail.window_games[win()]);
    return detail.games.filter((g) => ids.has(g.game_id)).reverse().map((g) => ({
      ...g,
      tip: `${g.label} ${g.is_home ? "vs" : "@"} ${g.opponent}: ${yesNo() ? (g.value ? "Yes" : "No") : g.value}\n${g.box}${g.out_names.length ? `\nOut: ${g.out_names.join(", ")}` : ""}`,
    }));
  }

  let chartWidth = 0;
  function renderChart(p) {
    const line = lineFor(p), gs = chartGames(), ov = SF.overlay(), box = $("chart");
    const resized = box.clientWidth !== chartWidth;
    chartWidth = box.clientWidth;
    box.classList.remove("loading");
    // Up to 25 games at once (fewer on small screens), then it scrolls sideways. Opens on the newest
    // games and stays put on redraws.
    const width = chartWidth || 700, was = box.querySelector(".chart-scroll");
    const fromEnd = was && was.clientWidth && !resized ? was.scrollWidth - was.clientWidth - was.scrollLeft : 0;
    const tonight = game.game, home = tonight.home_team === p.team;
    box.innerHTML = gs.length
      ? HDubChart.bars(gs, line, { width, height: width < 560 ? 250 : 290, overlay: ov, hits: true, yesNo: yesNo(),
          perView: Math.max(6, Math.min(25, Math.floor((width - 78) / (width < 560 ? 34 : 26)))),
          next: /^(scheduled|live)$/.test(tonight.status)
            ? { opponent: home ? tonight.away_team : tonight.home_team, is_home: home, label: tonight.game_date.slice(5).replace("-", "/") } : null })
      : `<div class="empty">${!detail.games.length ? "No games match these filters. Remove one to see more games."
          : win() === "h2h" ? "These teams haven't met this season with these filters." : "No games here yet. Try Last 20."}</div>`;
    const sc = box.querySelector(".chart-scroll");
    if (sc) sc.scrollLeft = sc.scrollWidth - sc.clientWidth - fromEnd;
    if (gs.length) HDubGameBox.attach(box, gs, yesNo() ? "PTS" : game.prop.short);
    const scrolls = sc && sc.scrollWidth > sc.clientWidth + 1;
    $("chart-legend").innerHTML = !gs.length ? "" : `
      ${ov ? `<span><i class="lg-dot"></i>${SF.legend(gs)}</span>` : ""}
      ${box.querySelector(".chart-ov-dot.low") ? `<span><i class="lg-dot low"></i>Played a lot less than usual</span>` : ""}
      <span>${matchMedia("(pointer: coarse)").matches ? "Tap" : "Click"} a game for details${scrolls ? ". Scroll left for older games" : ""}</span>`;
  }

  function renderHitStrip() {
    const line = lineFor(selected());
    $("hit-strip").innerHTML = WINDOWS.map(([k, label]) => {
      const h = windowHit(k);
      return `<button class="hs-cell ${k === state.win ? "active" : ""}" aria-pressed="${k === state.win}" data-win="${k}">
        <span class="hs-label">${label}</span><span class="hs-pct ${pctClass(h.pct)}">${line == null || h.pct == null ? "—" : `${h.pct}%`}</span>
        <span class="hit-n">${line == null ? plural(h.total, "game") : `${h.overs}/${h.n}`}</span></button>`;
    }).join("");
  }

  // ── filters ──
  function filterChips() {
    const name = (id) => ((detail && detail.teammates.find((t) => t.player_id === id)) || {}).name || "teammate";
    return [
      ...(state.venue !== "all" ? [{ k: "venue", text: state.venue === "home" ? "Home" : "Away" }] : []),
      ...(state.opp ? [{ k: "opp", text: `vs ${state.opp}` }] : []),
      ...(detail ? SF.chips().map((r) => ({ k: `range:${r.key}`, text: r.text })) : []),
      ...[...state.without].map((id) => ({ k: `without:${id}`, text: `Without ${name(id)}` })),
      ...[...state.with].map((id) => ({ k: `with:${id}`, text: `With ${name(id)}` })),
    ];
  }
  function clearChip(k) {
    const [type, id] = k.split(":");
    if (type === "venue") state.venue = "all";
    else if (type === "opp") state.opp = "";
    else if (type === "range") SF.clear(id);
    else state[type].delete(id);
    loadPlayer(true);
  }
  function renderFilters() {
    document.querySelectorAll("#venue-seg button").forEach((b) => b.classList.toggle("active", b.dataset.v === state.venue));
    $("opp-select").innerHTML = `<option value="">Any opponent</option>` + detail.opponents.map((o) => `<option ${o === state.opp ? "selected" : ""}>${esc(o)}</option>`).join("");
    const chips = filterChips();
    $("active-filters").innerHTML = !chips.length ? "" : chips.map((c) => `<button class="fchip" type="button" data-clear="${esc(c.k)}" aria-label="Remove ${esc(c.text)}">${esc(c.text)} <span aria-hidden="true">✕</span></button>`).join("")
      + `<span class="muted">${detail.games.length} of ${detail.total_games} games match</span>`;
    $("open-filters").textContent = chips.length ? `Filters (${chips.length})` : "Filters";
    $("reset-filters").disabled = !chips.length;
    $("apply-filters").textContent = `Show ${plural(chartGames().length, "game")}`;
  }

  // A Without/With button shows how many games it would leave, and is off when that's 0.
  function tmBtn(t, which, mode) {
    const active = mode === which, n = which === "without" ? t.if_without : t.if_with, off = !active && !n;
    return `<button type="button" data-tid="${esc(t.player_id)}" data-mode="${which}" class="${active ? "active" : ""}" aria-pressed="${active}" ${off ? 'disabled title="That would leave no games"' : `title="${plural(n, "game")}"`}>${which === "without" ? "Without" : "With"} <small>${n}</small></button>`;
  }
  function renderTeammates() {
    const inj = game.injuries || {};
    const modeOf = (t) => (state.without.has(t.player_id) ? "without" : state.with.has(t.player_id) ? "with" : "");
    const useful = detail.teammates.filter((t) => t.missed || modeOf(t)), rest = detail.teammates.length - useful.length;
    const rows = state.allMates ? detail.teammates : useful;
    $("teammates").innerHTML = rows.map((t) => {
      const mode = modeOf(t);
      return `<div class="tm-row ${mode}"><div class="tm-who"><div class="tm-name" title="${esc(t.name)}">${esc(t.name)}</div>
          <div class="muted">${t.missed ? `Missed ${t.missed}` : "Hasn't missed"} ${injTag(inj[t.player_id])}</div></div>
        <div class="tm-btns">${tmBtn(t, "without", mode)}${tmBtn(t, "with", mode)}</div></div>`;
    }).join("") + (rest ? `<button class="link-btn" type="button" data-all-mates>${state.allMates ? "Show fewer" : `Show ${rest} who ${rest === 1 ? "hasn't" : "haven't"} missed a game`}</button>` : "")
      || `<p class="hint">No teammates with enough games yet.</p>`;

    const s = detail.split, line = lineFor(selected());
    if (!s) { $("split-box").innerHTML = ""; return; }
    const col = (label, x) => `<div><span class="muted">${label}</span>
      <b class="${pctClass(x.hit && x.hit.pct)}">${line == null || !x.hit ? (x.avg ?? "—") : x.hit.pct == null ? "—" : `${x.hit.pct}%`}</b>
      <span class="muted">${plural(x.n, "game")}${yesNo() || x.avg == null ? "" : `, avg ${x.avg}`}</span>${x.low_sample ? `<span class="warn">Small sample</span>` : ""}</div>`;
    $("split-box").innerHTML = `<div class="split"><div class="split-who">${s.names.map(esc).join(" and ")}</div><div class="split-cols">${col("Without", s.without)}${col("With", s.with)}</div></div>`;
  }

  // Reference only: who's out or doubtful. Nothing is selected for you.
  function renderInjuryReport() {
    const rows = game.injury_report || [], p = selected(), teams = [game.game.away_team, game.game.home_team];
    if (p) teams.sort((a, b) => (b === p.team) - (a === p.team));        // this player's team first
    $("injury-report").innerHTML = teams.map((t) => {
      const list = rows.filter((r) => r.team === t);
      return `<div class="ir-team"><div class="ir-name">${esc(teamOf(t).nick)}</div>${list.length
        ? list.map((r) => `<div class="ir-line"><span title="${esc(r.detail || "")}">${esc(r.name)}</span>${injTag(r)}</div>`).join("") : `<div class="muted">No one listed</div>`}</div>`;
    }).join("");
  }

  // ── renders ──
  // ── NBA shot chart: same games as the bar chart (window + filters). Off the page since Dec 3;
  // to bring it back, add #shots-card and the nba/shot-chart.js script to the page. ──
  const shotsCache = {};          // player id → {shots, league, notes} | {error} | "loading"
  let shotDots = true;
  function renderShots() {
    const card = $("shots-card");
    if (!card || !window.HDubShots) return;
    const p = selected();
    if (!p || !detail) { card.innerHTML = ""; return; }
    const pid = String(p.player_id), title = `<div class="card-title">Shot chart · ${esc(p.name)}</div>`;
    const data = shotsCache[pid];
    if (data === undefined) {
      shotsCache[pid] = "loading";
      getJSON(api(`/players/${encodeURIComponent(pid)}/shots`))
        .then((d) => { shotsCache[pid] = d; })
        .catch((e) => { shotsCache[pid] = { error: e.message }; })
        .then(() => { if (String(state.pid) === pid) renderShots(); });
    }
    if (data === undefined || data === "loading") {
      card.innerHTML = `${title}<div class="muted small">Loading shots from the NBA stats site (first time for this player takes a few seconds)…</div>`;
      return;
    }
    if (data.error) {
      delete shotsCache[pid];       // try again next time
      card.innerHTML = `${title}<div class="muted small">Couldn't load shots: ${esc(data.error)}</div>`;
      return;
    }
    const ids = new Set(detail.window_games[win()] || []);
    const shots = data.shots.filter((s) => ids.has(s.g));
    const yy = data.shots.reduce((m, s) => (s.g.slice(3, 5) > m ? s.g.slice(3, 5) : m), "");
    const season = data.shots.filter((s) => s.g.slice(3, 5) === yy);
    const filtered = filterChips().length;
    const winLabel = `${(WINDOWS.find(([k]) => k === win()) || ["", win()])[1]} · ${ids.size} games${filtered ? " with your filters" : ""}`;
    card.innerHTML = `<div class="shots-head">${title}
        <label class="small muted push-right"><input type="checkbox" id="shot-dots" ${shotDots ? "checked" : ""}> show every shot</label></div>`
      + (data.shots.length ? HDubShots.render({ shots, season, league: data.league || {}, windowLabel: winLabel, showDots: shotDots })
                           : `<div class="muted small">No shots on file for him yet.</div>`)
      + (data.notes || []).map((n) => `<div class="muted small">${esc(n)}</div>`).join("");
  }
  document.addEventListener("change", (e) => { if (e.target.id === "shot-dots") { shotDots = e.target.checked; renderShots(); } });

  function renderPlayer() {
    const p = selected();
    if (!p) { $("player-head").innerHTML = `<div class="empty">Pick a player to start.</div>`; return; }
    if (!detail) { renderHead(p); return; }          // still loading
    SF.update(detail);
    renderHead(p);
    renderHitStrip();
    renderFilters();
    renderChart(p);
    $("player-avgs").innerHTML = SF.header(chartGames());
    $("defense-card").innerHTML = HDubDefense.render(detail.defense, yesNo());
    HDubLineups.matchups($("matchups-card"), api(`/players/${encodeURIComponent(p.player_id)}/matchups`), luCtx());
    HDubLineups.render(luCtx());
    HDubSimilar.show($("similar-card"), api(`/players/${encodeURIComponent(p.player_id)}/similar?prop=${encodeURIComponent(state.prop)}`));
    renderTeammates();
    renderShots();
  }

  // Lineups and matchups (NBA only) need the players, lines and injuries on this page.
  const luCtx = () => ({ players: game.players, injuries: game.injuries || {}, pid: state.pid, prop: state.prop, yesNo: yesNo(),
    name: (selected() || {}).name, nick: (t) => teamOf(t).nick,
    onPick: (pid) => { selectPlayer(pid); $("player-head").scrollIntoView({ behavior: "smooth", block: "start" }); } });
  function loadLineups(force) { if (window.HDubLineups && game) HDubLineups.load($("lineups-card"), api("/lineups"), luCtx(), force); }

  // ── loading ──
  async function loadGame() {
    const seq = ++gameSeq;
    if (!game) $("player-list").innerHTML = `<div class="skel pl-skel"></div>`.repeat(8);
    $("player-list").classList.add("loading");
    $("chart").classList.add("loading");
    let g;
    try {
      g = await getJSON(api(`/props?prop=${encodeURIComponent(state.prop)}`));
    } catch (e) {
      if (seq !== gameSeq) return;
      $("player-list").classList.remove("loading");
      $("player-list").innerHTML = `<div class="empty">Couldn't load this game. Reload the page to try again.<br><small>${esc(e.message)}</small></div>`;
      return;
    }
    if (seq !== gameSeq) return;               // another stat was picked meanwhile
    game = g;
    detail = null;                             // the old stat's numbers must not show under the new one
    $("player-list").classList.remove("loading");
    renderGame();
    if (!selected()) {
      const ranked = game.players.filter((p) => !isOut(p.injury)).sort((a, b) => (b.line ? 1 : 0) - (a.line ? 1 : 0)
        || (b.in_rotation ? 1 : 0) - (a.in_rotation ? 1 : 0) || b.usage_value - a.usage_value);
      state.pid = ranked.length ? String(ranked[0].player_id) : null;
    }
    renderList();
    renderInjuryReport();
    syncUrl();
    loadLineups();
    loadPlayer();
  }

  // quiet: keep the current chart as it is while the new numbers load (used while dragging a slider).
  async function loadPlayer(quiet = false) {
    clearTimeout(lineTimer);
    const p = selected();
    if (!p) { renderPlayer(); return; }
    const seq = ++detailSeq;
    const q = new URLSearchParams({ prop: game.prop.key, venue: state.venue });
    const line = lineFor(p);
    if (line != null) q.set("line", line);
    if (state.opp) q.set("opp", state.opp);
    if (state.without.size) q.set("without", [...state.without].join(","));
    if (state.with.size) q.set("with", [...state.with].join(","));
    if (SF.query()) q.set("stats", SF.query());
    if (!detail) renderHead(p);
    if (!quiet) {
      if (!$("chart").firstChild) $("chart").innerHTML = `<div class="skel chart-skel"></div>`;
      $("chart").classList.add("loading");
    }
    try {
      const d = await getJSON(api(`/players/${encodeURIComponent(p.player_id)}/detail?${q}`));
      if (seq !== detailSeq) return;          // a newer request is on its way
      detail = d;
      renderPlayer();
    } catch (e) {
      if (seq !== detailSeq) return;
      $("chart").classList.remove("loading");
      $("chart").innerHTML = `<div class="empty">Couldn't load this player. Pick them again to retry.<br><small>${esc(e.message)}</small></div>`;
      detail = null;
    }
  }

  function selectPlayer(pid) {
    if (String(pid) !== String(state.pid)) {
      state.pid = String(pid);
      state.manualLine = null;
      state.without.clear(); state.with.clear();
      state.opp = "";
      SF.newPlayer();                          // sliders are set per player
      detail = null;
      renderList();
      renderInjuryReport();
    }
    if (phone.matches && state.view === "list") {      // phones: open the player, and let the back button return
      listScroll = scrollY;
      setView("player");
      history.pushState({ fromList: true }, "");
      scrollTo(0, 0);
    } else setView("player");
    syncUrl();
    if (!detail) loadPlayer();
  }

  function backToList() { setView("list"); syncUrl(); scrollTo(0, listScroll); }
  $("to-list").addEventListener("click", () => { if (history.state && history.state.fromList) history.back(); else backToList(); });
  addEventListener("popstate", (e) => { if (e.state && e.state.fromList) { setView("player"); syncUrl(); } else if (phone.matches) backToList(); });

  function setProp(prop) {
    if (prop === state.prop || !game) return;
    state.prop = prop;
    state.manualLine = null;
    renderProps();
    syncUrl();
    loadGame();
  }

  function setLine(v) {
    const p = selected();
    state.manualLine = v == null || !Number.isFinite(v) || (p.line && v === p.line.line) ? null : Math.max(0, v);
    renderPlayer();
    clearTimeout(lineTimer);
    lineTimer = setTimeout(() => loadPlayer(true), 300);      // refreshes the with / without numbers
  }
  function stepLine(by) {
    const now = lineFor(selected()), avg = detail && detail.windows.season.avg;
    setLine(now == null ? Math.floor(avg || 0) + 0.5 : Math.max(0.5, now + by));
  }

  // ── events ──
  $("prop-chips").addEventListener("click", (e) => { const b = e.target.closest(".ptab"); if (b) setProp(b.dataset.prop); });
  $("sort-select").addEventListener("change", (e) => { state.sort = e.target.value; if (game) renderList(); });
  $("player-search").addEventListener("input", (e) => { state.search = e.target.value; if (game) renderList(); });
  $("player-list").addEventListener("click", (e) => {
    if (e.target.id === "pl-toggle") { state.showAll = !state.showAll; renderList(); return; }
    const b = e.target.closest(".pl-row"); if (b) selectPlayer(b.dataset.pid);
  });
  $("player-head").addEventListener("change", (e) => { if (e.target.id === "manual-line") setLine(parseFloat(e.target.value)); });
  $("player-head").addEventListener("click", (e) => {
    const id = (e.target.closest("button") || {}).id;
    if (id === "line-up") stepLine(1); else if (id === "line-down") stepLine(-1); else if (id === "clear-line") setLine(null);
  });
  $("hit-strip").addEventListener("click", (e) => {
    const b = e.target.closest("[data-win]");
    if (b) { state.win = state.win === b.dataset.win ? null : b.dataset.win; renderPlayer(); }
  });
  $("venue-seg").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { state.venue = state.venue === b.dataset.v ? "all" : b.dataset.v; loadPlayer(true); } });
  $("opp-select").addEventListener("change", (e) => { state.opp = e.target.value; loadPlayer(true); });
  SF.mount($("stat-filter"), { onFilter: () => loadPlayer(true), onView: () => renderPlayer() });
  $("active-filters").addEventListener("click", (e) => { const b = e.target.closest("[data-clear]"); if (b) clearChip(b.dataset.clear); });
  $("reset-filters").addEventListener("click", () => {
    Object.assign(state, { venue: "all", opp: "" });
    SF.clear();
    state.without.clear(); state.with.clear();
    loadPlayer(true);
  });
  $("teammates").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b || b.disabled) return;
    if ("allMates" in b.dataset) { state.allMates = !state.allMates; renderTeammates(); return; }
    const id = b.dataset.tid, set = state[b.dataset.mode], other = b.dataset.mode === "without" ? state.with : state.without;
    if (set.has(id)) set.delete(id); else { set.add(id); other.delete(id); }
    loadPlayer(true);
  });

  // ── filters panel (medium and small screens) ──
  function openFilters(open) {
    const was = root.classList.contains("filters-open");
    root.classList.toggle("filters-open", open);
    document.documentElement.classList.toggle("no-scroll", open);
    $("open-filters").setAttribute("aria-expanded", open);
    if (open) $("filters").focus({ preventScroll: true }); else if (was && drawer.matches) $("open-filters").focus({ preventScroll: true });
  }
  $("open-filters").addEventListener("click", () => openFilters(true));
  ["close-filters", "apply-filters", "filters-backdrop"].forEach((id) => $(id).addEventListener("click", () => openFilters(false)));
  addEventListener("keydown", (e) => { if (e.key === "Escape" && root.classList.contains("filters-open")) openFilters(false); });

  // The Last 5 / 10 / 20 buttons live in the filters, or above the chart when the filters are tucked away.
  function placeStrip() { (drawer.matches ? $("window-slot") : $("window-home")).append($("hit-strip")); if (!drawer.matches) openFilters(false); }
  drawer.addEventListener("change", placeStrip);
  phone.addEventListener("change", () => { if (game) syncUrl(); });
  placeStrip();

  // Redraw the chart whenever its space changes size, so it always fits.
  addEventListener("resize", centerProp);
  let sizeTimer = null;
  new ResizeObserver(() => {
    if (Math.abs($("chart").clientWidth - chartWidth) < 2 || !$("chart").clientWidth) return;
    clearTimeout(sizeTimer);
    sizeTimer = setTimeout(() => { if (detail && selected()) renderChart(selected()); }, 60);
  }).observe($("chart"));

  document.addEventListener("hdub:refreshed", () => { loadLineups(true); if (detail) loadPlayer(true); });
  loadGame();
})();
