// Shared "is my data fresh" widget: the status in the top bar, the refresh button, the message
// banner and the Updates page. Works for any league. It reads which league from the
// data-sync-league attribute and only ever calls that league's own /api/<league>/ endpoints.
(function () {
  const root = document.querySelector("[data-sync-league]");
  if (!root) return;
  const league = root.dataset.syncLeague;
  const LEAGUE = league.toUpperCase();
  const $ = (id) => document.getElementById(id);
  const pill = $("status-pill"), btn = $("refresh-btn"), banner = $("sync-banner");
  let pollTimer = null, wasRunning = false;

  function ago(iso) {
    if (!iso) return "never";
    const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
    if (mins < 1) return "just now";
    if (mins < 60) return `${mins} min ago`;
    const hrs = Math.round(mins / 60);
    if (hrs < 24) return `${hrs} hr ago`;
    return new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
  }

  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const fmt = (v) => (typeof v === "number" ? v.toLocaleString() : v ?? "—");

  function render(s) {
    // Pill
    const text = {
      running: "Updating…",
      ok: `Updated ${ago(s.last_success_at)}`,
      partial: "Some stats are behind",
      error: "Can't update right now",
      never: "No stats yet",
    }[s.overall];
    pill.textContent = text;
    pill.className = `status-pill ${s.overall}`;
    btn.disabled = s.running;
    btn.classList.toggle("spin", s.running);
    pill.title = s.running ? s.step || "" : "See what's up to date";
    if (wasRunning && !s.running) document.dispatchEvent(new Event("hdub:refreshed"));   // pages pick up the new numbers
    wasRunning = s.running;

    // Banner: explain problems in plain words, and reassure that cached data is shown.
    let msg = "";
    const hasData = Object.values(s.counts).some((v) => typeof v === "number" && v > 0 && v !== s.counts.teams);
    if (s.running && !hasData) {
      msg = `Getting ${LEAGUE} stats for the first time. This can take a minute or two.`;
    } else if (!s.running && s.errors.length) {
      const cached = s.last_success_at ? `You're seeing stats from ${ago(s.last_success_at)}.` : "";
      msg = `Some ${LEAGUE} stats couldn't update. ${cached} <details><summary>What went wrong</summary><ul>${s.errors.map((e) => `<li>${esc(e)}</li>`).join("")}</ul></details>`;
    } else if (s.crash) {
      msg = `The update stopped early. Try the refresh button again. <details><summary>What went wrong</summary>${esc(s.crash)}</details>`;
    }
    if (banner) {
      banner.innerHTML = msg;
      banner.className = `banner ${msg ? "" : "hidden"} ${s.errors.length && !s.running ? "warn" : "info"}`;
    }
    if ($("data-list")) renderDataPage(s);
  }

  // The Updates page: one plain line per kind of data, with the numbers tucked under "Technical details".
  function renderDataPage(s) {
    $("data-title").textContent = { running: "Updating now", ok: "Everything is up to date", partial: "Some stats are behind", error: "Can't update right now", never: "No stats yet" }[s.overall];
    $("data-list").innerHTML = s.datasets.filter((d) => !d.is_complete).map((d) => `<li>
      <span class="dot ${d.status === "ok" ? "ok" : "error"}"></span><span>${esc(d.label)}</span>
      <span class="muted">${d.status === "ok" ? ago(d.last_success_at) : "Didn't update"}</span></li>`).join("") || `<li class="muted">Nothing here yet.</li>`;
    document.querySelector("#dataset-table tbody").innerHTML = s.datasets.map((d) => `<tr><td>${esc(d.label)}</td><td>${esc(d.season || "—")}</td>
      <td class="num">${fmt(d.rows)}</td><td>${ago(d.last_success_at)}</td><td class="muted">${esc(d.message || "")}</td></tr>`).join("");
  }

  async function load() {
    clearTimeout(pollTimer);
    try {
      const res = await fetch(`/api/${league}/status`);
      const s = await res.json();
      render(s);
      if (s.running) pollTimer = setTimeout(load, 1500);   // live progress while refreshing
    } catch (e) {
      pill.textContent = "Not connected";
      pill.className = "status-pill error";
    }
  }

  btn.addEventListener("click", async () => {
    btn.disabled = true;
    await fetch(`/api/${league}/refresh`, { method: "POST" });
    load();
  });

  load();
})();
