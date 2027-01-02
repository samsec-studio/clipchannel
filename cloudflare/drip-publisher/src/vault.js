// The Mini App page "Vault" (user, 2027-01-02): the owner watches what lies in the private storage. READ ONLY: this file gets list, get and head of the bucket and nothing else, and every address answers GET and HEAD only.
// /vault is the page without data; /vault/api/… answers only the owner (Telegram's own signature, as in /studio); /vault/file plays one file, or one video inside a package, with a signed link of two hours, because a video player cannot send the login.
import { CHANNELS, mac, same } from "./lib.js";
const LIFE = 2 * 3600, PAGE_SIZE = 20, OPEN = ["clips/", "raw/", "masters/", "audio-library/"];      // only these folders can be played: never the memory, the queues or the lists of links
const TYPES = { mp4: "video/mp4", mp3: "audio/mpeg", wav: "audio/wav" }, QUEUES = { tiktok: "TikTok", queue: "Instagram", youtube: "YouTube" };
const SAFE = { "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store" };
const kind = (key) => TYPES[key.split(".").pop().toLowerCase()], brand = (c) => String(c || "").replace("channel_", ""), text = (s, n = 160) => String(s || "").slice(0, n);
/** All that this page may do with the bucket. */
const readOnly = (bucket) => ({ list: (o) => bucket.list(o), get: (k, o) => bucket.get(k, o), head: (k) => bucket.head(k) });

async function all(V, prefix, delimiter) {
  const objects = [], folders = []; let cursor;
  do { const r = await V.list({ prefix, limit: 1000, ...(delimiter ? { delimiter } : {}), ...(cursor ? { cursor } : {}) }); objects.push(...r.objects); folders.push(...(r.delimitedPrefixes || [])); cursor = r.truncated ? r.cursor : undefined; } while (cursor);
  return { objects, folders };
}
const json = async (V, key) => { const o = await V.get(key); if (!o) return {}; try { return await o.json(); } catch { return {}; } };
const sum = (env, key, from, size, e) => mac(env.LINK_KEY, `vault|${key}|${from}|${size}|${e}`);
async function play(env, now, key, from, size) {
  const e = Math.floor(now / 1000) + LIFE; return `/vault/file?${new URLSearchParams({ k: key, o: from, n: size, e, s: await sum(env, key, from, size, e) })}`;
}

/** The files inside a .tar without fetching it: only its 512-byte headers are read. [{ name, from, size }] */
export async function inside(V, key) {
  const out = [], dec = new TextDecoder(), read = async (offset, length) => { const o = await V.get(key, { range: { offset, length } }).catch(() => null); return o ? new Uint8Array(await o.arrayBuffer()) : new Uint8Array(); };
  let at = 0, long = "";
  for (let i = 0; i < 60; i++) {
    const h = await read(at, 512); if (h.length < 512 || !h[0]) break;
    const word = (a, b) => dec.decode(h.subarray(a, b)).split("\0")[0], size = parseInt(word(124, 136).trim() || "0", 8), type = word(156, 157) || "0"; if (!Number.isFinite(size) || word(257, 262) !== "ustar") break;
    const from = at + 512;
    if (type === "L" || type === "x") { const t = size < 65536 ? dec.decode(await read(from, size)) : ""; long = type === "L" ? t.split("\0")[0] : t.match(/ path=([^\n]*)\n/)?.[1] || long; }
    else { if (type === "0") out.push({ name: long || [word(345, 500), word(0, 100)].filter(Boolean).join("/"), from, size }); long = ""; }
    at = from + Math.ceil(size / 512) * 512;
  }
  return out;
}

/** The first file of a package is its plan; its title and creator are read from the first bytes. */
async function about(V, key) {
  const o = await V.get(key, { range: { offset: 0, length: 8192 } }).catch(() => null); if (!o) return {};
  const t = new TextDecoder().decode(await o.arrayBuffer()).slice(512), one = (k) => { const m = t.match(new RegExp(`"${k}"\\s*:\\s*("(?:[^"\\\\]|\\\\.)*")`)); try { return m ? JSON.parse(m[1]) : ""; } catch { return ""; } };
  return { title: one("title"), by: one("source_channel") };
}

