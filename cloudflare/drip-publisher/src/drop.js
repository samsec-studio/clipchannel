// /drop in Telegram (user, 2027-01-01): a link the owner sends is kept in the vault (queue/drops/<time>-<id>.json), and harvest_vault.yml takes those links before everything else (tools/drops.py).
//   /drop URL     /drop lumacue URL     /drop now URL     /drop now nearr URL     /drop   (what waits and what became of the last ones)
// A link to a shared folder is a key: it goes into the private vault only, never into a log or an answer. Only the owner's chat gets here (telegram() in taps.js checks that).
const BRANDS = { doomroast: "channel_doomroast", lumacue: "channel_lumacue", nearr: "channel_nearr" };
const TELL = "state/drops_tell/", SLOW = 4 * 3600e3, SERVICE = { youtube: "YouTube", twitch: "Twitch", reddit: "Reddit", pack: "scene pack" };
const REPO = "samsec-studio/clipchannel", NEXT = "will harvest next run";

/** { service, id } of an address this engine can read, { no } with the reason for one it cannot, or null for anything else. */
export function read(url) {
  let u; try { u = new URL(/^https?:\/\//i.test(url) ? url : `https://${url}`); } catch { return null; }
  const host = u.hostname.toLowerCase().replace(/^(?:www|m|old|new|music)\./, ""), path = u.pathname; let m;
  if (!/^https?:$/.test(u.protocol) || u.username || u.port) return null;
  if (host === "youtu.be" || host === "youtube.com") {
    const id = host === "youtu.be" ? path.slice(1, 12) : u.searchParams.get("v") || path.match(/^\/(?:shorts|live|embed)\/([\w-]{11})/)?.[1];
    return /^[\w-]{11}$/.test(id || "") ? { service: "youtube", id, url: `https://www.youtube.com/watch?v=${id}` } : { no: "Send the link of one YouTube video or stream, not of a channel or playlist." };
  }
  if (host === "clips.twitch.tv" || host === "twitch.tv") {
    const id = host === "twitch.tv" ? path.match(/^\/\w+\/clip\/([\w-]{4,120})/)?.[1] : path.match(/^\/([\w-]{4,120})\/?$/)?.[1];
    return id ? { service: "twitch", id, url: `https://clips.twitch.tv/${id}` } : { no: "From Twitch I can take clips only, not whole streams or channels." };
  }
  if (host === "redd.it" || host === "reddit.com") {
    const id = host === "redd.it" ? path.match(/^\/(\w{4,10})\/?$/)?.[1] : path.match(/\/comments\/(\w{4,10})(?:\/|$)/)?.[1];
    if (id) return { service: "reddit", id: id.toLowerCase(), url: `https://www.reddit.com/comments/${id.toLowerCase()}/` };
    return { no: /\/s\/\w+/.test(path) ? "This is Reddit's short share link, which I cannot open. Open the post in a browser and send the long link with /comments/ in it." : "Send the link of one Reddit post, with /comments/ in it." };
  }
  if ((host === "mega.nz" || host === "mega.co.nz") && /^(?:\/(?:file|folder)\/[\w-]{8}|\/?$)/.test(path)) return /^#(?:F?!|[\w-]{22})/.test(u.hash) ? { service: "pack", url: u.href } : { no: "This Mega link has no key. Copy the whole link, with everything behind the #." };
  if (host === "mediafire.com" && /^\/(?:file|folder)\/\w+/.test(path)) return { service: "pack", url: u.href };
  if (host === "drive.google.com" && /^\/(?:file\/|drive\/|open|uc|folderview)/.test(path)) return { service: "pack", url: u.href };
  if (host === "pixeldrain.com" && /^\/[ul]\/\w+/.test(path)) return { service: "pack", url: u.href };
  if (host === "dropbox.com") return /^\/(?:scl\/fi|s)\/[a-z0-9]{10,40}\/[^/]+$/.test(path) && (path.startsWith("/s/") || /^[a-z0-9]{10,60}$/.test(u.searchParams.get("rlkey") || "")) ? { service: "pack", url: u.href } : { no: "From Dropbox I can take the link of one video file, not of a folder. Copy the whole link." };
  return null;
}

/** Is this the link of one file, and not of a folder? Only such links can be picked for one edit (user, 2027-01-02). */
export function single(url) {
  const u = new URL(url), host = u.hostname.toLowerCase(), path = u.pathname;
  if (/(^|\.)mega(\.co)?\.nz$/.test(host)) return path.startsWith("/file/") || /\/file\/[\w-]{8}$/.test(u.hash) || /^#!/.test(u.hash);
  if (host === "drive.google.com") return /^\/(?:file\/|open|uc)/.test(path);
  return !/^\/(?:folder|l)\//.test(path);
}
/** Checks links that belong to one edit: the first is the film, the others bring its ending. Returns what is wrong, or "". */
export function fits(L) {
  if (L.length > 3) return "At most 3 files: the film and two for the ending."; if (L.length < 2) return "";
  if (new Set(L).size < L.length) return "The same file is in it twice."; const n = L.findIndex((u) => !single(u));
  return n < 0 ? "" : `Link ${n + 1} is a folder. Open the folder, pick the one file and copy its own link.`;
}
/** Film links pasted without a command: the /drop message they stand for, or null. "lumacue" or "nearr" may stand beside them. */
export function films(text) {
  const t = String(text || "").trim(); if (!t || t.startsWith("/")) return null; const words = t.split(/[\s,]+/), L = words.filter((w) => /^(?:https?:\/\/)?(?:[\w-]+\.)+[a-z]{2,}\//i.test(w));
  if (!L.length || !L.every((w) => read(w)?.service === "pack")) return null; return `/drop now ${words.map((w) => w.toLowerCase().replace(/\W/g, "")).find((w) => BRANDS[w]) || "lumacue"} ${L.join(" ")}`;
}

/** What a message asks for: { now, channel, url, service } or { no } with the answer to send. null: it is no /drop at all; { list } without a link. */
export function parse(text) {
  const m = String(text || "").trim().match(/^\/drop(?:@\w+)?(?:\s+([\s\S]*))?$/i); if (!m) return null;
  const words = (m[1] || "").split(/\s+/).filter(Boolean); if (!words.length) return { list: true };
  let now = false, brand = null, url = null; const more = [];
  for (const w of words) {
    const k = w.toLowerCase();
    if (k === "now" && !url) now = true; else if (BRANDS[k] && !brand) brand = k; else if (!url) url = w; else more.push(w);
  }
  if (!url) return { no: "There is no link in it. Like this: /drop lumacue LINK" };
  const q = read(url); if (!q) return { no: "I can take links from YouTube, Twitch clips, Reddit, Mega, MediaFire, Google Drive, Dropbox and Pixeldrain. If the brand is in it, write doomroast, lumacue or nearr." };
  if (q.no) return q;
  const ends = more.map(read); if (more.length && (q.service !== "pack" || ends.some((e) => e?.service !== "pack" && !e?.no))) return { no: "One link at a time, please. Only files from Mega, Drive, MediaFire, Dropbox or Pixeldrain can go together: the film first, then up to two for the ending." };
  const bad = ends.find((e) => e.no); if (bad) return bad; const wrong = fits([q.url, ...ends.map((e) => e.url)]); if (wrong) return { no: wrong };
  if (more.length && brand === "doomroast") return { no: "An ending from other films works for Lumacue and NEARR only." };
  brand ||= q.service === "pack" ? "lumacue" : "doomroast";
  if (q.service !== "pack" && brand !== "doomroast" && q.service !== "youtube") return { no: `${{ youtube: "YouTube", twitch: "Twitch", reddit: "Reddit" }[q.service]} links go to Doomroast only. ${q.service === "youtube" ? "The free tunnel gives 720p, and " : ""}${brand === "nearr" ? "NEARR" : "Lumacue"} needs scene packs in 1080p or more: send a Mega, MediaFire or Drive link.` };
  return { now, brand, channel: BRANDS[brand], ...q, ...(ends.length ? { ends: ends.map((e) => e.url) } : {}) };
}

const mark = async (s) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)))].slice(0, 5).map((b) => b.toString(16).padStart(2, "0")).join("");

