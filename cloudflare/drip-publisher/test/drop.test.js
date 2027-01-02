import { test } from "node:test";
import assert from "node:assert/strict";
import worker from "../src/index.js";
import { drop, parse, pasted, read, report } from "../src/drop.js";
import { mac } from "../src/lib.js";
const NOW = Date.parse("2027-01-02T10:00:00Z"), MEGA = `https://mega.nz/folder/abcdefgh#${"k".repeat(22)}`, YT = "https://youtu.be/QZqOLX2VQy4?t=30";
const env = (more = {}) => { const f = new Map(); return { f, down: false, TELEGRAM_BOT_TOKEN: "1:B", TELEGRAM_CHAT_ID: "77", ...more, VAULT: { async put(k, v) { f.set(k, v); return {}; }, async get(k) { return f.has(k) ? { json: async () => JSON.parse(f.get(k)) } : null; }, async delete(k) { f.delete(k); }, async list({ prefix }) { if (more.broken) throw new Error("down"); return { objects: [...f.keys()].filter((k) => k.startsWith(prefix)).map((key) => ({ key })), truncated: false }; } } }; };
const kept = (e) => [...e.f.keys()].filter((k) => k.startsWith("queue/drops/")).length;
const net = (status = 204) => { const calls = []; globalThis.fetch = async (url, o) => { calls.push({ url: String(url), ...o }); return String(url).includes("github") ? new Response(null, { status }) : new Response('{"ok":true,"result":true}'); }; return calls; };