const TABS = {
  async clips(env, V, now) {
    const where = {}; await Promise.all(Object.keys(QUEUES).flatMap((q) => CHANNELS.map(async (c) => { for (const o of (await all(V, `${q}/${c}/`)).objects) { const id = o.key.match(/_([0-9a-f]{16})\.json$/)?.[1]; if (id) (where[id] ||= []).push(QUEUES[q]); } })));
    const tapped = new Set((await all(V, "taps/")).objects.map((o) => o.key.slice(5, 21))), L = (await all(V, "clips/")).objects.filter((o) => o.key.endsWith(".mp4"));
    const out = await Promise.all(L.map(async (o) => { const id = o.key.slice(6, -4), d = await json(V, `clips/${id}.json`); return { title: text(d.title) || "Clip", brand: brand(d.channel), size: o.size, at: o.uploaded, note: where[id] ? `Scheduled: ${where[id].sort().join(", ")}` : tapped.has(id) ? "Not scheduled" : "Waiting for your tap", first: where[id] ? 0 : tapped.has(id) ? 2 : 1, url: await play(env, now, o.key, 0, o.size) }; }));
    return out.sort((a, b) => a.first - b.first);
  },
  raw: (env, V) => packages(V, "raw"), masters: (env, V) => packages(V, "masters"),
  async scenes(env, V) { return (await Promise.all(CHANNELS.map(async (c) => (await all(V, `raw/${c}/shots/`, "/")).folders.map((f) => ({ brand: brand(c), open: f, scenes: true }))))).flat(); },
  async songs(env, V, now) { return Promise.all((await all(V, "audio-library/songs/")).objects.filter((o) => kind(o.key)).map(async (o) => ({ file: o.key.split("/").pop(), title: o.key.split("/").pop(), note: o.key.split("/").at(-2).replaceAll("_", " "), size: o.size, at: o.uploaded, sound: true, url: await play(env, now, o.key, 0, o.size) }))); },
  async posted(env, V) {
    const L = (await Promise.all(["posted/", "published/tiktok/", "published/youtube/"].map((p) => all(V, p)))).flatMap((r, i) => r.objects.map((o) => [o, ["Instagram", "TikTok", "YouTube"][i]]));
    return Promise.all(L.sort((a, b) => b[0].uploaded - a[0].uploaded).slice(0, 60).map(async ([o, where]) => { const d = await json(V, o.key); return { title: text(d.features?.hook) || "Clip", brand: brand(o.key.match(/channel_\w+/)?.[0]), note: where, at: d.posted || o.uploaded, link: where === "TikTok" ? d.url : where === "YouTube" ? `https://www.youtube.com/shorts/${d.id}` : undefined }; }));
  },
};
async function packages(V, folder) {
  return (await Promise.all(CHANNELS.map(async (c) => (await all(V, `${folder}/${c}/`, "/")).objects.filter((o) => o.key.endsWith(".tar")).map((o) => ({ brand: brand(c), open: o.key, size: o.size, at: o.uploaded }))))).flat().sort((a, b) => b.at - a.at);
}
/** Titles cost one look each, so only the page that is shown gets them. */
async function named(V, q) {
  if (q.scenes) { const d = await json(V, `${q.open}index.json`), n = (d.shots || []).length; return { ...q, title: text(d.title) || "Scenes", note: [`${n} ${n === 1 ? "scene" : "scenes"}`, text(d.credit, 60)].filter(Boolean).join(" · "), at: d.made }; }
  if (q.open) { const d = await about(V, q.open); return { ...q, title: text(d.title) || "Footage", note: text(d.by, 60) }; }
  return q;
}

