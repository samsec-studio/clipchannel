import test from "node:test";
import assert from "node:assert/strict";
import { createHmac } from "node:crypto";
import worker from "../src/index.js";
import { VAULT_PAGE, inside } from "../src/vault.js";
const BOT = "123:TESTTOKEN", OWNER = "777", D = "channel_doomroast", N = "channel_nearr", A = "a".repeat(16), B = "b".repeat(16), X = "c".repeat(16), bytes = (s) => new TextEncoder().encode(s);
const signed = (id = OWNER) => { const q = { auth_date: String(Math.floor(Date.now() / 1000) - 5), user: JSON.stringify({ id: Number(id) }) }, t = Object.entries(q).map(([k, v]) => `${k}=${v}`).sort().join("\n"), key = createHmac("sha256", "WebAppData").update(BOT).digest(); return new URLSearchParams({ ...q, hash: createHmac("sha256", key).update(t).digest("hex") }).toString(); };
function tar(files) {
  const parts = []; for (const [name, body, type = "0"] of files) { const h = new Uint8Array(512), put = (s, at) => h.set(bytes(s), at); put(name.slice(0, 100), 0); put(body.length.toString(8).padStart(11, "0"), 124); put(type, 156); put("ustar", 257); parts.push(h, body, new Uint8Array((512 - body.length % 512) % 512)); }
  parts.push(new Uint8Array(1024)); const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0)); let at = 0; for (const p of parts) { out.set(p, at); at += p.length; } return out;
}
/** A bucket that fails the test the moment anything is written or deleted. */
function bucket(files) {
  const f = new Map(Object.entries(files).map(([k, v]) => [k, typeof v === "string" ? bytes(v) : v instanceof Uint8Array ? v : bytes(JSON.stringify(v))])), never = () => { throw new Error("READ ONLY"); }, uploaded = new Date("2027-01-01T20:00:00Z");
  const obj = (k, r) => { const all = f.get(k), b = r ? all.slice(r.offset, r.offset + r.length) : all; if (r && r.offset >= all.length) throw new Error("range"); return { size: all.length, uploaded, body: b, arrayBuffer: async () => b.buffer.slice(b.byteOffset, b.byteOffset + b.length), json: async () => JSON.parse(new TextDecoder().decode(all)) }; };
  return { put: never, delete: never, createMultipartUpload: never, async get(k, o = {}) { return f.has(k) ? obj(k, o.range) : null; }, async head(k) { return f.has(k) ? obj(k) : null; },
    async list({ prefix, delimiter, cursor }) { const K = [...f.keys()].filter((k) => k.startsWith(prefix)).sort(), deep = (k) => delimiter && k.slice(prefix.length).includes(delimiter), L = K.filter((k) => !deep(k)), from = Number(cursor || 0);
      return { objects: L.slice(from, from + 2).map((key) => ({ key, size: f.get(key).length, uploaded })), delimitedPrefixes: from ? [] : [...new Set(K.filter(deep).map((k) => prefix + k.slice(prefix.length).split(delimiter)[0] + delimiter))], truncated: from + 2 < L.length, cursor: String(from + 2) }; } };
}
const SCENES = `raw/${N}/shots/pack_a1/`, PACK = `raw/${D}/${X}.tar`, LONG = "temp/" + "x".repeat(120) + ".mp4";
const ENV = (over = {}) => ({ TELEGRAM_BOT_TOKEN: BOT, TELEGRAM_CHAT_ID: OWNER, LINK_KEY: "k", PUBLIC_URL: "https://x.example", VAULT: bucket({
  [`clips/${A}.mp4`]: "0123456789", [`clips/${A}.json`]: { title: "Waits", channel: D }, [`clips/${B}.mp4`]: "abc", [`clips/${B}.json`]: { title: "Goes out", channel: N }, [`clips/${X}.mp4`]: "abc", [`clips/${X}.json`]: { title: "Old", channel: D }, [`taps/${X}.json`]: {}, [`taps/${B}.json`]: {}, [`queue/${N}/20270101T000000_${B}.json`]: {}, [`tiktok/${N}/20270101T000000_${B}.json`]: {},
  [PACK]: tar([["plan.json", bytes(JSON.stringify({ title: "He \"won\"", source_channel: "Speed" }))], ["a/song.mp3", bytes("SONG")], ["././@LongLink", bytes(LONG + "\0"), "L"], ["temp/cut", bytes("VIDEOBYTES")], ["work/x.json", bytes("{}")]]),
  [`${SCENES}index.json`]: { title: "Rain", credit: "@maker", shots: [{ file: "00.mp4", seconds: 2.4, feeling: "calm", frame: "chest" }] }, [`${SCENES}00.mp4`]: "s0", "audio-library/songs/phonk_hype/s.mp3": "song", "audio-library/library.json": { tracks: {} },
  [`published/tiktok/${D}/${A}.json`]: { url: "https://www.tiktok.com/@x/video/1", posted: "2027-01-01T19:00:00Z", features: { hook: "Hook" } }, "analytics/dashboard.json": { vault: { bytes: 7, limit: 9 } }, "state/secret.json": { no: 1 } }), ...over });
