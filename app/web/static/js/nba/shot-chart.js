// NBA shot chart: half court (hoop at the top, as if you're standing at half court
// facing it), a dot per shot, and a badge per zone with FG% vs the league average.
// Coordinates are the NBA's own: tenths of a foot, hoop at (0, 0), negative x = left.
(function () {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const ZONES = {
    ra:    { label: "Restricted area", x: 0, y: 26 },
    paint: { label: "Paint (non-RA)", x: 0, y: 104 },
    mid_l: { label: "Mid-range left", x: -142, y: 90 },
    mid_c: { label: "Mid-range middle", x: 0, y: 190 },
    mid_r: { label: "Mid-range right", x: 142, y: 90 },
    c3_l:  { label: "Corner 3 left", x: -214, y: 18 },
    c3_r:  { label: "Corner 3 right", x: 214, y: 18 },
    ab3_l: { label: "Above-the-break 3 left", x: -168, y: 262 },
    ab3_c: { label: "Above-the-break 3 middle", x: 0, y: 310 },
    ab3_r: { label: "Above-the-break 3 right", x: 168, y: 262 },
  };
  const GROUPS = [["Rim", ["ra"]], ["Paint", ["paint"]], ["Mid-range", ["mid_l", "mid_c", "mid_r"]],
                  ["3PT", ["c3_l", "c3_r", "ab3_l", "ab3_c", "ab3_r"]]];
  const MIN_FGA = 5;      // fewer attempts than this: show the count but no hot/cold color
  const GAP = 4;          // FG% points above/below league to color a zone

  function court() {
    const L = 'class="court-line"';
    return `
      <rect x="-250" y="-47.5" width="500" height="470" class="court-floor"/>
      <rect x="-80" y="-47.5" width="160" height="190" ${L}/>
      <rect x="-60" y="-47.5" width="120" height="190" ${L}/>
      <circle cx="0" cy="142.5" r="60" ${L}/>
      <path d="M -40 0 A 40 40 0 0 0 40 0" ${L}/>
      <line x1="-220" y1="-47.5" x2="-220" y2="89.5" ${L}/>
      <line x1="220" y1="-47.5" x2="220" y2="89.5" ${L}/>
      <path d="M -220 89.5 A 237.5 237.5 0 0 0 220 89.5" ${L}/>
      <line x1="-30" y1="-7.5" x2="30" y2="-7.5" class="court-line strong"/>
      <circle cx="0" cy="0" r="7.5" class="court-line strong"/>`;
  }

  function zoneTable(shots) {
    const t = {};
    Object.keys(ZONES).forEach((z) => (t[z] = { fga: 0, fgm: 0 }));
    shots.forEach((s) => { if (t[s.z]) { t[s.z].fga++; t[s.z].fgm += s.m; } });
    return t;
  }

  function diet(shots) {
    const n = shots.filter((s) => ZONES[s.z]).length;
    return GROUPS.map(([label, zs]) => {
      const k = shots.filter((s) => zs.includes(s.z));
      return { label, share: n ? Math.round((100 * k.length) / n) : null, fga: k.length,
               pct: k.length ? Math.round((100 * k.reduce((a, s) => a + s.m, 0)) / k.length) : null };
    });
  }

  function badge(z, t, league) {
    const pos = ZONES[z], pct = t.fga ? (100 * t.fgm) / t.fga : null, lg = league[z];
    let cls = "zb-none";
    if (t.fga >= MIN_FGA && pct != null && lg != null) cls = pct >= lg + GAP ? "zb-hot" : pct <= lg - GAP ? "zb-cold" : "zb-avg";
    else if (t.fga) cls = "zb-small";
    const tip = `${pos.label}: ${t.fgm}/${t.fga}${pct != null ? ` · ${pct.toFixed(0)}%` : ""}${lg != null ? ` · league ${lg}%` : ""}${t.fga && t.fga < MIN_FGA ? " · small sample" : ""}`;
    return `<g class="zbadge ${cls}" transform="translate(${pos.x} ${pos.y})"><title>${esc(tip)}</title>
      <rect x="-31" y="-17" width="62" height="34" rx="7"/>
      <text y="-2" class="zb-pct">${pct != null ? pct.toFixed(0) + "%" : "—"}</text>
      <text y="11" class="zb-n">${t.fgm}/${t.fga}</text></g>`;
  }

  // shots: [{g, x, y, m, z, t}] already filtered to the window's games; season: this season's shots.
  function render({ shots, season, league, windowLabel, showDots }) {
    const t = zoneTable(shots);
    const dots = showDots ? shots.filter((s) => s.y <= 418).map((s) => s.m
      ? `<circle cx="${s.x}" cy="${s.y}" r="4.5" class="shot made"/>`
      : `<g class="shot miss" transform="translate(${s.x} ${s.y})"><line x1="-3.5" y1="-3.5" x2="3.5" y2="3.5"/><line x1="-3.5" y1="3.5" x2="3.5" y2="-3.5"/></g>`).join("") : "";
    const svg = `<svg viewBox="-250 -52 500 470" class="court" role="img" aria-label="Shot chart">${court()}
      <g class="shots">${dots}</g>${Object.keys(ZONES).map((z) => badge(z, t[z], league)).join("")}</svg>`;

    const fga = shots.length, fgm = shots.reduce((a, s) => a + s.m, 0);
    const threes = shots.filter((s) => s.t), tm = threes.reduce((a, s) => a + s.m, 0);
    const now = diet(shots), base = diet(season);
    const rows = now.map((d, i) => {
      const b = base[i], delta = d.share != null && b.share != null ? d.share - b.share : null;
      const arrow = delta == null || Math.abs(delta) < 4 ? "" : delta > 0 ? ` <span class="up">▲${delta}</span>` : ` <span class="down">▼${-delta}</span>`;
      return `<tr><td>${d.label}</td><td class="num">${d.share ?? "—"}${d.share != null ? "%" : ""}${arrow}</td>
        <td class="num muted">${b.share ?? "—"}${b.share != null ? "%" : ""}</td>
        <td class="num">${d.pct ?? "—"}${d.pct != null ? "%" : ""} <span class="muted small">(${d.fga})</span></td></tr>`;
    }).join("");

    return `<div class="shots-wrap">
      <div class="court-box">${svg}
        <div class="shot-legend small muted"><span class="lg-made">●</span> made <span class="lg-miss">✕</span> missed ·
          zone color = FG% vs league (<span class="zb-hot-t">≥${GAP} pts better</span>, <span class="zb-cold-t">≥${GAP} worse</span>, grey under ${MIN_FGA} shots)</div>
      </div>
      <div class="shot-side">
        <div class="shot-total"><span class="big">${fga ? Math.round((100 * fgm) / fga) : "—"}%</span> FG
          <span class="muted">· ${fgm}/${fga}</span></div>
        <div class="small muted">3PT ${tm}/${threes.length}${threes.length ? ` (${Math.round((100 * tm) / threes.length)}%)` : ""} · ${esc(windowLabel)}</div>
        <table class="diet"><thead><tr><th>Shot mix</th><th class="num">Here</th><th class="num">Season</th><th class="num">FG%</th></tr></thead>
          <tbody>${rows}</tbody></table>
        <div class="small muted">"Here" = the games in the chart above (window + filters). ▲▼ = share changed by 4+ points vs his whole season.</div>
      </div></div>`;
  }

  window.HDubShots = { render };
})();
