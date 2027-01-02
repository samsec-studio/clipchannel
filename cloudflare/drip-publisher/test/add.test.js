import { test } from "node:test";
import assert from "node:assert/strict";
import { ADD_PAGE, add, check } from "../src/add.js";
import worker from "../src/index.js";
const NOW = Date.parse("2027-01-02T10:00:00Z"), YT = "https://youtu.be/QZqOLX2VQy4?t=30", TW = "https://www.twitch.tv/kai/clip/Funny-Name_1", RD = "https://www.reddit.com/r/x/comments/1abcde/title/";
function world(tube = 200, more = {}) {
  const f = new Map(), calls = []; globalThis.fetch = async (u, o) => { calls.push({ url: String(u), ...o }); return String(u).includes("oembed") ? new Response('{"title":"Speed in Dubai"}', { status: tube }) : new Response(null, { status: 204 }); };
  const env = { ...more, VAULT: { async put(k, v) { if (more.broken) throw new Error("down"); f.set(k, v); return {}; }, async get(k) { return f.has(k) ? { json: async () => JSON.parse(f.get(k)) } : null; }, async list({ prefix }) { return { objects: [...f.keys()].filter((k) => k.startsWith(prefix)).map((key) => ({ key })) }; } } };
  return { f, calls, go: async (body, who = "owner") => { const r = await add(new Request("https://x.example/add/api", { method: body ? "POST" : "GET", body: body ? JSON.stringify(body) : undefined }), env, async () => who, NOW); return { status: r.status, ...(await r.json()) }; } };
}
test("only links of the picked platform that the engine can read", () => {
  for (const [p, u, s] of [["youtube", YT, "QZqOLX2VQy4"], ["youtube", ` ${YT} `, "QZqOLX2VQy4"], ["twitch", TW, "Funny-Name_1"], ["reddit", RD, "1abcde"]]) assert.equal(check(p, u).id, s);
  for (const [p, u, why] of [["youtube", TW, /is a Twitch link, but you picked YouTube/], ["twitch", "https://twitch.tv/videos/123", /clips only/], ["youtube", "https://youtube.com/@speed", /one YouTube video/], ["twitch", "https://youtube.com/@speed", /is a YouTube link/], ["youtube", "https://kick.com/adinross/clips/x", /^Kick is not supported/], ["youtube", "https://www.tiktok.com/@a/video/1", /^TikTok is not/], ["reddit", "https://evil.com/reddit.com/comments/1abcde", /not a Reddit link/], ["youtube", "https://notkick.com/a", /not a YouTube link/], ["youtube", "hello", /not a YouTube/], ["youtube", "", /Paste a link/], ["youtube", `${YT} ${TW}`, /one link/], ["youtube", `https://mega.nz/folder/abcdefgh#${"k".repeat(22)}`, /is a Mega link, but you picked YouTube\. Go back and choose Scene pack/], ["drive", YT, /choose Streamer video/], ["mega", "https://gofile.io/d/abc", /^Gofile is not supported. Use a Google Drive/], ["mega", "https://mega.nz/file/abcdefgh", /no key/], ["dropbox", "https://www.dropbox.com/scl/fo/abcdefghijklm/x?rlkey=abcdefghijklm", /not of a folder/], ["drive", "https://mail.google.com/x", /not a Google Drive link/]]) assert.match(check(p, u).no, why, u);
});
test("kept once, with the streamer, for Doomroast", async () => {
  const { f, go, calls } = world(), kept = () => [...f].filter(([k]) => k.startsWith("queue/")).map(([, v]) => JSON.parse(v)), b = { who: "Speed", platform: "youtube", url: YT }; assert.deepEqual(await go(b), { status: 200, ok: true, there: false, title: "Speed in Dubai", now: false, why: "" }); assert.equal((await go(b)).there, true); assert.equal(kept().length, 1);
  const q = kept()[0]; assert.deepEqual([q.who, q.channel, q.service, q.url, q.ref], ["Speed", "channel_doomroast", "youtube", "https://www.youtube.com/watch?v=QZqOLX2VQy4", "QZqOLX2VQy4"]); assert.ok(calls.every((c) => c.url.includes("oembed"))); assert.equal((await go()).waiting, 1);
  await go({ who: "", platform: "twitch", url: TW }); assert.equal("who" in kept()[1], false); for (const x of [null, {}, { ...b, who: "Nobody <b>" }, { ...b, platform: "kick" }, { ...b, platform: "constructor" }]) if (x) assert.equal((await go(x)).status, 400);
});
test("a dead video is refused, a silent YouTube stops nothing, start now says what happened", async () => {
  let w = world(404); const b = { who: "Speed", platform: "youtube", url: YT, now: true }; assert.match((await w.go(b)).no, /private, deleted/); assert.equal(w.f.size, 0); w = world(500); assert.equal((await w.go(b)).ok, true); assert.match((await w.go(b)).why, /not set yet/);
  w = world(200, { GITHUB_DISPATCH_TOKEN: "github_pat_abc" }); assert.equal((await w.go(b)).now, true); assert.match(w.calls.at(-1).url, /youtube_links\.yml\/dispatches$/); assert.equal((await world(200, { broken: true }).go(b)).status, 503);
});
test("only the owner, and a page without data", async () => {
  const w = world(); assert.equal((await w.go({ platform: "youtube", url: YT }, "stranger")).status, 403); assert.equal((await w.go(null, "")).status, 401); assert.equal(w.f.size, 0);
  const r = await worker.fetch(new Request("https://x.example/add"), {}), html = await r.text(); assert.equal(r.status, 200); assert.ok(!html.includes("__NONCE__") && !/innerHTML/.test(html)); new Function(ADD_PAGE.split('<script nonce="__NONCE__">')[1].split("</script>")[0]);
});
test("an exact film and two more for the ending", async () => {
  const A = `https://mega.nz/folder/abcdefgh#${"k".repeat(22)}/file/aaaaaaaa`, D = `https://drive.google.com/file/d/${"d".repeat(33)}/view`, { f, go } = world(), b = { platform: "mega", brand: "lumacue", url: A };
  for (const [ends, why] of [[YT, /^Ending file 1: only a film/], [`${D} x`, /^Ending file 2/], [`${D} ${D}`, /twice/], [`${D} https://mega.nz/folder/abcdefgh#${"k".repeat(22)}`, /^Link 3 is a folder/]]) assert.match((await go({ ...b, ends })).no, why); assert.match((await go({ ...b, brand: "doomroast", ends: D })).no, /Lumacue and NEARR/); assert.equal(f.size, 0);
  assert.equal((await go({ ...b, ends: `${D}\n` })).ok, true); assert.deepEqual(JSON.parse([...f].find(([k]) => k.startsWith("queue/"))[1]).ends, [D]);
});
test("scene packs: every host, for the picked page", async () => {
  const key = "k".repeat(22), L = { drive: "https://drive.google.com/drive/folders/1aaaaaaaaaaaaaaaaaaaaaaa?usp=sharing", mega: `https://mega.nz/folder/abcdefgh#${key}`, mediafire: "https://www.mediafire.com/folder/abc123/x", dropbox: "https://www.dropbox.com/scl/fi/abcdefghijklmno/Scene%201.mp4?rlkey=abcdefghijklmno&dl=0", pixeldrain: "https://pixeldrain.com/l/abcdefgh" }, { f, go, calls } = world();
  for (const [platform, url] of Object.entries(L)) assert.equal((await go({ platform, brand: "nearr", url })).ok, true, platform); const q = [...f].filter(([k]) => k.startsWith("queue/")).map(([, v]) => JSON.parse(v)); assert.equal(q.length, 5); assert.ok(q.every((x) => x.channel === "channel_nearr" && x.service === "pack" && !x.who)); assert.equal(calls.length, 0);
  assert.ok([...f].some(([k, v]) => k.includes("drops_tell") && JSON.parse(v).label === "Dropbox")); for (const b of [{}, { brand: "x" }]) assert.equal((await go({ platform: "mega", url: L.mega, ...b })).status, 400);
});
test("ten links at once, as a trend; one wrong link stops them all", async () => {
  const w = world(200, { GITHUB_DISPATCH_TOKEN: "github_pat_abc" }), L = Array.from({ length: 10 }, (_, i) => `https://youtu.be/abcdefghij${i}`), b = { who: "Speed", platform: "youtube", now: true, trend: true }, kept = () => [...w.f].filter(([k]) => k.startsWith("queue/")).map(([, v]) => JSON.parse(v));
  assert.match((await w.go({ ...b, url: [...L, YT].join("\n") })).no, /^At most 10 .* 11\./); assert.match((await w.go({ ...b, url: `${L[0]}\n${TW}` })).no, /^Link 2: This is a Twitch link/); assert.equal(w.f.size, 0);
  const r = await w.go({ ...b, url: L.join("\n") }); assert.deepEqual([r.ok, r.count, r.now], [true, 10, true]); assert.equal(kept().length, 10); assert.ok(kept().every((q) => q.trend && q.who === "Speed")); assert.equal(w.calls.filter((c) => c.url.includes("dispatches")).length, 1); assert.equal((await world(404).go({ ...b, url: L.join(" ") })).ok, undefined);
});
