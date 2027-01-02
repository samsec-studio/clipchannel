// The Mini App page "Vault" (user, 2027-01-02): the owner watches what lies in the private storage. READ ONLY: this file gets list, get and head of the bucket and nothing else, and every address answers GET and HEAD only.
// /vault is the page without data; /vault/api/… answers only the owner (Telegram's own signature, as in /studio); /vault/file plays one file, or one video inside a package, with a signed link of two hours, because a video player cannot send the login.
import { CHANNELS, mac, same } from "./lib.js";
const LIFE = 2 * 3600, PAGE_SIZE = 20, OPEN = ["clips/", "raw/", "masters/", "audio-library/"];      // only these folders can be played: never the memory, the queues or the lists of links
const TYPES = { mp4: "video/mp4", mp3: "audio/mpeg", wav: "audio/wav" }, QUEUES = { tiktok: "TikTok", queue: "Instagram", youtube: "YouTube" }, NAMES = { doomroast: "Doomroast", lumacue: "Lumacue", nearr: "NEARR" }, ORDER = ["scheduled", "waiting_for_your_tap", "not_scheduled", ...Object.keys(NAMES)];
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
    const out = await Promise.all(L.map(async (o) => { const id = o.key.slice(6, -4), d = await json(V, `clips/${id}.json`); return { title: text(d.title) || "Clip", brand: brand(d.channel), size: o.size, at: o.uploaded, note: [NAMES[brand(d.channel)], where[id] && where[id].sort().join(", ")].filter(Boolean).join(" · "), group: where[id] ? "scheduled" : tapped.has(id) ? "not_scheduled" : "waiting_for_your_tap", url: await play(env, now, o.key, 0, o.size) }; }));
    return out.sort((a, b) => b.at - a.at);
  },
  raw: (env, V) => packages(V, "raw"), masters: (env, V) => packages(V, "masters"),
  async scenes(env, V) { return (await Promise.all(CHANNELS.map(async (c) => (await all(V, `raw/${c}/shots/`, "/")).folders.map((f) => ({ brand: brand(c), open: f, scenes: true }))))).flat(); },
  async songs(env, V, now) { return Promise.all((await all(V, "audio-library/songs/")).objects.filter((o) => kind(o.key)).map(async (o) => ({ file: o.key.split("/").pop(), title: o.key.split("/").pop(), group: o.key.split("/").at(-2), size: o.size, at: o.uploaded, sound: true, url: await play(env, now, o.key, 0, o.size) }))); },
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

