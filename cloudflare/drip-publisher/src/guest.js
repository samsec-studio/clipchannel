// The app on somebody else's phone (user, 2027-01-02): the phone is lost or dead, so the owner opens the bot from another Telegram account and types a password only they know.
// The password is typed on /login, never in the chat, so nothing of it stays on that phone. Kept is only a keyed hash (state/guests.json); it opens the app for that one Telegram account for an hour. Only the owner's own account can set it.
// Wrong tries are counted BEFORE an answer goes out, in a file that cannot be written twice at once: 5 an hour for one account, 40 for all together.
import { mac, memory, same } from "./lib.js";
const FILE = "state/guests.json", HOUR = 3600e3, MINE = 5, ALL = 40, LEAST = 8, EASY = /^(?:0?123456789?0?|password\d*|qwerty\w*|abcd\w*)$/i;
const SAFE = { "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store" };
const clean = (s) => typeof s === "string" && s.length <= 200 ? s.normalize("NFC").trim() : "", seal = (env, salt, word) => mac(env.TELEGRAM_BOT_TOKEN, `guest password|${salt}|${word}`);
const idOf = (raw) => { try { return String(JSON.parse(new URLSearchParams(raw).get("user")).id); } catch { return ""; } };      // only asked after visitor() has proved the signature
/** What was typed wrongly within the last hour, and who is inside right now. */
function fresh(state, now) {
  state.tries = Object.fromEntries(Object.entries(state.tries || {}).map(([k, L]) => [k, L.filter((t) => now - t < HOUR)]).filter(([, L]) => L.length));
  state.guests = Object.fromEntries(Object.entries(state.guests || {}).filter(([, until]) => until > now)); return state;
}
/** Until when this account may use the app, or 0. Shut when the vault does not answer. */
export async function until(env, raw, now) { try { const o = await env.VAULT.get(FILE), t = o ? (await o.json()).guests?.[idOf(raw)] : 0; return t > now ? t : 0; } catch { return 0; } }
export async function ready(env) { try { const o = await env.VAULT.get(FILE); return Boolean(o && (await o.json()).hash); } catch { return false; } }

async function change(env, now, how) {
  for (let i = 0; i < 6; i++) { const { state, save } = await memory(env, FILE), out = await how(fresh(state, now)); if (out.skip || await save()) return out; }
  throw new Error("busy");
}
const open = (env, id, word, now) => change(env, now, async (s) => {
  const L = s.tries[id] || [], all = Object.values(s.tries).reduce((n, q) => n + q.length, 0); if (L.length >= MINE || all >= ALL) return { skip: true, said: "locked" };
  if (s.hash && word && same(s.hash, await seal(env, s.salt, word))) { s.guests[id] = now + HOUR; delete s.tries[id]; return { said: "open", until: s.guests[id], ring: "🔓 Your app was opened on another Telegram account with your password, for one hour. Not you? Open Studio, tap Use another phone, then Lock all other phones, and set a new password." }; }
  s.tries[id] = [...L, now]; const left = MINE - s.tries[id].length, loud = (!left || all + 1 >= ALL) && !(now - s.rang < HOUR); if (loud) s.rang = now;
  return { said: left ? "wrong" : "locked", left, ring: loud ? "⚠️ Somebody typed a wrong password for your app too many times. It is shut for them for an hour. If that was not you, nothing was opened." : "" };
});

