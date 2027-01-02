// What the two Mini App pages share, so that they feel like one app (user, 2027-01-02): the menu at the bottom and how it moves. now: the entry that is marked.
const svg = (...d) => `<svg viewBox="0 0 24 24" aria-hidden="true">${d.map((p) => `<path d="${p}"/>`).join("")}</svg>`;
const ITEMS = [["home", "Home", "/studio", svg("M4 11l8-7 8 7v9h-5v-6H9v6H4z")], ["next", "Schedule", "/vault?go=next", svg("M5 6h14v14H5z", "M5 10h14", "M9 3v4", "M15 3v4")], ["add", "Add", "/add", svg("M12 5v14", "M5 12h14")], ["vault", "Vault", "/vault", svg("M3 6.5A1.5 1.5 0 0 1 4.5 5h4.3l2.7 2h8A1.5 1.5 0 0 1 21 8.5v9a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5z")], ["songs", "Songs", "/vault?go=songs", svg("M9 18V6l10-2v12", "M9 18a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0z", "M19 16a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0z")]];
export const NAV = `<nav id="nav" aria-label="Menu">${ITEMS.map(([id, name, to, pic]) => `<button type="button" data-id="${id}" data-to="${to}">${pic}<span>${name}</span></button>`).join("")}</nav>`;
export const NAV_CSS = `@media (prefers-reduced-motion: no-preference) { @view-transition { navigation: auto; } ::view-transition-group(root) { animation-duration: .16s; } }
#nav { position: fixed; left: 0; right: 0; bottom: 0; z-index: 2; display: grid; grid-template-columns: repeat(5, 1fr); max-width: 760px; margin: 0 auto; background: var(--page); border-top: 1px solid var(--line); padding-bottom: var(--low); view-transition-name: menu; }
#nav button { min-height: 56px; display: grid; justify-items: center; align-content: center; gap: 3px; font-size: 11px; color: var(--soft); } #nav svg { width: 23px; height: 23px; } #nav [aria-current="page"] { color: var(--ink); font-weight: 600; }
body { padding-bottom: calc(84px + var(--low)) !important; }`;
/** In each page's own script. to(): the login of Telegram stands after the #, so it travels along. */
export const NAV_JS = `(function () {      // on a borrowed phone the page closes itself when the hour is over (guest.js), also when it slept in between
    var w = window.Telegram && window.Telegram.WebApp; if (!w || !w.initData) return;
    fetch("/login/api", { headers: { Authorization: "tma " + w.initData }, cache: "no-store" }).then(function (r) { return r.ok ? r.json() : {}; }).then(function (d) {
      if (d.who !== "guest") return; function shut() { if (Date.now() < d.until) return; try { sessionStorage.clear(); } catch (x) {} location.replace("/login" + location.hash); }
      setInterval(shut, 5000); document.addEventListener("visibilitychange", shut);
    }, function () {});
  })();
  function to(path) { location.href = path + location.hash; }
  function mark(id) { document.querySelectorAll("#nav button").forEach(function (b) { if (b.dataset.id === id) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); }); }`;
