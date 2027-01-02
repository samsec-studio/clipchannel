// The Mini App page "Vault" (user, 2027-01-02): the owner watches what lies in the private storage. READ ONLY: this file gets list, get and head of the bucket and nothing else, and every address answers GET and HEAD only. (Approve and Reject on a clip's page go to /vault/api/tap, which is choose() in taps.js.)
// /vault is the page without data; /vault/api/… answers only the owner (Telegram's own signature, as in /studio); /vault/file plays one file, or one video inside a package, with a signed link of two hours, because a video player cannot send the login.
import { CHANNELS, mac, same } from "./lib.js";
import { NAV, NAV_CSS, NAV_JS } from "./shell.js";
const LIFE = 2 * 3600, PAGE_SIZE = 20, OPEN = ["clips/", "raw/", "masters/", "audio-library/"];      // only these folders can be played: never the memory, the queues or the lists of links
const TYPES = { mp4: "video/mp4", mp3: "audio/mpeg", wav: "audio/wav" }, QUEUES = { tiktok: "TikTok", queue: "Instagram", youtube: "YouTube" }, NAMES = { doomroast: "Doomroast", lumacue: "Lumacue", nearr: "NEARR" }, ORDER = ["scheduled", "waiting_for_your_tap", "not_scheduled", ...Object.keys(NAMES)];
const SAFE = { "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store" };
const kind = (key) => TYPES[key.split(".").pop().toLowerCase()], brand = (c) => String(c || "").replace("channel_", ""), text = (s, n = 160) => String(s || "").slice(0, n);
/** All that this page may do with the bucket. */
const readOnly = (bucket) => ({ list: (o) => bucket.list(o), get: (k, o) => bucket.get(k, o), head: (k) => bucket.head(k) });

async function all(V, prefix, delimiter) {
  const objects = [], folders = []; let cursor;
  do { const r = await V.list({ prefix, limit: 1000, ...(delimiter ? { delimiter } : {}), ...(cursor ? { cursor } : {}) }); objects.push(...r.objects); folders.push(...(r.delimitedPrefixes || [])); cursor = r.truncated ? r.cursor : undefined; } while (cursor);
  return { objects, folders };
}
const json = async (V, key) => { const o = await V.get(key); if (!o) return {}; try { return await o.json(); } catch { return {}; } };
const sum = (env, key, from, size, e) => mac(env.LINK_KEY, `vault|${key}|${from}|${size}|${e}`);
async function play(env, now, key, from, size) {
  const e = Math.min(Math.floor(now / 1000) + LIFE, env.LINKS_UNTIL || Infinity); return `/vault/file?${new URLSearchParams({ k: key, o: from, n: size, e, s: await sum(env, key, from, size, e) })}`;
}

/** The files inside a .tar without fetching it: only its 512-byte headers are read. [{ name, from, size }] */
export async function inside(V, key) {
  const out = [], dec = new TextDecoder(), read = async (offset, length) => { const o = await V.get(key, { range: { offset, length } }).catch(() => null); return o ? new Uint8Array(await o.arrayBuffer()) : new Uint8Array(); };
  let at = 0, long = "";
  for (let i = 0; i < 60; i++) {
    const h = await read(at, 512); if (h.length < 512 || !h[0]) break;
    const word = (a, b) => dec.decode(h.subarray(a, b)).split("\0")[0], size = parseInt(word(124, 136).trim() || "0", 8), type = word(156, 157) || "0"; if (!Number.isFinite(size) || word(257, 262) !== "ustar") break;
    const from = at + 512;
    if (type === "L" || type === "x") { const t = size < 65536 ? dec.decode(await read(from, size)) : ""; long = type === "L" ? t.split("\0")[0] : t.match(/ path=([^\n]*)\n/)?.[1] || long; }
    else { if (type === "0") out.push({ name: long || [word(345, 500), word(0, 100)].filter(Boolean).join("/"), from, size }); long = ""; }
    at = from + Math.ceil(size / 512) * 512;
  }
  return out;
}

/** The first file of a package is its plan; its title and creator are read from the first bytes. */
async function about(V, key) {
  const o = await V.get(key, { range: { offset: 0, length: 8192 } }).catch(() => null); if (!o) return {};
  const t = new TextDecoder().decode(await o.arrayBuffer()).slice(512), one = (k) => { const m = t.match(new RegExp(`"${k}"\\s*:\\s*("(?:[^"\\\\]|\\\\.)*")`)); try { return m ? JSON.parse(m[1]) : ""; } catch { return ""; } };
  return { title: one("title"), by: one("source_channel") };
}

const TABS = {
  async clips(env, V, now) {
    const where = {}; await Promise.all(Object.keys(QUEUES).flatMap((q) => CHANNELS.map(async (c) => { for (const o of (await all(V, `${q}/${c}/`)).objects) { const id = o.key.match(/_([0-9a-f]{16})\.json$/)?.[1]; if (id) (where[id] ||= []).push(QUEUES[q]); } })));
    const tapped = new Set((await all(V, "taps/")).objects.map((o) => o.key.slice(5, 21))), L = (await all(V, "clips/")).objects.filter((o) => o.key.endsWith(".mp4"));
    const out = await Promise.all(L.map(async (o) => { const id = o.key.slice(6, -4), d = await json(V, `clips/${id}.json`); return { clip: id, title: text(d.title) || "Clip", brand: brand(d.channel), size: o.size, at: o.uploaded, note: [NAMES[brand(d.channel)], where[id] && where[id].sort().join(", ")].filter(Boolean).join(" · "), group: where[id] ? "scheduled" : tapped.has(id) ? "not_scheduled" : "waiting_for_your_tap", url: await play(env, now, o.key, 0, o.size) }; }));
    return out.sort((a, b) => b.at - a.at);
  },
  raw: (env, V) => packages(V, "raw"), masters: (env, V) => packages(V, "masters"),
  async scenes(env, V) { return (await Promise.all(CHANNELS.map(async (c) => (await all(V, `raw/${c}/shots/`, "/")).folders.map((f) => ({ brand: brand(c), open: f, scenes: true }))))).flat(); },
  async songs(env, V, now) { return Promise.all((await all(V, "audio-library/songs/")).objects.filter((o) => kind(o.key)).map(async (o) => ({ file: o.key.split("/").pop(), title: o.key.split("/").pop(), group: o.key.split("/").at(-2), size: o.size, at: o.uploaded, sound: true, url: await play(env, now, o.key, 0, o.size) }))); },
  async posted(env, V) {
    const L = (await Promise.all(["posted/", "published/tiktok/", "published/youtube/"].map((p) => all(V, p)))).flatMap((r, i) => r.objects.map((o) => [o, ["Instagram", "TikTok", "YouTube"][i]]));
    return Promise.all(L.sort((a, b) => b[0].uploaded - a[0].uploaded).slice(0, 60).map(async ([o, where]) => { const d = await json(V, o.key); return { clip: where === "YouTube" ? d.clip : d.id, title: text(d.features?.hook) || "Clip", brand: brand(o.key.match(/channel_\w+/)?.[0]), note: where, at: d.posted || o.uploaded, link: where === "TikTok" ? d.url : where === "YouTube" ? `https://www.youtube.com/shorts/${d.id}` : undefined }; }));
  },
};
async function packages(V, folder) {
  return (await Promise.all(CHANNELS.map(async (c) => (await all(V, `${folder}/${c}/`, "/")).objects.filter((o) => o.key.endsWith(".tar")).map((o) => ({ brand: brand(c), open: o.key, size: o.size, at: o.uploaded }))))).flat().sort((a, b) => b.at - a.at);
}
/** Titles cost one look each, so only the page that is shown gets them. */
async function named(V, q) {
  if (q.scenes) { const d = await json(V, `${q.open}index.json`), n = (d.shots || []).length; return { ...q, title: text(d.title) || "Scenes", note: [`${n} ${n === 1 ? "scene" : "scenes"}`, text(d.credit, 60)].filter(Boolean).join(" · "), at: d.made }; }
  if (q.open) { const d = await about(V, q.open); return { ...q, title: text(d.title) || "Footage", note: text(d.by, 60) }; }
  return q;
}