test("which links are read, and as what", () => {
  for (const [u, s] of [[YT, "youtube"], ["https://www.youtube.com/watch?v=QZqOLX2VQy4&list=x", "youtube"], ["https://youtube.com/shorts/QZqOLX2VQy4", "youtube"], ["https://www.twitch.tv/kai/clip/Funny-Name_1", "twitch"], ["https://clips.twitch.tv/FunnyName", "twitch"], ["https://www.reddit.com/r/x/comments/1abcde/title/", "reddit"], [MEGA, "pack"], ["https://www.mediafire.com/folder/abc123/x", "pack"], ["https://drive.google.com/file/d/1aaaaaaaaaaaaaaaaaaaaaaa/view", "pack"]]) assert.equal(read(u)?.service, s, u);
  for (const u of ["https://evil.com/youtube.com/watch?v=QZqOLX2VQy4", "https://mega.nz.evil.com/file/abcdefgh#k", "file:///etc/passwd", "https://a@youtube.com/watch?v=QZqOLX2VQy4", "hello"]) assert.equal(read(u), null, u);
  for (const u of ["https://youtube.com/@speed", "https://twitch.tv/videos/123", "https://reddit.com/r/x/s/AbC", "https://mega.nz/file/abcdefgh"]) assert.ok(read(u).no, u);
});
test("brand and now in any order, the usual brand without one", () => {
  const p = (t) => { const q = parse(t); return [q.brand, q.now]; };
  assert.deepEqual(p(`/drop ${YT}`), ["doomroast", false]); assert.deepEqual(p(`/drop ${MEGA}`), ["lumacue", false]); assert.deepEqual(p(`/drop nearr ${MEGA}`), ["nearr", false]); assert.deepEqual(p(`/drop now ${YT}`), ["doomroast", true]); assert.deepEqual(p(`/drop@samsec_bot NOW Nearr ${MEGA}`), ["nearr", true]); assert.deepEqual(p(`/drop doomroast ${MEGA}`), ["doomroast", false]);
  assert.equal(parse("/dropped x"), null); assert.ok(parse(`/drop nearr ${YT}`).no); assert.ok(parse(`/drop ${YT} ${MEGA}`).no); assert.ok(parse("/drop now").no); assert.ok(parse("/drop").list);
});
test("saved once, answered as the owner asked", async () => {
  net(); const e = env(); assert.equal(await drop(e, `/drop ${MEGA}`, NOW), "Queued for LUMACUE — will harvest next run"); assert.match(await drop(e, `/drop ${MEGA}`, NOW + 5000), /^Already queued/);
  const [k] = e.f.keys(); assert.equal(kept(e), 1); assert.match(k, /^queue\/drops\/20270102T100000-[0-9a-f]{10}\.json$/); assert.equal(JSON.parse(e.f.get(k)).url, MEGA); assert.match(await drop(e, "/drop", NOW), /^1 link waiting/);
});
test("now: starts the harvest, and says so honestly when it cannot", async () => {
  let c = net(); const t = { GITHUB_DISPATCH_TOKEN: " github_pat_abc\r\n" }; assert.equal(await drop(env(t), `/drop now ${YT}`, NOW), "Harvesting now... (DOOMROAST) I tell you here when it is done."); assert.equal(c[0].headers.Authorization, "Bearer github_pat_abc"); assert.match(c[0].url, /youtube_links\.yml\/dispatches$/); assert.deepEqual(JSON.parse(c[0].body), { ref: "main" }); c = net(); await drop(env(t), `/drop now ${MEGA}`, NOW); assert.match(c[0].url, /harvest_vault\.yml\/dispatches$/); assert.deepEqual(JSON.parse(c[0].body), { ref: "main", inputs: { only: "drops" } });
  c = net(); let e = env(); assert.match(await drop(e, `/drop now ${YT}`, NOW), /^Queued for DOOMROAST.*not set yet/); assert.equal(c.length, 0); assert.equal(kept(e), 1);
  net(403); e = env(t); assert.match(await drop(e, `/drop now ${YT}`, NOW), /^Queued.*\(403\)/); assert.equal(kept(e), 1); net(404); assert.match(await drop(env(t), `/drop now ${YT}`, NOW), /\(404\)/); net(500); assert.match(await drop(env(t), `/drop now ${YT}`, NOW), /code 500/); assert.match(await drop(env({ GITHUB_DISPATCH_TOKEN: "x" }), `/drop now ${YT}`, NOW), /not a GitHub token/);
});
test("only the owner's chat, and no silent loss", async () => {
  const send = async (e, chat, text) => worker.fetch(new Request("https://x.example/telegram", { method: "POST", headers: { "X-Telegram-Bot-Api-Secret-Token": await mac("1:B", "clip-drip taps") }, body: JSON.stringify({ update_id: 5, message: { message_id: 1, chat: { id: chat }, text } }) }), e);
  let c = net(), e = env(); await send(e, 88, `/drop ${YT}`); assert.equal(e.f.size, 0); assert.equal(c.length, 0);
  await send(e, 77, `/drop ${YT}`); assert.equal(kept(e), 1); assert.equal(JSON.parse(c[0].body).text, "Queued for DOOMROAST — will harvest next run");
  c = net(); e = env({ broken: true }); await send(e, 77, `/drop ${YT}`); assert.match(JSON.parse(c[0].body).text, /NOT saved/);
});
test("the owner hears what became of a link: once, and also when it did not work this time", async () => {
  net(); const e = env(), said = [], look = (at = NOW + 600e3, ok = true) => report(e, at, async (t, r) => { said.push([t, r]); return ok; }), done = (q) => e.f.set("state/drops_done.json", JSON.stringify([q])), item = () => [...e.f.keys()].find((k) => k.startsWith("queue/")), tells = () => [...e.f.keys()].filter((k) => k.includes("drops_tell")).length;
  await drop(e, `/drop now ${YT}`, NOW, 42); const q = JSON.parse(e.f.get(item())); done({ id: q.id, said: "2 clips stored", at: "2027-01-02T09:00:00Z" }); await look(); assert.equal(said.length, 0);      // the result of an older time
  e.f.set(item(), JSON.stringify({ ...q, last: "YouTube refused this machine", tried: "2027-01-02T10:03:00Z" })); await look(); await look(); assert.equal(said.length, 1); assert.match(said[0][0], /^⏳ Not this time \(YouTube\): YouTube refused this machine\. I kept/); assert.equal(said[0][1], 42);
  e.f.delete(item()); done({ id: q.id, said: "2 clips stored", at: "2027-01-02T16:03:00Z" }); await look(undefined, false); assert.equal(tells(), 1); await look(); await look(); assert.equal(said.length, 3); assert.match(said[2][0], /^✅ Harvest done \(YouTube\): 2 clips stored\./); assert.equal(tells(), 0);
  e.f.delete("state/drops_done.json"); await drop(e, `/drop ${YT}`, NOW); await look(NOW + 9 * 3600e3); assert.equal(said.length, 3); done({ id: q.id, said: "nothing stored: under the score", at: "2027-01-02T16:03:00Z" }); await look(); assert.match(said[3][0], /^❌ .*nothing was kept: under the score\.$/); await drop(e, `/drop now ${YT}`, Date.parse("2027-01-03T10:00:00Z")); await look(Date.parse("2027-01-03T15:00:00Z")); assert.match(said[4][0], /did not finish/);
});
test("links pasted without a command: kept, started once, one message for all", async () => {
  const T = { GITHUB_DISPATCH_TOKEN: "github_pat_abc" }, L = Array.from({ length: 12 }, (_, i) => `https://youtu.be/abcdefghi${10 + i}`), send = async (e, text) => worker.fetch(new Request("https://x.example/telegram", { method: "POST", headers: { "X-Telegram-Bot-Api-Secret-Token": await mac("1:B", "clip-drip taps") }, body: JSON.stringify({ update_id: 5, message: { message_id: 9, date: NOW / 1000, chat: { id: 77 }, text } }) }), e);
  let c = net(), e = env(T); await send(e, `trend\n1. ${L.slice(0, 3).join("\n2. ")}\nhttps://kick.com/a/b`); const item = () => [...e.f].filter(([k]) => k.startsWith("queue/drops/")).map(([k, v]) => [k, JSON.parse(v)]); assert.equal(item().length, 3); assert.ok(item().every(([, q]) => q.trend)); assert.equal(c.filter((q) => q.url.includes("youtube_links")).length, 1);
  const text = JSON.parse(c.at(-1).body).text; assert.match(text, /^📥 3 links for DOOMROAST, as a trend\. Harvesting now/); assert.match(text, /1 not taken/); const said = [], look = () => report(e, Date.now() + 600e3, async (t, r) => { said.push([t, r]); return true; }), at = new Date(Date.now() + 300e3).toISOString(), [[k0, a], [k1, b], [k2, d]] = item();
  await look(); assert.equal(said.length, 0); e.f.delete(k0); e.f.delete(k1); e.f.set("state/drops_done.json", JSON.stringify([{ id: a.id, said: "2 clips stored", at }, { id: b.id, said: "nothing stored: only talk", at }])); await look(); assert.equal(said.length, 0); e.f.set(k2, JSON.stringify({ ...d, last: "YouTube refused this machine today", tried: at })); await look(); await look();
  assert.equal(said.length, 1); assert.equal(said[0][1], 9); assert.match(said[0][0], /^✅ 3 links: 2 clips stored\.\n• 1 link brought footage\. They are edited before.*\n• 1 gave nothing: only talk\n• 1 wait for the next harvest: YouTube refused/); e.f.delete(k2); e.f.set("state/drops_done.json", JSON.stringify([{ id: d.id, said: "1 clip stored", at }])); await look(); assert.equal(said.length, 2); assert.equal([...e.f.keys()].filter((k) => k.includes("tell")).length, 0);
  e = env(T); c = net(); await send(e, L.join(" ")); assert.equal(item().length, 10); assert.match(JSON.parse(c.at(-1).body).text, /Only 10 at a time: 2 left out/); e = env(T); c = net(); e.f.set("state/learn.json", JSON.stringify({ until: NOW / 1000 + 60 })); await send(e, L[0]); assert.equal(item().length, 0); assert.ok([...e.f.keys()].some((k) => k.startsWith("inbox/")));
  for (const t of ["hello", "see example.com/x", `/learn doomroast ${L[0]}`, MEGA]) assert.equal(pasted(t), null, t); assert.ok(pasted("/yt"));
});
