import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import worker, { step, tiktokStep } from "../src/index.js";
import { approve, choose, listen, telegram } from "../src/taps.js";
import { mac } from "../src/lib.js";

const PARITY = JSON.parse(readFileSync(new URL("./parity.json", import.meta.url), "utf8")), A = PARITY[0].clip, ID = A.id, C = A.channel, NOW = Date.parse("2027-01-10T10:00:00Z"), BOT = "1:SECRETBOT", ME = "77";
function bucket(files = {}) {
  const f = new Map(Object.entries(files)), tags = new Map(); let n = 0; const text = (v) => typeof v === "string" ? v : JSON.stringify(v);
  const obj = (k) => ({ key: k, etag: tags.get(k) || "t0", size: 1, json: async () => JSON.parse(text(f.get(k))) });
  return { f, down: false, async get(k) { if (this.down) throw new Error("down"); return f.has(k) ? obj(k) : null; }, async head(k) { return f.has(k) ? obj(k) : null; },
    async put(k, v, o = {}) { if (this.down === "all" || this.down && !k.startsWith("inbox/")) throw new Error("down"); const w = o.onlyIf; if (w?.etagMatches && w.etagMatches !== (tags.get(k) || "t0")) return null; if (w instanceof Headers && f.has(k)) return null; f.set(k, v); tags.set(k, `e${++n}`); return { etag: `e${n}` }; },
    async delete(k) { for (const x of [k].flat()) f.delete(x); },
    async list({ prefix, limit = 1000, cursor }) { const L = [...f.keys()].filter((k) => k.startsWith(prefix)).sort(), from = Number(cursor || 0), some = Math.min(limit, 3); return { objects: L.slice(from, from + some).map((key) => ({ key, uploaded: this.at?.[key] })), truncated: L.length > from + some, cursor: String(from + some) }; } };
}
const clip = (c) => ({ [`clips/${c.id}.json`]: JSON.stringify(c), [`clips/${c.id}.mp4`]: "video" });
const ENV = (files = clip(A), over = {}) => ({ PREVIEW_ONLY: "false", PUBLISH: "on", SLOTS: "09:00,12:30", UTC_OFFSET: "1", PUBLIC_URL: "https://x.example", LINK_KEY: "k", TELEGRAM_BOT_TOKEN: BOT, TELEGRAM_CHAT_ID: ME, VAULT: bucket(files),
  ZERNIO_API_KEY: "z", ZERNIO_API_KEY_NEARR: "z", ZERNIO_TIKTOK_ID_DOOMROAST: "1", ZERNIO_TIKTOK_ID_LUMACUE: "2", ZERNIO_TIKTOK_ID_NEARR: "3", YT_ACCOUNTS_JSON: JSON.stringify(Object.fromEntries(["channel_doomroast", "channel_lumacue", "channel_nearr"].map((c) => [c, { refresh_token: "r" }]))), ...over });
function net(answer = () => ({ ok: true, result: true })) { const calls = []; globalThis.fetch = async (url, o = {}) => { const c = { how: String(url).split("/").pop(), body: o.body ? JSON.parse(o.body) : {} }; calls.push(c); const a = answer(c); return new Response(JSON.stringify(a), { status: a.ok === false ? 400 : 200 }); }; return calls; }
let serial = 100;
const tap = (data, more = {}, caption = "@doomroast.clips\nhe thought he won\nFOR REVIEW, not posted") => ({ update_id: ++serial, callback_query: { id: "q", data, message: { message_id: 5, date: NOW / 1000, chat: { id: Number(ME) }, caption, ...more } } });
async function send(e, u, key) { return worker.fetch(new Request("https://x.example/telegram", { method: "POST", headers: { "X-Telegram-Bot-Api-Secret-Token": key ?? await mac(BOT, "clip-drip taps") }, body: JSON.stringify(u) }), e); }
const lane = (e, l) => [...e.VAULT.f.keys()].filter((k) => k.startsWith(`${l}/`)), read = (e, k) => JSON.parse(e.VAULT.f.get(k));