const IDS = /^[0-9a-f]{16}$/, HOUR = 3600e3, iso = (t) => new Date(t).toISOString();
/** Every approved clip that still goes out, and when: TikTok in its slot, Instagram two hours later, YouTube four (index.js). [{ clip, title, brand, where, at }] */
async function next(env, V, ahead, now) {
  const line = async (q, c) => (await all(V, `${q}/${c}/`)).objects.map((o) => o.key).sort().map((k) => k.slice(-21, -5)).filter((id) => IDS.test(id));
  const L = (await Promise.all(CHANNELS.map(async (c) => {
    const [tk, ig, yt, state, up] = await Promise.all([line("tiktok", c), line("queue", c), line("youtube", c), json(V, `state/tiktok_${c}.json`), all(V, `published/youtube/${c}/`)]), at = new Map(), T = ahead(env, c, state, tk.length, now); tk.forEach((id, i) => at.set(id, T[i]));
    await Promise.all([...new Set([...ig, ...yt])].filter((id) => !at.has(id)).map(async (id) => { const t = Date.parse((await json(V, `published/tiktok/${c}/${id}.json`)).posted); if (t) at.set(id, t); }));
    const one = (where, hours) => (id) => ({ clip: id, brand: brand(c), where, at: at.has(id) ? iso(Math.max(now, at.get(id) + hours * HOUR)) : null });
    const ready = (await Promise.all(up.objects.sort((a, b) => b.uploaded - a.uploaded).slice(0, 10).map((o) => json(V, o.key)))).filter((d) => d.clip && Date.parse(d.posted) > now).map((d) => ({ clip: d.clip, brand: brand(c), where: "YouTube", at: d.posted }));      // YouTube keeps its own clock for what is already there
    return [...tk.map(one("TikTok", 0)), ...ig.map(one("Instagram", 2)), ...yt.map(one("YouTube", 4)), ...ready];
  }))).flat();
  const names = new Map(await Promise.all([...new Set(L.map((q) => q.clip))].map(async (id) => [id, text((await json(V, `clips/${id}.json`)).title) || "Clip"])));
  return L.map((q) => ({ ...q, title: names.get(q.clip) })).sort((a, b) => (a.at || "9").localeCompare(b.at || "9"));
}

const newest = async (V, prefix, n) => Promise.all((await all(V, prefix)).objects.sort((a, b) => b.uploaded - a.uploaded).slice(0, n).map((o) => json(V, o.key)));
/** Everything about one clip: its video, where it goes or went, its views, its song, its footage. */
async function clip(env, V, ahead, now, id) {
  const d = await json(V, `clips/${id}.json`), C = d.channel && CHANNELS.includes(d.channel) ? [d.channel] : CHANNELS, past = (await Promise.all(C.map(async (c) => ({ c, tk: await json(V, `published/tiktok/${c}/${id}.json`), ig: await json(V, `posted/${c}/${id}.json`) })))).find((q) => d.channel || q.tk.id || q.ig.id); if (!past) return null;
  const c = past.c, [film, tap, songs, dash, todo, tubes, master, raw] = await Promise.all([V.head(`clips/${id}.mp4`), json(V, `taps/${id}.json`), all(V, "audio-library/songs/"), json(V, "analytics/dashboard.json"), next(env, V, ahead, now), newest(V, `published/youtube/${c}/`, 60), V.head(`masters/${c}/${id}.tar`), V.head(`raw/${c}/${id}.tar`)]);
  const yt = tubes.find((q) => q.clip === id && Date.parse(q.posted) <= now) || {}, f = d.features || past.tk.features || past.ig.features || {}, hook = text(d.title) || text(f.hook) || "Clip", seen = (dash.clips || []).filter((q) => q.brand === brand(c));
  const posted = [["TikTok", past.tk, past.tk.url, (q) => past.tk.video && q.url.includes(past.tk.video)], ["Instagram", past.ig, "", (q) => q.hook && q.hook === f.hook], ["YouTube", yt, yt.id && `https://www.youtube.com/shorts/${yt.id}`, (q) => yt.id && q.url.includes(yt.id)]].filter(([, r]) => r.posted).map(([where, r, link, fits]) => { const q = seen.find((x) => x.platform === where.toLowerCase() && fits(x)); return { where, at: r.posted, link: link || q?.url || "", views: q ? q.views : null }; });
  const waits = todo.filter((q) => q.clip === id).map(({ where, at }) => ({ where, at })), stem = String(f.song || f.audio_track || ""), song = stem && songs.objects.find((o) => o.key.split("/").pop().replace(/\.\w+$/, "") === stem), pack = master ? `masters/${c}/${id}.tar` : raw ? `raw/${c}/${id}.tar` : "";
  return { clip: id, title: hook, brand: brand(c), by: text(f.source_channel, 60), caption: String(d.caption || "").slice(0, 2200), length: f.length || null, score: f.vision_score || null, at: d.made || null, url: film ? await play(env, now, `clips/${id}.mp4`, 0, film.size) : null, posted, waits, state: waits.length ? "scheduled" : posted.length ? "posted" : tap.no || tap.done ? "off" : "tap", no: Boolean(tap.no),
    song: song ? { file: song.key.split("/").pop(), title: text(String(d.caption || "").match(/^(?:Track|Song|Music): *(.+)$/m)?.[1]) || "Its song", url: await play(env, now, song.key, 0, song.size) } : null, pack };
}
/** Which of our clips a public video is. */
async function found(V, url, hook, b) {
  const c = `channel_${b}`; if (!CHANNELS.includes(c)) return null; const tube = url.match(/shorts\/([\w-]{11})/)?.[1]; if (tube) return (await json(V, `published/youtube/${c}/${tube}.json`)).clip || null;
  return (await newest(V, `published/tiktok/${c}/`, 100)).find((q) => q.video && url.includes(q.video) || hook && q.features?.hook === hook)?.id || null;
}
async function used(V, file) {
  const stem = file.replace(/\.\w+$/, ""), out = new Map(), add = (id, d, c) => { if (stem && id && (d.features?.song === stem || d.features?.audio_track === stem)) out.set(id, { clip: id, title: text(d.title || d.features.hook) || "Clip", brand: brand(c) }); };
  await Promise.all((await all(V, "clips/")).objects.filter((o) => o.key.endsWith(".json")).map(async (o) => { const d = await json(V, o.key); add(d.id, d, d.channel); })); for (const c of CHANNELS) for (const d of await newest(V, `published/tiktok/${c}/`, 60)) if (!out.has(d.id)) add(d.id, d, c);
  return [...out.values()];
}