/** /login (the page), /login/api (what it asks). visitor: who signed the request (index.js). ring: one message to the owner's chat. */
export async function login(request, env, { visitor, ring }, now) {
  const path = new URL(request.url).pathname, say = (status, body) => new Response(JSON.stringify(body), { status, headers: { ...SAFE, "Content-Type": "application/json; charset=utf-8" } });
  if (path === "/login" && request.method === "GET") {
    const nonce = crypto.randomUUID().replaceAll("-", "");
    return new Response(LOGIN_PAGE.replaceAll("__NONCE__", nonce), { headers: { ...SAFE, "Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": `default-src 'none'; script-src 'nonce-${nonce}'; style-src 'nonce-${nonce}'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors https://web.telegram.org https://*.telegram.org` } });
  }
  if (path !== "/login/api" || !["GET", "POST"].includes(request.method)) return say(404, { error: "not there" });
  const raw = (request.headers.get("Authorization") || "").match(/^tma (.+)$/)?.[1], who = await visitor(env, raw, now), id = who && idOf(raw); if (!who || !id) return say(401, { error: "open it from the bot" });
  try {
    if (request.method === "GET") { if (who !== "owner") { const t = await until(env, raw, now); return say(200, t ? { who: "guest", until: t } : { who: "stranger" }); } const o = await env.VAULT.get(FILE), s = fresh(o ? await o.json() : {}, now); return say(200, { who, set: Boolean(s.hash), phones: Object.keys(s.guests).length }); }
    let q; try { q = await request.json(); } catch { q = null; } const word = clean(q?.password);
    if (who === "owner") {
      if (q?.do === "lock") { await change(env, now, (s) => { s.guests = {}; return {}; }); return say(200, { said: "locked all" }); }
      if (q?.do !== "set") return say(400, { error: "not understood" });
      if ([...word].length < LEAST) return say(200, { said: "short" }); if (EASY.test(word) || new Set(word).size < 4) return say(200, { said: "easy" });
      await change(env, now, async (s) => { s.salt = crypto.randomUUID(); s.hash = await seal(env, s.salt, word); s.guests = {}; s.tries = {}; return {}; }); return say(200, { said: "set" });      // a new password also shuts every other phone
    }
    if (q?.do === "lock") { await change(env, now, (s) => { delete s.guests[id]; return {}; }); return say(200, { said: "locked" }); }
    if (q?.do !== "open") return say(400, { error: "not understood" });
    const { said, left, until: t, ring: text } = await open(env, id, word, now); console.log(`login on another phone: ${said}`); if (text) await ring(text); return say(200, { said, left, until: t });
  } catch (x) { console.log(`login failed (${x.name})`); return say(503, { error: "the vault did not answer" }); }
}

