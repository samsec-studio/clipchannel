import { test } from "node:test";
import assert from "node:assert/strict";
import worker, { step, held } from "../src/index.js";
import { engage, genuine, fit } from "../src/engage.js";

const C = "channel_doomroast", T0 = Date.parse("2027-01-10T11:35:00Z"), min = (m) => T0 + m * 60e3;
const IG = { ig_id: "1", token: "IGSECRET" }, TT = { key: "ZSECRET", id: "acc1" }, YT = () => ({ client_id: "ci", client_secret: "GSECRET", refresh_token: "RSECRET" });
function bucket(files = {}) {
  const f = new Map(Object.entries(files).map(([k, v]) => [k, JSON.stringify(v)])), tags = new Map(); let n = 0;
  const obj = (k) => ({ etag: tags.get(k) || "t0", json: async () => JSON.parse(f.get(k)) });
  return { f, async get(k) { return f.has(k) ? obj(k) : null; }, async head(k) { return f.has(k) ? obj(k) : null; }, async delete(k) { for (const x of [k].flat()) f.delete(x); },
    async put(k, v, o = {}) { const w = o.onlyIf; if (w?.etagMatches && w.etagMatches !== (tags.get(k) || "t0")) return null; if (w instanceof Headers && f.has(k)) return null; f.set(k, v); tags.set(k, `e${++n}`); return { etag: `e${n}` }; },
    async list({ prefix, limit }) { return { objects: [...f.keys()].filter((k) => k.startsWith(prefix)).sort().slice(0, limit).map((key) => ({ key })) }; } };
}
const at = new Date(T0).toISOString(), hook = "bro really thought he won";
const ENV = (over = {}) => ({ PREVIEW_ONLY: "false", PUBLISH: "on", REPLIES: "on", OPENAI_API_KEY: "OSECRET", SLOTS: "09:00,12:30,16:00,19:30,22:00", UTC_OFFSET: "1", FULL_FROM: "2027-01-05",
  VAULT: bucket({ [`state/drip_${C}.json`]: { first: at, last: { id: "M1", at, hook } }, [`state/tiktok_${C}.json`]: { last: { id: "Z1", at, hook } }, [`state/live_youtube_${C}.json`]: [{ id: "Y1", at, hook }] }), ...over });
const seen = (env, k) => env.VAULT.f.has(k) ? JSON.parse(env.VAULT.f.get(k)) : null;
/** The outside world. say(comments) gives the model's drafts. */
function world({ ig = [], tt = [], yt = [], say, fail = {} } = {}) {
  const calls = []; let line = 0;
  globalThis.fetch = async (url, o = {}) => {
    url = String(url); const body = o.body instanceof URLSearchParams ? Object.fromEntries(o.body) : o.body ? JSON.parse(o.body) : null; calls.push({ url, body, method: o.method || "GET" });
    const no = Object.entries(fail).find(([k]) => url.includes(k)); if (no) { if (no[1] === 0) throw new Error("cut"); return new Response(JSON.stringify({ error: { message: "no", code: "x" } }), { status: no[1] }); }
    const give = (x) => new Response(JSON.stringify(x));
    if (url.includes("openai.com")) { const d = JSON.parse(body.messages[0].content.split("\n").find((l) => l.startsWith('{"line_on'))); return give({ choices: [{ message: { content: JSON.stringify({ replies: d.comments.map((c) => ({ n: c.n, reply: say ? say(c) : `the pause at second ${++line} got me too` })) }) } }] }); }
    if (url.includes("oauth2")) return give({ access_token: "ya" });
    if (url.includes("/insights")) return give({ data: [{ name: "views", values: [{ value: 321 }] }] });
    if (url.includes("/videos?")) return give({ items: [{ statistics: { viewCount: "77" } }] });
    if (o.method === "POST") return give({ id: "R" });
    return give(url.includes("graph.facebook") ? { data: ig } : url.includes("zernio") ? { data: tt } : { items: yt });
  };
  calls.sent = () => calls.filter((c) => c.method === "POST" && !/openai|oauth2/.test(c.url)); return calls;
}
const viewer = (n, text = `why did he stop at number ${n}`, more = {}) => ({ id: `c${n}`, text, username: `viewer${n}`, timestamp: at, like_count: n, ...more });