test("the same texts and records as the Python side, for every kind of clip", async () => {
  net(); const e = ENV(Object.assign({}, ...PARITY.map((q) => clip(q.clip))));
  for (const { clip: c, want } of PARITY) {
    assert.equal((await approve(e, c.id, NOW)).said, "queued");
    for (const l of ["tiktok", "youtube", "queue"]) { const { approved, ...got } = read(e, `${l}/${c.channel}/20270110T100000_${c.id}.json`); assert.deepEqual(got, want[l], `${l} ${c.id}`); assert.equal(approved, "2027-01-10T10:00:00Z"); }
  }
});
test("Approve: answered first, three lanes, the button says Scheduled, no file is asked of Telegram", async () => {
  const calls = net(), e = ENV(); assert.equal((await send(e, tap(`drip:${ID}`))).status, 200);
  assert.equal(calls[0].how, "answerCallbackQuery"); assert.deepEqual(calls.map((c) => c.how), ["answerCallbackQuery", "editMessageCaption"]);
  assert.match(calls[1].body.caption, /^✅ Scheduled: TikTok in the next free slot, Instagram 2 hours later, YouTube 4 hours after TikTok\.\n\n@doom/); assert.ok(!calls[1].body.caption.includes("not posted")); assert.equal(calls[1].body.reply_markup.inline_keyboard[0][0].text, "✅ Scheduled");
  for (const l of ["tiktok", "youtube", "queue"]) assert.equal(lane(e, l).length, 1, l); assert.equal(read(e, lane(e, "inbox")[0]).note, "like");
});
test("tapped twice, also at the same moment: one record in each lane and one number", async () => {
  net(); const e = ENV(); const r = await Promise.all([approve(e, ID, NOW), approve(e, ID, NOW + 3000)]); assert.ok(r.every((q) => ["queued", "already"].includes(q.said)));
  await send(e, tap(`drip:${ID}`)); for (const l of ["tiktok", "youtube", "queue"]) assert.equal(lane(e, l).length, 1, l); assert.equal(read(e, "state/series.json").episodes.ego_check, 1);
});
test("posted, gone, foreign and already scheduled clips go nowhere", async () => {
  net(); let e = ENV({ ...clip(A), [`posted/${C}/${ID}.json`]: "{}" }); assert.equal((await approve(e, ID, NOW)).said, "already");
  e = ENV({}); assert.equal((await approve(e, ID, NOW)).said, "gone"); e = ENV(clip({ ...A, channel: "channel_action" })); assert.equal((await approve(e, ID, NOW)).said, "foreign");
  e = ENV({ ...clip(A), [`published/tiktok/${C}/${ID}.json`]: "{}" }); await approve(e, ID, NOW); assert.equal(lane(e, "tiktok").length, 0); assert.equal(lane(e, "queue").length, 1);
  const calls = net(); await send(e, tap(`done:${ID}`)); assert.deepEqual(calls.map((c) => c.body.text), ["Already scheduled ✅"]);
});
test("an account without a login gets no record there", async () => {
  net(); const e = ENV(clip(A), { YT_ACCOUNTS_JSON: "{}", ZERNIO_TIKTOK_ID_DOOMROAST: "" }); const r = await approve(e, ID, NOW); assert.deepEqual([r.tiktok, r.youtube, lane(e, "tiktok").length, lane(e, "youtube").length, lane(e, "queue").length], [false, false, 0, 0, 1]);
});
test("Approve & Schedule All: every clip once, not the rejected, unseen or newer ones", async () => {
  const more = PARITY.slice(1).map((q) => q.clip), e = ENV(Object.assign({}, clip(A), ...more.map(clip), { [`taps/${more[0].id}.json`]: '{"no":true}', [`clips/${more[1].id}.json`]: JSON.stringify({ ...more[1], unseen: true }) })); e.VAULT.at = { [`clips/${more[2].id}.json`]: new Date(NOW + 3600e3) };
  const calls = net(); await send(e, tap("approve_all:20270110", { caption: undefined, text: "Daily batch" })); const text = calls.at(-1).body.text;
  assert.match(text, /^✅ Scheduled 2 clips/); assert.match(text, /doomroast: 2/); assert.equal(lane(e, "queue").length, 2); assert.equal(new Set(lane(e, "queue").map((k) => k.split("/")[2].slice(0, 15))).size, 2);
  assert.equal(lane(e, "inbox").length, 3); await send(e, tap("approve_all:20270110")); assert.match(calls.at(-1).body.text, /^Nothing was waiting/); assert.equal(lane(e, "queue").length, 2);
});
test("two versions of one video: the batch takes the newest, the other waits for its own tap", async () => {
  const B = { ...A, id: "b".repeat(16), title: " He Thought he won " }, e = ENV({ ...clip(A), ...clip(B) }); e.VAULT.at = { [`clips/${ID}.json`]: new Date(NOW - 9e6), [`clips/${B.id}.json`]: new Date(NOW - 1e6) };
  const calls = net(); await send(e, tap("approve_all:1")); assert.equal(lane(e, "queue").length, 1); assert.ok(lane(e, "queue")[0].includes(B.id)); assert.match(calls.at(-1).body.text, /1 left out/); await send(e, tap(`drip:${ID}`)); assert.equal(lane(e, "queue").length, 2);
});
test("Reject takes a scheduled clip out of every lane again, and the reason is handed on", async () => {
  const calls = net(), e = ENV(); await send(e, tap(`drip:${ID}`)); await send(e, tap(`reject:${ID}`)); assert.match(calls.at(-1).body.caption, /^❌ Rejected\. It is out of the queue\. Tap/); assert.equal(calls.at(-1).body.reply_markup.inline_keyboard.length, 3);
  assert.equal(["tiktok", "youtube", "queue"].flatMap((l) => lane(e, l)).length, 0); await send(e, tap(`why:${ID}:blurry`, {}, "❌ Rejected. Tap the reason below.\n\nhello")); assert.equal(calls.at(-1).body.caption, "❌ Rejected: Blurry / low quality.\n\nhello");
  assert.deepEqual(lane(e, "inbox").map((k) => read(e, k)).map((q) => [q.note, q.reason ?? null]), [["like", null], ["reject", null], ["reject", "blurry"]]);
});
test("rejected while Instagram prepares it: it is not published", async () => {
  net(() => ({ status_code: "FINISHED", id: "M" })); const e = ENV(clip(A)); e.VAULT.f.set(`state/drip_${C}.json`, JSON.stringify({ pending: { id: ID, key: `queue/${C}/x_${ID}.json`, slot: "12:30", since: NOW, stage: "processing", box: "B" } }));
  globalThis.fetch = async () => { throw new Error("nobody may be asked"); }; assert.equal(await step(e, C, { ig_id: "1", token: "t" }, NOW), "failed"); assert.equal(lane(e, "posted").length, 0);
});
test("preview and clips that are never posted: only a good mark", async () => {
  const calls = net(); for (const [data, over] of [[`drip:${ID}`, { PREVIEW_ONLY: "true" }], [`like:${ID}`, {}]]) { const e = ENV(clip(A), over); await send(e, tap(data)); assert.equal(lane(e, "queue").length + lane(e, "tiktok").length + lane(e, "youtube").length, 0); assert.equal(read(e, lane(e, "inbox")[0]).note, "like"); assert.match(calls.at(-1).body.caption, /^✅ Approved\./); }
  const e = ENV(clip(A), { PREVIEW_ONLY: "true" }); await send(e, tap("approve_all:1")); assert.equal(lane(e, "queue").length, 0);
});
test("strangers, wrong secrets and other methods get nothing", async () => {
  const calls = net(), e = ENV(); for (const key of ["", "wrong", "0".repeat(64)]) assert.equal((await send(e, tap(`drip:${ID}`), key)).status, 404);
  assert.equal((await worker.fetch(new Request("https://x.example/telegram"), e)).status, 404); assert.equal((await send(ENV(clip(A), { TELEGRAM_BOT_TOKEN: "" }), tap(`drip:${ID}`))).status, 404);
  await send(e, tap(`drip:${ID}`, { chat: { id: 78 } })); await send(e, tap("drip:../../x")); assert.equal(["queue", "inbox"].flatMap((l) => lane(e, l)).length, 0); assert.deepEqual(calls.map((c) => c.how), ["answerCallbackQuery"]);
});
test("a held clip of the old release and every message go to Python; /studio is answered here", async () => {
  const calls = net(), e = ENV({}); await send(e, tap(`one:${ID}`)); assert.equal(read(e, lane(e, "inbox")[0]).update.callback_query.data, `one:${ID}`); assert.match(calls.at(-1).body.caption, /^⏳/);
  await send(e, { update_id: 900, message: { message_id: 1, date: 1, chat: { id: 77 }, text: "/learn nearr" } }); assert.equal(read(e, "inbox/000000000900.json").update.message.text, "/learn nearr");
  await send(e, { update_id: 901, message: { message_id: 1, date: 1, chat: { id: 77 }, text: "/studio" } }); assert.equal(calls.at(-1).body.reply_markup.inline_keyboard[0][0].web_app.url, "https://x.example/studio"); await send(e, { update_id: 950, message: { message_id: 5, date: 1, chat: { id: 77 }, text: "/vault" } }); assert.equal(calls.at(-1).body.reply_markup.inline_keyboard[0][0].web_app.url, "https://x.example/vault"); assert.equal(lane(e, "inbox").length, 2);
  const held = ENV(clip(A)); await send(held, tap(`one:${ID}`)); assert.equal(lane(held, "queue").length, 1);
});
test("trouble in the vault: put aside for Python, and when nothing works Telegram sends it again", async () => {
  net(); const e = ENV(); e.VAULT.down = true; assert.equal((await send(e, tap(`drip:${ID}`))).status, 200); assert.ok(read(e, lane(e, "inbox")[0]).update.callback_query); e.VAULT.down = "all"; assert.equal((await send(e, tap(`drip:${ID}`))).status, 500);
  net(() => ({ ok: false })); const f = ENV(); assert.equal((await send(f, tap(`drip:${ID}`))).status, 200); assert.equal(lane(f, "queue").length, 1);      // Telegram refuses the edit: the clip is scheduled all the same
});
test("the Worker signs up with Telegram by itself, and TAPS=off signs off", async () => {
  let url = ""; const calls = net((c) => { if (c.how === "setWebhook") url = c.body.url; if (c.how === "deleteWebhook") url = ""; return { ok: true, result: c.how === "getWebhookInfo" ? { url, pending_update_count: 0 } : true }; }), e = ENV();
  await listen(e, NOW); await listen(e, NOW); assert.deepEqual(calls.map((c) => c.how), ["getWebhookInfo", "setWebhook", "getWebhookInfo"]); assert.equal(calls[1].body.secret_token, await mac(BOT, "clip-drip taps")); assert.ok(!JSON.stringify(calls).includes(BOT)); assert.ok(!("drop_pending_updates" in calls[1].body));
  e.TAPS = "off"; await listen(e, NOW); assert.equal(url, ""); await listen(e, NOW); assert.equal(calls.length, 6);
});
test("the buttons in the app do what the buttons in the chat do", async () => {
  const calls = net(), e = ENV(clip(A)), owner = async () => "owner", go = async (body, at = NOW) => (await choose(new Request("https://x.example/vault/api/tap", { method: "POST", body: JSON.stringify({ clip: ID, ...body }) }), e, owner, at)).json(), lanes = () => ["tiktok", "youtube", "queue"].map((l) => lane(e, l).length);
  assert.deepEqual(await go({ do: "approve" }), { said: "queued" }); assert.deepEqual(lanes(), [1, 1, 1]); assert.equal((await go({ do: "approve" }, NOW + 1)).said, "already"); assert.deepEqual(lanes(), [1, 1, 1]);
  const no = await go({ do: "reject" }, NOW + 2); assert.equal(no.said, "rejected"); assert.ok(no.reasons.length > 1 && !no.live); assert.deepEqual(lanes(), [0, 0, 0]); assert.ok(e.VAULT.f.has(`clips/${ID}.mp4`)); assert.deepEqual((await go({ do: "reject", reason: no.reasons[0].id }, NOW + 3)).reasons, []);
  assert.deepEqual(lane(e, "inbox").map((k) => [read(e, k).note, read(e, k).reason]), [["like", undefined], ["reject", null], ["reject", no.reasons[0].id]]); assert.equal((await go({ do: "approve" }, NOW + 4)).said, "queued"); assert.deepEqual(lanes(), [1, 1, 1]);
  e.PREVIEW_ONLY = "true"; await go({ do: "reject" }, NOW + 5); assert.equal((await go({ do: "approve" }, NOW + 6)).said, "preview"); assert.deepEqual(lanes(), [0, 0, 0]); assert.equal((await go({ clip: "f".repeat(16), do: "reject" })).said, "gone"); assert.equal(calls.length, 0);
});
test("a clip of a trend goes before the others that wait", async () => {
  net(); const B = { ...A, id: "b".repeat(16), title: "hot", trend: true }, e = ENV({ ...clip(A), ...clip(B) }); await approve(e, ID, NOW); await approve(e, B.id, NOW + 9e6); for (const l of ["tiktok", "youtube", "queue"]) { const L = lane(e, l).sort(); assert.ok(L[0].endsWith(`/20000110T123000_${B.id}.json`), L[0]); assert.equal(read(e, L[0]).approved, "2027-01-10T12:30:00Z"); }
});
