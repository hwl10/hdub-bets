// NBA: the box that opens on a game in the big chart. Click a game to open it, click it again to close.
// It shows how the selected stat came about (from the API's `info`), plus who didn't play.
(function () {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function html(g, short) {
    const [y, m, d] = g.game_date.split("-");
    const res = g.margin == null ? "" : `<span class="gb-res ${g.margin > 0 ? "won" : "lost"}">${g.margin > 0 ? "Won" : "Lost"} by ${Math.abs(g.margin)}</span>`;
    const rows = g.info.map((r) => `<div class="gb-row ${r.main ? "main" : ""}"><span>${esc(r.label)}</span><b>${r.value ?? "—"}</b></div>`).join("");
    const pending = g.info.some((r) => r.value == null) ? `<div class="gb-note">— = no data from the NBA</div>` : "";
    const out = g.out_avg.length ? `<div class="gb-sub">Did not play (avg ${esc(short)})</div>`
      + g.out_avg.map((t) => `<div class="gb-row"><span>${esc(t.name)}</span><b>${t.avg}</b></div>`).join("") : "";
    return `<div class="gb-head"><span>${m}/${d}/${y.slice(2)} ${g.is_home ? "vs" : "@"} ${esc(g.opponent)}</span>${res}</div>${rows}${pending}${out}`;
  }

  // chart: the element holding the SVG. games: the same list, in the same order, as the bars.
  function attach(chart, games, short) {
    const box = document.createElement("div");
    box.className = "game-box hidden";
    chart.appendChild(box);
    const bars = [...chart.querySelectorAll(".chart-hit")];
    let pinned = null, scrolledAt = 0;

    function show(i) {
      bars.forEach((b, k) => b.classList.toggle("on", k === i));
      if (i == null) { box.classList.add("hidden"); return; }
      box.innerHTML = html(games[i], short);
      box.classList.remove("hidden");
      const c = chart.getBoundingClientRect(), b = bars[i].getBoundingClientRect(), gap = 8;
      const right = b.right - c.left + gap;
      const left = right + box.offsetWidth <= c.width ? right : b.left - c.left - gap - box.offsetWidth;
      box.style.left = `${Math.max(0, left)}px`;       // beside the bar, so it never covers it
    }
    const scroller = chart.querySelector(".chart-scroll");
    const pin = (i) => {
      pinned = pinned === i ? null : i;
      scrolledAt = scroller ? scroller.scrollLeft : 0;
      show(pinned);
      if (pinned != null && getComputedStyle(box).position === "static") box.scrollIntoView({ block: "nearest" });   // phones: it opens under the chart
    };
    if (scroller) scroller.addEventListener("scroll", () => { if (pinned != null && Math.abs(scroller.scrollLeft - scrolledAt) > 10) { pinned = null; show(null); } });

    bars.forEach((b, i) => {
      b.addEventListener("click", () => pin(i));
      b.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pin(i); }
        if (e.key === "Escape") { pinned = null; show(null); }
      });
    });
  }

  window.HDubGameBox = { attach };
})();
