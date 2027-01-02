import { test } from "node:test";
import assert from "node:assert/strict";
import { createHmac } from "node:crypto";
import worker from "../src/index.js";
import { LOGIN_PAGE } from "../src/guest.js";
import { mac } from "../src/lib.js";
const BOT = "123:TESTTOKEN", OWNER = "777", FRIEND = "888", WORD = "blue goat 42", FILE = "state/guests.json";
const signed = (id) => { const q = { auth_date: String(Math.floor(Date.now() / 1000) - 5), user: JSON.stringify({ id: Number(id) }) }, t = Object.entries(q).map(([k, v]) => `${k}=${v}`).sort().join("\n"), key = createHmac("sha256", "WebAppData").update(BOT).digest(); return new URLSearchParams({ ...q, hash: createHmac("sha256", key).update(t).digest("hex") }).toString(); };
function bucket() {
  const f = new Map(), tags = new Map(); let n = 0; const wait = () => new Promise((r) => setTimeout(r, 1));
  return { f, async get(k) { await wait(); if (!f.has(k)) return null; const v = f.get(k); return { etag: tags.get(k), json: async () => JSON.parse(v) }; }, async head(k) { return f.has(k) ? {} : null; }, async list() { return { objects: [], truncated: false }; },
    async put(k, v, o = {}) { await wait(); const w = o.onlyIf; if (w?.etagMatches && w.etagMatches !== tags.get(k)) return null; if (w instanceof Headers && f.has(k)) return null; f.set(k, v); tags.set(k, `e${++n}`); return { etag: `e${n}` }; } };
}
function world() {
  const calls = []; globalThis.fetch = async (url, o) => { calls.push({ how: String(url).split("/").pop(), body: JSON.parse(o.body) }); return new Response('{"ok":true,"result":true}'); };
  const e = { TELEGRAM_BOT_TOKEN: BOT, TELEGRAM_CHAT_ID: OWNER, LINK_KEY: "k", PUBLIC_URL: "https://x.example", PREVIEW_ONLY: "false", VAULT: bucket() }; e.VAULT.f.set("analytics/dashboard.json", "{}");
  const go = async (id, body, path = "/login/api") => { const r = await worker.fetch(new Request("https://x.example" + path, { method: body ? "POST" : "GET", headers: id ? { Authorization: `tma ${signed(id)}` } : {}, body: body ? JSON.stringify(body) : undefined }), e); return { status: r.status, ...(await r.json()) }; };
  return { e, calls, go, state: () => JSON.parse(e.VAULT.f.get(FILE)), age: (ms) => { const s = JSON.parse(e.VAULT.f.get(FILE)); for (const k in s.guests) s.guests[k] -= ms; for (const k in s.tries) s.tries[k] = s.tries[k].map((t) => t - ms); e.VAULT.f.set(FILE, JSON.stringify(s)); } };
}
const PATHS = ["/studio/api/data", "/vault/api/next", "/vault/api/home"];

