// The Mini App page "Add" (user, 2027-01-02): a streamer, a platform, then the link; or a scene pack, its brand, where it lies, then the link. It is /drop with buttons: the same read() decides what is supported, and the same place in the vault keeps the link (drop.js).
import { MOST, fits, keep, many, read, started } from "./drop.js";
import { NAV, NAV_CSS, NAV_JS } from "./shell.js";
import LIST from "../../../config/streamers.json" with { type: "json" };
const NAMES = LIST.streamers.map((q) => q.name), PLATFORMS = { youtube: "YouTube", twitch: "Twitch", reddit: "Reddit" }, PACKS = { drive: "Google Drive", mega: "Mega", mediafire: "MediaFire", dropbox: "Dropbox", pixeldrain: "Pixeldrain" }, ALL = { ...PLATFORMS, ...PACKS }, BRANDS = ["lumacue", "nearr", "doomroast"];
const HOSTS = [[/(^|\.)(youtube\.com|youtu\.be)$/, "youtube"], [/(^|\.)twitch\.tv$/, "twitch"], [/(^|\.)(reddit\.com|redd\.it)$/, "reddit"], [/(^|\.)google\.com$/, "drive"], [/(^|\.)mega(\.co)?\.nz$/, "mega"], [/(^|\.)mediafire\.com$/, "mediafire"], [/(^|\.)dropbox\.com$/, "dropbox"], [/(^|\.)pixeldrain\.com$/, "pixeldrain"]];
const OTHERS = [[/(^|\.)kick\.com$/, "Kick"], [/(^|\.)tiktok\.com$/, "TikTok"], [/(^|\.)instagram\.com$/, "Instagram"], [/(^|\.)(x|twitter)\.com$/, "X"], [/(^|\.)(facebook\.com|fb\.watch)$/, "Facebook"], [/(^|\.)rumble\.com$/, "Rumble"], [/(^|\.)gofile\.io$/, "Gofile"], [/tera(box|share)/, "TeraBox"], [/(^|\.)(wetransfer\.com|we\.tl)$/, "WeTransfer"], [/(^|\.)(1drv\.ms|onedrive\.live\.com)$/, "OneDrive"], [/(^|\.)icloud\.com$/, "iCloud"]];
const SAFE = { "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store" };

