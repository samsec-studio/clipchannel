// Helpers (user, 2027-01-02): somebody the owner trusts does everything the owner does in the bot and the app (approve, reject, send links, /drop, vault) and gets the same messages.
// Only the owner's own account adds or removes one, on /helpers. The owner's password and this list are never a helper's to change.
// A bot cannot write to a @username: the person presses Start once, and the name is then bound to their number (names can change hands, numbers cannot).
import { memory } from "./lib.js";
const FILE = "state/helpers.json", MOST = 5, SAFE = { "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store" };
export async function helpers(env) { try { const o = await env.VAULT.get(FILE); return o ? (await o.json()).list || [] : []; } catch { return []; } }      // nobody when the vault does not answer
export async function isHelper(env, id) { return Boolean(id) && (await helpers(env)).some((h) => h.id === String(id)); }
/** The owner first, then every helper who has a number. */
export async function team(env) { return [String(env.TELEGRAM_CHAT_ID), ...(await helpers(env)).map((h) => h.id).filter(Boolean)]; }
async function change(env, how) {
  for (let i = 0; i < 6; i++) { const { state, save } = await memory(env, FILE); state.list ||= []; const out = how(state); if (out.skip || await save()) return out; }
  throw new Error("busy");
}
/** from: who wrote to the bot. True when the owner had added that @name and it is now theirs. */
export async function claim(env, from) {
  const name = String(from?.username || "").toLowerCase(), id = String(from?.id || ""); if (!name || !id || !(await helpers(env)).some((h) => !h.id && h.user === name)) return false;
  return (await change(env, (s) => { const h = s.list.find((q) => !q.id && q.user === name); if (!h) return { skip: true }; h.id = id; return { bound: true }; })).bound === true;
}
/** "@name", "name", a t.me link or a number: { id } or { user }, or null. */
export function who(text) {
  const t = String(text || "").trim().replace(/^(?:https?:\/\/)?t\.me\//i, "").replace(/^@/, "");
  return /^\d{5,15}$/.test(t) ? { id: t } : /^[a-z]\w{3,31}$/i.test(t) ? { user: t.toLowerCase() } : null;
}
export const WELCOME = "✅ You have access now. Previews come here with Approve and Reject. Paste links here. /studio and /vault open the app.";

/** /helpers (the page), /helpers/api: GET the list, POST { do: "add", who } or { do: "remove", key }. tell(chat, text): one message, true when it arrived. */
export async function manage(request, env, { visitor, tell }, now) {
  const path = new URL(request.url).pathname, say = (status, body) => new Response(JSON.stringify(body), { status, headers: { ...SAFE, "Content-Type": "application/json; charset=utf-8" } });
  if (path === "/helpers" && request.method === "GET") {
    const nonce = crypto.randomUUID().replaceAll("-", "");
    return new Response(HELPERS_PAGE.replaceAll("__NONCE__", nonce), { headers: { ...SAFE, "Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": `default-src 'none'; script-src 'nonce-${nonce}' https://telegram.org; style-src 'nonce-${nonce}'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors https://web.telegram.org https://*.telegram.org` } });
  }
  if (path !== "/helpers/api" || !["GET", "POST"].includes(request.method)) return say(404, { error: "not there" });
  const asked = await visitor(env, (request.headers.get("Authorization") || "").match(/^tma (.+)$/)?.[1], now); if (asked !== "owner") return asked ? say(403, { error: "not yours" }) : say(401, { error: "open it from the bot" });
  const shown = async (said) => say(200, { said, list: (await helpers(env)).map((h) => ({ key: h.id || h.user, name: h.user ? `@${h.user}` : h.id, joined: Boolean(h.id) })) });
  try {
    if (request.method === "GET") return await shown("");
    let q; try { q = await request.json(); } catch { q = null; }
    if (q?.do === "remove") { await change(env, (s) => { s.list = s.list.filter((h) => (h.id || h.user) !== String(q.key)); return {}; }); return await shown("Removed"); }
    const w = q?.do === "add" ? who(q.who) : null; if (!w) return await shown("Type a @username or an ID number");
    if (w.id === String(env.TELEGRAM_CHAT_ID)) return await shown("That is you");
    const out = await change(env, (s) => { if (s.list.some((h) => w.id ? h.id === w.id : h.user === w.user)) return { skip: true, said: "Added already" }; if (s.list.length >= MOST) return { skip: true, said: `${MOST} at most` }; s.list.push({ ...w, added: new Date(now).toISOString() }); return {}; });
    if (out.said) return await shown(out.said);
    console.log("a helper was added");
    return await shown(w.id && await tell(w.id, WELCOME) ? "Added. They have a message from the bot" : "Added. Ask them to open the bot and press Start");
  } catch (x) { console.log(`helpers failed (${x.name})`); return say(503, { error: "the vault did not answer" }); }
}

export const HELPERS_PAGE = String.raw`<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex">
<title>Helpers</title>
<script nonce="__NONCE__" src="https://telegram.org/js/telegram-web-app.js"></script>
<style nonce="__NONCE__">
:root { --page: var(--tg-theme-bg-color, #fff); --ink: var(--tg-theme-text-color, #111); --soft: var(--tg-theme-hint-color, #777); --fill: var(--tg-theme-secondary-bg-color, #f1f1f3); }
* { box-sizing: border-box; } body { margin: 0; padding: 20px 16px; background: var(--page); color: var(--ink); font: 16px/1.4 system-ui, sans-serif; } main { max-width: 480px; margin: 0 auto; }
h1 { font-size: 22px; margin: 0 0 16px; } input, button { font: inherit; border: 0; border-radius: 12px; min-height: 48px; padding: 0 14px; } input { width: 100%; background: var(--fill); color: var(--ink); }
#go { width: 100%; margin-top: 10px; font-weight: 600; background: var(--tg-theme-button-color, #111); color: var(--tg-theme-button-text-color, #fff); } #said { min-height: 22px; color: var(--soft); }
ul { list-style: none; margin: 0; padding: 0; } li { display: flex; align-items: center; gap: 10px; padding: 12px 0; } li div { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; } li small { display: block; color: var(--soft); } li button { background: var(--fill); color: var(--ink); min-height: 40px; }
</style>
</head>
<body>
<main>
<h1>Helpers</h1>
<form id="form"><input id="who" placeholder="@username or ID" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="60"><button id="go">Add</button></form>
<p id="said" role="status"></p>
<ul id="list"></ul>
</main>
<script nonce="__NONCE__">
(function () {
  var w = window.Telegram && window.Telegram.WebApp, $ = function (i) { return document.getElementById(i); };
  if (w) { w.ready(); w.expand(); if (w.BackButton) { w.BackButton.show(); w.BackButton.onClick(function () { location.href = "/studio" + location.hash; }); } }
  function call(body) {
    return fetch("/helpers/api", { method: body ? "POST" : "GET", headers: { Authorization: "tma " + (w ? w.initData : ""), "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined, cache: "no-store" })
      .then(function (r) { return r.json().then(function (d) { if (!r.ok) throw new Error(r.status === 403 ? "Only the owner can do this" : "Open it from the bot"); return d; }); })
      .then(show).catch(function (x) { $("said").textContent = x.message; });
  }
  function show(d) {
    $("said").textContent = d.said; $("list").textContent = "";
    d.list.forEach(function (h) {
      var li = document.createElement("li"), t = document.createElement("div"), s = document.createElement("small"), b = document.createElement("button");
      t.textContent = h.name; s.textContent = h.joined ? "Has access" : "Waiting for Start"; t.appendChild(s); b.type = "button"; b.textContent = "Remove";
      b.onclick = function () { if (b.textContent === "Remove") { b.textContent = "Sure?"; return; } call({ do: "remove", key: h.key }); };
      li.appendChild(t); li.appendChild(b); $("list").appendChild(li);
    });
    if (d.said.indexOf("Added") === 0) $("who").value = "";
  }
  $("form").onsubmit = function (e) { e.preventDefault(); call({ do: "add", who: $("who").value }); };
  call();
})();
</script>
</body>
</html>`;
