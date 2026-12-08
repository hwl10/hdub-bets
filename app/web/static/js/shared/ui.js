// Small pieces every page uses: player photos, team logos and the ⓘ tips.
// Photos and logos come from the NBA's public image site. If one can't load (offline), initials show instead.
(function () {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const letters = (s) => String(s ?? "").replace(/[^A-Za-z ]/g, "");
  const img = (cls, src, fallback, lazy) => `<span class="${cls}"><img src="${src}" alt="" ${lazy ? 'loading="lazy"' : ""} referrerpolicy="no-referrer" onerror="this.replaceWith('${fallback}')"></span>`;

  window.HDubUI = {
    esc,
    photo: (id, name, cls = "") => img(`photo ${cls}`, `https://cdn.nba.com/headshots/nba/latest/260x190/${Number(id)}.png`,
      letters(name).split(" ").filter(Boolean).map((w) => w[0]).slice(0, 2).join(""), true),
    logo: (teamId, abbr) => img("logo", `https://cdn.nba.com/logos/nba/${Number(teamId)}/primary/D/logo.svg`, letters(abbr)),
  };

  // One shared bubble, always kept on screen. Hover or keyboard focus shows it; on a phone, tap the ⓘ.
  const tip = document.createElement("div");
  tip.className = "tip hidden";
  tip.setAttribute("role", "tooltip");
  document.body.append(tip);
  let from = null, at = 0;                    // the ⓘ it belongs to, and where that was
  const hide = () => { from = null; tip.classList.add("hidden"); };
  function show(el) {
    tip.textContent = el.dataset.tip;
    el.setAttribute("aria-label", el.dataset.tip);
    tip.classList.remove("hidden");
    from = el; at = el.getBoundingClientRect().top;
    const r = el.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
    tip.style.left = `${Math.max(8, Math.min(r.left + r.width / 2 - w / 2, document.documentElement.clientWidth - w - 8))}px`;
    tip.style.top = `${r.bottom + h + 14 > innerHeight ? Math.max(8, r.top - h - 8) : r.bottom + 8}px`;
  }
  const on = (type, fn) => document.addEventListener(type, (e) => { const el = e.target.closest && e.target.closest("[data-tip]"); if (el) fn(el); });
  on("mouseover", show); on("focusin", show); on("click", show);
  on("mouseout", hide); on("focusout", hide);
  addEventListener("scroll", () => { if (from && Math.abs(from.getBoundingClientRect().top - at) > 4) hide(); }, true);
  addEventListener("keydown", (e) => { if (e.key === "Escape") hide(); });
})();