async function opened(env, V, key, now) {
  if (new RegExp(`^raw/(${CHANNELS.join("|")})/shots/[\\w.-]+/$`).test(key)) {
    const d = await json(V, `${key}index.json`), by = new Map((d.shots || []).map((s) => [s.file, s]));
    return Promise.all((await all(V, key)).objects.filter((o) => o.key.endsWith(".mp4")).map(async (o, i) => { const s = by.get(o.key.slice(key.length)) || {}; return { title: `Scene ${i + 1}`, note: [s.seconds && `${s.seconds} s`, text(s.feeling, 30), text(s.frame, 30)].filter(Boolean).join(" · "), size: o.size, url: await play(env, now, o.key, 0, o.size) }; }));
  }
  if (!new RegExp(`^(raw|masters)/(${CHANNELS.join("|")})/[\\w.-]+\\.tar$`).test(key)) return null;
  const L = (await inside(V, key)).filter((f) => kind(f.name)); let n = 0;
  return Promise.all(L.sort((a, b) => a.name.endsWith(".mp3") - b.name.endsWith(".mp3")).map(async (f) => ({ title: kind(f.name).startsWith("video") ? `Video ${++n}` : "Its song", size: f.size, sound: !kind(f.name).startsWith("video"), url: await play(env, now, key, `${f.from}.${f.name.split(".").pop().toLowerCase()}`, f.size) })));
}

async function file(request, env, V, url, now) {
  const no = () => new Response("Not found", { status: 404, headers: SAFE }), q = (k) => url.searchParams.get(k) || "", key = q("k"), size = Number(q("n")), e = Number(q("e"));
  if (!env.LINK_KEY || !(e > now / 1000) || !same(await sum(env, key, q("o"), size, e), q("s")) || !OPEN.some((p) => key.startsWith(p))) return no();
  const [start, type] = q("o").split("."), base = Number(start), mime = type ? TYPES[type] : kind(key); if (!mime || !Number.isInteger(base) || !(size > 0)) return no();
  const head = { ...SAFE, "Content-Type": mime, "Accept-Ranges": "bytes", "Cache-Control": "private, no-store" }, m = (request.headers.get("range") || "").match(/^bytes=(\d*)-(\d*)$/);
  let a = 0, b = size - 1; if (m && (m[1] || m[2])) { if (m[1]) { a = Number(m[1]); if (m[2]) b = Math.min(b, Number(m[2])); } else a = Math.max(0, size - Number(m[2])); if (a > b) return new Response(null, { status: 416, headers: { ...SAFE, "Content-Range": `bytes */${size}` } }); }
  const part = Boolean(m && (m[1] || m[2])); Object.assign(head, { "Content-Length": String(b - a + 1) }, part ? { "Content-Range": `bytes ${a}-${b}/${size}` } : {});
  if (request.method === "HEAD") return new Response(null, { status: part ? 206 : 200, headers: head });
  const o = await V.get(key, { range: { offset: base + a, length: b - a + 1 } }).catch(() => null); return o ? new Response(o.body, { status: part ? 206 : 200, headers: head }) : no();
}

