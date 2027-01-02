// The Telegram Mini App "ClipChannel Studio" (user, 2026-12-31): one page, dark, for a phone. It holds no numbers and no secrets: those come from /studio/api/data, which only answers the owner.
// Everything that comes from outside (hooks, song names, titles) is written with textContent, never as HTML. __NONCE__ is filled in for every request (src/index.js).
// The colour of a brand never changes with a filter. The three were checked for colour-blind readers on this background.
import { NAV, NAV_CSS, NAV_JS } from "./shell.js";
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
:root { color-scheme: dark; --page: #0b0b0b; --card: #191919; --raised: #262626; --ink: #efefef; --soft: #9c9c9c; --line: #2a2a2a; --folder: #f0b23e; --up: #53c556; --down: #f08a8b; --doomroast: #e76624; --lumacue: #338ced; --nearr: #00a888; --top: calc(var(--tg-safe-area-inset-top, 0px) + var(--tg-content-safe-area-inset-top, 0px)); --low: var(--tg-safe-area-inset-bottom, env(safe-area-inset-bottom, 0px)); }
* { box-sizing: border-box; margin: 0; }
body { background: var(--page); color: var(--ink); font: 15px/1.35 system-ui, -apple-system, "Segoe UI", sans-serif; max-width: 760px; margin: 0 auto; padding-bottom: calc(28px + var(--low)); }
button, select { font: inherit; color: inherit; } button { background: none; border: 0; cursor: pointer; } :focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
svg { display: block; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; } .solid { fill: currentColor; stroke: none; }
h2 { font-size: 15px; font-weight: 600; } .soft { color: var(--soft); font-size: 13px; } [hidden] { display: none !important; } .busy { opacity: .55; }
header { position: sticky; top: 0; z-index: 2; background: var(--page); padding: calc(8px + var(--top)) 12px 8px; border-bottom: 1px solid var(--line); }
.bar { display: flex; align-items: center; gap: 4px; min-height: 44px; } .bar h1 { flex: 1; min-width: 0; font-size: 18px; font-weight: 650; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tool { width: 44px; height: 44px; display: grid; place-content: center; border-radius: 12px; flex: none; } .tool:active { background: var(--raised); } .tool svg { width: 22px; height: 22px; } #sift[aria-expanded="true"] { background: var(--raised); }
#path { display: flex; align-items: center; min-height: 32px; white-space: nowrap; font-size: 13px; color: var(--soft); } #path i { font-style: normal; } #path button { min-height: 32px; padding: 0 6px 0 0; } #path span { color: var(--ink); padding-left: 6px; }
.find { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; margin-top: 4px; } .find select { height: 40px; width: 100%; border: 0; border-radius: 10px; background: var(--card); padding: 0 10px; }
main { padding: 12px 12px 0; }
.note, .card { background: var(--card); border-radius: 14px; padding: 13px 14px; margin-bottom: 12px; } .note { font-size: 14px; }
.top { display: flex; justify-content: space-between; align-items: center; gap: 10px; } .hero { padding: 10px 4px 14px; } .big { font-size: 56px; font-weight: 700; line-height: 1.05; letter-spacing: -.03em; margin: 4px 0 6px; } .quiet { display: block; margin-left: auto; min-height: 36px; padding: 0 0 0 12px; color: var(--soft); font-size: 13px; } #folders { border-top: 1px solid var(--line); padding-top: 8px; }
.legend { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 13px; color: var(--soft); margin: 10px 0; } .legend b { color: var(--ink); font-weight: 600; } .key { display: inline-block; width: 14px; height: 3px; border-radius: 2px; vertical-align: middle; margin-right: 6px; }
.dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px; flex: none; } .doomroast { background: var(--doomroast); } .lumacue { background: var(--lumacue); } .nearr { background: var(--nearr); }
.plot { height: 150px; margin-top: 14px; position: relative; }
table { width: 100%; border-collapse: collapse; font-size: 13px; } th { white-space: nowrap; color: var(--soft); font-weight: 400; text-align: right; padding: 6px 0 6px 8px; } td { text-align: right; padding: 8px 0 8px 8px; border-top: 1px solid var(--line); font-variant-numeric: tabular-nums; } th:first-child, td:first-child { text-align: left; padding-left: 0; } .scroll { max-height: 320px; overflow: auto; }
.up { color: var(--up); } .down { color: var(--down); }
ul { list-style: none; padding: 0; } .row { display: grid; grid-template-columns: 44px minmax(0, 1fr) auto; align-items: center; gap: 12px; width: 100%; min-height: 64px; text-align: left; padding: 8px 4px; border-radius: 12px; } button.row:active { background: var(--card); }
.pic { width: 44px; height: 44px; display: grid; place-content: center; border-radius: 10px; background: var(--card); color: var(--soft); font-weight: 600; } .pic svg { width: 24px; height: 24px; } .pic.folder { background: none; color: var(--folder); } .pic.folder .solid { width: 42px; height: 42px; }
.name { font-weight: 550; overflow-wrap: anywhere; } .meta { color: var(--soft); font-size: 13px; overflow-wrap: anywhere; } .num { text-align: right; font-weight: 600; font-variant-numeric: tabular-nums; } .num .soft { font-weight: 400; } .num.none { color: var(--soft); font-weight: 400; } #inside-sub { padding: 0 4px 6px; } .go { color: #5c5c5c; } .go svg { width: 18px; height: 18px; }
.meter { height: 6px; border-radius: 3px; background: var(--raised); overflow: hidden; margin-top: 8px; } .meter i { display: block; height: 100%; border-radius: 3px; } .meter .store { background: var(--folder); min-width: 4px; }
${NAV_CSS}
.empty { color: var(--soft); text-align: center; padding: 34px 12px; } .gate { min-height: 70vh; display: grid; place-content: center; text-align: center; gap: 8px; padding: 0 24px; } .gate h1 { font-size: 19px; }
</style>
</head>
<body>
<div class="gate" id="gate"><h1 id="gate-title">Loading</h1><p class="soft" id="gate-text"></p></div>
<div id="app" hidden>
<header>
  <div class="bar"><button class="tool" id="up" type="button" aria-label="Back" hidden></button><h1 id="title">Studio</h1><button class="tool" id="sift" type="button" aria-label="Filters" aria-expanded="false"></button><button class="tool" id="again" type="button" aria-label="Refresh"></button></div>
  <nav id="path" aria-label="Path"></nav>
  <div class="find" id="find" hidden><select id="brand" aria-label="Brand"></select><select id="platform" aria-label="App"></select><select id="range" aria-label="Time"></select></div>
</header>
<main>
  <p class="note" id="note" hidden></p>
  <div id="home">
    <section class="hero"><p class="soft" id="views-sub"></p><div class="big" id="views"></div><p class="soft" id="trend"></p><div class="legend" id="legend"></div><div class="plot" id="plot"><canvas id="chart" role="img"></canvas></div><div class="scroll" id="chart-table" hidden></div><button class="quiet" id="as-table" type="button" aria-pressed="false">Table</button></section>
    <ul id="folders"></ul>
  </div>
  <section id="inside" hidden><p class="soft" id="inside-sub"></p><ul id="list"></ul></section>
</main>
</div>
${NAV}
<script nonce="__NONCE__">
(function () {
  "use strict";
  var tg = window.Telegram && window.Telegram.WebApp, D = null, chart = null, table = false, open = "", live = null;
  ${NAV_JS}
  var DRAW = { folder: ["M3 6.5A1.5 1.5 0 0 1 4.5 5h4.3c.5 0 .9.2 1.2.5L11.5 7h8A1.5 1.5 0 0 1 21 8.5v9A1.5 1.5 0 0 1 19.5 19h-15A1.5 1.5 0 0 1 3 17.5z"], back: ["M15 5l-7 7 7 7"], next: ["M9 5l7 7-7 7"], again: ["M20 12a8 8 0 1 1-2.5-5.8", "M20 4v4h-4"], user: ["M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z", "M4.5 20a7.5 7.5 0 0 1 15 0"], sift: ["M4 7h16", "M7 12h10", "M10 17h4"], lock: ["M6 11h12v9H6z", "M8.5 11V8a3.5 3.5 0 0 1 7 0v3"], clock: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z", "M12 7v5l3 2"] };
  var FOLDERS = { slots: "Next posts", clips: "Best videos", accounts: "Accounts", vault: "Footage", combos: "Hooks and songs" };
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

  function icon(name, solid) { var NS = "http://www.w3.org/2000/svg", s = document.createElementNS(NS, "svg"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); if (solid) s.setAttribute("class", "solid"); DRAW[name].forEach(function (d) { var p = document.createElementNS(NS, "path"); p.setAttribute("d", d); s.appendChild(p); }); return s; }
  function tabs(id, names) {
    $(id).replaceChildren.apply($(id), Object.keys(names).map(function (k) { var o = el("option", "", names[k]); o.value = k; return o; })); $(id).value = pick[id]; $(id).onchange = function () { pick[id] = $(id).value; draw(); };
  }
  function line(pic, title, meta, brand, right, act) {
    var m = el("div", "meta"); if (brand) m.appendChild(el("i", "dot " + brand)); m.appendChild(document.createTextNode(meta)); var b = el(act ? "button" : "div", "row", null, pic, el("div", "", null, el("div", "name", title), m), right); if (act) { b.type = "button"; b.onclick = act; } return el("li", "", null, b);
  }
  function inside(sub, L, empty) { $("inside-sub").textContent = sub; fill("list", L.length ? L : [el("li", "empty", empty)]); }
  function waits() { var L = []; brands().forEach(function (b) { Object.keys(PLATFORMS).forEach(function (p) { if (pick.platform !== "all" && p !== pick.platform) return; var q = (D.queue[b] || {})[p]; if (q) q.next.slice(0, q.waiting).forEach(function (t) { L.push([t, b, p]); }); }); }); return L.sort(); }
  function best() { return D.clips.filter(mine).filter(function (c) { return c.gained[pick.range] > 0; }).sort(function (a, b) { return b.gained[pick.range] - a.gained[pick.range]; }).slice(0, 10); }
  function footage(b) { return (D.vault.arcs[b] || 0) + ((D.vault.packages || {})[b] || 0); }
  function space() { return Math.round(D.vault.bytes / 1e9) + " / " + Math.round(D.vault.limit / 1e9) + " GB"; }

  function kpis(A) {
    var t = trend(week(A), add(A.map(function (a) { return a.week_before; })) || 0), W = waits(), B = best(), busy = A.filter(function (a) { return a.posts; }).length, waiting = 0;
    brands().forEach(function (b) { Object.keys(PLATFORMS).forEach(function (p) { if (pick.platform === "all" || p === pick.platform) waiting += ((D.queue[b] || {})[p] || {}).waiting || 0; }); });
    $("views-sub").textContent = ["Views, " + SAY[pick.range], pick.brand === "all" ? "" : BRANDS[pick.brand], pick.platform === "all" ? "" : PLATFORMS[pick.platform]].filter(Boolean).join(" · "); $("views").textContent = n(add(A.map(function (a) { return a.windows[pick.range].views; }))); $("trend").className = "soft " + (t === null ? "" : trendClass(t));
  function approveAll() {
    var sure = false, total = 0, row = line(el("div", "pic", null, icon("lock")), "Approve all", "", "", el("span", "go", null, icon("next")), function () {
      var name = function (t) { row.querySelectorAll("*").forEach(function (n) { if (!n.children.length && n.textContent === label) n.textContent = t; }); label = t; };
      if (label !== "Approve all" && !sure) return;
      if (!sure) { sure = true; name("Tap again to post all"); return; }
      sure = false; name("Approving...");
      (function go() {
        fetch("/vault/api/tap", { method: "POST", headers: { Authorization: "tma " + window.Telegram.WebApp.initData, "Content-Type": "application/json" }, body: JSON.stringify({ do: "all" }) })
          .then(function (r) { if (!r.ok) throw 0; return r.json(); })
          .then(function (d) { total += d.n; if (d.said === "preview") name("Preview mode: nothing posts"); else if (d.left) go(); else name(total + " approved"); })
          .catch(function () { name("Failed, reopen and try again"); });
      })();
    }), label = "Approve all";
    return row;
  }
    $("trend").textContent = n(add(A.map(function (a) { return a.total.views; }))) + " total" + (t === null ? "" : " · " + trendText(t) + " week");
    var SUB = { accounts: busy + "/" + A.length + " active", clips: B.length ? "Top: " + n(B[0].gained[pick.range]) + " views" : "No views yet", combos: "Top performers", vault: n(add(brands().map(footage))) + " ready", slots: live ? (live.length ? live.length + (live.length === 1 ? " post" : " posts") +  "" + (live[0].at ? " · next " + clock(live[0].at) : "") : "Empty") : waiting ? waiting + " waiting · next " + clock(W[0][0]) : "Empty" };
    fill("folders", Object.keys(FOLDERS).filter(function (k) { return k !== "combos" || D.combos.some(mine); }).map(function (k) { return line(el("div", "pic folder", null, icon("folder", true)), FOLDERS[k], SUB[k], "", el("span", "go", null, icon("next")), function () { if (k === "slots") to("/vault?go=next&from=studio"); else go(k); }); }).concat([approveAll(), line(el("div", "pic", null, icon("lock")), D.guest ? "Lock this phone" : "Other phone", "", "", el("span", "go", null, icon("next")), function () { to("/login"); })]).concat(D.owner ? [line(el("div", "pic", null, icon("lock")), "Helpers", "", "", el("span", "go", null, icon("next")), function () { to("/helpers"); })] : []));
  }

  function lines(A, days) { return brands().map(function (b) { var L = A.filter(function (a) { return a.brand === b; }); return { brand: b, data: days.map(function (_, i) { return add(L.map(function (a) { return a.series.views[a.series.views.length - days.length + i]; })) || 0; }) }; }); }
  var hair = { id: "hair", afterDraw: function (c) { var a = c.tooltip && c.tooltip.getActiveElements(); if (!a || !a.length) return; var x = a[0].element.x, g = c.ctx; g.save(); g.strokeStyle = "#474747"; g.lineWidth = 1; g.beginPath(); g.moveTo(x, c.chartArea.top); g.lineTo(x, c.chartArea.bottom); g.stroke(); g.restore(); } };
  function plot(A) {
    var many = Math.max(7, RANGES[pick.range]), days = D.days.slice(-many), L = lines(A, days), names = days.map(day); if (days[days.length - 1] === new Date().toISOString().slice(0, 10)) names[names.length - 1] = "Today"; var busy = L.filter(function (l) { return add(l.data); }); if (busy.length) L = busy;
    $("legend").hidden = L.length < 2; fill("legend", L.map(function (l) { var s = el("span"); s.appendChild(el("i", "key " + l.brand)); s.appendChild(document.createTextNode(BRANDS[l.brand] + " ")); s.appendChild(el("b", "", n(add(l.data)))); return s; }));
    $("chart").setAttribute("aria-label", "Views per day: " + L.map(function (l) { return BRANDS[l.brand] + " " + n(add(l.data)); }).join(", "));
    var asTable = table || !window.Chart; $("plot").hidden = asTable; $("chart-table").hidden = !asTable; $("as-table").hidden = !window.Chart; $("as-table").textContent = table ? "Chart" : "Table"; $("as-table").setAttribute("aria-pressed", String(table));
    var t = el("table"), h = el("tr", "", null, el("th", "", "Day")); L.forEach(function (l) { h.appendChild(el("th", "", BRANDS[l.brand])); }); t.appendChild(h);
    for (var i = days.length - 1; i >= 0; i--) { var r = el("tr", "", null, el("td", "", names[i])); L.forEach(function (l) { r.appendChild(el("td", "", n(l.data[i]))); }); t.appendChild(r); }
    fill("chart-table", [t]);
    if (asTable) return;
    var sets = L.map(function (l) { var c = color(l.brand); return { label: BRANDS[l.brand], data: l.data, borderColor: c, backgroundColor: c, borderWidth: 2, pointRadius: function (x) { return x.dataIndex === days.length - 1 ? 4 : 0; }, pointHoverRadius: 5, pointBorderColor: "#0b0b0b", pointBorderWidth: 2, pointHoverBorderColor: "#0b0b0b", pointHoverBorderWidth: 2, tension: 0, clip: 8 }; });
    if (chart) { chart.data.labels = names; chart.data.datasets = sets; chart.update("none"); return; }
    window.Chart.defaults.font.family = 'system-ui, -apple-system, "Segoe UI", sans-serif'; window.Chart.defaults.font.size = 12;
    chart = new window.Chart($("chart"), { type: "line", data: { labels: names, datasets: sets }, plugins: [hair], options: { responsive: true, maintainAspectRatio: false, animation: false, interaction: { mode: "index", intersect: false }, layout: { padding: { right: 8, top: 6 } },
      plugins: { legend: { display: false }, tooltip: { backgroundColor: "#262626", titleColor: "#9c9c9c", bodyColor: "#efefef", padding: 10, cornerRadius: 8, usePointStyle: true, boxWidth: 14, titleFont: { weight: "400" }, callbacks: { label: function (x) { return " " + full.format(x.parsed.y) + "  " + x.dataset.label; }, labelPointStyle: function () { return { pointStyle: "line", rotation: 0 }; }, labelColor: function (x) { return { borderColor: x.dataset.borderColor, backgroundColor: x.dataset.borderColor, borderWidth: 3 }; } } } },
      scales: { x: { grid: { display: false }, border: { color: "#474747" }, ticks: { color: "#9c9c9c", maxRotation: 0, autoSkipPadding: 14 } }, y: { beginAtZero: true, suggestedMax: 4, grid: { color: "#303030" }, border: { display: false }, ticks: { color: "#9c9c9c", maxTicksLimit: 3, precision: 0, callback: function (v) { return short_.format(v); } } } } } });
  }

  function num(big, small) { return el("div", "num" + (big === "0" ? " none" : ""), big, small ? el("div", "soft", small) : null); }
  var SHOW = {
    accounts: function (A) { inside("Views, " + SAY[pick.range], A.slice().sort(function (a, b) { return (b.windows[pick.range].views || 0) - (a.windows[pick.range].views || 0) || b.posts - a.posts; }).map(function (a) { var w = a.windows[pick.range], good = a.status === "ok"; return line(el("div", "pic", null, icon("user")), BRANDS[a.brand] + " on " + PLATFORMS[a.platform], good ? a.posts + (a.posts === 1 ? " post" : " posts") + (!w.shares ? "" : " · " + n(w.shares) + " shares") + (a.trend_7d === null ? "" : " · " + trendText(a.trend_7d) + " in 7 days") : a.status, a.brand, good || a.posts ? num(n(w.views), "") : null, function () { pick.brand = a.brand; pick.platform = a.platform; go(""); }); }), "No accounts"); },
    clips: function () { inside("Most views, " + SAY[pick.range], best().map(function (c, i) { return line(el("div", "pic", String(i + 1)), c.hook || "No hook", [BRANDS[c.brand], PLATFORMS[c.platform], c.audio].filter(Boolean).join(" · "), c.brand, num(n(c.gained[pick.range]), !c.share_rate ? "views" : c.share_rate.toFixed(1) + "% shared"), function () { to("/vault?" + new URLSearchParams({ from: "studio", post: c.url, hook: c.hook || "", brand: c.brand })); }); }), "No views yet"); },
    combos: function () {
      var C = {}; D.combos.filter(mine).forEach(function (c) { var k = c.brand + "|" + c.line + "|" + c.audio, q = C[k] = C[k] || { brand: c.brand, line: c.line, audio: c.audio, clips: 0, views: 0, shares: 0, base: 0 }; ["clips", "views", "shares", "base"].forEach(function (x) { q[x] += c[x]; }); });
      var L = Object.keys(C).map(function (k) { return C[k]; }).sort(function (a, b) { return b.views / b.clips - a.views / a.clips; }).slice(0, 8);
      inside("Views per clip", L.map(function (c, i) { return line(el("div", "pic", String(i + 1)), c.line === "no line" ? "No hook" : c.line.charAt(0).toUpperCase() + c.line.slice(1) + " hook", c.audio, c.brand, num(n(Math.round(c.views / c.clips)), c.clips + (c.clips === 1 ? " clip" : " clips") + (c.base ? ", " + (100 * c.shares / c.base).toFixed(1) + "% shared" : ""))); }), "Nothing yet");
    },
    vault: function () {
      var bar = function (part, cls) { var i = el("i", cls); i.style.width = Math.min(100, 100 * part) + "%"; return el("div", "meter", null, i); }, out = brands().map(function (b) { var v = footage(b), li = line(el("div", "pic folder", null, icon("folder", true)), BRANDS[b], n(v) + " ready, goal " + D.vault.goal + (b === "doomroast" && D.vault.reddit_posts ? ", " + n(D.vault.reddit_posts) + " Reddit posts" : ""), b, el("span", "go", null, icon("next")), function () { to("/vault?from=studio&go=" + (b === "doomroast" ? "raw/" : "scenes/") + b); }); li.querySelector(".meta").appendChild(bar(v / D.vault.goal, b)); return li; });
      var s = el("li", "card", null, el("div", "top", null, el("span", "", "Storage"), el("span", "soft", space())), bar(D.vault.bytes / D.vault.limit, "store")); s.style.marginTop = "10px"; inside("Updated " + ago(D.vault_at), [s].concat(out), "");
    },
  };
  function keep() { try { sessionStorage.setItem("studio", JSON.stringify({ pick: pick, open: open })); } catch (x) {} }
  function restore() {
    try { var s = JSON.parse(sessionStorage.getItem("studio") || "{}"); if (FOLDERS[s.open] && s.open !== "slots") open = s.open; if (s.pick) { if (BRANDS[s.pick.brand]) pick.brand = s.pick.brand; if (PLATFORMS[s.pick.platform]) pick.platform = s.pick.platform; if (RANGES[s.pick.range]) pick.range = s.pick.range; } } catch (x) {}
    var b = new URLSearchParams(location.search).get("brand"); if (BRANDS[b]) { pick.brand = b; pick.platform = "all"; open = ""; }
  }
  function soon() { fetch("/vault/api/next", { headers: { Authorization: "tma " + tg.initData }, cache: "no-store" }).then(function (r) { if (!r.ok) throw r.status; return r.json(); }).then(function (d) { soon.all = d.items; draw(); }, function () {}); }
  function up() { if (!open) pick.brand = pick.platform = "all"; go(""); }
  function go(k) { open = k; draw(); window.scrollTo(0, 0); }
  function draw() {
    tabs("brand", { all: "All brands", doomroast: BRANDS.doomroast, lumacue: BRANDS.lumacue, nearr: BRANDS.nearr }); tabs("platform", { all: "All apps", youtube: PLATFORMS.youtube, instagram: PLATFORMS.instagram, tiktok: PLATFORMS.tiktok }); tabs("range", { "24h": "24 hours", "7d": "7 days", "30d": "30 days" });
    keep(); live = soon.all ? soon.all.filter(function (q) { return mine({ brand: q.brand, platform: q.where.toLowerCase() }); }) : null; var A = D.accounts.filter(mine), locked = D.live && (D.live.preview_only || !D.live.publish), home = el("button", "", "Studio"); home.type = "button"; home.onclick = function () { go(""); };
    $("title").textContent = open ? FOLDERS[open] : [BRANDS[pick.brand], PLATFORMS[pick.platform]].filter(Boolean).join(" on ") || "Studio"; var narrow = pick.brand !== "all" || pick.platform !== "all"; $("up").hidden = !open && !narrow; fill("path", open ? [home, el("i", "", "›"), el("span", "", FOLDERS[open])] : [el("i", "", D.generated ? "Updated " + ago(D.generated) : "No numbers yet")]);
    if (tg.BackButton && tg.isVersionAtLeast && tg.isVersionAtLeast("6.1")) { if (open || narrow) tg.BackButton.show(); else tg.BackButton.hide(); }
    $("note").hidden = !locked; $("note").textContent = "Posting is locked";
    $("home").hidden = Boolean(open); $("inside").hidden = !open; if (open) SHOW[open](A); else { kpis(A); plot(A); }
  }
  function gate(title, text) { $("gate-title").textContent = title; $("gate-text").textContent = text; $("gate").hidden = false; $("app").hidden = true; }
  function load() {
    if (!tg || !tg.initData) return gate("Open in Telegram", "Send /studio to your bot.");
    $("app").classList.add("busy");
    fetch("/studio/api/data", { headers: { Authorization: "tma " + tg.initData }, cache: "no-store" }).then(function (r) { if (!r.ok) throw r.status; return r.json(); }).then(function (d) { D = d; $("gate").hidden = true; $("app").hidden = false; draw(); soon(); }, function (why) {
      if (why === 401) gate("Session ended", "Reopen from your bot."); else if (why === 403) location.replace("/login" + location.hash);
      else if (!D) gate("Could not load", why === 404 ? "No numbers yet." : "Check your connection."); else $("path").textContent = "Refresh failed";
    }).then(function () { $("app").classList.remove("busy"); });
  }
  $("sift").appendChild(icon("sift")); $("sift").onclick = function () { var on = $("find").hidden; $("find").hidden = !on; $("sift").setAttribute("aria-expanded", String(on)); }; $("up").onclick = up; $("up").appendChild(icon("back")); $("again").appendChild(icon("again")); document.querySelectorAll("#nav button").forEach(function (b) { b.onclick = function () { if (b.dataset.id === "home" && D) { pick.brand = pick.platform = "all"; go(""); } else to(b.dataset.to); }; }); mark("home"); restore();
  $("again").onclick = load; $("as-table").onclick = function () { table = !table; plot(D.accounts.filter(mine)); };
  if (tg) { tg.ready(); tg.expand(); if (tg.isVersionAtLeast && tg.isVersionAtLeast("6.1")) { tg.setHeaderColor("#0b0b0b"); tg.setBackgroundColor("#0b0b0b"); tg.BackButton.onClick(up); } }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", load); else load();
})();
</script>
</body>
</html>`;