/** The first screen: how many things lie in each folder, and the space they take (counted by tools/dashboard.py every morning). */
async function home(V) {
  const many = async (prefix, end) => (await all(V, prefix)).objects.filter((o) => o.key.endsWith(end)).length, each = async (f) => (await Promise.all(CHANNELS.map(f))).reduce((a, b) => a + b, 0), tars = (folder) => each(async (c) => (await all(V, `${folder}/${c}/`, "/")).objects.filter((o) => o.key.endsWith(".tar")).length);
  const [d, clips, raw, scenes, masters, songs, ig, others] = await Promise.all([json(V, "analytics/dashboard.json"), many("clips/", ".mp4"), tars("raw"), each(async (c) => (await all(V, `raw/${c}/shots/`, "/")).folders.length), tars("masters"), many("audio-library/songs/", ".mp3"), many("posted/", ".json"), many("published/", ".json")]);
  return { folders: { clips, raw, scenes, masters, songs, posted: ig + others }, bytes: d.vault?.bytes || 0, limit: d.vault?.limit || 0 };
}

async function opened(env, V, key, now) {
  if (new RegExp(`^raw/(${CHANNELS.join("|")})/shots/[\\w.-]+/$`).test(key)) {
    const d = await json(V, `${key}index.json`), by = new Map((d.shots || []).map((s) => [s.file, s]));
    return Promise.all((await all(V, key)).objects.filter((o) => o.key.endsWith(".mp4")).map(async (o, i) => { const s = by.get(o.key.slice(key.length)) || {}; return { title: `Scene ${i + 1}`, note: [s.seconds && `${s.seconds} s`, text(s.feeling, 30), text(s.frame, 30)].filter(Boolean).join(" · "), size: o.size, url: await play(env, now, o.key, 0, o.size) }; }));
  }
  if (!new RegExp(`^(raw|masters)/(${CHANNELS.join("|")})/[\\w.-]+\\.tar$`).test(key)) return null;
  const L = (await inside(V, key)).filter((f) => kind(f.name)), id = key.slice(-20, -4), done = IDS.test(id) && await V.head(`clips/${id}.json`); let n = 0;
  return (await Promise.all(L.sort((a, b) => a.name.endsWith(".mp3") - b.name.endsWith(".mp3")).map(async (f) => ({ title: kind(f.name).startsWith("video") ? `Video ${++n}` : "Its song", size: f.size, sound: !kind(f.name).startsWith("video"), url: await play(env, now, key, `${f.from}.${f.name.split(".").pop().toLowerCase()}`, f.size) })))).concat(done ? [{ title: "Its finished clip", note: "Posting times, views and song", clip: id, icon: "next" }] : []);
}

async function file(request, env, V, url, now) {
  const no = () => new Response("Not found", { status: 404, headers: SAFE }), q = (k) => url.searchParams.get(k) || "", key = q("k"), size = Number(q("n")), e = Number(q("e"));
  if (!env.LINK_KEY || !(e > now / 1000) || !same(await sum(env, key, q("o"), size, e), q("s")) || !OPEN.some((p) => key.startsWith(p))) return no();
  const [start, type] = q("o").split("."), base = Number(start), mime = type ? TYPES[type] : kind(key); if (!mime || !Number.isInteger(base) || !(size > 0)) return no();
  const head = { ...SAFE, "Content-Type": mime, "Accept-Ranges": "bytes", "Cache-Control": "private, no-store" }, m = (request.headers.get("range") || "").match(/^bytes=(\d*)-(\d*)$/);
  let a = 0, b = size - 1; if (m && (m[1] || m[2])) { if (m[1]) { a = Number(m[1]); if (m[2]) b = Math.min(b, Number(m[2])); } else a = Math.max(0, size - Number(m[2])); if (a > b) return new Response(null, { status: 416, headers: { ...SAFE, "Content-Range": `bytes */${size}` } }); }
  const part = Boolean(m && (m[1] || m[2])); Object.assign(head, { "Content-Length": String(b - a + 1) }, part ? { "Content-Range": `bytes ${a}-${b}/${size}` } : {});
  if (request.method === "HEAD") return new Response(null, { status: part ? 206 : 200, headers: head });
  const o = await V.get(key, { range: { offset: base + a, length: b - a + 1 } }).catch(() => null); return o ? new Response(o.body, { status: part ? 206 : 200, headers: head }) : no();
}