export const LOGIN_PAGE = String.raw`<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex">
<title>ClipChannel</title>
<script nonce="__NONCE__" src="https://telegram.org/js/telegram-web-app.js"></script>
<style nonce="__NONCE__">
:root { color-scheme: dark; --page: #0b0b0b; --card: #191919; --raised: #262626; --ink: #efefef; --soft: #9c9c9c; }
* { box-sizing: border-box; margin: 0; } [hidden] { display: none !important; }
body { background: var(--page); color: var(--ink); font: 16px/1.4 system-ui, -apple-system, "Segoe UI", sans-serif; max-width: 420px; margin: 0 auto; padding: calc(64px + var(--tg-safe-area-inset-top, 0px) + var(--tg-content-safe-area-inset-top, 0px)) 20px 32px; }
h1 { font-size: 26px; line-height: 1.2; letter-spacing: -.01em; margin-bottom: 8px; } p { color: var(--soft); } form { margin-top: 22px; display: grid; gap: 10px; }
button, input { font: inherit; color: inherit; } .field { display: flex; background: var(--card); border-radius: 12px; } .field input { flex: 1; min-width: 0; height: 52px; border: 0; background: none; padding: 0 16px; border-radius: 12px; } .field button { padding: 0 16px; min-width: 68px; background: none; border: 0; color: var(--soft); font-size: 14px; }
.main, .plain { min-height: 52px; width: 100%; border: 0; border-radius: 12px; font-weight: 600; cursor: pointer; } .main { background: var(--ink); color: var(--page); } .plain { background: var(--raised); margin-top: 10px; } button:disabled { opacity: .45; } :focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
#say { min-height: 24px; margin-top: 14px; color: var(--ink); }
</style>
</head>
<body>
<h1 id="title">One moment</h1><p id="text"></p>
<form id="form" hidden><div class="field"><input id="word" type="password" aria-label="Password" placeholder="Password" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" maxlength="100"><button id="eye" type="button">Show</button></div><button class="main" id="ok" type="submit"></button></form>
<p id="say" role="status"></p>
<button class="main" id="go" type="button" hidden>Open Studio</button><button class="plain" id="lock" type="button" hidden></button>
<script nonce="__NONCE__">
(function () {
  "use strict";
  var tg = window.Telegram && window.Telegram.WebApp, me = {}; function $(id) { return document.getElementById(id); }
  function ask(body) { return fetch("/login/api", { method: body ? "POST" : "GET", headers: { Authorization: "tma " + tg.initData, "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined, cache: "no-store" }).then(function (r) { if (!r.ok) throw r.status; return r.json(); }); }
  function head(t, p) { $("title").textContent = t; $("text").textContent = p; } function say(t) { $("say").textContent = t || ""; }
  function busy(on) { ["ok", "lock", "go"].forEach(function (k) { $(k).disabled = on; }); } function bad(why) { busy(false); say(why === 401 ? "This session has ended. Close this window and open it again from the bot." : "No answer came back. Try again."); }
  function home() { location.replace("/studio" + location.hash); }
  function show(d) {
    me = d; busy(false); $("form").hidden = d.who === "guest"; $("go").hidden = d.who === "stranger"; $("go").className = d.who === "owner" ? "plain" : "main"; $("lock").hidden = d.who === "stranger" || d.who === "owner" && !d.phones;
    if (d.who === "stranger") { head("Enter your password", "This bot is private."); $("ok").textContent = "Open"; $("word").focus(); }
    else if (d.who === "guest") { head("This phone is open", "Until " + new Date(d.until).toLocaleTimeString("en", { hour: "2-digit", minute: "2-digit", hour12: false }) + ". Lock it when you are done."); $("lock").textContent = "Lock this phone"; }
    else { head("Use another phone", d.set ? "Your password is set. If your phone is lost or dead, open this bot on any Telegram account, press Start and type it. You can change it here." : "Set a password. If your phone is lost or dead, open this bot on any Telegram account, press Start and type it."); $("word").placeholder = d.set ? "New password" : "Password, 8 letters or more"; $("ok").textContent = d.set ? "Change password" : "Set password"; $("lock").textContent = d.phones === 1 ? "Lock the other phone" : "Lock all other phones"; }
  }
  function load() { return ask().then(show, function (why) { head("This did not open", ""); bad(why); }); }
  $("eye").onclick = function () { var on = $("word").type === "password"; $("word").type = on ? "text" : "password"; $("eye").textContent = on ? "Hide" : "Show"; };
  $("form").onsubmit = function (e) {
    e.preventDefault(); var word = $("word").value; if (!word) return; busy(true); say("One moment");
    ask({ do: me.who === "owner" ? "set" : "open", password: word }).then(function (r) {
      busy(false); if (r.said === "open") { $("word").value = ""; return home(); } if (r.said === "set") { $("word").value = ""; return load().then(function () { say("Saved. Keep it in your head, not on your phone."); }); }
      if (r.said !== "short" && r.said !== "easy") $("word").value = "";
      say(r.said === "short" ? "Use 8 letters or more." : r.said === "easy" ? "That one is too easy to guess." : r.said === "locked" ? "Too many wrong tries. Try again in an hour." : "Wrong password. " + r.left + (r.left === 1 ? " try" : " tries") + " left.");
    }, bad);
  };
  $("go").onclick = home; $("lock").onclick = function () { busy(true); ask({ do: "lock" }).then(function () { return load(); }).then(function () { say("Locked."); }, bad); };
  if (!tg || !tg.initData) return head("Open this in Telegram", "Start the bot, then tap its button.");
  tg.ready(); tg.expand(); if (tg.isVersionAtLeast && tg.isVersionAtLeast("6.1")) { tg.setHeaderColor("#0b0b0b"); tg.setBackgroundColor("#0b0b0b"); } load();
})();
</script>
</body>
</html>`;