test("the password opens the whole app for that one account, for an hour", async () => {
  const { go, calls, state, age, e } = world(); assert.equal((await go(FRIEND, { do: "open", password: WORD })).said, "wrong"); assert.deepEqual(await go(OWNER, { do: "set", password: `${WORD} ` }), { status: 200, said: "set" }); assert.ok(!e.VAULT.f.get(FILE).includes("goat"));
  for (const p of PATHS) assert.equal((await go(FRIEND, null, p)).status, 403); assert.equal((await go(FRIEND)).who, "stranger"); assert.equal((await go(FRIEND, { do: "open", password: WORD })).said, "open"); assert.match(calls.at(-1).body.text, /opened on another/); assert.equal(calls.at(-1).body.chat_id, OWNER);
  for (const p of PATHS) { assert.equal((await go(FRIEND, null, p)).status, 200, p); assert.equal((await go("999", null, p)).status, 403); assert.equal((await go("", null, p)).status, 401); } assert.equal((await go(FRIEND, null, PATHS[0])).guest, true); assert.equal((await go(OWNER, null, PATHS[0])).guest, false);
  assert.equal((await go(FRIEND, { clip: "a".repeat(16), do: "approve" }, "/vault/api/tap")).said, "gone"); assert.equal((await go("999", { clip: "a".repeat(16), do: "approve" }, "/vault/api/tap")).status, 403);
  assert.equal((await go(FRIEND, { do: "set", password: "another word" })).status, 400); assert.equal((await go(OWNER)).phones, 1); age(3601e3); assert.equal((await go(FRIEND, null, PATHS[0])).status, 403); assert.equal(Object.keys(state().tries).length, 0);
});
test("when the hour is over nothing works any more until the password is typed again, not even a video link", async () => {
  const { go, age, e, state } = world(), L = async () => (await go(FRIEND, null, "/vault/api/list?tab=songs&group=x")).items[0].url, old = e.VAULT.list, song = "audio-library/songs/x/a.mp3"; e.VAULT.list = async ({ prefix }) => ({ objects: song.startsWith(prefix) ? [{ key: song, size: 3, uploaded: new Date() }] : [], truncated: false });
  await go(OWNER, { do: "set", password: WORD }); await go(FRIEND, { do: "open", password: WORD }); age(1800e3); const end = Number(new URL(await L(), "https://x.example").searchParams.get("e")); assert.equal(end, Math.floor(state().guests[FRIEND] / 1000)); assert.ok(end < Date.now() / 1000 + 1801);
  age(1801e3); for (const p of PATHS) assert.equal((await go(FRIEND, null, p)).status, 403); assert.equal((await go(FRIEND, { clip: "a".repeat(16), do: "approve" }, "/vault/api/tap")).status, 403); assert.equal((await go(FRIEND)).who, "stranger"); await go(FRIEND, { do: "open", password: WORD }); assert.equal((await go(FRIEND, null, PATHS[0])).status, 200); e.VAULT.list = old;
});
test("it is shut by the guest, by the owner, and by a new password", async () => {
  const { go } = world(), inn = async () => (await go(FRIEND, null, PATHS[0])).status; await go(OWNER, { do: "set", password: WORD });
  for (const [who, body] of [[FRIEND, { do: "lock" }], [OWNER, { do: "lock" }], [OWNER, { do: "set", password: "green goat 43" }]]) { assert.equal((await go(FRIEND, { do: "open", password: WORD })).said, "open"); assert.equal(await inn(), 200); await go(who, body); assert.equal(await inn(), 403); } assert.equal((await go(FRIEND, { do: "open", password: WORD })).said, "wrong");
  for (const [p, s] of [["short", "short"], ["12345678", "easy"], ["password1", "easy"], ["aaaaaaaaaa", "easy"], [undefined, "short"]]) assert.equal((await go(OWNER, { do: "set", password: p })).said, s);
});
test("guessing: five tries an hour, also when they come all at once, and one warning", async () => {
  const { go, calls, age } = world(); await go(OWNER, { do: "set", password: WORD }); const L = (await Promise.all(Array.from({ length: 12 }, () => go(FRIEND, { do: "open", password: "wrong one" })))); for (let i = 0; i < 6; i++) await go(FRIEND, { do: "open", password: "wrong one" });
  assert.ok(L.filter((r) => r.said === "wrong").length <= 4); assert.equal((await go(FRIEND, { do: "open", password: WORD })).said, "locked"); assert.equal(calls.filter((c) => /wrong password/.test(c.body.text)).length, 1); assert.equal((await go("999", { do: "open", password: WORD })).said, "open");
  for (let i = 0; i < 40; i++) await go(String(1000 + i), { do: "open", password: "no" }); assert.equal((await go("5000", { do: "open", password: WORD })).said, "locked"); age(3601e3); assert.equal((await go(FRIEND, { do: "open", password: WORD })).said, "open");
});
test("the bot sends another account to the page, and takes typed words out of the chat", async () => {
  const { e, go, calls } = world(), send = async (text, type = "private") => { calls.length = 0; await worker.fetch(new Request("https://x.example/telegram", { method: "POST", headers: { "X-Telegram-Bot-Api-Secret-Token": await mac(BOT, "clip-drip taps") }, body: JSON.stringify({ update_id: 1, message: { message_id: 9, text, chat: { id: Number(FRIEND), type } } }) }), e); return calls.map((c) => c.how); };
  assert.deepEqual(await send("/start"), []); await go(OWNER, { do: "set", password: WORD }); assert.deepEqual(await send("/start"), ["sendMessage"]); assert.equal(calls[0].body.reply_markup.inline_keyboard[0][0].web_app.url, "https://x.example/login"); assert.deepEqual(await send(WORD), ["deleteMessage", "sendMessage"]); assert.deepEqual(await send("/start", "group"), []); assert.ok(![...e.VAULT.f.keys()].some((k) => k.startsWith("inbox/")));
});
test("the page: no data, sound script", async () => {
  const r = await worker.fetch(new Request("https://x.example/login"), world().e), html = await r.text(); assert.equal(r.status, 200); assert.ok(html.includes(r.headers.get("content-security-policy").match(/nonce-(\w+)/)[1]) && !html.includes("__NONCE__") && !/innerHTML/.test(html)); new Function(LOGIN_PAGE.split('<script nonce="__NONCE__">')[1].split("</script>")[0]);
});