/** env.LINKS_UNTIL: on a borrowed phone no link lives longer than the hour there. visitor: who asks; ahead: the next posting times (both in index.js). */
export async function vault(request, env, { visitor, ahead }, now) {
  const url = new URL(request.url), path = url.pathname, V = readOnly(env.VAULT); if (!["GET", "HEAD"].includes(request.method)) return new Response("Not found", { status: 404 });
  if (path === "/vault/file") return file(request, env, V, url, now);
  if (path === "/vault") {
    const nonce = crypto.randomUUID().replaceAll("-", "");
    return new Response(VAULT_PAGE.replaceAll("__NONCE__", nonce), { headers: { ...SAFE, "Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": `default-src 'none'; script-src 'nonce-${nonce}'; style-src 'nonce-${nonce}'; connect-src 'self'; media-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors https://web.telegram.org https://*.telegram.org` } });
  }
  const say = (status, body) => new Response(JSON.stringify(body), { status, headers: { ...SAFE, "Content-Type": "application/json; charset=utf-8" } });
  const who = await visitor(env, (request.headers.get("Authorization") || "").match(/^tma (.+)$/)?.[1], now); if (who !== "owner") return who ? say(403, { error: "not yours" }) : say(401, { error: "open it from the bot" });
  if (!env.LINK_KEY) return say(503, { error: "LINK_KEY is missing" });
  if (path === "/vault/api/songs") { const o = await V.get("audio-library/library.json"); return o ? new Response(o.body, { headers: { ...SAFE, "Content-Type": "application/json; charset=utf-8" } }) : say(404, {}); }      // the page finds the names itself: two megabytes are too much work here
  if (path === "/vault/api/open") { const L = await opened(env, V, url.searchParams.get("key") || "", now); return L ? say(200, { items: L }) : say(404, { error: "not there" }); }
  const ask = (k) => url.searchParams.get(k) || "";
  if (path === "/vault/api/next") { const [items, clips, taps] = await Promise.all([next(env, V, ahead, now), all(V, "clips/"), all(V, "taps/")]), gone = new Set([...items.map((q) => q.clip), ...taps.objects.map((o) => o.key.slice(5, 21))]); return say(200, { items, tap: clips.objects.filter((o) => o.key.endsWith(".mp4") && !gone.has(o.key.slice(6, -4))).length }); }
  if (path === "/vault/api/clip") { const q = IDS.test(ask("id")) ? await clip(env, V, ahead, now, ask("id")) : null; return q ? say(200, q) : say(404, { error: "not there" }); }
  if (path === "/vault/api/find") { const id = await found(V, ask("url").slice(0, 400), ask("hook").slice(0, 200), ask("brand")); return id ? say(200, { clip: id }) : say(404, { error: "not ours" }); }
  if (path === "/vault/api/used") return say(200, { items: await used(V, ask("file").slice(0, 120)) });
  if (path === "/vault/api/home") return say(200, await home(V));
  const tab = url.searchParams.get("tab") || ""; if (!["/vault/api/list", "/vault/api/groups"].includes(path) || !Object.hasOwn(TABS, tab)) return say(404, { error: "not there" });
  const every = (await TABS[tab](env, V, now)).map((q) => ({ ...q, group: q.group || q.brand || "other" }));
  if (path === "/vault/api/groups") { const n = new Map(); for (const q of every) n.set(q.group, (n.get(q.group) || 0) + 1); const at = (g) => (ORDER.indexOf(g) + 1) || 99; return say(200, { groups: [...n].map(([id, count]) => ({ id, count })).sort((a, b) => at(a.id) - at(b.id) || a.id.localeCompare(b.id)) }); }
  const want = url.searchParams.get("group") || "", from = Math.max(0, Math.floor(Number(url.searchParams.get("from"))) || 0), L = every.filter((q) => q.group === want), size = tab === "songs" ? 500 : PAGE_SIZE;
  return say(200, { total: L.length, next: from + size < L.length ? from + size : null, items: await Promise.all(L.slice(from, from + size).map((q) => named(V, q))) });
}

