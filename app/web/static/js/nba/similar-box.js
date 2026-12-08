// NBA: how similar players did against this opponent, against their line that day.
// Play style = closest players by minutes and stats. Position = same PG / SG / SF / PF / C.
(function () {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const FIRST = 8;
  const TIP = "Play style: the 40 players closest to him this season by minutes, scoring, rebounds, assists, threes, free throws, steals, blocks and turnovers. The stat you picked counts most. Position: everyone who plays his position. A small sample, so treat it as a hint.";
  const cls = (v) => (v > 0 ? "up" : v < 0 ? "down" : "");
  const sign = (v, unit = "") => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v)}${unit}`;
  let card, url = null, data = null, mode = "style", all = false;

  function draw() {
    card.classList.toggle("hidden", !data);
    if (!data) return;
    const s = data[mode], rows = all ? s.rows : s.rows.slice(0, FIRST);
    const btn = (m, label) => `<button data-mode="${m}" class="${mode === m ? "active" : ""}">${label}</button>`;
    const pct = s.n ? Math.round((100 * s.overs) / s.n) : null;
    const who = mode === "style" ? `Most similar: ${data.closest.map(esc).join(", ")}` : data.position ? `Everyone listed as ${esc(data.position)}` : "No exact position on file";
    card.innerHTML = `
      <div class="sp-head"><div class="card-title">Similar players vs ${esc(data.team)} <span class="tip-i" tabindex="0" data-tip="${esc(TIP)}">ⓘ</span></div>
        <div class="seg">${btn("style", "Play style")}${btn("by_position", "Position")}</div></div>
      <div class="muted">${who}</div>
      ${!s.rows.length ? `<div class="empty">None of them have played the ${esc(data.team)} with a ${data.ref === "Line" ? "line" : "big enough role"} yet.</div>` : `
      <div class="sp-sum">
        <div><b class="${pct == null ? "" : cls(pct - 50)}">${pct == null ? "—" : `${pct}%`}</b><span class="muted">went over (${s.overs} of ${s.n})</span></div>
        <div><b class="${cls(s.diff)}">${sign(s.diff)}</b><span class="muted">average vs ${data.ref === "Line" ? "the line" : "season average"}</span></div>
        <div><b class="${cls(s.diff_pct)}">${sign(s.diff_pct, "%")}</b><span class="muted">as a percentage</span></div>
      </div>
      <table class="sp-table"><thead><tr><th>Date</th><th>Team</th><th>Player</th><th class="num">${esc(data.ref)}</th><th class="num">Result</th><th class="num">+/−</th></tr></thead>
      <tbody>${rows.map((r) => `<tr><td>${esc(r.game_date.slice(5).replace("-", "/"))}</td><td>${esc(r.team)}</td><td>${esc(r.name)}</td>
        <td class="num">${r.ref}</td><td class="num">${r.value}</td><td class="num sp-tag ${cls(r.value - r.ref)}">${sign(r.pct, "%")}</td></tr>`).join("")}</tbody></table>
      ${s.rows.length > FIRST ? `<button class="link-btn sp-more" data-more>${all ? "Show fewer" : `Show all ${s.rows.length}`}</button>` : ""}`}`;
  }

  async function show(node, newUrl) {
    if (!card) {
      card = node;
      card.addEventListener("click", (e) => {
        const b = e.target.closest("button");
        if (!b) return;
        if ("more" in b.dataset) all = !all;
        else { mode = mode === b.dataset.mode ? "style" : b.dataset.mode; all = false; }      // second click: back to Play style
        draw();
      });
    }
    if (newUrl === url) return;                 // same player and prop: nothing to reload
    url = newUrl; data = null; all = false;
    draw();
    try {
      const r = await fetch(newUrl);
      const d = r.ok ? (await r.json()).similar : null;
      if (url === newUrl) { data = d; draw(); }
      if (!r.ok && url === newUrl) url = null;   // try again next time
    } catch (_) { if (url === newUrl) url = null; }
  }

  window.HDubSimilar = { show };
})();
