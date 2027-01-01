// /drop in Telegram (user, 2027-01-01): a link the owner sends is kept in the vault (queue/drops/<time>-<id>.json), and harvest_vault.yml takes those links before everything else (tools/drops.py).
//   /drop URL     /drop lumacue URL     /drop now URL     /drop now nearr URL     /drop   (what waits and what became of the last ones)
// A link to a shared folder is a key: it goes into the private vault only, never into a log or an answer. Only the owner's chat gets here (telegram() in taps.js checks that).
const BRANDS = { doomroast: "channel_doomroast", lumacue: "channel_lumacue", nearr: "channel_nearr" };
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
  return null;
}

/** What a message asks for: { now, channel, url, service } or { no } with the answer to send. null: it is no /drop at all; { list } without a link. */
export function parse(text) {
  const m = String(text || "").trim().match(/^\/drop(?:@\w+)?(?:\s+([\s\S]*))?$/i); if (!m) return null;
  const words = (m[1] || "").split(/\s+/).filter(Boolean); if (!words.length) return { list: true };
  let now = false, brand = null, url = null;
  for (const w of words) {
    const k = w.toLowerCase();
    if (k === "now" && !url) now = true; else if (BRANDS[k] && !brand) brand = k; else if (!url) url = w; else return { no: "One link at a time, please." };
  }
  if (!url) return { no: "There is no link in it. Like this: /drop lumacue LINK" };
  const q = read(url); if (!q) return { no: "I can take links from YouTube, Twitch clips, Reddit, Mega, MediaFire, Google Drive and Pixeldrain. If the brand is in it, write doomroast, lumacue or nearr." };
  if (q.no) return q;
  brand ||= q.service === "pack" ? "lumacue" : "doomroast";
  if (q.service !== "pack" && brand !== "doomroast") return { no: `${{ youtube: "YouTube", twitch: "Twitch", reddit: "Reddit" }[q.service]} links go to Doomroast only. ${q.service === "youtube" ? "The free tunnel gives 720p, and " : ""}${brand === "nearr" ? "NEARR" : "Lumacue"} needs scene packs in 1080p or more: send a Mega, MediaFire or Drive link.` };
  return { now, brand, channel: BRANDS[brand], ...q };
}

const mark = async (s) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)))].slice(0, 5).map((b) => b.toString(16).padStart(2, "0")).join("");

/** Starts harvest_vault.yml for the dropped links alone. GITHUB_DISPATCH_TOKEN: a fine-grained token for this one repository with "Actions: read and write" and nothing else. */
async function start(env) {
  if (!env.GITHUB_DISPATCH_TOKEN) return "none";
  const key = String(env.GITHUB_DISPATCH_TOKEN).match(/(?:github_pat|gh[a-z])_\w+/)?.[0]; if (!key) return "form";      // a paste can bring blanks or other characters along
  try {
    const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/harvest_vault.yml/dispatches`, { method: "POST", headers: { Authorization: `Bearer ${key}`, Accept: "application/vnd.github+json", "User-Agent": "clip-engine", "Content-Type": "application/json" }, body: JSON.stringify({ ref: "main", inputs: { only: "drops" } }) });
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

/** The answer to a /drop message, or null when it is none. */
export async function drop(env, text, now) {
  const q = parse(text); if (!q) return null; if (q.list) return list(env); if (q.no) return q.no;
  const id = await mark(`${q.channel} ${q.url}`), BRAND = q.brand.toUpperCase(), L = (await env.VAULT.list({ prefix: "queue/drops/", limit: 1000 })).objects, there = L.some((o) => o.key.endsWith(`-${id}.json`));
  if (!there) await env.VAULT.put(`queue/drops/${new Date(now).toISOString().slice(0, 19).replace(/[-:]/g, "")}-${id}.json`, JSON.stringify({ id, channel: q.channel, brand: q.brand, service: q.service, url: q.url, ...(q.id ? { ref: q.id } : {}), at: new Date(now).toISOString() }), { httpMetadata: { contentType: "application/json" } });
  const queued = `${there ? "Already queued" : "Queued"} for ${BRAND} — ${NEXT}`; if (!q.now) return queued;
  const said = await start(env);
  return said === "started" ? `Harvesting now... (${BRAND})` : `${queued}. ${WHY[said] || `GitHub did not let me start it right now (code ${said}).`}`;
}
