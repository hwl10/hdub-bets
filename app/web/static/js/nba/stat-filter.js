// NBA "Splits" and "Stats" filters. Splits has on/off buttons (No Blowout, B2B) plus game facts
// (margin, total points) that work like a stat. Pick a stat: it becomes the blue line on the chart, and its slider
// keeps only the games in that range. Ranges on several stats can be on at once.
// Average / Median changes the header numbers and the line's averages.
(function () {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const MODE_TIP = "Average: add the games up and divide by how many there are. Median: the middle game when sorted, so one huge or tiny game can't skew it. Changes the numbers at the top and the line's averages.";
  const HEADER = [["pts", "Points"], ["reb", "Rebounds"], ["ast", "Assists"], ["fg3m", "Threes"], ["minutes", "Minutes"]];

  let el, onFilter, onView, detail = null, drawn = "", timer = null;
  let key = "minutes", mode = "avg";
  const ranges = {};                         // {stat: [low, high]}; not set = every game. On/off splits are [1, 1].

  const stat = () => detail.stat_filters.find((s) => s.key === key);   // undefined when nothing is picked (key = null)
  // His lowest and highest game this season: the two ends of the slider.
  function limits(k) {
    const v = detail.season_stats.map((g) => g[k]).filter((x) => x != null);
    if (!v.length) return [0, 1];
    const min = Math.floor(Math.min(...v));
    return [min, Math.max(min + 1, Math.ceil(Math.max(...v)))];
  }

  const signed = (k, v) => (k === "margin" && v > 0 ? `+${v}` : `${v}`);
  const isFlag = (k) => detail.split_flags.some((f) => f.key === k);

  function calc(games, k) {
    const v = games.map((g) => g[k]).filter((x) => x != null).sort((a, b) => a - b);
    if (!v.length) return null;
    const mid = v.length >> 1;
    return mode === "median" ? (v.length % 2 ? v[mid] : (v[mid - 1] + v[mid]) / 2) : v.reduce((a, b) => a + b, 0) / v.length;
  }
  const fmt = (x) => (x == null ? "—" : x.toFixed(1));

  // Redrawn only when the stat, mode or limits change, so a reload never interrupts a drag.
  function draw() {
    const [min, max] = key ? limits(key) : [0, 1];
    const flags = detail.split_flags.map((f) => ({ ...f, on: !!ranges[f.key], n: detail.season_stats.filter((g) => g[f.key] === 1).length }));
    const sig = `${key}|${mode}|${min}|${max}|${flags.map((f) => `${f.on}${f.n}`)}`;
    if (sig !== drawn) {
      drawn = sig;
      const picks = (split) => detail.stat_filters.filter((s) => s.split === split).map((s) => `<button data-stat="${s.key}" class="${s.key === key ? "active" : ""}">${esc(s.label)}</button>`).join("");
      const slider = !key ? "" : `<div class="sf-slider"><span class="sf-end">${signed(key, min)}</span>
          <div class="sf-track"><div class="sf-fill"></div><output class="sf-lo"></output><output class="sf-hi"></output>
            <input type="range" min="${min}" max="${max}" step="1" data-end="0" aria-label="Lowest ${esc(stat().label)}">
            <input type="range" min="${min}" max="${max}" step="1" data-end="1" aria-label="Highest ${esc(stat().label)}"></div>
          <span class="sf-end">${signed(key, max)}</span></div>`;
      el.innerHTML = `
        <div class="sf-stats">${flags.map((f) => `<button data-flag="${f.key}" class="${f.on ? "active" : ""}" aria-pressed="${f.on}" title="${esc(f.tip)}" ${!f.n && !f.on ? "disabled" : ""}>${esc(f.label)} <small>${f.n}</small></button>`).join("")}${picks(true)}</div>
        ${key && stat().split ? slider : ""}
        <h3>Stats</h3><p class="hint">Pick one to draw it on the chart, then drag to keep only the games you want.</p>
        <div class="sf-head"><span class="muted">Show as <span class="tip-i" tabindex="0" data-tip="${esc(MODE_TIP)}">ⓘ</span></span>
          <div class="seg"><button data-mode="avg" class="${mode === "avg" ? "active" : ""}">Average</button><button data-mode="median" class="${mode === "median" ? "active" : ""}">Median</button></div></div>
        <div class="sf-stats">${picks(false)}</div>
        ${key && stat().split ? "" : slider}`;
    }
    if (!key) return;
    const [lo, hi] = ranges[key] || [min, max];
    const inputs = el.querySelectorAll("input[type=range]");
    inputs[0].value = lo; inputs[1].value = hi;
    inputs[0].style.zIndex = lo > (min + max) / 2 ? 3 : 2;          // keep both handles reachable when they meet
    const at = (v) => (v - min) / (max - min), pos = (v) => `calc(8px + (100% - 16px) * ${at(v)})`;
    const fill = el.querySelector(".sf-fill");
    fill.style.left = pos(lo); fill.style.right = `calc(100% - (8px + (100% - 16px) * ${at(hi)}))`;
    [[".sf-lo", lo], [".sf-hi", hi]].forEach(([c, v]) => {
      const o = el.querySelector(c);
      o.textContent = signed(key, v); o.style.left = pos(v); o.hidden = !ranges[key] || (c === ".sf-hi" && lo === hi);
    });
  }

  function slide(input) {
    const [min, max] = limits(key), end = Number(input.dataset.end), r = [...(ranges[key] || [min, max])];
    r[end] = end ? Math.max(Number(input.value), r[0]) : Math.min(Number(input.value), r[1]);
    if (r[0] === min && r[1] === max) delete ranges[key]; else ranges[key] = r;
    draw();
    clearTimeout(timer);
    timer = setTimeout(onFilter, 120);
  }

  window.HDubStatFilter = {
    mount(node, handlers) {
      el = node; ({ onFilter, onView } = handlers);
      el.addEventListener("input", (e) => { if (e.target.type === "range") slide(e.target); });
      el.addEventListener("click", (e) => {
        const b = e.target.closest("button");
        if (!b) return;
        if (b.dataset.flag) {
          const k = b.dataset.flag, on = !ranges[k];
          if (k.startsWith("b2b")) { delete ranges.b2b; delete ranges.b2b_first; }   // a game can't be both nights
          if (on) ranges[k] = [1, 1]; else delete ranges[k];
          draw();
          onFilter();
          return;
        }
        if (b.dataset.stat && b.dataset.stat === key) {          // second click: turn it off, range included
          const had = ranges[key];
          delete ranges[key];
          key = null;
          draw();
          onView();
          if (had) onFilter();
          return;
        }
        if (b.dataset.stat) key = b.dataset.stat;
        if (b.dataset.mode) mode = mode === b.dataset.mode ? "avg" : b.dataset.mode;   // Median again = back to Average
        draw();
        onView();
      });
    },
    update(d) { detail = d; draw(); },
    clear(k) { clearTimeout(timer); if (k) delete ranges[k]; else Object.keys(ranges).forEach((x) => delete ranges[x]); },
    // On/off splits stay on for the next player (like Home / Away); sliders don't.
    newPlayer() { clearTimeout(timer); Object.keys(ranges).forEach((k) => { if (!detail || !isFlag(k)) delete ranges[k]; }); },
    query: () => Object.entries(ranges).map(([k, r]) => `${k}:${r[0]}:${r[1]}`).join(","),
    chips: () => Object.entries(ranges).map(([k, r]) => ({ key: k, text: isFlag(k)
      ? detail.split_flags.find((f) => f.key === k).label
      : `${detail.stat_filters.find((s) => s.key === k).label}: ${signed(k, r[0])} to ${signed(k, r[1])}` })),
    // The chart's line (null = none).
    overlay: () => key && ({ key, label: stat().label, min: stat().split ? limits(key)[0] : 0, max: limits(key)[1], unit: "", flagLow: key === "minutes" }),
    legend: (shown) => `${esc(stat().label)}: ${mode === "median" ? "median" : "average"} ${fmt(calc(shown, key))} here, ${fmt(calc(detail.season_stats, key))} this season`,
    // Numbers at the top: the games on the chart, and how they compare with the games filtered out.
    header(shown) {
      const kept = new Set(detail.games.map((g) => g.game_id));
      const cut = detail.season_stats.filter((g) => !kept.has(g.game_id));
      const cells = HEADER.map(([k, label]) => {
        const a = calc(shown, k), b = calc(cut, k), d = a == null || b == null ? null : a - b;
        return `<div class="hs"><div class="hs-l">${label}</div><div class="hs-v">${fmt(a)}</div>
          ${d == null ? "" : `<div class="hs-d ${d >= 0.05 ? "up" : d <= -0.05 ? "down" : ""}">${d >= 0.05 ? "+" : ""}${fmt(d)}</div>`}</div>`;
      }).join("");
      return `${cells}<div class="muted ph-stats-note">${mode === "median" ? "Median" : "Average"} in the games shown${cut.length && shown.length ? ". +/− compares them with the games you filtered out." : "."}</div>`;
    },
  };
})();
