import { readFileSync } from "node:fs";
import { test } from "node:test";
import assert from "node:assert/strict";
import worker, { due, step, link, settle, tiktokStep, tiktokBody, visitor } from "../src/index.js";

const C = "channel_doomroast", ID = "0123456789abcdef", ACC = { ig_id: "1", token: "SECRETTOKEN" };
const at = (hhmm, day = "2027-01-10") => Date.parse(`${day}T${hhmm}:00Z`) - 3600e3;      // West Africa Time
const ENV = (over = {}) => ({ PREVIEW_ONLY: "false", PUBLISH: "on", SLOTS: "08:00,12:00,15:00,18:00,21:00", UTC_OFFSET: "1", FULL_FROM: "2027-01-05", WARM_SLOTS: "12:00,18:00", PUBLIC_URL: "https://x.example", LINK_KEY: "k", VAULT: bucket(), ...over });

function bucket(files = {}) {
  const f = new Map(Object.entries(files)); let n = 0; const tags = new Map();
  const obj = (k, range) => { const v = f.get(k), all = typeof v === "string" ? new TextEncoder().encode(v) : v; let r; if (range) { const m = range.get("range").match(/bytes=(\d+)-(\d*)/); if (+m[1] >= all.length) throw new Error("(10039)"); r = { offset: +m[1], length: (m[2] ? +m[2] : all.length - 1) - +m[1] + 1 }; }
    return { etag: tags.get(k) || "t0", size: all.length, range: r, body: r ? all.slice(r.offset, r.offset + r.length) : all, json: async () => JSON.parse(new TextDecoder().decode(all)) }; };
  return { f, async get(k, o = {}) { return f.has(k) ? obj(k, o.range) : null; }, async head(k) { return f.has(k) ? obj(k) : null; },
    async put(k, v, o = {}) { const w = o.onlyIf; if (w?.etagMatches && w.etagMatches !== (tags.get(k) || "t0")) return null; if (w instanceof Headers && w.get("If-None-Match") === "*" && f.has(k)) return null; f.set(k, v); tags.set(k, `e${++n}`); return { etag: `e${n}` }; },
    async delete(k) { for (const x of [k].flat()) f.delete(x); }, async list({ prefix, limit }) { return { objects: [...f.keys()].filter((k) => k.startsWith(prefix)).sort().slice(0, limit).map((key) => ({ key })) }; } };
}
const queued = (env, id = ID, when = "20270110T000000") => { env.VAULT.f.set(`queue/${C}/${when}_${id}.json`, JSON.stringify({ id, channel: C, caption: "hi", thumb_offset: 8400 })); env.VAULT.f.set(`clips/${id}.mp4`, "0123456789"); };
const state = (env) => JSON.parse(env.VAULT.f.get(`state/drip_${C}.json`));
function instagram(answers) { const calls = []; globalThis.fetch = async (url, o = {}) => { calls.push({ url: String(url), form: o.body instanceof URLSearchParams ? Object.fromEntries(o.body) : o.body, head: o.headers }); const a = answers(String(url), calls.length); if (a instanceof Error) throw a; return new Response(JSON.stringify(a.body ?? a), { status: a.status ?? 200 }); }; return calls; }
const good = (url) => url.includes("media_publish") ? { id: "M1" } : url.includes("status_code") ? { status_code: "FINISHED" } : { id: "BOX" };

