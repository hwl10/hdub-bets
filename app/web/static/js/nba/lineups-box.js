// NBA: starting lineups side by side by position (from the NBA's own lineup page; ESPN's
// depth chart before it's posted, and for the bench order), and who guarded the player.
(function () {
  const { esc, photo } = HDubUI;
  const STATUS_TIP = {
    Confirmed: "The team's official starting five, from NBA.com.",
    Expected: "NBA.com's expected starters. Teams confirm about 30 minutes before tip-off.",
    Projected: "NBA.com hasn't posted this lineup yet (usually on game day), so these are the top names on ESPN's depth chart.",
  };
  const MU_TIP = "From the NBA's player tracking: who was guarding him, for how long, and what he did on those plays. Only the games against this team, so samples are small. A few minutes is not much to go on.";

  // ── Starting lineups ──
  let lu = { node: null, data: null, url: null };
  function renderLineups(ctx) {
    const { node, data } = lu;
    if (!node) return;
    node.classList.toggle("hidden", !data || !data.teams.some((t) => t.starters.length));
    if (!data || node.classList.contains("hidden")) { if (data && data.note) { node.classList.remove("hidden"); node.innerHTML = `<div class="card-title">Starting lineups</div><div class="muted small">${esc(data.note)}</div>`; } return; }
    const [away, home] = data.teams;
    const known = (pid) => pid != null && ctx.players.some((p) => String(p.player_id) === String(pid));
    const lineOf = (pid) => { const p = ctx.players.find((x) => String(x.player_id) === String(pid)); return p && p.line && !ctx.yesNo ? p.line.line : null; };
    const who = (s, side) => {
      if (!s) return `<span class="lu-who ${side} empty">—</span>`;
      const ln = lineOf(s.player_id), sel = String(s.player_id) === String(ctx.pid);
      const inner = `${s.player_id ? photo(s.player_id, s.name) : ""}<span class="lu-name"><span>${esc(s.name)}</span>${ln != null ? `<small>${ln}</small>` : ""}</span>`;
      return known(s.player_id) ? `<button class="lu-who ${side} ${sel ? "active" : ""}" data-pid="${esc(s.player_id)}" title="Open ${esc(s.name)}">${inner}</button>` : `<span class="lu-who ${side}">${inner}</span>`;
    };
    const head = (t) => `<div class="lu-team">${esc(ctx.nick(t.team))} ${t.status ? `<span class="lu-st ${t.status.toLowerCase()}" tabindex="0" data-tip="${esc(STATUS_TIP[t.status] || "")}">${esc(t.status)}</span>` : ""}</div>`;
    const pos = ["PG", "SG", "SF", "PF", "C"];
    const at = (t, p, i) => t.starters.find((s) => s.position === p) || (t.starters.every((s) => !pos.includes(s.position)) ? t.starters[i] : null);
    const rows = pos.map((p, i) => `<div class="lu-row">${who(at(away, p, i), "a")}<span class="lu-pos">${p}</span>${who(at(home, p, i), "h")}</div>`).join("");
    const out = (pid) => { const inj = ctx.injuries[String(pid)]; return inj && /^out|susp/i.test(inj.status); };
    const bench = (t) => t.bench.filter((b) => !out(b.player_id)).map((b) => known(b.player_id)
      ? `<button class="lu-b" data-pid="${esc(b.player_id)}">${esc(b.name)} <span class="muted">${esc(b.position)}</span></button>`
      : `<span class="lu-b">${esc(b.name)} <span class="muted">${esc(b.position)}</span></span>`).join("") || `<span class="muted">—</span>`;
    const inactive = (t) => t.inactive.map((pid) => (ctx.players.find((p) => String(p.player_id) === String(pid)) || {}).name).filter(Boolean);
    const inact = [away, home].map((t) => inactive(t).length ? `${esc(ctx.nick(t.team))}: ${inactive(t).map(esc).join(", ")}` : "").filter(Boolean).join(" · ");
    node.innerHTML = `<div class="card-title">Starting lineups</div>
      <div class="lu-heads">${head(away)}<span></span>${head(home)}</div>
      <div class="lu-grid">${rows}</div>
      <details class="lu-more"><summary>Bench, in depth-chart order</summary>
        <div class="lu-bench"><div>${bench(away)}</div><div>${bench(home)}</div></div>
        <p class="muted small">Depth charts are ESPN's; the NBA doesn't publish one.${inact ? ` Inactive tonight (NBA.com): ${inact}.` : ""}</p></details>
      ${data.note ? `<p class="muted small">${esc(data.note)}</p>` : ""}`;
    const d = node.querySelector("details");
    if (d) { d.open = !!lu.open; d.addEventListener("toggle", () => { lu.open = d.open; }); }
  }
  async function loadLineups(node, url, ctx, force) {
    if (!lu.node) { lu.node = node; node.addEventListener("click", (e) => { const b = e.target.closest("[data-pid]"); if (b && lu.onPick) lu.onPick(b.dataset.pid); }); }
    lu.onPick = ctx.onPick;
    if (url === lu.url && !force) { renderLineups(ctx); return; }
    lu.url = url;
    try {
      const r = await fetch(url);
      if (r.ok && lu.url === url) lu.data = await r.json();
    } catch (_) { /* keep what we had */ }
    renderLineups(ctx);
  }

  // ── Who guards him ──
  let mu = { node: null, url: null, data: null, all: false };
  const FIRST = 6;
  const HL = { pts: ["pts", "fg", "fg3"], fg3m: ["fg3"], ast: ["ast"], tov: ["tov"], pa: ["pts", "fg", "ast"], pr: ["pts", "fg"], pra: ["pts", "fg", "ast"], ra: ["ast"] };
  function renderMatchups(ctx) {
    const { node, data } = mu;
    if (!node) return;
    node.classList.toggle("hidden", !data);
    if (!data) return;
    const first = (ctx.name || "him").split(" ")[0];
    const title = `<div class="card-title">Who guarded ${esc(first)} <span class="tip-i" tabindex="0" data-tip="${esc(MU_TIP)}">ⓘ</span></div>`;
    if (!data.rows.length) {
      node.innerHTML = `${title}<div class="muted small">${data.note ? esc(data.note) : `No tracking data against the ${esc(ctx.nick(data.team))} this season or last.`}</div>`;
      return;
    }
    const hl = new Set(HL[ctx.prop] || []), c = (k) => (hl.has(k) ? "num hl" : "num");
    const games = Math.max(...data.rows.map((r) => r.gp));
    const rows = mu.all ? data.rows : data.rows.slice(0, FIRST);
    node.innerHTML = `${title}
      <div class="muted small">Against the ${esc(ctx.nick(data.team))} ${data.this_season ? "this season" : `last season (${esc(data.season)}), since they haven't met this season`}: up to ${games} game${games === 1 ? "" : "s"}. Minutes are time guarding him.</div>
      <table class="sp-table mu-table"><thead><tr><th>Defender</th><th class="num">Min</th><th class="${c("pts")}">Pts</th><th class="${c("fg")}">FG</th><th class="${c("fg3")}">3P</th><th class="${c("ast")}">Ast</th><th class="${c("tov")}">TO</th></tr></thead>
      <tbody>${rows.map((r) => `<tr><td><span class="mu-who">${photo(r.def_player_id, r.def_name)}<span>${esc(r.def_name)}${r.starting ? ` <span class="lu-st ${(data.starters_status || "").toLowerCase()}">Starts</span>` : ""}</span></span></td>
        <td class="num">${r.minutes}</td><td class="${c("pts")}">${r.pts}</td><td class="${c("fg")}">${r.fgm}/${r.fga}</td><td class="${c("fg3")}">${r.fg3m}/${r.fg3a}</td><td class="${c("ast")}">${r.ast}</td><td class="${c("tov")}">${r.tov}</td></tr>`).join("")}</tbody></table>
      ${data.rows.length > FIRST ? `<button class="link-btn" data-more>${mu.all ? "Show fewer" : `Show all ${data.rows.length}`}</button>` : ""}
      ${data.note ? `<p class="muted small">${esc(data.note)}</p>` : ""}`;
  }
  async function loadMatchups(node, url, ctx) {
    if (!mu.node) { mu.node = node; node.addEventListener("click", (e) => { if (e.target.closest("[data-more]")) { mu.all = !mu.all; renderMatchups(mu.ctx); } }); }
    mu.ctx = ctx;
    if (url === mu.url) { renderMatchups(ctx); return; }
    mu.url = url; mu.data = null; mu.all = false;
    renderMatchups(ctx);
    try {
      const r = await fetch(url);
      const d = r.ok ? await r.json() : null;
      if (mu.url === url) { mu.data = d; renderMatchups(ctx); if (!d) mu.url = null; }
    } catch (_) { if (mu.url === url) mu.url = null; }
  }

  window.HDubLineups = { load: loadLineups, render: renderLineups, matchups: loadMatchups };
})();