/** The link as drop.js reads it, or { no } with what is wrong with it. */
export function check(platform, text) {
  const url = String(text || "").trim(); if (!url) return { no: "Paste a link first." }; if (/\s/.test(url)) return { no: "Paste one link only, without other words." };
  const q = read(url.slice(0, 2000)), want = ALL[platform], ours = PACKS[platform] ? "Google Drive, Mega, MediaFire, Dropbox or Pixeldrain" : "YouTube, Twitch or Reddit";
  let host = ""; try { host = new URL(/^https?:\/\//i.test(url) ? url : `https://${url}`).hostname.toLowerCase(); } catch { /* no address at all */ }
  if (!q) { const name = OTHERS.find(([r]) => r.test(host))?.[1]; return { no: name ? `${name} is not supported. Use a ${ours} link.` : `This is not a ${want} link.` }; }
  const is = HOSTS.find(([r]) => r.test(host))?.[1]; if (is !== platform) return { no: `This is a ${ALL[is]} link, but you picked ${want}.${Boolean(PACKS[is]) === Boolean(PACKS[platform]) ? "" : PACKS[is] ? " Go back and choose Scene pack." : " Go back and choose Streamer video."}` };
  return q;
}
/** YouTube says for free whether a video is there and what it is called. null: no answer, which stops nothing. */
async function look(q) {
  if (q.service !== "youtube") return null;
  try { const r = await fetch(`https://www.youtube.com/oembed?format=json&url=${encodeURIComponent(q.url)}`, { headers: { "User-Agent": "clip-engine" }, signal: AbortSignal.timeout(5000) }); if ([400, 401, 403, 404].includes(r.status)) return { gone: true }; return r.ok ? { title: String((await r.json()).title || "").slice(0, 140) } : null; } catch { return null; }
}

/** /add (the page), /add/api (GET: what waits; POST { who, platform, url, now }). enter: who asks (index.js). */
export async function add(request, env, enter, now) {
  const path = new URL(request.url).pathname, say = (status, body) => new Response(JSON.stringify(body), { status, headers: { ...SAFE, "Content-Type": "application/json; charset=utf-8" } });
  if (path === "/add" && request.method === "GET") {
    const nonce = crypto.randomUUID().replaceAll("-", "");
    return new Response(ADD_PAGE.replaceAll("__NONCE__", nonce), { headers: { ...SAFE, "Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": `default-src 'none'; script-src 'nonce-${nonce}'; style-src 'nonce-${nonce}'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors https://web.telegram.org https://*.telegram.org` } });
  }
  if (path !== "/add/api" || !["GET", "POST"].includes(request.method)) return say(404, { error: "not there" });
  const who = await enter(env, (request.headers.get("Authorization") || "").match(/^tma (.+)$/)?.[1], now); if (who !== "owner") return who ? say(403, { error: "not yours" }) : say(401, { error: "open it from the bot" });
  try {
    if (request.method === "GET") { const [wait, done] = await Promise.all([env.VAULT.list({ prefix: "queue/drops/", limit: 1000 }), env.VAULT.get("state/drops_done.json")]), last = done ? (await done.json()).slice(-5).reverse() : []; return say(200, { waiting: wait.objects.length, last: last.map((q) => ({ who: q.who || "", service: PLATFORMS[q.service] || "Scene pack", said: q.said, at: q.at })) }); }
    let b; try { b = await request.json(); } catch { b = null; }
    const pack = Boolean(b && Object.hasOwn(PACKS, b.platform)); if (!b || !pack && !Object.hasOwn(PLATFORMS, b.platform) || !pack && b.who && !NAMES.includes(b.who) || pack && !BRANDS.includes(b.brand)) return say(400, { error: "not understood" });
    const words = String(b.url || "").split(/\s+/).filter(Boolean);
    if (!pack && words.length > 1) {                                       // several videos at once
      if (words.length > MOST) return say(200, { no: `At most ${MOST} links at a time. These are ${words.length}.` });
      const L = words.map((w) => check(b.platform, w)), wrong = L.findIndex((q) => q.no); if (wrong >= 0) return say(200, { no: `Link ${wrong + 1}: ${L[wrong].no}` });
      const gone = (await Promise.all(L.map(look))).findIndex((s) => s?.gone); if (gone >= 0) return say(200, { no: `Link ${gone + 1}: YouTube does not show this video. It is private, deleted or the link is wrong.` });
      const r = await many(env, [...new Map(L.map((q) => [q.url, q])).values()], now, { now: b.now === true, trend: b.trend === true, label: ALL[b.platform], ...(b.who ? { who: b.who } : {}) }); return say(200, { ok: true, count: r.kept, now: Boolean(r.run?.ok), why: r.run && !r.run.ok ? r.run.why : "" });
    }
    const q = check(b.platform, b.url); if (q.no) return say(200, { no: q.no }); const seen = await look(q); if (seen?.gone) return say(200, { no: "YouTube does not show this video. It is private, deleted or the link is wrong." });
    const ends = pack ? String(b.ends || "").split(/\s+/).filter(Boolean).map((w) => read(w.slice(0, 2000)) || { no: "it is not from Google Drive, Mega, MediaFire, Dropbox or Pixeldrain." }) : [];
    if (ends.length) {                                                     // the film, then up to two files for its ending
      if (b.brand === "doomroast") return say(200, { no: "An ending from other films works for Lumacue and NEARR only." });
      const n = ends.findIndex((e) => e.service !== "pack"); if (n >= 0) return say(200, { no: `Ending file ${n + 1}: ${ends[n].no || "only a film file works here."}` }); const wrong = fits([q.url, ...ends.map((e) => e.url)]); if (wrong) return say(200, { no: wrong });
    }
    const { there } = await keep(env, { ...q, ...(ends.length ? { ends: ends.map((e) => e.url) } : {}), brand: pack ? b.brand : "doomroast", channel: `channel_${pack ? b.brand : "doomroast"}`, label: ALL[b.platform], now: b.now === true, trend: !pack && b.trend === true, ...(b.who && !pack ? { who: b.who } : {}) }, now), run = b.now === true ? await started(env, b.platform === "youtube") : null;
    return say(200, { ok: true, there, title: seen?.title || "", now: run ? run.ok : false, why: run && !run.ok ? run.why : "" });
  } catch (x) { console.log(`a link from the app was not kept (${x.name})`); return say(503, { error: "the vault did not answer" }); }
}

export const ADD_PAGE = String.raw`<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex">
<title>ClipChannel Add</title>
<script nonce="__NONCE__" src="https://telegram.org/js/telegram-web-app.js"></script>
<style nonce="__NONCE__">
:root { color-scheme: dark; --page: #0b0b0b; --card: #191919; --raised: #262626; --ink: #efefef; --soft: #9c9c9c; --line: #2a2a2a; --top: calc(var(--tg-safe-area-inset-top, 0px) + var(--tg-content-safe-area-inset-top, 0px)); --low: var(--tg-safe-area-inset-bottom, env(safe-area-inset-bottom, 0px)); }
* { box-sizing: border-box; margin: 0; } [hidden] { display: none !important; }
body { background: var(--page); color: var(--ink); font: 15px/1.35 system-ui, -apple-system, "Segoe UI", sans-serif; max-width: 760px; margin: 0 auto; }
button, input { font: inherit; color: inherit; } button { background: none; border: 0; cursor: pointer; } :focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; } button:disabled { opacity: .45; }
svg { display: block; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; } .soft { color: var(--soft); font-size: 13px; }
header { position: sticky; top: 0; z-index: 2; background: var(--page); padding: calc(8px + var(--top)) 12px 8px; border-bottom: 1px solid var(--line); } .bar { display: flex; align-items: center; gap: 4px; min-height: 44px; } .bar h1 { font-size: 18px; font-weight: 650; } #up { width: 44px; height: 44px; display: grid; place-content: center; } #up svg { width: 22px; height: 22px; }
main { padding: 16px 12px 0; } h2 { font-size: 22px; line-height: 1.2; letter-spacing: -.01em; margin: 2px 4px 4px; } #hint { padding: 0 4px 14px; }
input { width: 100%; height: 50px; border: 0; border-radius: 12px; background: var(--card); padding: 0 14px; font-size: 16px; } #search { margin-bottom: 8px; }
textarea { display: block; width: 100%; min-height: 76px; max-height: 260px; resize: none; border: 0; border-radius: 12px; background: var(--card); color: inherit; padding: 14px; font: inherit; font-size: 16px; overflow-wrap: anywhere; } #tail { padding-top: 20px; } #tail h3 { font-size: 16px; font-weight: 600; padding: 0 4px; } #tail p { padding: 2px 4px 10px; } #hot { display: flex; align-items: center; gap: 12px; min-height: 48px; padding: 4px; } #hot input { width: 22px; height: 22px; accent-color: var(--ink); }
ul { list-style: none; padding: 0; } li > button { display: grid; grid-template-columns: 44px minmax(0, 1fr) 20px; align-items: center; gap: 12px; width: 100%; min-height: 60px; text-align: left; padding: 8px 4px; border-radius: 12px; } li > button:active { background: var(--card); } li svg { width: 18px; height: 18px; color: #5c5c5c; }
.pic { width: 44px; height: 44px; display: grid; place-content: center; border-radius: 50%; background: var(--card); color: var(--soft); font-weight: 600; } .name { font-weight: 550; }
#say { padding: 12px 4px; min-height: 44px; overflow-wrap: anywhere; } .main, .plain { width: 100%; min-height: 50px; border-radius: 12px; font-weight: 600; } .main { background: var(--ink); color: var(--page); } .plain { background: var(--raised); margin-top: 10px; }
#last { border-top: 1px solid var(--line); margin-top: 18px; padding: 14px 4px 0; } #last h3 { font-size: 15px; font-weight: 600; } #last p { padding: 8px 0 0; }
${NAV_CSS}
</style>
</head>
<body>
<header><div class="bar"><button id="up" type="button" aria-label="Back" hidden><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg></button><h1>Add a link</h1></div></header>
<main>
  <h2 id="ask">Who is in it?</h2><p class="soft" id="hint"></p>
  <input id="search" type="search" placeholder="Search a streamer" aria-label="Search a streamer" autocomplete="off">
  <ul id="list"></ul>
  <form id="form" hidden><textarea id="url" rows="2" inputmode="url" aria-label="Link" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" maxlength="4000"></textarea><div id="tail" hidden><h3>Files for the ending</h3><p class="soft">Optional. Up to two more film files, one below the other. They give extra hard cuts at the end.</p><textarea id="ends" rows="3" inputmode="url" aria-label="Files for the ending" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" maxlength="4000"></textarea></div><label id="hot" hidden><input id="trend" type="checkbox"><span>It is a trend: edit and post it first</span></label><p id="say" role="status"></p><button class="main" id="keep" type="submit">Add</button><button class="plain" id="now" type="button">Add and start now</button></form>
  <button class="main" id="more" type="button" hidden>Add another</button>
  <section id="last" hidden><h3>Your last links</h3><div id="news"></div></section>
</main>
${NAV}
<script nonce="__NONCE__">
(function () {
  "use strict";
  var tg = window.Telegram && window.Telegram.WebApp, NAMES = ${JSON.stringify(NAMES)}, P = { youtube: ["YouTube", "One video or stream", "https://youtu.be/..."], twitch: ["Twitch", "A clip, not a whole stream", "https://clips.twitch.tv/..."], reddit: ["Reddit", "A post with a video in it", "https://www.reddit.com/r/.../comments/..."] },
    K = { drive: ["Google Drive", "A file or folder that anyone with the link can open", "https://drive.google.com/..."], mega: ["Mega", "A file or folder, the whole link with everything behind the #", "https://mega.nz/folder/...#..."], mediafire: ["MediaFire", "A file or folder", "https://www.mediafire.com/folder/..."], dropbox: ["Dropbox", "One video file, no folder", "https://www.dropbox.com/scl/fi/..."], pixeldrain: ["Pixeldrain", "A file or list", "https://pixeldrain.com/u/..."] },
    B = { lumacue: ["Lumacue", "Films, anime and sport"], nearr: ["NEARR", "K-drama and couples"], doomroast: ["Doomroast", "Action and funny scenes"] }, step = -1, pack = false, who = "", brand = "", platform = "", info = null;
  ${NAV_JS}
  function $(id) { return document.getElementById(id); } function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; for (var i = 3; i < arguments.length; i++) if (arguments[i]) e.appendChild(arguments[i]); return e; }
  function api(body) { return fetch("/add/api", { method: body ? "POST" : "GET", headers: { Authorization: "tma " + tg.initData, "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined, cache: "no-store" }).then(function (r) { if (!r.ok) throw r.status; return r.json(); }); }
  function row(mark, name, note, act) { var s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), p = document.createElementNS("http://www.w3.org/2000/svg", "path"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); p.setAttribute("d", "M9 5l7 7-7 7"); s.appendChild(p); var b = el("button", "", null, el("div", "pic", mark), el("div", "", null, el("div", "name", name), note ? el("div", "soft", note) : null), s); b.type = "button"; b.onclick = act; return el("li", "", null, b); }
  function fill(L) { $("list").replaceChildren.apply($("list"), L); }
  function links() { return pack ? K : P; } function names() { var w = $("search").value.trim().toLowerCase(), L = NAMES.filter(function (n) { return n.toLowerCase().indexOf(w) >= 0; }).map(function (n) { return row(n.charAt(0).toUpperCase(), n, "", function () { who = n; go(1); }); }); L.push(row("?", "Somebody else", "The name is taken from the video", function () { who = ""; go(1); })); fill(L); }
  function news() { var on = step === -1 && info && (info.waiting || info.last.length); $("last").hidden = !on; if (!on) return; $("news").replaceChildren.apply($("news"), (info.waiting ? [el("p", "", info.waiting + (info.waiting === 1 ? " link waits" : " links wait") + " for the next harvest")] : []).concat(info.last.map(function (q) { return el("p", "soft", [q.who, q.service].filter(Boolean).join(", ") + ": " + q.said); }))); }
  function go(n) {
    step = n; var mid = n >= 0 && n < 3; $("up").hidden = !mid; if (tg.BackButton && tg.isVersionAtLeast && tg.isVersionAtLeast("6.1")) { if (mid) tg.BackButton.show(); else tg.BackButton.hide(); }
    $("search").hidden = n !== 0 || pack; $("list").hidden = n > 1; $("form").hidden = n !== 2; $("more").hidden = n !== 3; var said = pack ? n > 0 ? B[brand][0] : "" : who || "Somebody else";
    if (n === -1) { $("ask").textContent = "What are you adding?"; $("hint").textContent = ""; fill([row("V", "Streamer video", "YouTube, Twitch or Reddit", function () { pack = false; go(0); }), row("S", "Scene pack", "Google Drive, Mega, MediaFire and more", function () { pack = true; go(0); })]); }
    if (n === 0 && pack) { $("ask").textContent = "For which page?"; $("hint").textContent = "Raw scenes without a logo work best."; fill(Object.keys(B).map(function (k) { return row(B[k][0].charAt(0), B[k][0], B[k][1], function () { brand = k; go(1); }); })); }
    if (n === 0 && !pack) { $("ask").textContent = "Who is in it?"; $("hint").textContent = "Pick the streamer first."; $("search").value = ""; names(); }
    if (n === 1) { $("ask").textContent = pack ? "Where is the pack?" : "Where is the video?"; $("hint").textContent = said; var L = links(); fill(Object.keys(L).map(function (k) { return row(L[k][0].charAt(0), L[k][0], L[k][1], function () { platform = k; go(2); }); })); }
    if (n === 2) { $("ask").textContent = pack ? "Paste the link" : "Paste the links"; $("hint").textContent = said + (pack ? ", " : " on ") + links()[platform][0] + ". " + (pack ? links()[platform][1] + "." + (brand === "doomroast" ? "" : " For one exact file, copy the link of that file.") : "Up to 10 at once, one below the other."); $("url").value = ""; $("url").rows = pack ? 2 : 5; $("tail").hidden = !pack || brand === "doomroast"; $("ends").value = ""; $("hot").hidden = pack || platform === "reddit"; $("trend").checked = false; $("url").placeholder = links()[platform][2]; $("say").textContent = ""; busy(false); $("url").focus(); }
    news(); window.scrollTo(0, 0);
  }
  function busy(on) { $("keep").disabled = $("now").disabled = on; }
  function send(now) {
    busy(true); $("say").textContent = "Checking the link";
    api({ who: pack ? "" : who, brand: pack ? brand : "", platform: platform, url: $("url").value, ends: $("tail").hidden ? "" : $("ends").value, now: now, trend: $("trend").checked && !$("hot").hidden }).then(function (r) {
      if (r.no) { busy(false); $("say").textContent = r.no; return; }
      go(3); $("ask").textContent = r.now ? r.count ? "Started with " + r.count + " links" : "Started" : r.there ? "This link waits already" : r.count ? r.count + " links added" : "Added"; $("hint").textContent = (r.title ? r.title + ". " : "") + (r.now ? (pack ? "I am reading the pack now. " : "I am looking for the best moments now. ") + "Your bot sends you a message when it is done." : (r.why ? r.why + " " : "") + "It is taken first at the next harvest, 04:00 or 17:00."); load();
    }).catch(function (why) { if (why === 403) return location.replace("/login" + location.hash); busy(false); $("say").textContent = why === 401 ? "This session has ended. Close this window and open it again from your bot." : "No clear answer came back. Try again: a link is never added twice."; });
  }
  function load() { return api().then(function (d) { info = d; news(); }, function (why) { if (why === 403) location.replace("/login" + location.hash); else if (why === 401) { $("ask").textContent = "This session has ended"; $("hint").textContent = "Close this window and open it again from your bot."; $("list").hidden = $("search").hidden = true; } }); }
  function up() { if (step >= 0 && step < 3) go(step - 1); }
  document.querySelectorAll("#nav button").forEach(function (b) { b.onclick = function () { if (b.dataset.id === "add") go(-1); else to(b.dataset.to); }; }); mark("add");
  if (!tg || !tg.initData) { $("ask").textContent = "Open this in Telegram"; $("hint").textContent = "Send /studio to your bot, then tap Open Studio."; $("search").hidden = $("nav").hidden = true; return; }
  $("search").oninput = names; $("up").onclick = up; $("more").onclick = function () { go(-1); }; $("form").onsubmit = function (e) { e.preventDefault(); send(false); }; $("now").onclick = function () { send(true); };
  tg.ready(); tg.expand(); if (tg.isVersionAtLeast && tg.isVersionAtLeast("6.1")) { tg.setHeaderColor("#0b0b0b"); tg.setBackgroundColor("#0b0b0b"); tg.BackButton.onClick(up); } go(-1); load();
})();
</script>
</body>
</html>`;