test("warm-up by date: two slots a day until 4 January 2027, five from the 5th on (Nigerian time), whatever an account posted before", () => {
  const S = ["08:00", "12:00", "15:00", "18:00", "21:00"], open = (day, e = ENV(), st = {}) => { const used = []; for (const s of S) { const d = due(at(s, day), e, { ...st, day, used: [...used] }); if (d) used.push(d.slot); } return used; };
  for (const day of ["2027-01-01", "2027-01-02", "2027-01-03", "2027-01-04"]) assert.deepEqual(open(day, ENV(), { first: "2026-11-01T00:00:00Z" }), ["12:00", "18:00"]);
  for (const day of ["2027-01-05", "2027-01-06", "2027-02-01"]) assert.deepEqual(open(day), S);
  assert.deepEqual(open("2027-06-01", ENV({ FULL_FROM: undefined })), ["12:00", "18:00"]);      // no date: it stays slow
  assert.equal(due(Date.parse("2027-01-04T23:10:00Z"), ENV({ SLOTS: "00:00,01:00,02:00,03:00,04:00" }), {}).slot, "00:00"); assert.equal(due(Date.parse("2027-01-03T23:10:00Z"), ENV({ SLOTS: "00:00,01:00,02:00,03:00,04:00" }), {}), null);      // midnight in Nigeria, not in London
  assert.equal(due(at("18:00", "2027-01-04"), ENV(), { day: "2027-01-04", used: ["09:30", "14:00"] }), null);      // two that followed TikTok count too
});
test("the real settings: two a day for everybody until 4 January, then seven for Doomroast and five for the others", () => {
  const toml = readFileSync(new URL("../wrangler.toml", import.meta.url), "utf8"), e = Object.fromEntries([...toml.matchAll(/^(\w+) = "([^"]*)"/gm)].map((m) => [m[1], m[2]]));
  const day = (d, channel) => { const used = []; for (let m = 0; m < 1440; m += 5) { const t = Date.parse(`${d}T00:00:00Z`) - 3600e3 + m * 60e3, got = due(t, e, { day: d, used: [...used] }, channel); if (got) { assert.equal(got.day, d); used.push(got.slot); } } return used; };
  for (const c of ["channel_doomroast", "channel_lumacue", "channel_nearr"]) for (const d of ["2027-01-01", "2027-01-02", "2027-01-03", "2027-01-04"]) assert.deepEqual(day(d, c), ["12:30", "19:30"]);
  for (const d of ["2027-01-05", "2027-03-28"]) { assert.deepEqual(day(d, "channel_doomroast"), ["08:30", "11:00", "13:30", "16:00", "18:30", "20:30", "22:30"]); for (const c of ["channel_lumacue", "channel_nearr"]) assert.deepEqual(day(d, c), ["09:00", "12:30", "16:00", "19:30", "22:00"]); }
});
test("seven Reels a day for Doomroast, each two hours after TikTok, and not an eighth", async () => {
  const own = { SLOTS_DOOMROAST: "08:30,11:00,13:30,16:00,18:30,20:30,22:30", ZERNIO_API_KEY: "ZKEY", ZERNIO_TIKTOK_ID_DOOMROAST: Z.id }; instagram(good);
  const go = (used) => { const e = ENV(own); queued(e); e.VAULT.f.set(`published/tiktok/${C}/${ID}.json`, JSON.stringify({ posted: new Date(at("18:30")).toISOString(), slot: "18:30" })); e.VAULT.f.set(`state/drip_${C}.json`, JSON.stringify({ day: "2027-01-10", used })); return step(e, C, ACC, at("20:31")); };
  assert.equal(await go(["1", "2", "3", "4", "5", "6"]), "started"); assert.equal(await go(["1", "2", "3", "4", "5", "6", "7"]), "7 a day: enough for today");
});
test("due", () => {
  const e = ENV(), slow = ENV({ FULL_FROM: "2027-02-01" }); assert.equal(due(at("08:05"), slow, {}), null); assert.equal(due(at("12:05"), slow, {}).slot, "12:00"); assert.equal(due(at("18:59"), slow, {}).slot, "18:00"); assert.equal(due(at("19:01"), slow, {}), null);
  const first = "2027-01-01T00:00:00Z"; for (const s of ["08:00", "12:00", "15:00", "18:00", "21:00"]) assert.equal(due(at(s), e, { first }).slot, s);
  assert.equal(due(at("12:05"), e, { first, day: "2027-01-10", used: ["12:00"] }), null); assert.equal(due(at("12:05"), e, { first, day: "2027-01-09", used: ["12:00"] }).slot, "12:00");
});
test("one clip: started, then posted, with its cover", async () => {
  const e = ENV(); queued(e); const calls = instagram(good);
  assert.equal(await step(e, C, ACC, at("12:01")), "started"); assert.equal(calls[0].form.thumb_offset, "8400"); assert.equal(calls[0].form.media_type, "REELS"); assert.match(calls[0].form.video_url, /^https:\/\/x\.example\/v\/0123456789abcdef\.mp4\?e=\d+&s=[0-9a-f]{64}$/);
  assert.equal(await step(e, C, ACC, at("12:06")), "posted"); assert.ok(e.VAULT.f.has(`posted/${C}/${ID}.json`)); assert.ok(!e.VAULT.f.has(`clips/${ID}.mp4`)); assert.equal(state(e).pending, null); assert.ok(state(e).first);
  assert.equal(await step(e, C, ACC, at("12:11")), "queue empty"); assert.ok(calls.every((c) => !c.url.includes("SECRETTOKEN")));
});
test("still processing: waits, then gives up without posting", async () => {
  const e = ENV(); queued(e); instagram((u) => u.includes("status_code") ? { status_code: "IN_PROGRESS" } : { id: "BOX" });
  await step(e, C, ACC, at("12:01")); assert.equal(await step(e, C, ACC, at("12:06")), "processing"); assert.equal(await step(e, C, ACC, at("12:45")), "failed"); assert.ok(e.VAULT.f.has(`failed/${C}/${ID}.json`)); assert.ok(!e.VAULT.f.has(`posted/${C}/${ID}.json`));
});
test("no answer while publishing: never tried again", async () => {
  const e = ENV(); queued(e); let n = 0; instagram((u) => u.includes("media_publish") ? (n++, new Error("cut")) : good(u));
  await step(e, C, ACC, at("12:01")); assert.equal(await step(e, C, ACC, at("12:06")), "failed"); await step(e, C, ACC, at("18:01")); await step(e, C, ACC, at("18:06")); assert.equal(n, 1);
});
test("a run that died while publishing is not repeated", async () => {
  const e = ENV(); queued(e); const calls = instagram(good); await step(e, C, ACC, at("12:01")); const s = state(e); s.pending.stage = "publishing"; await e.VAULT.put(`state/drip_${C}.json`, JSON.stringify(s));
  assert.equal(await step(e, C, ACC, at("12:06")), "failed"); assert.ok(!calls.some((c) => c.url.includes("media_publish")));
});
test("two runs at once: one post", async () => {
  const e = ENV(); queued(e); const calls = instagram(good); await step(e, C, ACC, at("12:01")); const got = await Promise.all([step(e, C, ACC, at("12:06")), step(e, C, ACC, at("12:06"))]);
  assert.deepEqual(got.sort(), ["busy", "posted"]); assert.equal(calls.filter((c) => c.url.includes("media_publish")).length, 1);
});
test("Instagram down before anything is public: the clip waits for the next slot", async () => {
  const e = ENV(); queued(e); instagram(() => new Error("down")); assert.equal(await step(e, C, ACC, at("12:01")), "later"); assert.ok(e.VAULT.f.has(`queue/${C}/20270110T000000_${ID}.json`)); instagram(good); assert.equal(await step(e, C, ACC, at("12:06")), "no slot now"); assert.equal(await step(e, C, ACC, at("18:01")), "started");
});
test("a clip queued for another account, or posted before, is left out", async () => {
  const e = ENV(); e.VAULT.f.set(`queue/${C}/1_${ID}.json`, JSON.stringify({ id: ID, channel: "channel_action", caption: "" })); e.VAULT.f.set(`clips/${ID}.mp4`, "x"); instagram(good); assert.equal(await step(e, C, ACC, at("12:01")), "left out");
  queued(e); e.VAULT.f.set(`posted/${C}/${ID}.json`, "{}"); assert.equal(await step(e, C, ACC, at("12:01")), "left out");
});
test("off means off", async () => {
  const e = ENV({ PUBLISH: "off", IG_ACCOUNTS_JSON: JSON.stringify({ [C]: ACC }) }); queued(e); const calls = instagram(good); await worker.scheduled({ scheduledTime: at("12:01") }, e); assert.equal(calls.length, 0);
  e.PUBLISH = "on"; for (const v of ["true", "", undefined, "False"]) { e.PREVIEW_ONLY = v; await worker.scheduled({ scheduledTime: at("12:01") }, e); assert.equal(calls.length, 0); }      // the big lock wins
  e.PREVIEW_ONLY = "false"; await worker.scheduled({ scheduledTime: at("12:01") }, e); assert.equal(calls.length, 1);
});
test("video links: signed, short-lived, ranges", async () => {
  const e = ENV(); queued(e); const u = await link(e, ID, Date.now()), ask = (url, o) => worker.fetch(new Request(url, o), e);
  const all = await ask(u); assert.equal(all.status, 200); assert.equal(await all.text(), "0123456789");
  const some = await ask(u, { headers: { range: "bytes=2-4" } }); assert.equal(some.status, 206); assert.equal(some.headers.get("content-range"), "bytes 2-4/10"); assert.equal(await some.text(), "234");
  for (const bad of [u.replace(/s=./, "s=z"), u.replace("0123", "1123"), u.split("?")[0], await link(e, ID, Date.now() - 2 * 3600e3), "https://x.example/state/drip_x.json", "https://x.example/"]) assert.equal((await ask(bad)).status, 404);
  assert.equal((await ask(u, { headers: { range: "bytes=99-" } })).status, 416);
  assert.equal((await ask(u, { method: "POST" })).status, 404); assert.equal((await ask(u, { method: "HEAD" })).headers.get("content-length"), "10");
});

test("the question goes under the clip once; when that fails the clip stays posted", async () => {
  const ask = (e) => e.VAULT.f.set(`queue/${C}/20270110T000000_${ID}.json`, JSON.stringify({ id: ID, channel: C, caption: "hi", thumb_offset: 0, comment: "Right or wrong?" }));
  let e = ENV(); queued(e); ask(e); let calls = instagram(good); await step(e, C, ACC, at("12:01")); assert.equal(await step(e, C, ACC, at("12:06")), "posted");
  const said = calls.filter((c) => c.url.endsWith("/M1/comments")); assert.equal(said.length, 1); assert.equal(said[0].form.message, "Right or wrong?");
  e = ENV(); queued(e); ask(e); calls = instagram((url) => url.endsWith("/comments") ? { status: 403, body: { error: { message: "no permission" } } } : good(url)); await step(e, C, ACC, at("12:01")); assert.equal(await step(e, C, ACC, at("12:06")), "posted");
  assert.ok(e.VAULT.f.has(`posted/${C}/${ID}.json`)); assert.equal(state(e).pending, null); assert.equal(await step(e, C, ACC, at("12:11")), "queue empty");
});

// ---- TikTok through Zernio
const Z = { key: "ZKEY", id: "a".repeat(24) };
const tik = (env, id = ID, more = {}) => { env.VAULT.f.set(`tiktok/${C}/20270110T000000_${id}.json`, JSON.stringify({ id, channel: C, caption: "why is it smoking?", thumb_offset: 8400, features: { preset: "x" }, ...more })); env.VAULT.f.set(`clips/${id}.mp4`, "0123456789"); };
const leg = (status, more = {}) => ({ id: "P1", status, platforms: [{ platform: "tiktok", status, platformPostUrl: null, platformPostId: null, error: null, ...more }] });
const zern = (url, n) => url.endsWith("/posts") ? { status: 202, body: leg("pending") } : { status: 200, body: leg("published", { platformPostId: "V1" }) };
const tstate = (env) => JSON.parse(env.VAULT.f.get(`state/tiktok_${C}.json`));

test("TikTok: sent, then posted, written down, video gone", async () => {
  const e = ENV(); tik(e); const calls = instagram(zern); assert.equal(await tiktokStep(e, C, Z, at("12:01")), "sent");
  const b = JSON.parse(calls[0].form), o = b.platforms[0].platformOptions; assert.equal(calls[0].url, "https://api.zernio.com/v2/posts"); assert.equal(calls[0].head.Authorization, "Bearer ZKEY"); assert.ok(calls[0].head["Idempotency-Key"]);
  assert.equal(b.publishNow, true); assert.equal(b.platforms[0].accountId, Z.id); assert.equal(o.videoCoverTimestampMs, 8400); assert.equal(o.commercialContentType, undefined); assert.match(b.mediaItems[0].url, /^https:\/\/x\.example\/v\/0123456789abcdef\.mp4\?e=\d+&s=/);
  assert.equal(await tiktokStep(e, C, Z, at("12:06")), "posted"); const w = JSON.parse(e.VAULT.f.get(`published/tiktok/${C}/${ID}.json`)); assert.equal(w.post, "P1"); assert.equal(w.features.preset, "x");
  assert.ok(!e.VAULT.f.has(`clips/${ID}.mp4`)); assert.ok(![...e.VAULT.f.keys()].some((k) => k.startsWith("tiktok/"))); assert.equal(await tiktokStep(e, C, Z, at("12:11")), "no slot now"); assert.equal(calls.filter((c) => c.url.endsWith("/posts")).length, 1);
});
test("TikTok: no answer: the very same request again, never a new one", async () => {
  const e = ENV(); tik(e); let n = 0; const calls = instagram((u, k) => u.endsWith("/posts") && ++n < 3 ? new Error("cut") : zern(u, k));
  assert.equal(await tiktokStep(e, C, Z, at("12:01")), "sending"); assert.equal(await tiktokStep(e, C, Z, at("12:06")), "sending"); assert.equal(await tiktokStep(e, C, Z, at("12:11")), "sent");
  const s = calls.filter((c) => c.url.endsWith("/posts")); assert.equal(s.length, 3); assert.equal(new Set(s.map((c) => c.form)).size, 1); assert.equal(new Set(s.map((c) => c.head["Idempotency-Key"])).size, 1); assert.equal(await tiktokStep(e, C, Z, at("12:16")), "posted");
});
test("TikTok: never an answer: given up, not sent in the next slot", async () => {
  const e = ENV(); tik(e); const calls = instagram(() => ({ status: 503, body: {} })); await tiktokStep(e, C, Z, at("12:01")); assert.equal(await tiktokStep(e, C, Z, at("12:45")), "failed");
  const n = calls.length; assert.equal(await tiktokStep(e, C, Z, at("18:01")), "queue empty"); assert.equal(calls.length, n); assert.match(e.VAULT.f.get(`failed/tiktok/${C}/${ID}.json`), /may be on TikTok already/); assert.ok(e.VAULT.f.has(`clips/${ID}.mp4`));
});
test("TikTok: trouble with the account keeps the clip, a refused clip goes out of the queue", async () => {
  let e = ENV(); tik(e); instagram(() => ({ status: 402, body: { error: { code: "insufficient_balance", message: "x ZKEY" } } })); assert.equal(await tiktokStep(e, C, Z, at("12:01")), "later"); assert.ok(e.VAULT.f.has(`tiktok/${C}/20270110T000000_${ID}.json`)); instagram(zern); assert.equal(await tiktokStep(e, C, Z, at("12:06")), "no slot now"); assert.equal(await tiktokStep(e, C, Z, at("18:01")), "sent");
  e = ENV(); tik(e); instagram(() => ({ status: 400, body: { error: { code: "invalid_field_value", message: "bad ZKEY" } } })); assert.equal(await tiktokStep(e, C, Z, at("12:01")), "failed"); assert.ok(![...e.VAULT.f.values()].some((v) => String(v).includes("ZKEY")));
  e = ENV(); tik(e); instagram(() => ({ status: 409, body: { error: { code: "duplicate_content" } } })); assert.equal(await tiktokStep(e, C, Z, at("12:01")), "failed"); assert.match(e.VAULT.f.get(`failed/tiktok/${C}/${ID}.json`), /already/);
});
test("TikTok: slow, refused by TikTok, two runs at once", async () => {
  let e = ENV(); tik(e); instagram((u) => u.endsWith("/posts") ? { status: 202, body: leg("pending") } : { status: 200, body: leg("uploading") }); await tiktokStep(e, C, Z, at("12:01")); assert.equal(await tiktokStep(e, C, Z, at("12:06")), "processing"); assert.equal(await tiktokStep(e, C, Z, at("14:05")), "failed");
  e = ENV(); tik(e); instagram((u) => u.endsWith("/posts") ? { status: 202, body: leg("pending") } : { status: 200, body: leg("failed", { error: { message: "too many posts" } }) }); await tiktokStep(e, C, Z, at("12:01")); assert.equal(await tiktokStep(e, C, Z, at("12:06")), "failed"); assert.match(e.VAULT.f.get(`failed/tiktok/${C}/${ID}.json`), /too many posts/);
  e = ENV(); tik(e); const calls = instagram(zern), got = await Promise.all([tiktokStep(e, C, Z, at("12:01")), tiktokStep(e, C, Z, at("12:01"))]); assert.deepEqual(got.sort(), ["busy", "sent"]); assert.equal(calls.length, 1); assert.equal(tstate(e).pending.post, "P1");
});
test("one clip, three times: TikTok in its slot, Instagram two hours later, the video stays for YouTube", async () => {
  const both = (u, n) => u.includes("zernio") ? zern(u, n) : good(u), env = (o = {}) => { const e = ENV({ ZERNIO_API_KEY: "ZKEY", ZERNIO_TIKTOK_ID_DOOMROAST: Z.id, ...o }); queued(e); tik(e); return e; }, V = `clips/${ID}.mp4`;
  let e = env(); instagram(both); e.VAULT.f.set(`youtube/${C}/20270110T000000_${ID}.json`, "{}");
  assert.equal(await step(e, C, ACC, at("12:01")), "waits for TikTok"); await tiktokStep(e, C, Z, at("12:01")); assert.equal(await step(e, C, ACC, at("12:02")), "waits for TikTok"); assert.equal(await tiktokStep(e, C, Z, at("12:06")), "posted"); assert.ok(e.VAULT.f.has(V));
  assert.equal(await step(e, C, ACC, at("13:55")), "two hours after TikTok"); assert.equal(await step(e, C, ACC, at("14:06")), "started"); assert.equal(await step(e, C, ACC, at("14:11")), "posted");
  const r = JSON.parse(e.VAULT.f.get(`posted/${C}/${ID}.json`)); assert.equal(r.slot, "14:06"); assert.equal(r.launch, "12:00"); assert.ok(e.VAULT.f.has(V));      // YouTube has not had it yet
  e = env(); instagram(both); await tiktokStep(e, C, Z, at("12:01")); await tiktokStep(e, C, Z, at("12:06")); await step(e, C, ACC, at("14:06")); await step(e, C, ACC, at("14:11")); assert.ok(!e.VAULT.f.has(V));
});
test("Instagram keeps the slots itself when TikTok will not have the clip", async () => {
  const both = (u, n) => u.includes("zernio") ? zern(u, n) : good(u); let e = ENV(); queued(e); tik(e); instagram(both); assert.equal(await step(e, C, ACC, at("12:01")), "started");      // no TikTok login
  e = ENV({ ZERNIO_API_KEY: "ZKEY", ZERNIO_TIKTOK_ID_DOOMROAST: Z.id }); queued(e); assert.equal(await step(e, C, ACC, at("12:01")), "started");      // never went to TikTok, or failed there
  e = ENV({ ZERNIO_API_KEY: "ZKEY", ZERNIO_TIKTOK_ID_DOOMROAST: Z.id }); queued(e); tik(e); e.VAULT.f.set(`state/tiktok_${C}.json`, JSON.stringify({ blocked: at("11:00") })); assert.equal(await step(e, C, ACC, at("12:01")), "started");      // login refused today
});
test("Reels stay an hour apart, and two a day in the warm-up", async () => {
  const make = (st, over = {}) => { const e = ENV({ ...over, ZERNIO_API_KEY: "ZKEY", ZERNIO_TIKTOK_ID_DOOMROAST: Z.id }); queued(e); e.VAULT.f.set(`published/tiktok/${C}/${ID}.json`, JSON.stringify({ posted: new Date(at("09:00")).toISOString(), slot: "09:00" })); e.VAULT.f.set(`state/drip_${C}.json`, JSON.stringify(st)); return e; }; instagram(good);
  assert.equal(await step(make({ last: { id: "M0", at: new Date(at("11:30")).toISOString() } }), C, ACC, at("12:01")), "an hour between two Reels");
  const two = { day: "2027-01-10", used: ["09:30", "11:00"] }; assert.equal(await step(make(two, { FULL_FROM: "2027-01-11" }), C, ACC, at("12:01")), "2 a day: enough for today"); assert.equal(await step(make(two), C, ACC, at("12:01")), "started");
});
test("the lock holds TikTok too; each account only with its own key; TikTok works without Instagram", async () => {
  const e = ENV({ ZERNIO_API_KEY: "ZKEY", ZERNIO_TIKTOK_ID_DOOMROAST: Z.id }); tik(e); const calls = instagram(zern), go = () => worker.scheduled({ scheduledTime: at("12:01") }, e);
  for (const v of ["true", "", undefined, "False"]) { e.PREVIEW_ONLY = v; await go(); } e.PREVIEW_ONLY = "false"; e.PUBLISH = "off"; await go(); assert.equal(calls.length, 0); e.PUBLISH = "on"; await go(); assert.equal(calls.length, 1);
  const n = ENV({ ZERNIO_API_KEY: "ZKEY", ZERNIO_TIKTOK_ID_NEARR: Z.id }); n.VAULT.f.set(`tiktok/channel_nearr/1_${ID}.json`, JSON.stringify({ id: ID, channel: "channel_nearr", caption: "" })); n.VAULT.f.set(`clips/${ID}.mp4`, "x"); const c2 = instagram(zern); await worker.scheduled({ scheduledTime: at("12:01") }, n); assert.equal(c2.length, 0);
});
test("an offer is declared to TikTok", () => { assert.equal(tiktokBody("i", { caption: "try it #ad" }, "u").platforms[0].platformOptions.commercialContentType, "brand_organic"); assert.equal(tiktokBody("i", { caption: "so sad #adventure" }, "u").platforms[0].platformOptions.commercialContentType, undefined); });

// ---- the Mini App
import { createHmac } from "node:crypto";
import { PAGE } from "../src/studio.js";
const BOT = "123:TESTTOKEN", OWNER = "777";
function initData(over = {}, token = BOT) {
  const q = { auth_date: String(Math.floor(Date.now() / 1000) - 5), query_id: "AAE", signature: "third_party", user: JSON.stringify({ id: Number(OWNER), first_name: "Ann & Bo = x" }), ...over };
  const text = Object.entries(q).map(([k, v]) => `${k}=${v}`).sort().join("\n"), key = createHmac("sha256", "WebAppData").update(token).digest();
  return new URLSearchParams({ ...q, hash: createHmac("sha256", key).update(text).digest("hex") }).toString();
}
const STUDIO = (over = {}) => { const e = ENV({ TELEGRAM_BOT_TOKEN: BOT, TELEGRAM_CHAT_ID: OWNER, PREVIEW_ONLY: "true", PUBLISH: "off", ...over }); e.VAULT.f.set("analytics/dashboard.json", JSON.stringify({ version: 1 })); return e; };
const data = (e, raw, o = {}) => worker.fetch(new Request("https://x.example/studio/api/data", { headers: raw ? { Authorization: `tma ${raw}` } : {}, ...o }), e);

test("the Mini App's numbers: only for the owner", async () => {
  const e = STUDIO(), r = await data(e, initData()); assert.equal(r.status, 200); assert.equal(r.headers.get("cache-control"), "no-store"); assert.deepEqual(await r.json(), { version: 1, live: { preview_only: true, publish: false }, guest: false, owner: true });
  assert.equal((await data(e, initData({ user: JSON.stringify({ id: 778 }) }))).status, 403);                       // a real user, but another one
  const now = Math.floor(Date.now() / 1000), good = initData(), bad = [undefined, "", "x", "hash=", initData({}, "123:OTHER"), good.replace("777", "778"), good + "&user=%7B%22id%22%3A777%7D", good.replace(/hash=[^&]+/, "hash=" + "0".repeat(64)), good.replace(/&?hash=[^&]+/, ""), initData({ auth_date: String(now - 13 * 3600) }), initData({ auth_date: String(now + 3600) }), initData({ auth_date: "" }), initData({ user: "no json" }), good + "&hash=" + "0".repeat(64)];
  for (const raw of bad) { const x = await data(e, raw); assert.equal(x.status, 401, String(raw).slice(0, 60)); assert.ok(!(await x.text()).includes("version")); }
  assert.equal((await data(e, good, { method: "POST" })).status, 404);
  assert.equal((await data(STUDIO({ TELEGRAM_BOT_TOKEN: undefined }), good)).status, 401); assert.equal((await data(STUDIO({ TELEGRAM_CHAT_ID: undefined }), good)).status, 403); assert.equal((await data(STUDIO({ TELEGRAM_CHAT_ID: "" }), initData({ user: "{}" }))).status, 403);
  const empty = STUDIO(); empty.VAULT.f.clear(); assert.equal((await data(empty, good)).status, 404); assert.equal(await visitor(e, good, Date.now()), "owner");
});
test("the page: no data in it, a new nonce each time, nothing else opens", async () => {
  const e = STUDIO(), get = (p) => worker.fetch(new Request("https://x.example" + p), e), a = await get("/studio"), b = await get("/studio"), html = await a.text(), csp = a.headers.get("content-security-policy");
  assert.equal(a.status, 200); assert.match(a.headers.get("content-type"), /text\/html/); assert.notEqual(csp, b.headers.get("content-security-policy")); assert.ok(!html.includes("__NONCE__")); assert.ok(html.includes(csp.match(/nonce-(\w+)/)[1])); assert.ok(!html.includes(BOT) && !html.includes(OWNER) && !html.includes("version\""));
  for (const p of ["/studio/", "/studio/api", "/studio/api/data/x", "/analytics/dashboard.json", "/"]) assert.equal((await get(p)).status, 404, p);
  assert.ok(!/innerHTML|insertAdjacentHTML|document\.write/.test(PAGE)); new Function(PAGE.split('<script nonce="__NONCE__">')[1].split("</script>")[0]);
});
test("the Worker stays quiet in Telegram, but a refused login rings", async () => {
  const e = ENV({ TELEGRAM_BOT_TOKEN: BOT, TELEGRAM_CHAT_ID: OWNER }); queued(e); let calls = instagram(good); await step(e, C, ACC, at("12:01")); await step(e, C, ACC, at("12:06")); assert.ok(!calls.some((c) => c.url.includes("api.telegram.org")));
  const f = ENV({ TELEGRAM_BOT_TOKEN: BOT, TELEGRAM_CHAT_ID: OWNER }); queued(f); calls = instagram((u) => u.includes("api.telegram.org") ? {} : { status: 400, body: { error: { code: 190, message: "token expired" } } }); await step(f, C, ACC, at("12:01")); assert.equal(calls.filter((c) => c.url.includes("api.telegram.org")).length, 1);
});
test("a New Year line leaves when its days are over", async () => {
  const wave = "Starting 2027 with 9 hours of screen time already 💀", ask = "My 2027 resolution was less scrolling. It lasted ten minutes 💀", caption = `He fell.\n\n${wave}\n\nfootage: x`;
  assert.equal(settle(caption, Date.parse("2027-01-02T22:59:00Z")), caption); assert.equal(settle(caption, Date.parse("2027-01-02T23:01:00Z")), "He fell.\n\nfootage: x"); assert.equal(settle(undefined, 0), "");
  for (const [day, there] of [["2027-01-02", true], ["2027-01-05", false]]) {
    let e = ENV(); queued(e); e.VAULT.f.set(`queue/${C}/20270110T000000_${ID}.json`, JSON.stringify({ id: ID, channel: C, caption, comment: `Fair?\n\n${ask}` })); let calls = instagram(good);
    await step(e, C, ACC, at("12:01", day)); await step(e, C, ACC, at("12:06", day)); assert.equal(calls[0].form.caption.includes(wave), there); assert.equal(calls.at(-1).form.message, there ? `Fair?\n\n${ask}` : "Fair?");
    e = ENV(); tik(e, ID, { caption }); calls = instagram(zern); await tiktokStep(e, C, Z, at("12:01", day)); assert.equal(JSON.stringify(calls[0].form).includes("2027 with"), there);
  }
});