/** visitor: who asks (index.js). */
export async function vault(request, env, visitor, now) {
  const url = new URL(request.url), path = url.pathname, V = readOnly(env.VAULT); if (!["GET", "HEAD"].includes(request.method)) return new Response("Not found", { status: 404 });
  if (path === "/vault/file") return file(request, env, V, url, now);
  if (path === "/vault") {
    const nonce = crypto.randomUUID().replaceAll("-", "");
    return new Response(VAULT_PAGE.replaceAll("__NONCE__", nonce), { headers: { ...SAFE, "Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": `default-src 'none'; script-src 'nonce-${nonce}'; style-src 'nonce-${nonce}'; connect-src 'self'; media-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors https://web.telegram.org https://*.telegram.org` } });
  }
  const say = (status, body) => new Response(JSON.stringify(body), { status, headers: { ...SAFE, "Content-Type": "application/json; charset=utf-8" } });
  const who = await visitor(env, (request.headers.get("Authorization") || "").match(/^tma (.+)$/)?.[1], now); if (who !== "owner") return who ? say(403, { error: "not yours" }) : say(401, { error: "open it from the bot" });
  if (!env.LINK_KEY) return say(503, { error: "LINK_KEY is missing" });
  if (path === "/vault/api/songs") { const o = await V.get("audio-library/library.json"); return o ? new Response(o.body, { headers: { ...SAFE, "Content-Type": "application/json; charset=utf-8" } }) : say(404, {}); }      // the page finds the names itself: two megabytes are too much work here
  if (path === "/vault/api/open") { const L = await opened(env, V, url.searchParams.get("key") || "", now); return L ? say(200, { items: L }) : say(404, { error: "not there" }); }
  const tab = url.searchParams.get("tab") || ""; if (path !== "/vault/api/list" || !Object.hasOwn(TABS, tab)) return say(404, { error: "not there" });
  const want = url.searchParams.get("brand") || "all", from = Math.max(0, Math.floor(Number(url.searchParams.get("from"))) || 0), L = (await TABS[tab](env, V, now)).filter((q) => want === "all" || !q.brand || q.brand === want), size = tab === "songs" ? 500 : PAGE_SIZE;
  return say(200, { total: L.length, next: from + size < L.length ? from + size : null, items: await Promise.all(L.slice(from, from + size).map((q) => named(V, q))) });
}