test("which comments are genuine", () => {
  for (const s of ["why did he do that", "bro was NOT ready 😭", "the way she looked at him", "nah this is wild"]) assert.ok(genuine(s), s);
  for (const s of ["", "😭😭😭", "first", "check my channel please", "go to cheap-views.com now", "https://x.y hi there", "hey @someone look here", "dm me for promo", "call me +44 7700 900 123 now", "my dad passed away last week", "is this a bot replying", "are you AI or what", "loooooooooooool haha", "x".repeat(300), "c h e a p www.a.b", "bitcoin made me rich"]) assert.ok(!genuine(s), s);
});
test("which drafts may go out", () => {
  assert.equal(fit("“the pause got me too”"), "the pause got me too"); assert.equal(fit("one two three four five six seven eight nine ten eleven"), "one two three four five six seven eight nine ten eleven");
  for (const s of ["one two three four five six seven eight nine ten eleven twelve", "yes", "link in bio for more", "follow us for part 2", "i am a real person", "no bot here friend", "that is some shit", "see it at x.com now", "wow 😭😭 so good", null, 7, "thanks @viewer that helps"]) assert.equal(fit(s), "", String(s));
  assert.equal(fit("The pause got me too!", ["the pause got me too"]), "");      // never the same line twice on one account
});
test("all three platforms: two replies a look, five in all, each comment once", async () => {
  const L = [1, 2, 3, 4, 5, 6, 7].map((n) => viewer(n)), e = ENV(), calls = world({ ig: L, tt: L.map((c) => ({ id: `acc1:77:${c.id}`, message: c.text, createdTime: at, from: { isOwner: false }, likeCount: c.like_count, replies: [] })), yt: L.map((c) => ({ id: c.id, snippet: { channelId: "UCme", canReply: true, topLevelComment: { snippet: { textDisplay: c.text, likeCount: c.like_count, publishedAt: at, authorChannelId: { value: "UCx" } } } } })) });
  for (const m of [5, 10, 14]) await engage(e, C, { instagram: IG, tiktok: TT, youtube: YT() }, min(m)); assert.equal(calls.length, 0);      // too early: nothing is even read
  let before = 0; for (const m of [15, 20, 25, 30, 35, 40, 45, 50]) { await engage(e, C, { instagram: IG, tiktok: TT, youtube: YT() }, min(m)); assert.ok(calls.sent().length - before <= 6); before = calls.sent().length; }
  const s = calls.sent(), of = (x) => s.filter((c) => c.url.includes(x)); assert.deepEqual(["graph.facebook", "zernio", "googleapis"].map((x) => of(x).length), [5, 5, 5]);
  assert.equal(of("graph.facebook")[0].url.split("v27.0/")[1], "c7/replies"); assert.equal(new Set(of("graph.facebook").map((c) => c.url)).size, 5);      // the most liked one first
  assert.match(of("zernio")[0].url, /\/comments\/acc1%3A77%3Ac7\/replies$/); assert.equal(typeof of("zernio")[0].body.text, "string"); assert.equal(of("googleapis")[0].body.snippet.parentId, "c7");
  assert.ok(calls.every((c) => !/SECRET/.test(c.url))); assert.ok(!calls.filter((c) => c.url.includes("openai")).some((c) => /viewer\d/.test(JSON.stringify(c.body))));      // no name goes to the AI
});
test("ours, answered, hidden and spam comments are left alone", async () => {
  const e = ENV(), calls = world({ ig: [viewer(1, undefined, { username: "doomroast.clips" }), viewer(2, undefined, { from: { id: "1" } }), viewer(3, undefined, { hidden: true }), viewer(4, undefined, { replies: { data: [{ username: "doomroast.clips" }] } }), viewer(5, "get rich with crypto today"), viewer(6, undefined, { username: undefined })] });
  await engage(e, C, { instagram: IG }, min(20)); assert.equal(calls.sent().length, 0); assert.ok(!calls.some((c) => c.url.includes("openai")));
});
test("locked, switched off, no key, a silent or a bad brain: nobody gets a reply", async () => {
  const L = { ig: [viewer(1), viewer(2)] };
  for (const v of ["true", "", undefined, "False"]) { const c = world(L); await engage(ENV({ PREVIEW_ONLY: v }), C, { instagram: IG }, min(20)); await worker.scheduled({ scheduledTime: min(20) }, ENV({ PREVIEW_ONLY: v, IG_ACCOUNTS_JSON: JSON.stringify({ [C]: IG }) })); assert.equal(c.length, 0); }
  let c = world(L); await engage(ENV({ REPLIES: "off" }), C, { instagram: IG }, min(20)); assert.equal(c.length, 0);
  c = world(L); await engage(ENV({ OPENAI_API_KEY: undefined }), C, { instagram: IG }, min(20)); assert.equal(c.sent().length, 0);
  c = world({ ...L, fail: { "openai.com": 500 } }); await engage(ENV(), C, { instagram: IG }, min(20)); assert.equal(c.sent().length, 0);
  c = world({ ...L, say: () => "check the link in our bio" }); await engage(ENV(), C, { instagram: IG }, min(20)); assert.equal(c.sent().length, 0);
});
test("no answer after sending: that comment is never answered again; a refusal stops the post", async () => {
  let e = ENV(), c = world({ ig: [viewer(1)], fail: { "/replies": 0 } }); for (const m of [20, 25, 30]) await engage(e, C, { instagram: IG }, min(m)); assert.equal(c.filter((x) => /c1\/replies/.test(x.url)).length, 1);
  e = ENV(); c = world({ ig: [viewer(1), viewer(2)], fail: { "/replies": 403 } }); for (const m of [20, 25]) await engage(e, C, { instagram: IG }, min(m)); assert.equal(c.filter((x) => /\/replies$/.test(x.url)).length, 1); assert.equal(seen(e, `state/replies_instagram_${C}.json`).stop, true);
});
test("two looks at once: one reply", async () => {
  const e = ENV(), c = world({ ig: [viewer(1)] }); await Promise.all([engage(e, C, { instagram: IG }, min(20)), engage(e, C, { instagram: IG }, min(20))]); assert.equal(c.sent().length, 1);
});
test("one platform down does not stop the others", async () => {
  const e = ENV(), c = world({ ig: [viewer(1)], yt: [], fail: { zernio: 500 } }); await engage(e, C, { instagram: IG, tiktok: TT, youtube: YT() }, min(20)); assert.equal(c.sent().length, 1); assert.ok(c.some((x) => x.url.includes("commentThreads")));
});
test("the views of the first hour, once", async () => {
  const e = ENV(), c = world(); for (const m of [55, 60, 65, 185]) await engage(e, C, { instagram: IG, tiktok: TT, youtube: YT() }, min(m));
  assert.deepEqual(seen(e, `state/hour1_instagram_${C}.json`), { M1: { views: 321, minutes: 60, at } }); assert.equal(seen(e, `state/hour1_youtube_${C}.json`).Y1.views, 77); assert.equal(c.filter((x) => x.url.includes("insights")).length, 1); assert.equal(c.sent().length, 0);
});
test("the post that just went live is remembered for the replies", async () => {
  const e = ENV({ PUBLIC_URL: "https://x.example", LINK_KEY: "k" }), id = "0123456789abcdef"; e.VAULT.f.clear(); e.VAULT.f.set(`queue/${C}/1_${id}.json`, JSON.stringify({ id, channel: C, caption: "hi", features: { hook } })); e.VAULT.f.set(`clips/${id}.mp4`, "x");
  globalThis.fetch = async (u) => new Response(JSON.stringify(String(u).includes("media_publish") ? { id: "M9" } : String(u).includes("status_code") ? { status_code: "FINISHED" } : { id: "BOX" }));
  await step(e, C, IG, min(0)); assert.equal(await step(e, C, IG, min(5)), "posted"); assert.deepEqual(seen(e, `state/drip_${C}.json`).last, { id: "M9", at: new Date(min(5)).toISOString(), hook });
});

