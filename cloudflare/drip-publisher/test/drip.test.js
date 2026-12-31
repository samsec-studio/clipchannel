import { test } from "node:test";
import assert from "node:assert/strict";
import worker, { due, step, link } from "../src/index.js";

const C = "channel_doomroast", ID = "0123456789abcdef", ACC = { ig_id: "1", token: "SECRETTOKEN" };
const at = (hhmm, day = "2027-01-10") => Date.parse(`${day}T${hhmm}:00Z`) - 3600e3;      // West Africa Time
const ENV = (over = {}) => ({ PREVIEW_ONLY: "false", PUBLISH: "on", SLOTS: "08:00,12:00,15:00,18:00,21:00", UTC_OFFSET: "1", WARM_DAYS: "7", PUBLIC_URL: "https://x.example", LINK_KEY: "k", VAULT: bucket(), ...over });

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

test("two slots in the first week, five after it", () => {
  const e = ENV(); assert.equal(due(at("08:05"), e, {}), null); assert.equal(due(at("12:05"), e, {}).slot, "12:00"); assert.equal(due(at("18:59"), e, {}).slot, "18:00"); assert.equal(due(at("19:01"), e, {}), null);
  const first = "2027-01-01T00:00:00Z"; for (const s of ["08:00", "12:00", "15:00", "18:00", "21:00"]) assert.equal(due(at(s), e, { first }).slot, s);
  assert.equal(due(at("12:05"), e, { first, day: "2027-01-10", used: ["12:00"] }), null); assert.equal(due(at("12:05"), e, { first, day: "2027-01-09", used: ["12:00"] }).slot, "12:00");
});
test("one clip: started, then posted, with its cover", async () => {
  const e = ENV(); queued(e); const calls = instagram(good);
  assert.equal(await step(e, C, ACC, at("12:01")), "started"); assert.equal(calls[0].form.thumb_offset, "8400"); assert.equal(calls[0].form.media_type, "REELS"); assert.match(calls[0].form.video_url, /^https:\/\/x\.example\/v\/0123456789abcdef\.mp4\?e=\d+&s=[0-9a-f]{64}$/);
  assert.equal(await step(e, C, ACC, at("12:06")), "posted"); assert.ok(e.VAULT.f.has(`posted/${C}/${ID}.json`)); assert.ok(!e.VAULT.f.has(`clips/${ID}.mp4`)); assert.equal(state(e).pending, null); assert.ok(state(e).first);
  assert.equal(await step(e, C, ACC, at("12:11")), "no slot now"); assert.ok(calls.every((c) => !c.url.includes("SECRETTOKEN")));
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
  assert.ok(e.VAULT.f.has(`posted/${C}/${ID}.json`)); assert.equal(state(e).pending, null); assert.equal(await step(e, C, ACC, at("12:11")), "no slot now");
});
