// Tells the server this tab is open, so it can stop itself once every tab is closed
// (only when started from "HDub Bets.app"; see app/presence.py).
(function () {
  const PING_MS = 20000;   // keep in sync with PING_SECONDS in app/presence.py
  const tab = Math.random().toString(36).slice(2, 12);
  const q = "?tab=" + tab;
  let fails = 0;

  function showStopped() {
    if (document.getElementById("stopped-banner")) return;
    const b = document.createElement("div");
    b.id = "stopped-banner";
    b.className = "stopped-banner";
    b.textContent = "HDub Bets has stopped. Open the HDub Bets app to start it again.";
    document.body.prepend(b);
  }

  function ping() {
    fetch("/api/presence/ping" + q, { method: "POST", keepalive: true })
      .then(r => { if (!r.ok) throw new Error(r.status); fails = 0;
                   const b = document.getElementById("stopped-banner"); if (b) b.remove(); })
      .catch(() => { if (++fails >= 2) showStopped(); });
  }

  ping();
  setInterval(ping, PING_MS);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) ping(); });
  window.addEventListener("pageshow", e => { if (e.persisted) ping(); });   // back/forward cache
  window.addEventListener("pagehide", () => navigator.sendBeacon("/api/presence/bye" + q));
})();