const order = ["19:30", "22:00", "12:30", "09:00", "16:00"], first = "2026-12-01T00:00:00Z", env = ENV();
const pick = (day, waiting, st = { first }, o = order) => { let used = []; for (const slot of ["09:00", "12:30", "16:00", "19:30", "22:00"]) if (waiting > used.length && !held(Date.parse(`${day}T12:00:00Z`), env, st, o, waiting - used.length, { day, slot, used })) used.push(slot); return used; };
test("few clips go to the strongest hours, enough clips use them all", () => {
  const day = "2027-01-11"; assert.notEqual(Math.floor(Date.parse(day) / 864e5) % 5, 0);
  assert.deepEqual([1, 2, 3, 5, 9].map((n) => pick(day, n)), [["19:30"], ["19:30", "22:00"], ["12:30", "19:30", "22:00"], ["09:00", "12:30", "16:00", "19:30", "22:00"], ["09:00", "12:30", "16:00", "19:30", "22:00"]]);
  assert.deepEqual(pick(day, 1, { first }, null), ["09:00"]); assert.equal(held(Date.parse(`${day}T12:00:00Z`), ENV({ FULL_FROM: "2027-01-12" }), {}, order, 1, { day, slot: "12:30", used: [] }), false);      // no plan yet, or the warm-up: as before
  const days = [0, 1, 2, 3, 4].map((i) => new Date(Date.parse(day) + i * 864e5).toISOString().slice(0, 10)); assert.equal(days.filter((d) => pick(d, 1)[0] === "09:00").length, 1);      // one day in five is for the other hours
});
test("the plan is read from the vault; an old one does not count", async () => {
  const id = "0123456789abcdef", make = (updated) => { const e = ENV({ PUBLIC_URL: "https://x.example", LINK_KEY: "k" }); e.VAULT.f.clear(); e.VAULT.f.set(`state/drip_${C}.json`, JSON.stringify({ first })); e.VAULT.f.set("state/slot_plan.json", JSON.stringify({ updated, channels: { [C]: { order } } })); e.VAULT.f.set(`queue/${C}/1_${id}.json`, JSON.stringify({ id, channel: C, caption: "hi" })); e.VAULT.f.set(`clips/${id}.mp4`, "x"); return e; };
  world(); const nine = Date.parse("2027-01-11T08:05:00Z"); let e = make("2027-01-11T04:00:00Z"); assert.equal(await step(e, C, IG, nine), "waits for a stronger hour today"); assert.equal(await step(e, C, IG, Date.parse("2027-01-11T18:35:00Z")), "started");
  assert.equal(await step(make("2026-12-20T04:00:00Z"), C, IG, nine), "started");
});
