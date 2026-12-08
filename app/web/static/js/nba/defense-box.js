// NBA: the opponent defense box under the chart. Labels instead of rankings, so green
// always means "helps the over" and red "helps the under".
(function () {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const SIDE = { 1: ["over", "Helps over"], 0: ["", "Average"], "-1": ["under", "Helps under"] };
  const TIP = "Helps over: one of the 10 teams where this number helps players most. Helps under: one of the 10 where it helps least. It's a small nudge, and the line usually accounts for it already.";

  window.HDubDefense = {
    // yesNo: double-double / triple-double, where there's no over or under.
    render: (d, yesNo) => `<div class="card-title">${esc(d.team)} defense <span class="tip-i" tabindex="0" data-tip="${esc(TIP)}">ⓘ</span></div>`
      + (d.rows.length ? d.rows.map((r) => `<div class="db-row">
          <div class="db-label">${esc(r.label)}<div class="muted">${r.pct != null ? esc(r.note) : `${r.note ? `${esc(r.note)} · ` : ""}league average ${r.avg.toFixed(1)}`}</div></div>
          <div class="db-val">${r.pct != null ? `${r.pct > 0 ? "+" : r.pct < 0 ? "−" : ""}${Math.abs(r.pct)}%` : r.value.toFixed(1)}</div><div class="db-tag ${SIDE[r.side][0]}">${yesNo ? SIDE[r.side][1].replace("over", "yes").replace("under", "no") : SIDE[r.side][1]}</div></div>`).join("")
        : `<div class="muted small">No games on file for this team yet.</div>`),
  };
})();
