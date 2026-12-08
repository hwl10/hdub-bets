// Shared SVG charts. League-agnostic.
//
// bars(): one bar per game, green = over the line, red = under, grey = push,
// dashed line = the prop line. Optional `overlay` draws a second series (e.g.
// minutes) as dots + a line on its own 0–max scale, so low-minute games and
// blowouts that drag a hit rate down are easy to spot. Dots under 75% of the
// player's average turn amber.
//   overlay: { key: "minutes", label: "Minutes", max: 48, unit: " min" }   (min: scale start, default 0)
// `hits: true` adds an invisible full-height target per game (.chart-hit) in place of the
// browser's plain tooltips, for pages that open their own box.
// `perView: 25` keeps bars readable: past 25 the chart scrolls sideways (.chart-scroll), with the
// line's value on the left and the overlay scale on the right staying put.
// `yesNo`: values are 1 / 0, shown as Yes / No with no line across.
// `width` is in real pixels, so text stays readable at any size.
// `next: {opponent, is_home, label}` adds an empty dashed bar for the upcoming game.
const chartEsc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

window.HDubChart = {
  LOW_SHARE: 0.75,

  bars(games, line, { width = 640, height = 150, labels = true, mini = false, overlay = null, hits = false, perView = 0, next = null, yesNo = false } = {}) {
    if (!games.length) return `<div class="muted small">No games yet.</div>`;
    const values = games.map((g) => g.value);
    const max = Math.max(...values, line ?? 0) * 1.12 || 1;
    const top = labels ? 14 : 2, bottom = mini ? 0 : 30, right = overlay ? 34 : 0;
    const left = perView ? 44 : 0, viewW = width - right - left;      // viewW: what's visible at once
    const slots = games.length + (next ? 1 : 0);
    const plotW = perView ? viewW * Math.max(1, slots / perView) : viewW;
    const h = height - top - bottom, bw = plotW / slots;
    const color = (v) => (line == null ? "var(--push)" : v > line ? "var(--over)" : v < line ? "var(--under)" : "var(--push)");

    // Overlay series: its own scale, and the player's average for the "low" cut-off.
    const ov = overlay ? games.map((g) => (g[overlay.key] == null ? null : Number(g[overlay.key]))) : [];
    const ovVals = ov.filter((v) => v != null);
    const ovMax = overlay ? Math.max(overlay.max, ...ovVals) : 1;
    const ovMin = overlay && overlay.min != null ? Math.min(overlay.min, ...ovVals) : 0;
    const ovAvg = ovVals.length ? ovVals.reduce((a, b) => a + b, 0) / ovVals.length : null;
    const fmtOv = (v) => `${Math.round(v)}${overlay.unit}`;

    const svg = (w, body, pct = 100) => `<svg viewBox="0 0 ${w} ${height}" width="${pct}%" preserveAspectRatio="none" class="chart" role="img">${body}</svg>`;
    let s = "", lineTag = "", axis = "", vals = "";
    const barW = Math.min(bw * 0.72, 64), barX = (i) => i * bw + (bw - barW) / 2;
    games.forEach((g, i) => {
      const bh = Math.max((g.value / max) * h, yesNo ? 24 : 2), x = barX(i), w = barW, y = top + h - bh;
      const ovTip = overlay && ov[i] != null ? ` · ${fmtOv(ov[i])}` : "";
      const tip = g.tip ? chartEsc(g.tip) : `${g.game_date || g.label || ""} ${g.opponent ? (g.is_home ? "vs " : "@ ") + g.opponent : ""}: ${g.value}${ovTip}`;
      s += `<rect x="${x}" y="${y}" width="${w}" height="${bh}" rx="4" fill="${color(g.value)}">${hits ? "" : `<title>${tip}</title>`}</rect>`;
      // The number sits at the foot of its bar, clear of the dashed line. Bars too short for it get it on top.
      if (labels) vals += `<text x="${x + w / 2}" y="${bh >= 24 ? top + h - 8 : y - 5}" text-anchor="middle" class="chart-val ${bh >= 24 ? "in" : ""}">${yesNo ? (g.value ? "Yes" : "No") : g.value}</text>`;
      if (!mini) {
        s += `<text x="${x + w / 2}" y="${top + h + 13}" text-anchor="middle" class="chart-axis ${bw < 32 ? "tight" : ""}">${g.is_home ? "" : "@"}${g.opponent || ""}</text>`;
        s += `<text x="${x + w / 2}" y="${top + h + 25}" text-anchor="middle" class="chart-axis dim ${bw < 32 ? "tight" : ""}">${g.label || (g.game_date || "").slice(5).replace("-", "/")}</text>`;
      }
    });
    if (next) {
      const v = line ?? values.reduce((a, b) => a + b, 0) / values.length;
      const bh = Math.max((v / max) * h, 24), x = barX(games.length), w = barW, mid = x + w / 2;
      s += `<rect x="${x}" y="${top + h - bh}" width="${w}" height="${bh}" rx="3" class="chart-next"/>
        <text x="${mid}" y="${top + h - 7}" text-anchor="middle" class="chart-line-label">?</text>
        <text x="${mid}" y="${top + h + 13}" text-anchor="middle" class="chart-axis ${bw < 32 ? "tight" : ""}">${next.is_home ? "" : "@"}${chartEsc(next.opponent)}</text>
        <text x="${mid}" y="${top + h + 25}" text-anchor="middle" class="chart-axis dim ${bw < 32 ? "tight" : ""}">${chartEsc(next.label)}</text>`;
    }
    if (line != null && !yesNo) {
      const ly = top + h - (line / max) * h;
      s += `<line x1="0" x2="${plotW}" y1="${ly}" y2="${ly}" class="chart-line"/>`;
      if (perView) lineTag = `<rect x="0" y="${ly - 10}" width="${left - 4}" height="20" rx="5" class="chart-line-tag"/><text x="${(left - 4) / 2}" y="${ly + 4}" text-anchor="middle" class="chart-line-label">${line}</text>`;
      else if (!mini) s += `<text x="${plotW - 2}" y="${ly - 4}" text-anchor="end" class="chart-line-label">${line}</text>`;
    }
    if (overlay && ovVals.length) {
      const oy = (v) => top + h - ((v - ovMin) / (ovMax - ovMin)) * h;
      const ox = (i) => i * bw + bw / 2;
      // Line segments only join games that both have a value (skip gaps).
      let path = "";
      ov.forEach((v, i) => {
        if (v == null) return;
        path += `${i > 0 && ov[i - 1] != null ? "L" : "M"}${ox(i).toFixed(1)},${oy(v).toFixed(1)} `;
      });
      s += `<path d="${path}" class="chart-ov-line"/>`;
      ov.forEach((v, i) => {
        if (v == null) return;
        const low = overlay.flagLow !== false && ovAvg != null && v < ovAvg * this.LOW_SHARE;
        s += `<circle cx="${ox(i)}" cy="${oy(v)}" r="3.5" class="chart-ov-dot ${low ? "low" : ""}"><title>${overlay.label}: ${fmtOv(v)}${low ? " (well below his average)" : ""}</title></circle>`;
      });
      // Right-hand scale for the overlay.
      const ax = (perView ? right : width) - 2;
      axis += `<text x="${ax}" y="${top + 8}" text-anchor="end" class="chart-axis ov">${Math.round(ovMax)}</text>`;
      axis += `<text x="${ax}" y="${top + h / 2 + 3}" text-anchor="end" class="chart-axis ov">${ovMax < 10 && !ovMin ? ovMax / 2 : Math.round((ovMax + ovMin) / 2)}</text>`;
      axis += `<text x="${ax}" y="${top + h}" text-anchor="end" class="chart-axis ov">${Math.round(ovMin)}</text>`;
    }
    s += vals;
    if (hits) games.forEach((g, i) => {
      s += `<rect x="${i * bw}" y="0" width="${bw}" height="${height}" class="chart-hit" tabindex="0" role="button" aria-label="${chartEsc(g.tip || g.label)}"/>`;
    });
    if (!perView) return svg(width, s + axis);
    const part = (w, cls, html) => `<div class="${cls}" style="flex:${w} 0 0">${html}</div>`;
    return `<div class="chart-parts">${part(left, "", svg(left, lineTag))}${part(viewW, "chart-scroll", svg(plotW, s, (100 * plotW) / viewW))}${right ? part(right, "", svg(right, axis)) : ""}</div>`;
  },
};