/** The first screen: how many things lie in each folder, and the space they take (counted by tools/dashboard.py every morning). */
async function home(V) {
  const many = async (prefix, end) => (await all(V, prefix)).objects.filter((o) => o.key.endsWith(end)).length, each = async (f) => (await Promise.all(CHANNELS.map(f))).reduce((a, b) => a + b, 0), tars = (folder) => each(async (c) => (await all(V, `${folder}/${c}/`, "/")).objects.filter((o) => o.key.endsWith(".tar")).length);
  const [d, clips, raw, scenes, masters, songs, ig, others] = await Promise.all([json(V, "analytics/dashboard.json"), many("clips/", ".mp4"), tars("raw"), each(async (c) => (await all(V, `raw/${c}/shots/`, "/")).folders.length), tars("masters"), many("audio-library/songs/", ".mp3"), many("posted/", ".json"), many("published/", ".json")]);
  return { folders: { clips, raw, scenes, masters, songs, posted: ig + others }, bytes: d.vault?.bytes || 0, limit: d.vault?.limit || 0 };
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
  if (path === "/vault/api/home") return say(200, await home(V));
  const tab = url.searchParams.get("tab") || ""; if (!["/vault/api/list", "/vault/api/groups"].includes(path) || !Object.hasOwn(TABS, tab)) return say(404, { error: "not there" });
  const every = (await TABS[tab](env, V, now)).map((q) => ({ ...q, group: q.group || q.brand || "other" }));
  if (path === "/vault/api/groups") { const n = new Map(); for (const q of every) n.set(q.group, (n.get(q.group) || 0) + 1); const at = (g) => (ORDER.indexOf(g) + 1) || 99; return say(200, { groups: [...n].map(([id, count]) => ({ id, count })).sort((a, b) => at(a.id) - at(b.id) || a.id.localeCompare(b.id)) }); }
  const want = url.searchParams.get("group") || "", from = Math.max(0, Math.floor(Number(url.searchParams.get("from"))) || 0), L = every.filter((q) => q.group === want), size = tab === "songs" ? 500 : PAGE_SIZE;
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
:root { color-scheme: dark; --page: #0b0b0b; --card: #191919; --raised: #262626; --ink: #efefef; --soft: #9c9c9c; --line: #2a2a2a; --folder: #f0b23e; --video: #5aa9f2; --song: #d683e6; --pack: #6cc08b; --top: calc(var(--tg-safe-area-inset-top, 0px) + var(--tg-content-safe-area-inset-top, 0px)); --low: var(--tg-safe-area-inset-bottom, env(safe-area-inset-bottom, 0px)); }
* { box-sizing: border-box; margin: 0; }
body { background: var(--page); color: var(--ink); font: 15px/1.35 system-ui, -apple-system, "Segoe UI", sans-serif; max-width: 760px; margin: 0 auto; padding-bottom: calc(28px + var(--low)); }
button, input, select { font: inherit; color: inherit; } button { background: none; border: 0; cursor: pointer; } :focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
svg { display: block; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; } .solid { fill: currentColor; stroke: none; }
.soft { color: var(--soft); font-size: 13px; } [hidden] { display: none !important; }
header { position: sticky; top: 0; z-index: 2; background: var(--page); padding: calc(8px + var(--top)) 12px 8px; border-bottom: 1px solid var(--line); }
.bar { display: flex; align-items: center; gap: 4px; min-height: 44px; } .bar h1 { flex: 1; min-width: 0; font-size: 18px; font-weight: 650; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tool { width: 44px; height: 44px; display: grid; place-content: center; border-radius: 12px; flex: none; } .tool:active { background: var(--raised); } .tool svg { width: 22px; height: 22px; }
#path { display: flex; overflow-x: auto; scrollbar-width: none; white-space: nowrap; font-size: 13px; color: var(--soft); } #path::-webkit-scrollbar { display: none; }
#path button { min-height: 32px; padding: 0 6px; border-radius: 6px; } #path button:first-child { padding-left: 0; } #path button:last-child { color: var(--ink); } #path i { align-self: center; font-style: normal; }
.find { display: flex; gap: 8px; margin-top: 4px; } .find input, .find select { height: 40px; border: 0; border-radius: 10px; background: var(--card); padding: 0 12px; } .find input { flex: 1; min-width: 0; font-size: 16px; } .find select { max-width: 116px; }
main { padding: 10px 12px 0; }
#space { background: var(--card); border-radius: 14px; padding: 13px 14px; margin-bottom: 12px; } #space div { display: flex; justify-content: space-between; gap: 10px; } .meter { height: 6px; border-radius: 3px; background: var(--raised); overflow: hidden; margin-top: 9px; } .meter i { display: block; height: 100%; min-width: 4px; border-radius: 3px; background: var(--folder); }
ul { list-style: none; padding: 0; }
li > button { display: grid; grid-template-columns: 44px minmax(0, 1fr) 20px; align-items: center; gap: 12px; width: 100%; min-height: 64px; text-align: left; padding: 8px 4px; border-radius: 12px; } li > button:active { background: var(--card); }
.pic { width: 44px; height: 44px; display: grid; place-content: center; overflow: hidden; border-radius: 10px; position: relative; } .pic svg { width: 26px; height: 26px; } .pic .solid { width: 42px; height: 42px; } .pic video { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
.folder { color: var(--folder); } .video { color: var(--video); } .song { color: var(--song); } .pack { color: var(--pack); } .video, .song, .pack { background: var(--card); }
.name { font-weight: 550; overflow-wrap: anywhere; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; } .go { color: #5c5c5c; } .go svg { width: 18px; height: 18px; }
ul.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(104px, 1fr)); gap: 12px 10px; } .grid li > button { grid-template-columns: minmax(0, 1fr); align-items: start; align-content: start; gap: 7px; padding: 4px; text-align: center; } .grid .pic { width: 100%; height: auto; aspect-ratio: 1; } .grid .pic svg { width: 40px; height: 40px; } .grid .pic .solid { width: 84px; height: 84px; } .grid .name { font-size: 13px; } .grid .soft { font-size: 12px; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; } .grid .go { display: none; }
#say { padding: 34px 12px; text-align: center; color: var(--soft); } #more { display: block; margin: 12px auto 0; min-height: 44px; padding: 0 18px; border-radius: 10px; background: var(--raised); }
#view { position: fixed; inset: 0; z-index: 3; background: #000; display: flex; flex-direction: column; padding: var(--top) 0 var(--low); } #view .bar { padding: 4px 8px; } #view h2 { flex: 1; min-width: 0; font-size: 15px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } #view .stage { flex: 1; min-height: 0; display: grid; place-items: center; position: relative; } #view video { width: 100%; height: 100%; object-fit: contain; } #view .art { position: absolute; pointer-events: none; color: var(--song); } #view .art svg { width: 110px; height: 110px; } #view p { padding: 8px 14px; text-align: center; }
</style>
</head>
<body>
<header>
  <div class="bar"><button class="tool" id="up" type="button" aria-label="Back" hidden></button><h1 id="title">My vault</h1><button class="tool" id="studio" type="button" aria-label="Open Studio, the numbers"></button><button class="tool" id="look" type="button"></button><button class="tool" id="again" type="button" aria-label="Refresh"></button></div>
  <nav id="path" aria-label="Folder path"></nav>
  <div class="find" id="find" hidden><input id="word" type="search" placeholder="Search this folder" aria-label="Search this folder" autocomplete="off"><select id="sort" aria-label="Sort by"><option value="">Default</option><option value="new">Newest</option><option value="name">Name</option><option value="size">Largest</option></select></div>
</header>
<main>
  <section id="space" hidden><div><span>Storage</span><span class="soft" id="used"></span></div><div class="meter"><i id="fill"></i></div></section>
  <p id="say" role="status">Loading</p>
  <ul id="list" hidden></ul>
  <button id="more" type="button" hidden>Show more</button>
</main>
<section id="view" role="dialog" aria-modal="true" aria-label="Player" hidden>
  <div class="bar"><button class="tool" id="close" type="button" aria-label="Close"></button><h2 id="now"></h2><button class="tool" id="before" type="button" aria-label="Previous"></button><button class="tool" id="after" type="button" aria-label="Next"></button></div>
  <div class="stage"><div class="art" id="art" hidden></div><video id="video" controls playsinline preload="metadata"></video></div>
  <p class="soft" id="facts"></p>
</section>
<script nonce="__NONCE__">
(function () {
  "use strict";
  var NS = "http://www.w3.org/2000/svg", tg = window.Telegram && window.Telegram.WebApp, video, turn = 0, names = null, sight = null, grid = false, playing = null, AT_ONCE = 15;
  var DRAW = {
    folder: ["M3 6.5A1.5 1.5 0 0 1 4.5 5h4.3c.5 0 .9.2 1.2.5L11.5 7h8A1.5 1.5 0 0 1 21 8.5v9A1.5 1.5 0 0 1 19.5 19h-15A1.5 1.5 0 0 1 3 17.5z"], video: ["M4 5h16v14H4z", "M10 9l5 3-5 3z"], song: ["M9 18V6l10-2v12", "M9 18a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0z", "M19 16a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0z"], pack: ["M4 8l8-4 8 4v8l-8 4-8-4z", "M4 8l8 4 8-4", "M12 12v8"],
    chart: ["M5 20V11", "M12 20V4", "M19 20v-6"], back: ["M15 5l-7 7 7 7"], next: ["M9 5l7 7-7 7"], close: ["M6 6l12 12", "M18 6L6 18"], again: ["M20 12a8 8 0 1 1-2.5-5.8", "M20 4v4h-4"], grid: ["M4 4h6v6H4z", "M14 4h6v6h-6z", "M4 14h6v6H4z", "M14 14h6v6h-6z"], rows: ["M4 6h16", "M4 12h16", "M4 18h16"] };
  var TOP = { clips: "Finished clips", raw: "Raw footage", scenes: "Scene packs", masters: "Clean copies", songs: "Songs", posted: "Posted" }, SAY = { clips: "Ready videos, scheduled or waiting", raw: "Not edited yet", scenes: "Films, drama and sport, cut in scenes", masters: "Kept to edit again", songs: "Music for the edits", posted: "Already on your pages" };
  var NAMES = { doomroast: "Doomroast", lumacue: "Lumacue", nearr: "NEARR" }, where = [], rows = [], next = null;
  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; for (var i = 3; i < arguments.length; i++) if (arguments[i]) e.appendChild(arguments[i]); return e; }
  function icon(name, solid) { var s = document.createElementNS(NS, "svg"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); if (solid) s.setAttribute("class", "solid"); DRAW[name].forEach(function (d) { var p = document.createElementNS(NS, "path"); p.setAttribute("d", d); s.appendChild(p); }); return s; }
  function put(id, name) { $(id).replaceChildren(icon(name)); }
  function ask(path) { return fetch(path, { headers: { Authorization: "tma " + tg.initData }, cache: "no-store" }).then(function (r) { if (!r.ok) throw r.status; return r.json(); }); }
  function say(t) { $("say").textContent = t || ""; $("say").hidden = !t; }
  function wrong(why) { say(why === 401 ? "This session has ended. Close this window and open it again from your bot." : why === 403 ? "This vault is private. Only the owner of the bot can open it." : "This folder did not load. Check your connection and tap Refresh."); }
  function big(n) { return !n ? "" : n >= 1e9 ? (n / 1e9).toFixed(1) + " GB" : Math.max(.1, n / 1e6).toFixed(n < 1e7 ? 1 : 0) + " MB"; }
  function date(s) { return s ? new Date(s).toLocaleString("en", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false }) : ""; }
  function many(n) { return n + (n === 1 ? " item" : " items"); }
  function nice(g) { var t = NAMES[g] || g.replace(/_/g, " "); return t.charAt(0).toUpperCase() + t.slice(1); }
  function meta(q) { return [q.note, q.folder ? "" : big(q.size), q.folder ? "" : date(q.at)].filter(Boolean).join(" · "); }

  // ---- folders and files
  function picture(q) {
    var type = q.folder ? "folder" : q.open ? (q.scenes ? "folder" : "pack") : q.sound ? "song" : "video", box = el("div", "pic " + type, null, icon(type, type === "folder"));
    if (grid && type === "video" && q.url && sight) { box.film = q.url; sight.observe(box); } return box;
  }
  function row(q) {
    var b = el("button", "", null, picture(q), el("div", "", null, el("div", "name", q.title), el("div", "soft", meta(q))), el("span", "go", null, q.folder || q.open || q.link ? icon("next") : null)); b.type = "button";
    if (q.url) b.onclick = function () { play(q); }; else if (q.folder || q.open) b.onclick = function () { enter(q); }; else if (/^https:\/\/www\.(tiktok|youtube)\.com\//.test(q.link || "")) b.onclick = function () { tg.openLink(q.link); }; else b.disabled = true;
    return el("li", "", null, b);
  }
  function seen() {
    var w = $("word").value.trim().toLowerCase(), s = $("sort").value, L = rows.filter(function (q) { return !w || (q.title + " " + (q.note || "")).toLowerCase().indexOf(w) >= 0; });
    if (s) L.sort(function (a, b) { return s === "name" ? a.title.localeCompare(b.title) : s === "size" ? (b.size || 0) - (a.size || 0) : Date.parse(b.at || 0) - Date.parse(a.at || 0); }); return L;
  }
  function draw() {
    if (sight) sight.disconnect(); var L = seen(); $("list").className = grid ? "grid" : ""; $("list").replaceChildren.apply($("list"), L.map(row)); $("list").hidden = !L.length; if (!L.length) say(rows.length ? "Nothing with that name here." : "This folder is empty."); else say("");
  }
  function frame() {
    var here = where[where.length - 1]; $("title").textContent = here ? here.title : "My vault"; $("up").hidden = !here; $("studio").hidden = Boolean(here); $("space").hidden = true; $("find").hidden = true; $("more").hidden = true; put("look", grid ? "rows" : "grid"); $("look").setAttribute("aria-label", grid ? "Show as a list" : "Show as pictures");
    var P = []; [{ title: "My vault" }].concat(where).forEach(function (q, i) { if (i) P.push(el("i", "", "›")); var b = el("button", "", q.title); b.type = "button"; b.onclick = function () { if (i < where.length) { where = where.slice(0, i); load(); } }; P.push(b); }); $("path").replaceChildren.apply($("path"), P); $("path").scrollLeft = 1e5; $("path").hidden = !here;
    if (tg.BackButton && tg.isVersionAtLeast && tg.isVersionAtLeast("6.1")) { if (here) tg.BackButton.show(); else tg.BackButton.hide(); }
  }
  function enter(q) { where.push(q); load(); }
  function up() { if (playing) return stop(); if (where.length) { where.pop(); load(); } }
  function titles(L) {
    if (!where[0] || where[0].tab !== "songs") return Promise.resolve(L);
    return (names ? Promise.resolve() : ask("/vault/api/songs").then(function (d) { names = {}; Object.keys(d.tracks || {}).forEach(function (k) { names[k.split("/").pop()] = d.tracks[k]; }); }, function () {})).then(function () {
      L.forEach(function (q) { var t = (names || {})[q.file]; if (t) { q.title = t.title || q.title; q.note = [t.version === "slowed" ? "slowed" : "", t.licence ? "licensed" : "no licence"].filter(Boolean).join(" · "); } }); return L;
    });
  }
  function page(mine, from, left) {
    var here = where[where.length - 1]; return ask("/vault/api/list?tab=" + here.tab + "&group=" + encodeURIComponent(here.group) + "&from=" + from).then(function (d) { return titles(d.items).then(function (L) {
      if (mine !== turn) return; rows = rows.concat(L); next = d.next; $("find").hidden = rows.length < 2; draw(); $("more").hidden = next === null || left > 1; if (next !== null && left > 1) return page(mine, next, left - 1);
    }); });
  }
  function load() {
    var mine = ++turn, here = where[where.length - 1], job; frame(); rows = []; next = null; $("word").value = ""; $("list").hidden = true; say("Loading"); window.scrollTo(0, 0);
    if (!here) job = ask("/vault/api/home").then(function (d) {
      if (mine !== turn) return; rows = Object.keys(TOP).map(function (k) { return { folder: true, tab: k, title: TOP[k], note: many(d.folders[k] || 0) + " · " + SAY[k] }; }); draw();
      if (d.limit) { $("space").hidden = false; $("used").textContent = (d.bytes / 1e9).toFixed(1) + " of " + Math.round(d.limit / 1e9) + " GB used"; $("fill").style.width = Math.min(100, 100 * d.bytes / d.limit) + "%"; }
    });
    else if (here.open) job = ask("/vault/api/open?key=" + encodeURIComponent(here.open)).then(function (d) { if (mine !== turn) return; rows = d.items; $("find").hidden = rows.length < 2; draw(); });
    else if (!here.group) job = ask("/vault/api/groups?tab=" + here.tab).then(function (d) { if (mine !== turn) return; rows = d.groups.map(function (g) { return { folder: true, tab: here.tab, group: g.id, title: nice(g.id), note: many(g.count) }; }); draw(); });
    else job = page(mine, 0, AT_ONCE);
    job.catch(function (why) { if (mine === turn) { if (rows.length) $("more").hidden = next === null; else wrong(why); } });
  }

  // ---- the player
  function stop() { playing = null; video.pause(); video.removeAttribute("src"); video.load(); $("view").hidden = true; document.body.style.overflow = ""; if (!where.length && tg.BackButton) tg.BackButton.hide(); }
  function play(q) {
    playing = q; $("view").hidden = false; document.body.style.overflow = "hidden"; $("now").textContent = q.title; $("facts").textContent = meta(q); $("art").hidden = !q.sound; var L = seen().filter(function (x) { return x.url; }), i = L.indexOf(q);
    [["before", i - 1], ["after", i + 1]].forEach(function (p) { $(p[0]).style.visibility = L[p[1]] ? "visible" : "hidden"; $(p[0]).onclick = function () { if (L[p[1]]) play(L[p[1]]); }; }); video.src = q.url; video.play().catch(function () {}); $("close").focus();
  }
  function begin() {
    video = $("video"); put("up", "back"); put("close", "close"); put("before", "back"); put("after", "next"); put("again", "again"); put("studio", "chart"); $("studio").onclick = function () { location.href = "/studio" + location.hash; }; put("look", "grid"); $("art").appendChild(icon("song"));
    if (!tg || !tg.initData) { $("look").hidden = $("again").hidden = $("studio").hidden = true; return say("Open this in Telegram: send /vault to your bot, then tap Open my vault."); }
    try { grid = localStorage.getItem("vault-look") === "grid"; } catch (x) {}
    tg.ready(); tg.expand(); if (tg.isVersionAtLeast && tg.isVersionAtLeast("6.1")) { tg.setHeaderColor("#0b0b0b"); tg.setBackgroundColor("#0b0b0b"); tg.BackButton.onClick(up); }
    if (window.IntersectionObserver) sight = new IntersectionObserver(function (E) { E.forEach(function (e) { var b = e.target, v = b.querySelector("video"); if (e.isIntersecting && !v) { v = document.createElement("video"); v.muted = true; v.playsInline = true; v.preload = "metadata"; v.tabIndex = -1; v.src = b.film + "#t=1"; b.appendChild(v); } else if (!e.isIntersecting && v) { v.removeAttribute("src"); v.load(); v.remove(); } }); }, { rootMargin: "80px" });
    video.onerror = function () { if (video.getAttribute("src")) $("facts").textContent = "This one did not play. Close it and tap Refresh for a fresh link."; };
    $("up").onclick = up; $("close").onclick = stop; $("again").onclick = load; $("word").oninput = draw; $("sort").onchange = draw; $("more").onclick = function () { $("more").hidden = true; page(turn, next, AT_ONCE).catch(wrong); };
    $("look").onclick = function () { grid = !grid; try { localStorage.setItem("vault-look", grid ? "grid" : "list"); } catch (x) {} put("look", grid ? "rows" : "grid"); $("look").setAttribute("aria-label", grid ? "Show as a list" : "Show as pictures"); if (rows.length) draw(); };
    document.onkeydown = function (e) { if (e.key === "Escape") up(); }; load();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", begin); else begin();
})();
</script>
</body>
</html>`;
