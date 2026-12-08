// NBA game list: day tabs (today + next 2 days) and a card per game.
(function () {
  const { esc, logo } = HDubUI;
  const tabs = document.getElementById("day-tabs");
  const list = document.getElementById("games-list");
  let days = [], active = null;

  function dayLabel(iso, i) {
    if (i === 0) return "Today";
    if (i === 1) return "Tomorrow";
    return new Date(iso + "T12:00:00").toLocaleDateString([], { weekday: "long" });
  }

  function timeLabel(g) {
    if (g.status === "final") return "Final";
    if (g.status === "live") return "Live now";
    if (g.status === "postponed") return "Postponed";
    if (!g.game_time_utc) return "Time not set";
    return new Date(g.game_time_utc).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  }

  function teamRow(g, side) {
    const final = g.status === "final", other = side === "home" ? "away" : "home";
    const lost = final && g[`${side}_score`] < g[`${other}_score`];
    return `<div class="gc-team ${lost ? "lost" : ""}">${logo(g[`${side}_team_id`], g[`${side}_team`])}
      <span class="gc-name">${esc(g[`${side}_nick`] || g[`${side}_team`])}<small>${esc(g[`${side}_record`] || "")}</small></span>
      ${final ? `<span class="gc-score">${g[`${side}_score`]}</span>` : ""}</div>`;
  }

  function render() {
    tabs.innerHTML = days.map((d, i) =>
      `<button class="day-tab ${i === active ? "active" : ""}" aria-pressed="${i === active}" data-i="${i}">${dayLabel(d.date, i)}</button>`).join("");
    const games = days[active]?.games || [];
    list.innerHTML = games.length ? games.map((g) => `<a class="game-card" href="/nba/game/${esc(g.game_id)}">
        <div class="gc-time ${esc(g.status)}">${timeLabel(g)}${g.season_type === "regular" ? "" : ` · ${esc(g.season_type)}`}</div>
        ${teamRow(g, "away")}${teamRow(g, "home")}</a>`).join("")
      : `<div class="empty">No NBA games ${active === 0 ? "today" : "this day"}. Try another day.</div>`;
  }

  tabs.addEventListener("click", (e) => {
    const b = e.target.closest(".day-tab");
    if (!b) return;
    active = Number(b.dataset.i);
    render();
  });

  function load() {
    fetch("/api/nba/games?days=3")
      .then((r) => { if (!r.ok) throw new Error(); return r.json(); })
      .then((d) => {
        days = d.days;
        if (active == null) {      // open on the first day that still has a game to play
          const next = days.findIndex((x) => x.games.some((g) => g.status === "scheduled" || g.status === "live"));
          active = Math.max(0, next);
        }
        render();
      })
      .catch(() => { if (!days.length) list.innerHTML = `<div class="empty">Couldn't load the games. Open the HDub Bets app again, then reload this page.</div>`; });
  }
  load();
  document.addEventListener("hdub:refreshed", load);
})();
