// The Telegram Mini App "ClipChannel Studio" (user, 2026-12-31): one page, dark, for a phone. It holds no numbers and no secrets: those come from /studio/api/data, which only answers the owner.
// Everything that comes from outside (hooks, song names, titles) is written with textContent, never as HTML. __NONCE__ is filled in for every request (src/index.js).
// The colour of a brand never changes with a filter. The three were checked for colour-blind readers on this background.
export const PAGE = String.raw`<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex">
<title>ClipChannel Studio</title>
<script nonce="__NONCE__" src="https://telegram.org/js/telegram-web-app.js"></script>
<script nonce="__NONCE__" defer src="https://cdn.jsdelivr.net/npm/chart.js@4.5.1/dist/chart.umd.min.js" integrity="sha384-jb8JQMbMoBUzgWatfe6COACi2ljcDdZQ2OxczGA3bGNeWe+6DChMTBJemed7ZnvJ" crossorigin="anonymous"></script>
<style nonce="__NONCE__">
:root { color-scheme: dark; --page: #0b0b0b; --card: #191919; --raised: #262626; --ink: #efefef; --soft: #9c9c9c; --line: #303030; --axis: #474747; --up: #53c556; --down: #f08a8b; --doomroast: #e76624; --lumacue: #338ced; --nearr: #00a888; }
* { box-sizing: border-box; margin: 0; }
body { background: var(--page); color: var(--ink); font: 15px/1.4 system-ui, -apple-system, "Segoe UI", sans-serif; padding: calc(12px + var(--tg-safe-area-inset-top, 0px) + var(--tg-content-safe-area-inset-top, 0px)) 12px calc(28px + var(--tg-safe-area-inset-bottom, env(safe-area-inset-bottom, 0px))); max-width: 720px; margin: 0 auto; -webkit-text-size-adjust: 100%; }
button { font: inherit; color: inherit; background: none; border: 0; cursor: pointer; }
button:focus-visible, a:focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
header { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 14px; }
h1 { font-size: 19px; font-weight: 650; letter-spacing: -.01em; }
h2 { font-size: 15px; font-weight: 600; }
.soft { color: var(--soft); font-size: 13px; }
.filters { position: sticky; top: 0; z-index: 2; background: var(--page); padding: 6px 0 10px; display: grid; gap: 6px; }
.seg { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; background: var(--card); border-radius: 10px; padding: 3px; }
.seg button { min-height: 38px; border-radius: 8px; font-size: 13px; color: var(--soft); padding: 0 4px; white-space: nowrap; }
.seg button[aria-pressed="true"] { background: var(--raised); color: var(--ink); font-weight: 600; }
.note { background: var(--card); border-radius: 12px; padding: 11px 14px; margin-bottom: 10px; font-size: 14px; }
.kpis { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 10px; }
.card { background: var(--card); border-radius: 14px; padding: 14px; margin-bottom: 10px; }
.kpis .card { margin: 0; min-width: 0; }
.kpis .value { font-size: 29px; font-weight: 650; line-height: 1.15; letter-spacing: -.02em; margin: 5px 0 2px; }
.top { display: flex; justify-content: space-between; align-items: center; gap: 10px; min-height: 32px; margin-bottom: 8px; }
.link { color: var(--soft); font-size: 13px; min-height: 32px; padding: 0 10px; border-radius: 8px; background: var(--raised); }
.legend { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 13px; color: var(--soft); margin-bottom: 10px; }
.legend b { color: var(--ink); font-weight: 600; }
.key { display: inline-block; width: 14px; height: 3px; border-radius: 2px; vertical-align: middle; margin-right: 6px; }
.dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px; flex: none; }
.doomroast { background: var(--doomroast); } .lumacue { background: var(--lumacue); } .nearr { background: var(--nearr); }
.plot { height: 210px; position: relative; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th { white-space: nowrap; color: var(--soft); font-weight: 400; text-align: right; padding: 6px 0 6px 8px; } td { text-align: right; padding: 8px 0 8px 8px; border-top: 1px solid var(--line); font-variant-numeric: tabular-nums; }
th:first-child, td:first-child { text-align: left; padding-left: 0; }
.scroll { max-height: 320px; overflow: auto; }
.up { color: var(--up); } .down { color: var(--down); }
ol, ul { list-style: none; padding: 0; }
li.row { border-top: 1px solid var(--line); } li.row:first-child { border-top: 0; }
.row > button, .row > div { display: grid; grid-template-columns: 22px 1fr auto; gap: 10px; width: 100%; text-align: left; padding: 11px 0; align-items: start; }
.row .hook { font-weight: 550; overflow-wrap: anywhere; } .row .num { text-align: right; font-weight: 600; } .row .num .soft { font-weight: 400; }
.meta { color: var(--soft); font-size: 13px; overflow-wrap: anywhere; }
.meter { height: 6px; border-radius: 3px; background: var(--raised); overflow: hidden; margin: 6px 0 14px; } .meter i { display: block; height: 100%; border-radius: 3px; }
.split { display: flex; justify-content: space-between; gap: 10px; font-size: 14px; }
.empty { color: var(--soft); font-size: 14px; padding: 6px 0; }
.gate { min-height: 70vh; display: grid; place-content: center; text-align: center; gap: 8px; padding: 0 24px; }
[hidden] { display: none !important; } .busy { opacity: .55; }
@media (min-width: 600px) { .kpis { grid-template-columns: repeat(4, 1fr); } .filters { grid-template-columns: 1fr 1fr; } }
</style>
</head>
<body>
<div class="gate" id="gate"><h1 id="gate-title">Loading your numbers</h1><p class="soft" id="gate-text">One moment.</p></div>
<main id="app" hidden>
  <header><div><h1>ClipChannel Studio</h1><p class="soft" id="updated"></p></div><div><button class="link" id="watch" type="button">Vault</button> <button class="link" id="again" type="button">Refresh</button></div></header>
  <div class="filters"><div class="seg" id="brand" role="group" aria-label="Brand"></div><div class="seg" id="platform" role="group" aria-label="Platform"></div><div class="seg" id="range" role="group" aria-label="Time"></div></div>
  <p class="note" id="note" hidden></p>
  <section class="kpis" id="kpis"></section>
  <section class="card"><div class="top"><h2 id="chart-title"></h2><button class="link" id="as-table" type="button" aria-pressed="false">Table</button></div><div class="legend" id="legend"></div><div class="plot" id="plot"><canvas id="chart" role="img"></canvas></div><div class="scroll" id="chart-table" hidden></div></section>
  <section class="card"><div class="top"><h2>Accounts</h2><span class="soft" id="accounts-sub"></span></div><div id="accounts"></div></section>
  <section class="card"><div class="top"><h2>Breakout videos</h2><span class="soft" id="clips-sub"></span></div><ol id="clips"></ol></section>
  <section class="card"><div class="top"><h2>Winning hooks and audio</h2><span class="soft">views per clip</span></div><ol id="combos"></ol></section>
  <section class="card"><div class="top"><h2>Footage in the vault</h2><span class="soft" id="space"></span></div><div id="vault"></div></section>
  <section class="card"><div class="top"><h2>Next slots</h2><span class="soft">your time</span></div><ul id="slots"></ul></section>
</main>
<script nonce="__NONCE__">
(function () {
  "use strict";
  var tg = window.Telegram && window.Telegram.WebApp, D = null, chart = null, table = false;
  var BRANDS = { doomroast: "Doomroast", lumacue: "Lumacue", nearr: "NEARR" }, PLATFORMS = { youtube: "YouTube", instagram: "Instagram", tiktok: "TikTok" }, RANGES = { "24h": 1, "7d": 7, "30d": 30 }, SAY = { "24h": "last 24 hours", "7d": "last 7 days", "30d": "last 30 days" };
  var pick = { brand: "all", platform: "all", range: "7d" };
  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined && text !== null) e.textContent = text; for (var i = 3; i < arguments.length; i++) if (arguments[i]) e.appendChild(arguments[i]); return e; }
  function fill(id, nodes) { var e = $(id); e.replaceChildren.apply(e, nodes.filter(Boolean)); }
  var short_ = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }), full = new Intl.NumberFormat("en");
  function n(v) { return v === null || v === undefined ? "–" : Math.abs(v) < 10000 ? full.format(v) : short_.format(v); }
  function color(b) { return getComputedStyle(document.documentElement).getPropertyValue("--" + b).trim(); }
  function add(L) { var K = L.filter(function (v) { return v !== null && v !== undefined; }); return K.length ? K.reduce(function (a, b) { return a + b; }, 0) : null; }
  function mine(q) { return (pick.brand === "all" || q.brand === pick.brand) && (pick.platform === "all" || q.platform === pick.platform); }
  function brands() { return Object.keys(BRANDS).filter(function (b) { return pick.brand === "all" || b === pick.brand; }); }
  function day(s) { return new Date(s + "T12:00:00Z").toLocaleDateString("en", { month: "short", day: "numeric", timeZone: "UTC" }); }
  function clock(s) { return new Date(s).toLocaleString("en", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false }); }
  function ago(s) { var m = Math.max(0, Math.round((Date.now() - Date.parse(s)) / 6e4)); return m < 60 ? m + " min ago" : m < 2880 ? Math.round(m / 60) + " h ago" : Math.round(m / 1440) + " days ago"; }
  function trend(now, before) { return before ? 100 * (now - before) / before : null; }
  function trendText(t) { return t === null ? "–" : (t > 0 ? "▲ " : t < 0 ? "▼ " : "") + (Math.abs(t) >= 1000 ? short_.format(Math.abs(t)) : Math.abs(t).toFixed(Math.abs(t) < 10 ? 1 : 0)) + "%"; }
  function trendClass(t) { return t > 0 ? "up" : t < 0 ? "down" : ""; }
  function week(A) { return add(A.map(function (a) { return a.windows["7d"].views; })) || 0; }

  function tabs(id, names) {
    fill(id, Object.keys(names).map(function (k) { var b = el("button", "", names[k]); b.type = "button"; b.setAttribute("aria-pressed", String(pick[id] === k)); b.onclick = function () { pick[id] = k; if (tg && tg.HapticFeedback && tg.isVersionAtLeast && tg.isVersionAtLeast("6.1")) tg.HapticFeedback.selectionChanged(); draw(); }; return b; }));
  }
  function kpi(name, value, cls, sub) { return el("div", "card", null, el("div", "soft", name), el("div", "value " + (cls || ""), value), el("div", "soft", sub)); }

  function kpis(A) {
    var t = trend(week(A), add(A.map(function (a) { return a.week_before; })) || 0), arcs = brands().map(function (b) { return D.vault.arcs[b] || 0; }), waiting = 0, next = [];
    brands().forEach(function (b) { Object.keys(PLATFORMS).forEach(function (p) { if (pick.platform !== "all" && p !== pick.platform) return; var q = (D.queue[b] || {})[p]; if (!q) return; waiting += q.waiting; if (q.waiting) next = next.concat(q.next); }); });
    next.sort();
    fill("kpis", [kpi("Total views", n(add(A.map(function (a) { return a.windows[pick.range].views; }))), "", SAY[pick.range] + ", " + n(add(A.map(function (a) { return a.total.views; }))) + " in all"), kpi("7-day trend", trendText(t), trendClass(t), t === null ? "needs two weeks of views" : "against the week before"),
      kpi("Vault arcs ready", n(add(arcs)), "", "goal " + n(D.vault.goal * arcs.length) + " or more"), kpi("Scheduled slots", n(waiting), "", next.length ? "next " + clock(next[0]) : "no approved clip waits")]);
  }

  function lines(A, days) { return brands().map(function (b) { var L = A.filter(function (a) { return a.brand === b; }); return { brand: b, data: days.map(function (_, i) { return add(L.map(function (a) { return a.series.views[a.series.views.length - days.length + i]; })) || 0; }) }; }); }
  var hair = { id: "hair", afterDraw: function (c) { var a = c.tooltip && c.tooltip.getActiveElements(); if (!a || !a.length) return; var x = a[0].element.x, g = c.ctx; g.save(); g.strokeStyle = "#474747"; g.lineWidth = 1; g.beginPath(); g.moveTo(x, c.chartArea.top); g.lineTo(x, c.chartArea.bottom); g.stroke(); g.restore(); } };
  function plot(A) {
    var many = Math.max(7, RANGES[pick.range]), days = D.days.slice(-many), L = lines(A, days), names = days.map(day);
    $("chart-title").textContent = "Views per day, last " + many + " days";
    fill("legend", L.map(function (l) { var s = el("span"); s.appendChild(el("i", "key " + l.brand)); s.appendChild(document.createTextNode(BRANDS[l.brand] + " ")); s.appendChild(el("b", "", n(add(l.data)))); return s; }));
    $("chart").setAttribute("aria-label", "Views per day: " + L.map(function (l) { return BRANDS[l.brand] + " " + n(add(l.data)); }).join(", "));
    var asTable = table || !window.Chart; $("plot").hidden = asTable; $("chart-table").hidden = !asTable; $("as-table").hidden = !window.Chart; $("as-table").textContent = table ? "Chart" : "Table"; $("as-table").setAttribute("aria-pressed", String(table));
    var t = el("table"), h = el("tr", "", null, el("th", "", "Day")); L.forEach(function (l) { h.appendChild(el("th", "", BRANDS[l.brand])); }); t.appendChild(h);
    for (var i = days.length - 1; i >= 0; i--) { var r = el("tr", "", null, el("td", "", names[i])); L.forEach(function (l) { r.appendChild(el("td", "", n(l.data[i]))); }); t.appendChild(r); }
    fill("chart-table", [t]);
    if (asTable) return;
    var sets = L.map(function (l) { var c = color(l.brand); return { label: BRANDS[l.brand], data: l.data, borderColor: c, backgroundColor: c, borderWidth: 2, pointRadius: function (x) { return x.dataIndex === days.length - 1 ? 4 : 0; }, pointHoverRadius: 5, pointBorderColor: "#191919", pointBorderWidth: 2, pointHoverBorderColor: "#191919", pointHoverBorderWidth: 2, tension: 0, clip: 8 }; });
    if (chart) { chart.data.labels = names; chart.data.datasets = sets; chart.update("none"); return; }
    window.Chart.defaults.font.family = 'system-ui, -apple-system, "Segoe UI", sans-serif'; window.Chart.defaults.font.size = 12;
    chart = new window.Chart($("chart"), { type: "line", data: { labels: names, datasets: sets }, plugins: [hair], options: { responsive: true, maintainAspectRatio: false, animation: false, interaction: { mode: "index", intersect: false }, layout: { padding: { right: 8, top: 6 } },
      plugins: { legend: { display: false }, tooltip: { backgroundColor: "#262626", titleColor: "#9c9c9c", bodyColor: "#efefef", padding: 10, cornerRadius: 8, usePointStyle: true, boxWidth: 14, titleFont: { weight: "400" }, callbacks: { label: function (x) { return " " + full.format(x.parsed.y) + "  " + x.dataset.label; }, labelPointStyle: function () { return { pointStyle: "line", rotation: 0 }; }, labelColor: function (x) { return { borderColor: x.dataset.borderColor, backgroundColor: x.dataset.borderColor, borderWidth: 3 }; } } } },
      scales: { x: { grid: { display: false }, border: { color: "#474747" }, ticks: { color: "#9c9c9c", maxRotation: 0, autoSkipPadding: 14 } }, y: { beginAtZero: true, suggestedMax: 4, grid: { color: "#303030" }, border: { display: false }, ticks: { color: "#9c9c9c", maxTicksLimit: 5, precision: 0, callback: function (v) { return short_.format(v); } } } } } });
  }

  function accounts(A) {
    $("accounts-sub").textContent = SAY[pick.range];
    var t = el("table"), h = el("tr"); ["Account", "Views", "Shares", "7d trend"].forEach(function (x) { h.appendChild(el("th", "", x)); }); t.appendChild(h);
    A.forEach(function (a) {
      var name = el("td"), good = a.status === "ok", w = a.windows[pick.range]; name.appendChild(el("i", "dot " + a.brand)); name.appendChild(document.createTextNode(BRANDS[a.brand] + " ")); name.appendChild(el("span", "soft", PLATFORMS[a.platform]));
      var r = el("tr", "", null, name); if (good || a.posts) { if (!good) name.appendChild(el("div", "soft", a.status)); r.appendChild(el("td", "", n(w.views))); r.appendChild(el("td", "", n(w.shares))); r.appendChild(el("td", trendClass(a.trend_7d), trendText(a.trend_7d))); } else { var c = el("td", "soft", a.status); c.colSpan = 3; r.appendChild(c); }
      t.appendChild(r);
    });
    fill("accounts", [t]);
  }

  function row(i, title, meta, brand, big, small, url) {
    var body = el("div", "", null, el("div", "hook", title)), m = el("div", "meta"); m.appendChild(el("i", "dot " + brand)); m.appendChild(document.createTextNode(meta)); body.appendChild(m);
    var ok = /^https:\/\/(www\.)?(youtube\.com|instagram\.com|tiktok\.com)\//.test(url || ""), box = el(ok ? "button" : "div", "", null, el("span", "soft", String(i)), body, el("div", "num", big, el("div", "soft", small)));
    if (ok) { box.type = "button"; box.onclick = function () { if (tg && tg.openLink) tg.openLink(url); else window.open(url, "_blank", "noopener"); }; }
    return el("li", "row", null, box);
  }
  function clips() {
    var L = D.clips.filter(mine).filter(function (c) { return c.gained[pick.range] > 0; }).sort(function (a, b) { return b.gained[pick.range] - a.gained[pick.range]; }).slice(0, 10); $("clips-sub").textContent = SAY[pick.range];
    fill("clips", L.length ? L.map(function (c, i) { return row(i + 1, c.hook || "No hook on screen", [BRANDS[c.brand], PLATFORMS[c.platform], c.audio].filter(Boolean).join(" · "), c.brand, n(c.gained[pick.range]), c.share_rate === null ? "views" : c.share_rate.toFixed(1) + "% shared", c.url); }) : [el("li", "empty", "No views in this time yet. The first videos show up here the morning after they are posted.")]);
  }
  function combos() {
    var C = {}; D.combos.filter(mine).forEach(function (c) { var k = c.brand + "|" + c.line + "|" + c.audio, q = C[k] = C[k] || { brand: c.brand, line: c.line, audio: c.audio, clips: 0, views: 0, shares: 0, base: 0 }; ["clips", "views", "shares", "base"].forEach(function (x) { q[x] += c[x]; }); });
    var L = Object.keys(C).map(function (k) { return C[k]; }).sort(function (a, b) { return b.views / b.clips - a.views / a.clips; }).slice(0, 8);
    fill("combos", L.length ? L.map(function (c, i) { return row(i + 1, c.line === "no line" ? "No hook on screen" : c.line.charAt(0).toUpperCase() + c.line.slice(1) + " hook", c.audio, c.brand, n(Math.round(c.views / c.clips)), c.clips + (c.clips === 1 ? " clip" : " clips") + (c.base ? ", " + (100 * c.shares / c.base).toFixed(1) + "% shared" : "")); }) : [el("li", "empty", "Nothing to compare yet. This fills up once clips made by the engine are posted.")]);
  }
  function vault() {
    $("space").textContent = (D.vault.bytes / 1e9).toFixed(1) + " of " + Math.round(D.vault.limit / 1e9) + " GB used"; var out = [];
    brands().forEach(function (b) { var v = D.vault.arcs[b] || 0, bar = el("i", b); bar.style.width = Math.min(100, 100 * v / D.vault.goal) + "%"; var extra = b === "doomroast" ? ", " + n(D.vault.reddit_posts) + " Reddit posts" : ""; out.push(el("div", "split", null, el("span", "", BRANDS[b]), el("span", "soft", n(v) + (v === 1 ? " arc" : " arcs") + ", goal " + D.vault.goal + extra)), el("div", "meter", null, bar)); });
    out.push(el("p", "soft", "Counted " + ago(D.vault_at))); fill("vault", out);
  }
  function slots() {
    var L = []; brands().forEach(function (b) { Object.keys(PLATFORMS).forEach(function (p) { if (pick.platform !== "all" && p !== pick.platform) return; var q = (D.queue[b] || {})[p]; if (q) q.next.slice(0, q.waiting).forEach(function (t) { L.push([t, b, p]); }); }); }); L.sort();
    fill("slots", L.length ? L.slice(0, 8).map(function (q) { var s = el("span"); s.appendChild(el("i", "dot " + q[1])); s.appendChild(document.createTextNode(BRANDS[q[1]] + " ")); s.appendChild(el("span", "soft", PLATFORMS[q[2]])); var li = el("li", "row split", null, s, el("span", "soft", clock(q[0]))); li.style.padding = "10px 0"; return li; }) : [el("li", "empty", "No approved clip waits for a slot.")]);
  }
  function draw() {
    tabs("brand", { all: "All", doomroast: BRANDS.doomroast, lumacue: BRANDS.lumacue, nearr: BRANDS.nearr }); tabs("platform", { all: "All", youtube: PLATFORMS.youtube, instagram: PLATFORMS.instagram, tiktok: PLATFORMS.tiktok }); tabs("range", { "24h": "24 hours", "7d": "7 days", "30d": "30 days" });
    var A = D.accounts.filter(mine), locked = D.live && (D.live.preview_only || !D.live.publish);
    $("updated").textContent = D.generated ? "Numbers from " + ago(D.generated) : "No numbers collected yet"; $("note").hidden = !locked; $("note").textContent = "Posting is locked. Clips only go to Telegram for review, so new views come from videos posted by hand.";
    kpis(A); plot(A); accounts(A); clips(); combos(); vault(); slots();
  }
  function gate(title, text) { $("gate-title").textContent = title; $("gate-text").textContent = text; $("gate").hidden = false; $("app").hidden = true; }
  function load() {
    if (!tg || !tg.initData) return gate("Open this in Telegram", "Send /studio to your bot, then tap Open Studio.");
    $("app").classList.add("busy");
    fetch("/studio/api/data", { headers: { Authorization: "tma " + tg.initData }, cache: "no-store" }).then(function (r) { if (!r.ok) throw r.status; return r.json(); }).then(function (d) { D = d; $("gate").hidden = true; $("app").hidden = false; draw(); }, function (why) {
      if (why === 401) gate("This session has ended", "Close this window and open Studio again from your bot."); else if (why === 403) gate("This dashboard is private", "Only the owner of the bot can open it.");
      else if (!D) gate("The numbers did not load", why === 404 ? "No dashboard has been made yet. It is made every morning." : "Check your connection, close this window and open it again."); else $("updated").textContent = "Refresh did not work. Older numbers are shown.";
    }).then(function () { $("app").classList.remove("busy"); });
  }
  $("watch").onclick = function () { location.href = "/vault" + location.hash; };
  $("again").onclick = load; $("as-table").onclick = function () { table = !table; plot(D.accounts.filter(mine)); };
  if (tg) { tg.ready(); tg.expand(); if (tg.isVersionAtLeast && tg.isVersionAtLeast("6.1")) { tg.setHeaderColor("#0b0b0b"); tg.setBackgroundColor("#0b0b0b"); } }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", load); else load();
})();
</script>
</body>
</html>`;