const ask = (e, p, raw = signed(), o = {}) => worker.fetch(new Request("https://x.example" + p, { ...o, headers: { ...(raw ? { Authorization: `tma ${raw}` } : {}), ...o.headers } }), e), list = async (e, tab, group) => (await ask(e, `/vault/api/list?tab=${tab}&group=${group}`)).json(), groups = async (e, tab) => (await (await ask(e, `/vault/api/groups?tab=${tab}`)).json()).groups.map((g) => [g.id, g.count]);

test("only the owner gets a list, and nothing but GET", async () => {
  const e = ENV(); for (const p of ["/vault/api/home", "/vault/api/groups?tab=clips", "/vault/api/list?tab=clips&group=scheduled", "/vault/api/songs", `/vault/api/open?key=${PACK}`]) { assert.equal((await ask(e, p)).status, 200, p); assert.equal((await ask(e, p, "")).status, 401); assert.equal((await ask(e, p, "x")).status, 401); assert.equal((await ask(e, p, signed(778))).status, 403); for (const method of ["POST", "DELETE", "PUT"]) assert.equal((await ask(e, p, signed(), { method })).status, 404); }
  assert.equal((await ask(ENV({ LINK_KEY: undefined }), "/vault/api/list?tab=clips")).status, 503); for (const t of ["", "x", "constructor", "__proto__"]) assert.equal((await ask(e, `/vault/api/list?tab=${t}`)).status, 404);
});
test("clips: scheduled first, then those that wait for a tap", async () => {
  const e = ENV(), d = await list(e, "clips", "scheduled"); assert.deepEqual(await groups(e, "clips"), [["scheduled", 1], ["waiting_for_your_tap", 1], ["not_scheduled", 1]]); assert.deepEqual(d.items.map((q) => [q.title, q.note]), [["Goes out", "NEARR · Instagram, TikTok"]]); assert.equal((await list(e, "clips", "waiting_for_your_tap")).items[0].title, "Waits"); assert.equal((await list(e, "clips", "x")).total, 0);
  assert.deepEqual(await (await ask(e, "/vault/api/home")).json(), { folders: { clips: 3, raw: 1, scenes: 1, masters: 0, songs: 1, posted: 1 }, bytes: 7, limit: 9 });
});
test("a package is looked into without unpacking it, and its video plays in parts", async () => {
  const e = ENV(), d = await list(e, "raw", "doomroast"); assert.equal(d.items[0].title, "He \"won\""); assert.equal(d.items[0].note, "Speed"); assert.equal((await inside(e.VAULT, PACK))[2].name, LONG);
  const L = (await (await ask(e, `/vault/api/open?key=${PACK}`)).json()).items; assert.deepEqual(L.map((q) => [q.title, q.sound]), [["Video 1", false], ["Its song", true], ["Its finished clip", undefined]]);
  const get = (range, o) => ask(e, L[0].url, "", { ...o, headers: range ? { range } : {} }); let r = await get(); assert.equal(r.status, 200); assert.equal(await r.text(), "VIDEOBYTES"); assert.equal(r.headers.get("content-type"), "video/mp4");
  r = await get("bytes=2-4"); assert.equal(r.status, 206); assert.equal(await r.text(), "DEO"); assert.equal(r.headers.get("content-range"), "bytes 2-4/10"); assert.equal(await (await get("bytes=-3")).text(), "TES"); assert.equal(await (await get("bytes=8-999")).text(), "ES"); assert.equal((await get("bytes=10-")).status, 416);
  r = await get("", { method: "HEAD" }); assert.equal(r.headers.get("content-length"), "10"); assert.equal(await r.text(), "");
});
test("a link plays only its own file, and not for ever", async () => {
  const e = ENV(), u = new URL((await list(e, "clips", "waiting_for_your_tap")).items[0].url, "https://x.example"), go = (c) => { const v = new URL(u); for (const [k, x] of Object.entries(c)) v.searchParams.set(k, x); return ask(e, v.pathname + v.search, ""); };
  assert.equal(await (await go({})).text(), "0123456789"); for (const c of [{ k: "state/secret.json" }, { k: PACK }, { o: "1" }, { n: "5" }, { e: "9999999999" }, { s: "" }]) assert.equal((await go(c)).status, 404, JSON.stringify(c));
  const old = Math.floor(Date.now() / 1000) - 1, mac = (t) => createHmac("sha256", "k").update(t).digest("hex"); assert.equal((await go({ e: old, s: mac(`vault|clips/${A}.mp4|0|10|${old}`) })).status, 404);
  const e2 = old + 999; assert.equal((await go({ k: "state/secret.json", n: "8", e: e2, s: mac(`vault|state/secret.json|0|8|${e2}`) })).status, 404);                     // even signed: that folder is never shown
});
test("scene packs, songs and posted clips; other folders do not open", async () => {
  const e = ENV(), s = (await list(e, "scenes", "nearr")).items[0]; assert.equal(s.title, "Rain"); assert.equal(s.note, "1 scene · @maker"); const L = (await (await ask(e, `/vault/api/open?key=${s.open}`)).json()).items; assert.equal(L[0].note, "2.4 s · calm · chest"); assert.equal(await (await ask(e, L[0].url, "")).text(), "s0");
  const song = (await list(e, "songs", "phonk_hype")).items[0]; assert.equal(song.sound, true); assert.equal(await (await ask(e, song.url, "")).text(), "song"); assert.deepEqual((await list(e, "posted", "doomroast")).items.map((q) => [q.title, q.note, q.link]), [["Hook", "TikTok", "https://www.tiktok.com/@x/video/1"]]);
  for (const k of ["state/", "state/secret.json", "raw/../state/secret.json", `queue/${N}/`, `raw/${N}/shots/../../`, ""]) assert.equal((await ask(e, `/vault/api/open?key=${encodeURIComponent(k)}`)).status, 404, k);
});
test("one clip ties it all together: video, times, views, song, footage", async () => {
  const e = ENV({ WARM_SLOTS: "12:30,19:30", FULL_FROM: "2099-01-01", UTC_OFFSET: "1" }), K = "d".repeat(16), F = new Map(Object.entries({
    [`clips/${K}.mp4`]: "abc", [`clips/${K}.json`]: { id: K, title: "Tied", channel: D, caption: "Hi\nTrack: Airfox - NEXT!", features: { song: "s", source_channel: "Speed", length: 13.4 } }, [`taps/${K}.json`]: {}, [`queue/${D}/20270101T000000_${K}.json`]: {}, [`youtube/${D}/20270101T000000_${K}.json`]: {}, [`masters/${D}/${K}.tar`]: "x",
    [`published/tiktok/${D}/${K}.json`]: { id: K, video: "99", url: "https://www.tiktok.com/@x/video/99", posted: new Date(Date.now() - 600e3).toISOString(), features: { hook: "Tied" } }, "analytics/dashboard.json": { clips: [{ brand: "doomroast", platform: "tiktok", url: "https://www.tiktok.com/@x/video/99?utm=1", hook: "Tied", views: 57 }] } }).map(([k, v]) => [k, bytes(typeof v === "string" ? v : JSON.stringify(v))]));
  const old = e.VAULT, obj = (k) => ({ size: F.get(k).length, body: F.get(k), json: async () => JSON.parse(new TextDecoder().decode(F.get(k))) }); e.VAULT = { ...old, get: async (k, o) => F.has(k) ? obj(k) : old.get(k, o), head: async (k) => F.has(k) ? obj(k) : old.head(k), list: async (o) => { const r = await old.list(o); if (!o.cursor) r.objects.push(...[...F.keys()].filter((k) => k.startsWith(o.prefix)).map((key) => ({ key, size: F.get(key).length, uploaded: new Date() }))); return r; } };
  const get = async (p) => { const r = await ask(e, p); return [r.status, await r.json()]; }, [, c] = await get(`/vault/api/clip?id=${K}`); assert.equal(c.state, "scheduled"); assert.deepEqual(c.posted.map((p) => [p.where, p.views]), [["TikTok", 57]]); assert.deepEqual(c.waits.map((w) => w.where), ["Instagram", "YouTube"]);
  const gap = (Date.parse(c.waits[1].at) - Date.parse(c.waits[0].at)) / 36e5; assert.ok(Math.abs(gap - 2) < .01); assert.equal(c.song.title, "Airfox - NEXT!"); assert.equal(await (await ask(e, c.song.url, "")).text(), "song"); assert.equal(c.pack, `masters/${D}/${K}.tar`); assert.equal(c.by, "Speed");
  assert.deepEqual((await get("/vault/api/used?file=s.mp3"))[1].items.map((q) => q.clip), [K]); assert.equal((await get(`/vault/api/find?brand=doomroast&url=${encodeURIComponent("https://www.tiktok.com/@x/video/99?utm=1")}`))[1].clip, K); assert.equal((await get("/vault/api/find?brand=doomroast&url=https://www.tiktok.com/@x/video/5"))[0], 404); assert.equal((await get("/vault/api/find?brand=../state&url=x"))[0], 404);
  const N_ = (await get("/vault/api/next"))[1].items, b = N_.filter((q) => q.clip === B); assert.deepEqual(b.map((q) => q.where), ["TikTok", "Instagram"]); assert.match(b[0].at, /T(11|18):30:00/); assert.equal(Date.parse(b[1].at) - Date.parse(b[0].at), 2 * 36e5); assert.deepEqual(N_.map((q) => q.at), N_.map((q) => q.at).sort());
  assert.equal((await get(`/vault/api/clip?id=${A}`))[1].state, "posted"); assert.equal((await get(`/vault/api/clip?id=${"e".repeat(16)}`))[0], 404); assert.equal((await get("/vault/api/clip?id=../x"))[0], 404); for (const p of ["next", `clip?id=${K}`, "find?brand=doomroast", "used?file=s"]) assert.equal((await ask(e, `/vault/api/${p}`, "")).status, 401);
});
test("the vault's own addresses still write nothing; the tap address takes only the owner's POST", async () => {
  const e = ENV({ PREVIEW_ONLY: "false" }), go = (raw, body, method = "POST") => ask(e, "/vault/api/tap", raw, { method, ...(method === "POST" ? { body: JSON.stringify(body) } : {}) }), ok = { clip: A, do: "approve" };      // this bucket throws on every write, so a request that got through would answer 503
  assert.equal((await go("", ok)).status, 401); assert.equal((await go("x", ok)).status, 401); assert.equal((await go(signed(778), ok)).status, 403); assert.equal((await go(signed(), ok, "GET")).status, 404); for (const b of [null, {}, { clip: "../x", do: "approve" }, { clip: A, do: "delete" }]) assert.equal((await go(signed(), b)).status, 400); assert.equal((await go(signed(), { clip: A, do: "reject" })).status, 503);
  assert.equal((await (await ask(e, "/vault/api/next")).json()).tap, 1);
});
test("the page holds no data, and its script is sound", async () => {
  const r = await ask(ENV(), "/vault", ""), html = await r.text(), csp = r.headers.get("content-security-policy"); assert.equal(r.status, 200); assert.match(csp, /media-src 'self'/); assert.ok(html.includes(csp.match(/nonce-(\w+)/)[1]) && !html.includes("__NONCE__") && !html.includes(OWNER)); assert.ok(!/innerHTML|insertAdjacentHTML|document\.write/.test(VAULT_PAGE)); new Function(VAULT_PAGE.split('<script nonce="__NONCE__">')[1].split("</script>")[0]);
});