// Titles and notes come from outside and are written with textContent, never as HTML.
export const VAULT_PAGE = String.raw`<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex">
<title>ClipChannel Vault</title>
<script nonce="__NONCE__" src="https://telegram.org/js/telegram-web-app.js"></script>
<style nonce="__NONCE__">
:root { color-scheme: dark; --page: #0b0b0b; --card: #191919; --raised: #262626; --ink: #efefef; --soft: #9c9c9c; --line: #303030; --doomroast: #e76624; --lumacue: #338ced; --nearr: #00a888; }
* { box-sizing: border-box; margin: 0; }
body { background: var(--page); color: var(--ink); font: 15px/1.4 system-ui, -apple-system, "Segoe UI", sans-serif; padding: calc(12px + var(--tg-safe-area-inset-top, 0px) + var(--tg-content-safe-area-inset-top, 0px)) 12px calc(28px + var(--tg-safe-area-inset-bottom, env(safe-area-inset-bottom, 0px))); max-width: 720px; margin: 0 auto; }
button { font: inherit; color: inherit; background: none; border: 0; cursor: pointer; } button:focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
header { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 12px; } h1 { font-size: 19px; font-weight: 650; letter-spacing: -.01em; }
.soft { color: var(--soft); font-size: 13px; }
.seg { display: flex; gap: 6px; overflow-x: auto; scrollbar-width: none; margin-bottom: 8px; } .seg::-webkit-scrollbar { display: none; }
.seg button { min-height: 40px; border-radius: 10px; font-size: 14px; color: var(--soft); background: var(--card); padding: 0 14px; white-space: nowrap; flex: none; } .seg button[aria-pressed="true"] { background: var(--ink); color: var(--page); font-weight: 600; }
#player { position: sticky; top: 0; z-index: 2; background: var(--page); padding: 4px 0 10px; } #player video { display: block; width: 100%; max-height: 62vh; background: #000; border-radius: 14px; } #player.sound video { height: 54px; }
#player .bar { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding-top: 8px; } #now { overflow-wrap: anywhere; font-weight: 550; }
.link { color: var(--ink); font-size: 13px; min-height: 36px; padding: 0 12px; border-radius: 8px; background: var(--raised); flex: none; }
ul { list-style: none; padding: 0 14px; background: var(--card); border-radius: 14px; } li + li { border-top: 1px solid var(--line); }
li button { display: grid; grid-template-columns: 1fr auto; gap: 12px; width: 100%; min-height: 56px; text-align: left; padding: 11px 0; align-items: center; } li .name { font-weight: 550; overflow-wrap: anywhere; } li .go { color: var(--soft); font-size: 13px; } li [aria-current="true"] .name { text-decoration: underline; text-underline-offset: 3px; }
.dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px; } .doomroast { background: var(--doomroast); } .lumacue { background: var(--lumacue); } .nearr { background: var(--nearr); }
#say { padding: 26px 8px; text-align: center; color: var(--soft); } #more { display: block; margin: 12px auto 0; } [hidden] { display: none !important; }
</style>
</head>
<body>
<header><div><h1>ClipChannel Vault</h1><p class="soft" id="sub">Only for watching. Nothing can be deleted here.</p></div><button class="link" id="studio" type="button">Numbers</button></header>
<div class="seg" id="tabs" role="group" aria-label="What to watch"></div>
<div class="seg" id="brands" role="group" aria-label="Brand"></div>
<section id="player" hidden><video id="video" controls playsinline preload="metadata"></video><div class="bar"><span id="now"></span><button class="link" id="close" type="button">Close</button></div></section>
<button class="link" id="back" type="button" hidden>Back</button>
<p id="say" role="status">Loading</p>
<ul id="list" hidden></ul>
<button class="link" id="more" type="button" hidden>Show more</button>
<script nonce="__NONCE__">
(function () {
  "use strict";
  var tg = window.Telegram && window.Telegram.WebApp, video, turn = 0, names = null, kept = null;
  var TABS = { clips: "Finished clips", raw: "Raw footage", scenes: "Scene packs", masters: "Clean copies", songs: "Songs", posted: "Posted" }, BRANDS = { all: "All", doomroast: "Doomroast", lumacue: "Lumacue", nearr: "NEARR" }, pick = { tabs: "clips", brands: "all" }, next = null;
  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; for (var i = 3; i < arguments.length; i++) if (arguments[i]) e.appendChild(arguments[i]); return e; }
  function ask(path) { return fetch(path, { headers: { Authorization: "tma " + tg.initData }, cache: "no-store" }).then(function (r) { if (!r.ok) throw r.status; return r.json(); }); }
  function say(t) { $("say").textContent = t || ""; $("say").hidden = !t; }
  function wrong(why) { say(why === 401 ? "This session has ended. Close this window and open it again from your bot." : why === 403 ? "This vault is private. Only the owner of the bot can open it." : "It did not load. Check your connection and tap the tab again."); }
  function mb(n) { return n ? n >= 1e9 ? (n / 1e9).toFixed(1) + " GB" : Math.max(.1, n / 1e6).toFixed(n < 1e7 ? 1 : 0) + " MB" : ""; }
  function date(s) { return s ? new Date(s).toLocaleString("en", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false }) : ""; }
  function stop() { video.pause(); video.removeAttribute("src"); video.load(); $("player").hidden = true; document.querySelectorAll("[aria-current]").forEach(function (b) { b.removeAttribute("aria-current"); }); }
  function start(q, b) { stop(); $("player").hidden = false; $("player").className = q.sound ? "sound" : ""; $("now").textContent = q.title; b.setAttribute("aria-current", "true"); video.src = q.url; video.play().catch(function () {}); }
  function row(q) {
    var meta = el("div", "soft"); if (BRANDS[q.brand]) meta.appendChild(el("i", "dot " + q.brand)); meta.appendChild(document.createTextNode([BRANDS[q.brand], q.note, mb(q.size), date(q.at)].filter(Boolean).join(" · ")));
    var b = el("button", "", null, el("div", "", null, el("div", "name", q.title), meta), el("span", "go", q.url ? "Play" : q.open ? "Open" : q.link ? "See it" : "")); b.type = "button";
    if (q.url) b.onclick = function () { start(q, b); }; else if (q.open) b.onclick = function () { open(q); }; else if (/^https:\/\/www\.(tiktok|youtube)\.com\//.test(q.link || "")) b.onclick = function () { tg.openLink(q.link); }; else b.disabled = true;
    return el("li", "", null, b);
  }
  function show(L, add) { if (!add) $("list").replaceChildren(); L.forEach(function (q) { $("list").appendChild(row(q)); }); $("list").hidden = !$("list").children.length; say($("list").hidden ? "Nothing here right now." : ""); }
  function title(L) {
    if (pick.tabs !== "songs") return Promise.resolve(L);
    return (names ? Promise.resolve() : ask("/vault/api/songs").then(function (d) { names = {}; Object.keys(d.tracks || {}).forEach(function (k) { names[k.split("/").pop()] = d.tracks[k]; }); }, function () { names = null; })).then(function () {
      L.forEach(function (q) { var t = (names || {})[q.file]; if (t) { q.title = t.title || q.title; q.note = [t.version === "slowed" ? "slowed" : "", q.note, t.licence ? "licensed" : "no licence"].filter(Boolean).join(" · "); } }); return L;
    });
  }
  function load(from) {
    var mine = ++turn; $("more").hidden = true; if (!from) { stop(); kept = null; $("back").hidden = true; $("list").hidden = true; say("Loading"); }
    ask("/vault/api/list?tab=" + pick.tabs + "&brand=" + pick.brands + "&from=" + (from || 0)).then(function (d) { return title(d.items).then(function (L) { if (mine !== turn) return; next = d.next; show(L, from); $("more").hidden = next === null; $("sub").textContent = d.total + " in this list. Only for watching, nothing can be deleted here."; }); }).catch(function (why) { if (mine === turn) { wrong(why); $("more").hidden = !from; } });
  }
  function open(q) {
    var mine = ++turn; kept = { nodes: Array.prototype.slice.call($("list").children), more: $("more").hidden, y: window.scrollY }; $("list").hidden = true; $("more").hidden = true; $("back").hidden = false; say("Opening " + q.title); window.scrollTo(0, 0);
    ask("/vault/api/open?key=" + encodeURIComponent(q.open)).then(function (d) { if (mine === turn) show(d.items.map(function (x) { x.note = x.note || q.title; return x; })); }, function (why) { if (mine === turn) wrong(why); });
  }
  function back() { if (!kept) return; turn++; stop(); $("list").replaceChildren.apply($("list"), kept.nodes); $("list").hidden = false; $("more").hidden = kept.more; $("back").hidden = true; say(""); window.scrollTo(0, kept.y); kept = null; }
  function tabs(id, L) { $(id).replaceChildren.apply($(id), Object.keys(L).map(function (k) { var b = el("button", "", L[k]); b.type = "button"; b.setAttribute("aria-pressed", String(pick[id] === k)); b.onclick = function () { pick[id] = k; draw(); }; return b; })); }
  function draw() { tabs("tabs", TABS); tabs("brands", BRANDS); $("brands").hidden = pick.tabs === "songs"; load(0); }
  function begin() {
    video = $("video"); if (!tg || !tg.initData) { $("studio").hidden = true; return say("Open this in Telegram: send /vault to your bot, then tap Watch the vault."); }
    tg.ready(); tg.expand(); if (tg.isVersionAtLeast && tg.isVersionAtLeast("6.1")) { tg.setHeaderColor("#0b0b0b"); tg.setBackgroundColor("#0b0b0b"); }
    video.onerror = function () { if (video.getAttribute("src")) $("now").textContent = "This one did not play. Tap its tab again for a fresh link."; };
    $("close").onclick = stop; $("more").onclick = function () { load(next); }; $("back").onclick = back; $("studio").onclick = function () { location.href = "/studio" + location.hash; }; draw();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", begin); else begin();
})();
</script>
</body>
</html>`;