/** Starts youtube_links.yml when all links are of YouTube (tube), else harvest_vault.yml for the dropped links alone. GITHUB_DISPATCH_TOKEN: a fine-grained token for this one repository with "Actions: read and write" and nothing else. */
async function start(env, tube) {
  if (!env.GITHUB_DISPATCH_TOKEN) return "none";
  const key = String(env.GITHUB_DISPATCH_TOKEN).match(/(?:github_pat|gh[a-z])_\w+/)?.[0]; if (!key) return "form";      // a paste can bring blanks or other characters along
  try {
    const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${tube ? "youtube_links" : "harvest_vault"}.yml/dispatches`, { method: "POST", headers: { Authorization: `Bearer ${key}`, Accept: "application/vnd.github+json", "User-Agent": "clip-engine", "Content-Type": "application/json" }, body: JSON.stringify({ ref: "main", ...(tube ? {} : { inputs: { only: "drops" } }) }) });
    if (!r.ok) console.log(`drop: GitHub said ${r.status}`); return r.ok ? "started" : String(r.status);
  } catch { console.log("drop: GitHub did not answer"); return "silent"; }
}

const WHY = {
  none: "I could not start it right now: the GitHub key for this is not set yet.", form: "I could not start it right now: what was saved is not a GitHub token. It should start with github_pat_.",
  401: "GitHub does not know this token (401): it was not copied whole, or it has expired.", 403: "GitHub knows the token but it may not start runs (403): it needs Actions: Read and write.",
  404: "GitHub does not show this token the repository (404): its owner must be samsec-studio and the repository clipchannel must be picked.", silent: "GitHub did not answer, so I could not start it right now.",
};

async function list(env) {
  const [wait, done] = await Promise.all([env.VAULT.list({ prefix: "queue/drops/", limit: 1000 }), env.VAULT.get("state/drops_done.json")]), n = wait.objects.length, last = done ? (await done.json()).slice(-5).reverse() : [];
  return [`${n ? `${n} link${n > 1 ? "s" : ""} waiting for the next harvest.` : "No link is waiting."}`, ...(last.length ? ["", "The last ones:", ...last.map((q) => `• ${q.brand}, ${q.service}: ${q.said}`)] : []), "", "Send: /drop LINK, /drop lumacue LINK or /drop now LINK"].join("\n");
}

/** Keeps one link in the vault, once. q: { channel, brand, service, url, id?, who? }. */
export async function keep(env, q, now) {
  const id = await mark([q.channel, q.url, ...(q.ends || [])].join(" ")), L = (await env.VAULT.list({ prefix: "queue/drops/", limit: 1000 })).objects, there = L.some((o) => o.key.endsWith(`-${id}.json`));
  if (!there || q.trend) await env.VAULT.put(there ? L.find((o) => o.key.endsWith(`-${id}.json`)).key : `queue/drops/${new Date(now).toISOString().slice(0, 19).replace(/[-:]/g, "")}-${id}.json`, JSON.stringify({ id, channel: q.channel, brand: q.brand, service: q.service, url: q.url, ...(q.ends?.length ? { ends: q.ends } : {}), ...(q.id ? { ref: q.id } : {}), ...(q.who ? { who: q.who } : {}), ...(q.trend ? { trend: true } : {}), at: new Date(now).toISOString() }), { httpMetadata: { contentType: "application/json" } });
  await env.VAULT.put(`${TELL}${id}.json`, JSON.stringify({ id, at: new Date(now).toISOString(), now: Boolean(q.now), ...(q.trend ? { trend: true } : {}), service: q.service, brand: q.brand, ...(q.label ? { label: q.label } : {}), ...(q.who ? { who: q.who } : {}), ...(q.reply ? { reply: q.reply } : {}), ...(q.from ? { from: q.from } : {}), ...(q.batch ? { batch: q.batch } : {}) }));
  return { there };
}
/** Links that were sent together get one message, when each of them was finished or tried. Those that still wait speak for themselves later. */
async function together(env, now, send, M, done, objects, json) {
  let clips = 0, good = 0; const why = new Map(), wait = new Map(), late = [], add = (m, k) => m.set(k, (m.get(k) || 0) + 1), list = (m) => [...m].map(([k, n]) => (n > 1 ? `${k} (${n})` : k)).join(", ");
  for (const { key, t } of M) {
    const since = Math.floor(Date.parse(t.at) / 1000) * 1000, d = done.findLast((q) => q.id === t.id && Date.parse(q.at) >= since), k = objects.find((q) => q.key.endsWith(`-${t.id}.json`))?.key;
    if (d) { const n = /stored/.test(d.said) && !/^nothing/.test(d.said); if (n) { good++; clips += parseInt(d.said, 10) || 1; } else add(why, d.said.replace(/^nothing stored: /, "")); continue; }
    const q = k ? await json(k) : null; if (q?.tried && Date.parse(q.tried) >= since) add(wait, q.last); else if (t.now && now - since > SLOW) add(wait, "the harvest on GitHub did not finish"); else return; if (k) late.push([key, t]);
  }
  const bad = [...why.values()].reduce((a, b) => a + b, 0), rest = [...wait.values()].reduce((a, b) => a + b, 0), trend = M.some((q) => q.t.trend);
  const text = [`${good ? "✅" : rest ? "⏳" : "❌"} ${M.length} links: ${clips} clip${clips === 1 ? "" : "s"} stored.`, good ? `• ${good} link${good > 1 ? "s" : ""} brought footage. ${trend ? "They are edited before all others and come here for your tap." : "The edits come here with Approve and Reject when they are ready."}` : "", bad ? `• ${bad} gave nothing: ${list(why)}` : "", rest ? `• ${rest} wait for the next harvest: ${list(wait)}` : ""].filter(Boolean).join("\n");
  if (!(await send(text, M[0].t.reply, M[0].t.from))) return; const stay = new Set(late.map(([k]) => k));
  for (const [key, { batch, ...t }] of late) await env.VAULT.put(key, JSON.stringify({ ...t, late: true })); for (const { key } of M) if (!stay.has(key)) await env.VAULT.delete(key);
}

export const MOST = 10;
/** Links pasted without a command, or after /yt: { links, bad, trend } or null when the message is something else. Only YouTube, Twitch clips and Reddit posts; packs need their page, so they stay with /drop. */
export function pasted(text) {
  const t = String(text || "").trim(), yt = /^\/yt(?:@\w+)?(?:\s|$)/i.test(t); if (!yt && t.startsWith("/")) return null;
  const words = t.replace(/^\/yt(?:@\w+)?/i, "").split(/[\s,]+/).filter(Boolean), links = [], bad = [], seen = new Set();
  for (const w of words) { if (!/^(?:https?:\/\/)?(?:[\w-]+\.)+[a-z]{2,}\//i.test(w)) continue; const q = read(w); if (!q || q.no || q.service === "pack") bad.push(q?.no || (q ? "For a scene pack write /drop LINK, or use Add in Studio." : "One link is not from YouTube, Twitch or Reddit.")); else if (!seen.has(q.url)) { seen.add(q.url); links.push(q); } }
  return yt || links.length ? { links, bad, brand: words.map((w) => w.toLowerCase().match(/^#?(nearr|lumacue)[:!]?$/)?.[1]).find(Boolean), trend: words.some((w) => /^#?trend(?:ing)?[:!]?$/i.test(w)) } : null;
}
/** Keeps several links and starts the harvest. more: { who, trend, now, reply }. Returns { kept, over, run }. */
export async function many(env, links, now, more = {}) {
  const L = links.slice(0, MOST), batch = L.length > 1 ? (await mark(L.map((q) => q.url).join(" ") + now)) : ""; for (const q of L) await keep(env, { ...q, ...more, ...(more.brand && q.service === "youtube" ? { brand: more.brand, channel: `channel_${more.brand}` } : { brand: "doomroast", channel: "channel_doomroast" }), batch }, now);
  return { kept: L.length, over: links.length - L.length, run: more.now ? await started(env, L.every((q) => q.service === "youtube")) : null };
}
export async function paste(env, p, now, reply, from) {
  if (!p.links.length) return p.bad.length ? [...new Set(p.bad)].join("\n") : `Paste up to ${MOST} YouTube links in one message. Write trend in front when they have to be edited and posted first.`;
  const r = await many(env, p.links, now, { trend: p.trend, brand: p.brand, now: true, reply, from }), n = `${r.kept} link${r.kept > 1 ? "s" : ""}`;
  return [`📥 ${n} for ${(p.brand || "doomroast").toUpperCase()}${p.trend ? ", as a trend" : ""}. ${r.run.ok ? "Harvesting now, I tell you here when it is done." : `They wait for the next harvest. ${r.run.why}`}`, r.over ? `Only ${MOST} at a time: ${r.over} left out.` : "", p.bad.length ? `${p.bad.length} not taken: ${[...new Set(p.bad)].join(" ")}` : ""].filter(Boolean).join("\n");
}

/** What became of the links the owner sent, one message for each (user, 2027-01-02). Runs every five minutes; tools/drops.py writes the results. send(text, reply) says whether it arrived. */
export async function report(env, now, send) {
  const L = (await env.VAULT.list({ prefix: TELL, limit: 100 })).objects; if (!L.length) return; const json = async (k) => { const o = await env.VAULT.get(k); return o ? o.json() : null; };
  const [done, wait] = await Promise.all([json("state/drops_done.json"), env.VAULT.list({ prefix: "queue/drops/", limit: 1000 })]);
  const T = (await Promise.all(L.map(async (o) => ({ key: o.key, t: await json(o.key) })))).filter((q) => q.t), many = Map.groupBy(T.filter((q) => q.t.batch), (q) => q.t.batch);
  for (const M of many.values()) await together(env, now, send, M, done || [], wait.objects, json);
  for (const { key, t } of T.filter((q) => !q.t.batch)) {
    const o = { key }, since = Math.floor(Date.parse(t.at) / 1000) * 1000, d = (done || []).findLast((q) => q.id === t.id && Date.parse(q.at) >= since), name = [t.who, t.label || SERVICE[t.service]].filter(Boolean).join(", ");
    if (d) {
      const good = /stored/.test(d.said) && !/^nothing/.test(d.said), why = String(d.said).replace(/^nothing stored: /, "");
      if (await send(good ? `✅ Harvest done (${name}): ${d.said}. The edit comes here with Approve and Reject when it is ready.` : `❌ Harvest done (${name}), but nothing was kept: ${why}.`, t.reply, t.from)) await env.VAULT.delete(o.key);
    } else if (t.now && !t.late) {
      const k = wait.objects.find((q) => q.key.endsWith(`-${t.id}.json`))?.key, q = k ? await json(k) : null, tried = q?.tried && Date.parse(q.tried) >= since;
      if ((tried || now - since > SLOW) && await send(`⏳ Not this time (${name}): ${tried ? q.last : "the harvest on GitHub did not finish"}. ${k ? "I kept the link and try again at the next harvest." : "Please send the link again."}`, t.reply, t.from)) k ? await env.VAULT.put(o.key, JSON.stringify({ ...t, late: true })) : await env.VAULT.delete(o.key);
    } else if (now - since > 14 * 864e5) await env.VAULT.delete(o.key);
  }
}
/** Starts the harvest of the kept links: { ok, why }. */
export async function started(env, tube = false) { const said = await start(env, tube); return { ok: said === "started", why: said === "started" ? "" : WHY[said] || `GitHub did not let me start it right now (code ${said}).` }; }

/** The answer to a /drop message, or null when it is none. */
export async function drop(env, text, now, reply, from) {
  const q = parse(text); if (!q) return null; if (q.list) return list(env); if (q.no) return q.no;
  const BRAND = q.brand.toUpperCase(), { there } = await keep(env, { ...q, reply, from }, now);
  const queued = `${there ? "Already queued" : "Queued"} for ${BRAND} — ${NEXT}`; if (!q.now) return queued;
  const run = await started(env, q.service === "youtube"); return run.ok ? `Harvesting now... (${BRAND}) I tell you here when it is done.${q.ends ? ` The first file is the edit, the other ${q.ends.length > 1 ? "two bring" : "one brings"} the hard cuts of the ending.` : ""}` : `${queued}. ${run.why}`;
}
