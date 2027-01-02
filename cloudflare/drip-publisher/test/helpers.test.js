import { test } from "node:test";
import assert from "node:assert/strict";
import worker from "../src/index.js";
import { claim, who } from "../src/helpers.js";
import { mac } from "../src/lib.js";

const BOT = "1:SECRETBOT", ME = "77", HIM = 5551234, vid = "a".repeat(16);
function bucket(files = {}) {
  const f = new Map(Object.entries(files)), tags = new Map(); let n = 0; const text = (v) => typeof v === "string" ? v : JSON.stringify(v);
  const obj = (k) => ({ key: k, etag: tags.get(k) || "t0", size: 1, json: async () => JSON.parse(text(f.get(k))) });
  return { f, async get(k) { return f.has(k) ? obj(k) : null; }, async head(k) { return f.has(k) ? obj(k) : null; },
    async put(k, v, o = {}) { const w = o.onlyIf; if (w?.etagMatches && w.etagMatches !== (tags.get(k) || "t0")) return null; if (w instanceof Headers && f.has(k)) return null; f.set(k, v); tags.set(k, `e${++n}`); return {}; },
    async delete(k) { for (const x of [k].flat()) f.delete(x); },
    async list({ prefix }) { return { objects: [...f.keys()].filter((k) => k.startsWith(prefix)).sort().map((key) => ({ key })), truncated: false }; } };
}
const ENV = (files) => ({ PREVIEW_ONLY: "true", TELEGRAM_BOT_TOKEN: BOT, TELEGRAM_CHAT_ID: ME, PUBLIC_URL: "https://x.example", VAULT: bucket(files) });
function net() { const calls = []; globalThis.fetch = async (url, o = {}) => { calls.push({ how: String(url).split("/").pop(), body: o.body ? JSON.parse(o.body) : {} }); return new Response(JSON.stringify({ ok: true, result: { message_id: 9 } })); }; return calls; }
async function signed(id) {
  const q = { auth_date: String(Math.floor(Date.now() / 1000)), user: JSON.stringify({ id: Number(id) }) }, text = Object.keys(q).sort().map((k) => `${k}=${q[k]}`).join("\n");
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode("WebAppData"), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const first = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(BOT)), k2 = await crypto.subtle.importKey("raw", first, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const hash = [...new Uint8Array(await crypto.subtle.sign("HMAC", k2, new TextEncoder().encode(text)))].map((b) => b.toString(16).padStart(2, "0")).join("");
  return `tma ${new URLSearchParams({ ...q, hash })}`;
}
const api = async (e, path, id, body) => worker.fetch(new Request(`https://x.example${path}`, { method: body ? "POST" : "GET", headers: { Authorization: await signed(id) }, body: body && JSON.stringify(body) }), e);
let serial = 1;
const hook = async (e, u) => worker.fetch(new Request("https://x.example/telegram", { method: "POST", headers: { "X-Telegram-Bot-Api-Secret-Token": await mac(BOT, "clip-drip taps") }, body: JSON.stringify({ update_id: ++serial, ...u }) }), e);
const says = (chat, text, username) => ({ message: { message_id: 3, date: Math.floor(Date.now() / 1000), text, chat: { id: chat, type: "private" }, from: { id: chat, username } } });

test("a name or a number", () => {
  assert.deepEqual(who("@Some_One"), { user: "some_one" }); assert.deepEqual(who("https://t.me/some_one"), { user: "some_one" }); assert.deepEqual(who(" 5551234 "), { id: "5551234" }); assert.equal(who("two words"), null); assert.equal(who(""), null);
});
test("only the owner adds; the added name is bound at Start; then app, links and taps work; removing ends it", async () => {
  const calls = net(), e = ENV();
  assert.equal((await api(e, "/helpers/api", HIM, { do: "add", who: "@mate99" })).status, 403);
  assert.equal((await api(e, "/vault/api/tap", HIM, { clip: vid, do: "reject" })).status, 403);
  assert.equal((await (await api(e, "/helpers/api", ME, { do: "add", who: "@Mate99" })).json()).list[0].joined, false);
  await hook(e, says(999, "/start", "other")); assert.equal(await claim(e, { id: 999, username: "other" }), false);
  await hook(e, says(HIM, "/start", "MATE99")); assert.match(calls.at(-1).body.text, /You have access/);
  assert.equal((await (await api(e, "/helpers/api", ME)).json()).list[0].joined, true);
  assert.equal(await claim(e, { id: 999, username: "mate99" }), false);      // the name is taken: another account cannot have it
  assert.equal((await api(e, "/helpers/api", HIM)).status, 403);
  assert.equal((await (await api(e, "/vault/api/tap", HIM, { clip: vid, do: "reject" })).json()).said, "gone");
  await hook(e, says(HIM, "https://youtu.be/dQw4w9WgXcQ", "mate99")); const kept = [...e.VAULT.f.keys()].find((k) => k.startsWith("state/drop_reply") || k.includes("queue/drops/"));
  assert.ok(kept, "the link of the helper is kept"); assert.equal(calls.at(-1).body.chat_id, HIM);
  await api(e, "/helpers/api", ME, { do: "remove", key: String(HIM) });
  assert.equal((await api(e, "/vault/api/tap", HIM, { clip: vid, do: "reject" })).status, 403);
  const before = e.VAULT.f.size; await hook(e, { callback_query: { id: "q", data: `reject:${vid}`, message: { message_id: 1, chat: { id: HIM, type: "private" }, caption: "c" } } }); assert.equal(e.VAULT.f.size, before);
});
test("one tap settles every copy of the preview", async () => {
  const calls = net(), e = ENV({ "state/helpers.json": JSON.stringify({ list: [{ id: String(HIM) }] }), [`state/sent/${vid}.json`]: JSON.stringify({ copies: [[ME, 11], [String(HIM), 22], ["999", 33]] }) });
  await hook(e, { callback_query: { id: "q", data: `reject:${vid}`, message: { message_id: 22, date: 1, chat: { id: HIM, type: "private" }, caption: "@x\nhook" } } });
  assert.deepEqual(calls.filter((c) => c.how === "editMessageCaption").map((c) => c.body.message_id), [22, 11]);
});