// Titles and notes come from outside and are written with textContent, never as HTML.
export const VAULT_PAGE = String.raw`<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex">
<title>ClipChannel Vault</title>
<script nonce="__NONCE__" src="https://telegram.org/js/telegram-web-app.js"></script>
<style nonce="__NONCE__">
:root { color-scheme: dark; --page: #0b0b0b; --card: #191919; --raised: #262626; --ink: #efefef; --soft: #9c9c9c; --line: #2a2a2a; --folder: #f0b23e; --video: #5aa9f2; --song: #d683e6; --pack: #6cc08b; --top: calc(var(--tg-safe-area-inset-top, 0px) + var(--tg-content-safe-area-inset-top, 0px)); --low: var(--tg-safe-area-inset-bottom, env(safe-area-inset-bottom, 0px)); }
* { box-sizing: border-box; margin: 0; }
body { background: var(--page); color: var(--ink); font: 15px/1.35 system-ui, -apple-system, "Segoe UI", sans-serif; max-width: 760px; margin: 0 auto; padding-bottom: calc(28px + var(--low)); }
button, input, select { font: inherit; color: inherit; } button { background: none; border: 0; cursor: pointer; } :focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
svg { display: block; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; } .solid { fill: currentColor; stroke: none; }
.soft { color: var(--soft); font-size: 13px; } [hidden] { display: none !important; }
header { position: sticky; top: 0; z-index: 2; background: var(--page); padding: calc(8px + var(--top)) 12px 8px; border-bottom: 1px solid var(--line); }
.bar { display: flex; align-items: center; gap: 4px; min-height: 44px; } .bar h1 { flex: 1; min-width: 0; font-size: 18px; font-weight: 650; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tool { width: 44px; height: 44px; display: grid; place-content: center; border-radius: 12px; flex: none; } .tool:active { background: var(--raised); } .tool svg { width: 22px; height: 22px; }
#path { display: flex; overflow-x: auto; scrollbar-width: none; white-space: nowrap; font-size: 13px; color: var(--soft); } #path::-webkit-scrollbar { display: none; }
#path button { min-height: 32px; padding: 0 6px; border-radius: 6px; } #path button:first-child { padding-left: 0; } #path button:last-child { color: var(--ink); } #path i { align-self: center; font-style: normal; }
.find { display: flex; gap: 8px; margin-top: 4px; } .find input, .find select { height: 40px; border: 0; border-radius: 10px; background: var(--card); padding: 0 12px; } .find input { flex: 1; min-width: 0; font-size: 16px; } .find select { max-width: 116px; }
main { padding: 10px 12px 0; }
#space { background: var(--card); border-radius: 14px; padding: 13px 14px; margin-bottom: 12px; } #space div { display: flex; justify-content: space-between; gap: 10px; } .meter { height: 6px; border-radius: 3px; background: var(--raised); overflow: hidden; margin-top: 9px; } .meter i { display: block; height: 100%; min-width: 4px; border-radius: 3px; background: var(--folder); }
ul { list-style: none; padding: 0; }
li > button { display: grid; grid-template-columns: 44px minmax(0, 1fr) 20px; align-items: center; gap: 12px; width: 100%; min-height: 64px; text-align: left; padding: 8px 4px; border-radius: 12px; } li > button:active { background: var(--card); }
.pic { width: 44px; height: 44px; display: grid; place-content: center; overflow: hidden; border-radius: 10px; position: relative; } .pic svg { width: 26px; height: 26px; } .pic .solid { width: 42px; height: 42px; } .pic video { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
.folder { color: var(--folder); } .video { color: var(--video); } .song { color: var(--song); } .pack { color: var(--pack); } .video, .song, .pack, .chart { background: var(--card); } .chart { color: var(--soft); }
.name { font-weight: 550; overflow-wrap: anywhere; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; } .go { color: #5c5c5c; } .go svg { width: 18px; height: 18px; }
ul.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(104px, 1fr)); gap: 12px 10px; } .grid li > button { grid-template-columns: minmax(0, 1fr); align-items: start; align-content: start; gap: 7px; padding: 4px; text-align: center; } .grid .pic { width: 100%; height: auto; aspect-ratio: 1; } .grid .pic svg { width: 40px; height: 40px; } .grid .pic .solid { width: 84px; height: 84px; } .grid .name { font-size: 13px; } .grid .soft { font-size: 12px; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; } .grid .go { display: none; }
#say { padding: 34px 12px; text-align: center; color: var(--soft); } #words { padding: 14px 4px; border-top: 1px solid var(--line); margin-top: 8px; } #words summary { min-height: 32px; cursor: pointer; font-weight: 550; } #uses { align-self: center; min-height: 44px; padding: 0 18px; border-radius: 10px; background: var(--raised); margin-bottom: 10px; } #more { display: block; margin: 12px auto 0; min-height: 44px; padding: 0 18px; border-radius: 10px; background: var(--raised); }
#clip video { display: block; width: 100%; max-height: 52vh; background: #000; border-radius: 14px; } #clip h2 { font-size: 22px; line-height: 1.2; font-weight: 700; letter-spacing: -.01em; margin: 14px 4px 4px; overflow-wrap: anywhere; } #clip-say { padding: 0 4px 10px; } #clip-words { white-space: pre-wrap; overflow-wrap: anywhere; padding-top: 6px; }
.end { text-align: right; font-weight: 600; white-space: nowrap; font-variant-numeric: tabular-nums; } .end .soft { font-weight: 400; } li > button.wide { grid-template-columns: 44px minmax(0, 1fr) auto; } .clock, .done { background: var(--card); color: var(--soft); } .done { color: var(--pack); } .grid .end { display: none; }
#choice { display: flex; gap: 10px; padding: 0 4px 12px; } #choice button { flex: 1; min-height: 48px; border-radius: 12px; font-weight: 600; background: var(--raised); } #choice #yes { background: var(--ink); color: var(--page); } #choice button:disabled { opacity: .45; }
#why { padding: 0 4px 12px; } #reasons { display: flex; flex-wrap: wrap; gap: 8px; padding-top: 8px; } #reasons button { min-height: 44px; padding: 0 14px; border-radius: 10px; background: var(--card); }
${NAV_CSS}
#view { position: fixed; inset: 0; z-index: 3; view-transition-name: none; background: #000; display: flex; flex-direction: column; padding: var(--top) 0 var(--low); } #view .bar { padding: 4px 8px; } #view h2 { flex: 1; min-width: 0; font-size: 15px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } #view .stage { flex: 1; min-height: 0; display: grid; place-items: center; position: relative; } #view video { width: 100%; height: 100%; object-fit: contain; } #view .art { position: absolute; pointer-events: none; color: var(--song); } #view .art svg { width: 110px; height: 110px; } #view p { padding: 8px 14px; text-align: center; }
</style>
</head>
<body>
<header>
  <div class="bar"><button class="tool" id="up" type="button" aria-label="Back" hidden></button><h1 id="title">My vault</h1><button class="tool" id="look" type="button"></button><button class="tool" id="again" type="button" aria-label="Refresh"></button></div>
  <nav id="path" aria-label="Folder path"></nav>
  <div class="find" id="find" hidden><input id="word" type="search" placeholder="Search this folder" aria-label="Search this folder" autocomplete="off"><select id="sort" aria-label="Sort by"><option value="">Default</option><option value="new">Newest</option><option value="name">Name</option><option value="size">Largest</option></select></div>
</header>
<main>
  <section id="space" hidden><div><span>Storage</span><span class="soft" id="used"></span></div><div class="meter"><i id="fill"></i></div></section>
  <section id="clip" hidden><video id="film" controls playsinline preload="metadata"></video><h2 id="clip-title"></h2><p class="soft" id="clip-say"></p><div id="choice" hidden><button id="yes" type="button">Approve</button><button id="no" type="button">Reject</button></div><div id="why" hidden><p class="soft">Why? This teaches the next search.</p><div id="reasons"></div></div></section>
  <p id="say" role="status">Loading</p>
  <ul id="list" hidden></ul>
  <button id="more" type="button" hidden>Show more</button>
  <details id="words" hidden><summary>Caption</summary><p class="soft" id="clip-words"></p></details>
</main>
${NAV}
<section id="view" role="dialog" aria-modal="true" aria-label="Player" hidden>
  <div class="bar"><button class="tool" id="close" type="button" aria-label="Close"></button><h2 id="now"></h2><button class="tool" id="before" type="button" aria-label="Previous"></button><button class="tool" id="after" type="button" aria-label="Next"></button></div>
  <div class="stage"><div class="art" id="art" hidden></div><video id="video" controls playsinline preload="metadata"></video></div>
  <p class="soft" id="facts"></p><button id="uses" type="button" hidden>Clips with this song</button>
</section>
<script nonce="__NONCE__">
(function () {
  "use strict";
  var NS = "http://www.w3.org/2000/svg", tg = window.Telegram && window.Telegram.WebApp, video, turn = 0, names = null, sight = null, grid = false, playing = null, AT_ONCE = 15;
  var DRAW = {
    folder: ["M3 6.5A1.5 1.5 0 0 1 4.5 5h4.3c.5 0 .9.2 1.2.5L11.5 7h8A1.5 1.5 0 0 1 21 8.5v9A1.5 1.5 0 0 1 19.5 19h-15A1.5 1.5 0 0 1 3 17.5z"], video: ["M4 5h16v14H4z", "M10 9l5 3-5 3z"], song: ["M9 18V6l10-2v12", "M9 18a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0z", "M19 16a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0z"], pack: ["M4 8l8-4 8 4v8l-8 4-8-4z", "M4 8l8 4 8-4", "M12 12v8"],
    clock: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z", "M12 7v5l3 2"], done: ["M5 12.5l4.5 4.5L19 7.5"], chart: ["M5 20V11", "M12 20V4", "M19 20v-6"], back: ["M15 5l-7 7 7 7"], next: ["M9 5l7 7-7 7"], close: ["M6 6l12 12", "M18 6L6 18"], again: ["M20 12a8 8 0 1 1-2.5-5.8", "M20 4v4h-4"], grid: ["M4 4h6v6H4z", "M14 4h6v6h-6z", "M4 14h6v6H4z", "M14 14h6v6h-6z"], rows: ["M4 6h16", "M4 12h16", "M4 18h16"] };
  var TOP = { clips: "Finished clips", raw: "Raw footage", scenes: "Scene packs", masters: "Clean copies", songs: "Songs", posted: "Posted" }, SAY = { clips: "Ready videos, scheduled or waiting", raw: "Not edited yet", scenes: "Films, drama and sport, cut in scenes", masters: "Kept to edit again", songs: "Music for the edits", posted: "Already on your pages" };
  var NAMES = { doomroast: "Doomroast", lumacue: "Lumacue", nearr: "NEARR" }, where = [], rows = [], next = null, deep = false, asked = null, film;
  ${NAV_JS}
  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; for (var i = 3; i < arguments.length; i++) if (arguments[i]) e.appendChild(arguments[i]); return e; }
  function icon(name, solid) { var s = document.createElementNS(NS, "svg"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); if (solid) s.setAttribute("class", "solid"); DRAW[name].forEach(function (d) { var p = document.createElementNS(NS, "path"); p.setAttribute("d", d); s.appendChild(p); }); return s; }
  function put(id, name) { $(id).replaceChildren(icon(name)); }
  function ask(path) { return fetch(path, { headers: { Authorization: "tma " + tg.initData }, cache: "no-store" }).then(function (r) { if (!r.ok) throw r.status; return r.json(); }); }
  function say(t) { $("say").textContent = t || ""; $("say").hidden = !t; }
  function wrong(why) { if (why === 403) return location.replace("/login" + location.hash); say(why === 401 ? "This session has ended. Close this window and open it again from your bot." : "This folder did not load. Check your connection and tap Refresh."); }
  function big(n) { return !n ? "" : n >= 1e9 ? (n / 1e9).toFixed(1) + " GB" : Math.max(.1, n / 1e6).toFixed(n < 1e7 ? 1 : 0) + " MB"; }
  function date(s) { return s ? new Date(s).toLocaleString("en", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false }) : ""; }
  function near(s) { if (!s) return "After TikTok"; var d = new Date(s), a = new Date(), k = Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - new Date(a.getFullYear(), a.getMonth(), a.getDate())) / 864e5); return (k === 0 ? "Today" : k === 1 ? "Tomorrow" : k === -1 ? "Yesterday" : d.toLocaleDateString("en", { weekday: "short", day: "numeric", month: "short" })) + ", " + hour(s); }
  function hour(s) { return new Date(s).toLocaleTimeString("en", { hour: "2-digit", minute: "2-digit", hour12: false }); }
  function many(n) { return n + (n === 1 ? " item" : " items"); }
  function nice(g) { var t = NAMES[g] || g.replace(/_/g, " "); return t.charAt(0).toUpperCase() + t.slice(1); }
  function meta(q) { return [q.note, q.folder ? "" : big(q.size), q.folder ? "" : date(q.at)].filter(Boolean).join(" · "); }

  // ---- folders and files
  function picture(q) {
    var type = q.icon && q.icon !== "next" ? q.icon : q.folder ? "folder" : q.open ? (q.scenes ? "folder" : "pack") : q.sound ? "song" : "video", box = el("div", "pic " + type, null, icon(type, type === "folder"));
    if (grid && type === "video" && q.url && sight) { box.film = q.url; sight.observe(box); } return box;
  }
  function row(q) {
    var b = el("button", "", null, picture(q), el("div", "", null, el("div", "name", q.title), el("div", "soft", meta(q))), el("span", "go", null, q.folder || q.open || q.link || q.clip || q.act ? icon("next") : null)); b.type = "button";
    if (q.end) { b.className = "wide"; b.lastChild.replaceWith(el("div", "end", q.end, el("div", "soft", q.small))); }
    if (q.act) b.onclick = q.act; else if (q.url && !q.clip) b.onclick = function () { play(q); }; else if (q.folder || q.open || q.clip) b.onclick = function () { enter(q); }; else if (/^https:\/\/(www\.)?(tiktok|youtube|instagram)\.com\//.test(q.link || "")) b.onclick = function () { tg.openLink(q.link); }; else b.disabled = true;
    return el("li", "", null, b);
  }
  function seen() {
    var w = $("word").value.trim().toLowerCase(), s = $("sort").value, L = rows.filter(function (q) { return !w || (q.title + " " + (q.note || "")).toLowerCase().indexOf(w) >= 0; });
    if (s) L.sort(function (a, b) { return s === "name" ? a.title.localeCompare(b.title) : s === "size" ? (b.size || 0) - (a.size || 0) : Date.parse(b.at || 0) - Date.parse(a.at || 0); }); return L;
  }
  function draw() {
    if (sight) sight.disconnect(); var L = seen(); $("list").className = grid ? "grid" : ""; $("list").replaceChildren.apply($("list"), L.map(row)); $("list").hidden = !L.length; if (!L.length) say(rows.length ? "Nothing with that name here." : "This folder is empty."); else say("");
  }
  function frame() {
    var here = where[where.length - 1]; $("title").textContent = here ? here.title : "My vault"; var own = Boolean(where[0] && (where[0].next || where[0].tab === "songs")), first = own && where.length === 1 && !deep; $("up").hidden = !here || first; $("look").hidden = Boolean(here && (here.next || here.clip)); $("clip").hidden = $("words").hidden = true; film.pause(); film.removeAttribute("src"); film.load(); mark(where[0] && where[0].next ? "next" : where[0] && where[0].tab === "songs" ? "songs" : "vault"); $("space").hidden = true; $("find").hidden = true; $("more").hidden = true; put("look", grid ? "rows" : "grid"); $("look").setAttribute("aria-label", grid ? "Show as a list" : "Show as pictures");
    var P = []; (own ? where : [{ title: "My vault" }].concat(where)).forEach(function (q, i) { var n = own ? i + 1 : i; if (i) P.push(el("i", "", "›")); var b = el("button", "", q.title); b.type = "button"; b.onclick = function () { if (n < where.length) { where = where.slice(0, n); load(); } }; P.push(b); }); $("path").replaceChildren.apply($("path"), P); $("path").scrollLeft = 1e5; $("path").hidden = !here || P.length < 2;
    if (tg.BackButton && tg.isVersionAtLeast && tg.isVersionAtLeast("6.1")) { if (here && !first) tg.BackButton.show(); else tg.BackButton.hide(); }
  }
  function enter(q) { where.push(q); load(); }
  function up() { if (playing) return stop(); if (deep && where.length === 1 && history.length > 1) return history.back(); if (where.length > 1 || where.length && !where[0].next && where[0].tab !== "songs") { where.pop(); load(); } }
  function titles(L) {
    if (!where[0] || where[0].tab !== "songs") return Promise.resolve(L);
    return (names ? Promise.resolve() : ask("/vault/api/songs").then(function (d) { names = {}; Object.keys(d.tracks || {}).forEach(function (k) { names[k.split("/").pop()] = d.tracks[k]; }); }, function () {})).then(function () {
      L.forEach(function (q) { var t = (names || {})[q.file]; if (t) { q.title = t.title || q.title; q.note = [t.version === "slowed" ? "slowed" : "", t.licence ? "licensed" : "no licence"].filter(Boolean).join(" · "); } }); return L;
    });
  }
  function page(mine, from, left) {
    var here = where[where.length - 1]; return ask("/vault/api/list?tab=" + here.tab + "&group=" + encodeURIComponent(here.group) + "&from=" + from).then(function (d) { return titles(d.items).then(function (L) {
      if (mine !== turn) return; rows = rows.concat(L); next = d.next; $("find").hidden = rows.length < 2; draw(); $("more").hidden = next === null || left > 1; if (next !== null && left > 1) return page(mine, next, left - 1);
    }); });
  }
  function load() {
    var mine = ++turn, here = where[where.length - 1], job; frame(); rows = []; next = null; $("word").value = ""; $("list").hidden = true; say("Loading"); window.scrollTo(0, 0);
    if (here && here.next) job = ask("/vault/api/next").then(function (d) { if (mine !== turn) return; var by = {}, order = [], tap = d.tap ? [{ folder: true, tab: "clips", group: "waiting_for_your_tap", title: "Waiting for your tap", note: d.tap + (d.tap === 1 ? " clip" : " clips") + " to approve or reject" }] : []; d.items.forEach(function (q) { if (!by[q.clip]) order.push(by[q.clip] = { clip: q.clip, title: q.title, icon: "clock", at: q.at, brand: q.brand, times: [] }); var o = by[q.clip], day = near(q.at).split(",")[0]; o.times.push(q.where + " " + (q.at ? (day === near(o.at).split(",")[0] ? "" : day + " ") + hour(q.at) : "later")); });
      rows = tap.concat(order.map(function (o) { return { clip: o.clip, title: o.title, icon: "clock", note: NAMES[o.brand] + " · " + o.times.join(", "), end: o.at ? hour(o.at) : "–", small: near(o.at).split(",")[0] }; })); draw(); if (!rows.length) say("No approved clip waits. Approve one and it shows up here."); });
    else if (here && here.clip) job = ask("/vault/api/clip?id=" + here.clip).then(function (d) { if (mine === turn) one(d, here); });
    else if (here && here.used) job = ask("/vault/api/used?file=" + encodeURIComponent(here.used)).then(function (d) { if (mine !== turn) return; rows = d.items.map(function (q) { q.note = NAMES[q.brand]; return q; }); draw(); if (!rows.length) say("No clip has this song yet."); });
    else if (!here) job = ask("/vault/api/home").then(function (d) {
      if (mine !== turn) return; rows = Object.keys(TOP).map(function (k) { return { folder: true, tab: k, title: TOP[k], note: many(d.folders[k] || 0) + " · " + SAY[k] }; }); draw();
      if (d.limit) { $("space").hidden = false; $("used").textContent = (d.bytes / 1e9).toFixed(1) + " of " + Math.round(d.limit / 1e9) + " GB used"; $("fill").style.width = Math.min(100, 100 * d.bytes / d.limit) + "%"; }
    });
    else if (here.open) job = ask("/vault/api/open?key=" + encodeURIComponent(here.open)).then(function (d) { if (mine !== turn) return; rows = d.items; $("find").hidden = rows.length < 2; draw(); });
    else if (!here.group) job = ask("/vault/api/groups?tab=" + here.tab).then(function (d) { if (mine !== turn) return; rows = d.groups.map(function (g) { return { folder: true, tab: here.tab, group: g.id, title: nice(g.id), note: many(g.count) }; }); draw(); });
    else job = page(mine, 0, AT_ONCE);
    job.catch(function (why) { if (mine === turn) { if (rows.length) $("more").hidden = next === null; else wrong(why); } });
  }

  // ---- one clip, and everything that belongs to it
  function one(d, here) {
    here.title = d.title; $("title").textContent = "Clip"; if ($("path").lastChild) $("path").lastChild.textContent = d.title; $("clip").hidden = false; $("clip-title").textContent = d.title; film.hidden = !d.url; if (d.url) film.src = d.url;
    var soon = d.waits[0]; $("clip-say").textContent = [d.state === "scheduled" ? "Next: " + soon.where + ", " + near(soon.at) : d.state === "posted" ? "Posted" : d.state === "tap" ? "Waiting for your tap" : d.no ? "Rejected" : "Not scheduled", d.by, d.length ? Math.round(d.length) + " s" : ""].filter(Boolean).join(" · "); buttons(d);
    rows = d.posted.map(function (p) { return { title: p.where, note: near(p.at), icon: "done", link: p.link, end: p.views === null ? "" : String(p.views), small: p.views === 1 ? "view" : "views" }; }).concat(d.waits.map(function (p) { return { title: p.where, note: near(p.at), icon: "clock" }; }));
    if (d.song) rows.push({ title: d.song.title, note: "Song", sound: true, url: d.song.url, file: d.song.file });
    if (d.pack) rows.push({ title: "Its footage", note: "The video before the edit", open: d.pack });
    rows.push({ title: NAMES[d.brand] + " numbers", note: "Views of this brand", icon: "chart", act: function () { to("/studio?brand=" + d.brand); } });
    $("list").className = ""; $("list").replaceChildren.apply($("list"), rows.map(row)); $("list").hidden = false; $("words").hidden = !d.caption; $("words").open = false; $("clip-words").textContent = d.caption; say("");
  }

  // ---- Approve and Reject: the same as the buttons in the chat
  function buttons(d) {
    var can = Boolean(d.url), yes = can && (d.state === "tap" || d.no && d.state === "off"), no = can && (d.state === "tap" || d.state === "scheduled" && !d.posted.length);
    $("choice").hidden = !yes && !no; $("yes").hidden = !yes; $("no").hidden = !no; $("yes").disabled = $("no").disabled = false; $("yes").textContent = d.no ? "Approve after all" : "Approve"; $("no").textContent = d.state === "scheduled" ? "Reject after all" : "Reject";
    $("yes").onclick = function () { sure("Post this clip for real? It goes to TikTok in the next free slot, then Instagram and YouTube.", function () { choose(d, "approve"); }); }; $("no").onclick = function () { choose(d, "reject"); };
    var L = d.no && asked && asked.clip === d.clip ? asked.reasons : []; $("why").hidden = !L.length; $("reasons").replaceChildren.apply($("reasons"), L.map(function (r) { var b = el("button", "", r.label); b.type = "button"; b.onclick = function () { choose(d, "reject", r.id); }; return b; }));
  }
  function sure(text, go) { if (tg.showConfirm && tg.isVersionAtLeast && tg.isVersionAtLeast("6.2")) tg.showConfirm(text, function (ok) { if (ok) go(); }); else if (window.confirm(text)) go(); }
  function choose(d, what, reason) {
    var mine = turn, tell = function (t) { if (mine === turn) $("clip-say").textContent = t; }; $("yes").disabled = $("no").disabled = true; $("reasons").querySelectorAll("button").forEach(function (b) { b.disabled = true; }); tell("One moment");
    fetch("/vault/api/tap", { method: "POST", headers: { Authorization: "tma " + tg.initData, "Content-Type": "application/json" }, body: JSON.stringify({ clip: d.clip, do: what, reason: reason }) }).then(function (r) { if (!r.ok) throw r.status; return r.json(); }).then(function (r) {
      asked = r.reasons && r.reasons.length ? { clip: d.clip, reasons: r.reasons } : null; if (mine !== turn) return;
      if (r.said === "gone" || r.said === "foreign") return tell("This clip can't be posted any more."); if (r.said === "preview") return tell("Preview mode: nothing is posted.");
      if (r.live) return tell("Stopped, but it is already public somewhere. Delete it there by hand."); load();
    }).catch(function (why) { if (why === 403) return wrong(why); tell(why === 401 ? "This session has ended. Close this window and open it again from your bot." : "No clear answer came back. Tap Refresh to see where this clip stands."); });
  }

  // ---- the player
  function stop() { playing = null; video.pause(); video.removeAttribute("src"); video.load(); $("view").hidden = true; document.body.style.overflow = ""; if (!where.length && tg.BackButton) tg.BackButton.hide(); }
  function play(q) {
    playing = q; $("view").hidden = false; document.body.style.overflow = "hidden"; $("now").textContent = q.title; $("facts").textContent = meta(q); $("art").hidden = !q.sound; $("uses").hidden = !q.file; $("uses").onclick = function () { stop(); enter({ used: q.file, title: "Clips with this song" }); }; film.pause(); var L = seen().filter(function (x) { return x.url; }), i = L.indexOf(q);
    [["before", i - 1], ["after", i + 1]].forEach(function (p) { $(p[0]).style.visibility = L[p[1]] ? "visible" : "hidden"; $(p[0]).onclick = function () { if (L[p[1]]) play(L[p[1]]); }; }); video.src = q.url; video.play().catch(function () {}); $("close").focus();
  }
  function start() {
    var q = new URLSearchParams(location.search), g = (q.get("go") || "").split("/"), url = q.get("post") || "", hook = q.get("hook") || ""; deep = q.has("from");
    if (/^[0-9a-f]{16}$/.test(q.get("clip") || "")) where = [{ clip: q.get("clip"), title: "Clip" }]; else if (g[0] === "next") where = [{ next: true, title: "Schedule" }]; else if (TOP[g[0]]) { where = [{ folder: true, tab: g[0], title: TOP[g[0]] }]; if (NAMES[g[1]]) where.push({ folder: true, tab: g[0], group: g[1], title: NAMES[g[1]] }); }
    if (!url) return load(); frame(); $("up").hidden = false; say("Loading");
    ask("/vault/api/find?" + new URLSearchParams({ url: url, hook: hook, brand: q.get("brand") || "" })).then(function (d) { where = [{ clip: d.clip, title: hook || "Clip" }]; load(); }, function (why) {
      if (why !== 404) return wrong(why); where = [{ clip: "", title: hook || "Video" }]; frame(); rows = [{ title: hook || "This video", note: "Posted by hand, so there is no more about it here", icon: "done", link: url }]; draw();
    });
  }
  function begin() {
    video = $("video"); film = $("film"); document.querySelectorAll("#nav button").forEach(function (b) { b.onclick = function () { try { if (b.dataset.id === "home") sessionStorage.removeItem("studio"); } catch (x) {} to(b.dataset.to); }; }); put("up", "back"); put("close", "close"); put("before", "back"); put("after", "next"); put("again", "again"); put("look", "grid"); $("art").appendChild(icon("song"));
    if (!tg || !tg.initData) { $("look").hidden = $("again").hidden = $("nav").hidden = true; return say("Open this in Telegram: send /vault to your bot, then tap Open my vault."); }
    try { grid = localStorage.getItem("vault-look") === "grid"; } catch (x) {}
    tg.ready(); tg.expand(); if (tg.isVersionAtLeast && tg.isVersionAtLeast("6.1")) { tg.setHeaderColor("#0b0b0b"); tg.setBackgroundColor("#0b0b0b"); tg.BackButton.onClick(up); }
    if (window.IntersectionObserver) sight = new IntersectionObserver(function (E) { E.forEach(function (e) { var b = e.target, v = b.querySelector("video"); if (e.isIntersecting && !v) { v = document.createElement("video"); v.muted = true; v.playsInline = true; v.preload = "metadata"; v.tabIndex = -1; v.src = b.film + "#t=1"; b.appendChild(v); } else if (!e.isIntersecting && v) { v.removeAttribute("src"); v.load(); v.remove(); } }); }, { rootMargin: "80px" });
    video.onerror = function () { if (video.getAttribute("src")) $("facts").textContent = "This one did not play. Close it and tap Refresh for a fresh link."; };
    $("up").onclick = up; $("close").onclick = stop; $("again").onclick = load; $("word").oninput = draw; $("sort").onchange = draw; $("more").onclick = function () { $("more").hidden = true; page(turn, next, AT_ONCE).catch(wrong); };
    $("look").onclick = function () { grid = !grid; try { localStorage.setItem("vault-look", grid ? "grid" : "list"); } catch (x) {} put("look", grid ? "rows" : "grid"); $("look").setAttribute("aria-label", grid ? "Show as a list" : "Show as pictures"); if (rows.length) draw(); };
    document.onkeydown = function (e) { if (e.key === "Escape") up(); }; start();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", begin); else begin();
})();
</script>
</body>
</html>`;
