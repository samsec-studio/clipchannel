// Posts approved clips to Instagram, one per slot and account, through Meta's official API.
// It only takes clips from queue/, and a clip only gets there after a tap in Telegram (tools/approvals.py).
// A clip is never tried twice once Instagram may have published it. Logs hold ids and reasons only, never a login or a caption.
const API = "https://graph.facebook.com/v27.0";
const CHANNELS = ["channel_doomroast", "channel_lumacue", "channel_nearr"];
const LATE = 60;          // minutes a slot stays open when the publisher was late
const GIVE_UP = 40;       // minutes Instagram may take to process one video
const LINK_LIFE = 3600;   // seconds a video link works

const minutes = (hhmm) => { const [h, m] = hhmm.trim().split(":").map(Number); return h * 60 + m; };

/** The slot that is due now and not used yet: { day, slot } or null. */
export function due(now, env, state) {
  const local = new Date(now + Number(env.UTC_OFFSET || 0) * 3600e3), day = local.toISOString().slice(0, 10), at = local.getUTCHours() * 60 + local.getUTCMinutes();
  let slots = env.SLOTS.split(",").map((s) => s.trim());
  const warm = !state.first || now - Date.parse(state.first) < Number(env.WARM_DAYS || 7) * 864e5;
  if (warm) slots = slots.filter((_, i) => i === 1 || i === 3);
  const used = state.day === day ? state.used : [];
  const slot = slots.find((s) => at >= minutes(s) && at < minutes(s) + LATE && !used.includes(s));
  return slot ? { day, slot, used } : null;
}

async function mac(key, text) {
  const k = await crypto.subtle.importKey("raw", new TextEncoder().encode(key), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return [...new Uint8Array(await crypto.subtle.sign("HMAC", k, new TextEncoder().encode(text)))].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function same(a, b) { let d = a.length ^ b.length; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i % (b.length || 1)); return d === 0; }

/** A link to one clip that stops working after an hour. */
export async function link(env, id, now) {
  const e = Math.floor(now / 1000) + LINK_LIFE;
  return `${env.PUBLIC_URL.replace(/\/+$/, "")}/v/${id}.mp4?e=${e}&s=${await mac(env.LINK_KEY, `${id}|${e}`)}`;
}

async function graph(path, token, form) {
  let r;
  try { r = await fetch(`${API}/${path}`, { method: form ? "POST" : "GET", headers: { Authorization: `OAuth ${token}` }, body: form ? new URLSearchParams(form) : undefined }); }
  catch { throw Object.assign(new Error("Instagram did not answer"), { unsure: true }); }
  let body = {};
  try { body = await r.json(); } catch { if (r.ok) throw Object.assign(new Error("Instagram's answer could not be read"), { unsure: true }); }
  if (!r.ok) throw Object.assign(new Error(`Instagram said ${r.status}: ${String(body?.error?.error_user_msg || body?.error?.message || "no reason given").slice(0, 200)}`), { unsure: r.status >= 500 });
  return body;
}

async function tell(env, text) {
  if (!env.TELEGRAM_BOT_TOKEN || !env.TELEGRAM_CHAT_ID) return;
  try { await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/sendMessage`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ chat_id: env.TELEGRAM_CHAT_ID, text }) }); }
  catch { console.log("Telegram did not answer"); }
}

/** One account, one step. Returns what happened, in a word or two. */
export async function step(env, channel, account, now) {
  const file = `state/drip_${channel}.json`, old = await env.VAULT.get(file);
  const state = old ? await old.json() : {}; let tag = old?.etag;
  // Saved only when nobody else changed it since, so two runs can never post the same clip.
  const save = async () => {
    const put = await env.VAULT.put(file, JSON.stringify(state), { onlyIf: tag ? { etagMatches: tag } : new Headers({ "If-None-Match": "*" }) });
    if (put) tag = put.etag;
    return Boolean(put);
  };
  const drop = async (why) => {
    const p = state.pending; state.pending = null;
    if (!(await save())) return "busy";
    await env.VAULT.put(`failed/${channel}/${p.id}.json`, JSON.stringify({ ...p, why, at: new Date(now).toISOString() })); await env.VAULT.delete(p.key);
    console.log(`${channel}: ${p.id} failed: ${why}`); await tell(env, `${channel}: a clip was not posted on Instagram.\n${why}\nIt will not be tried again by itself.`);
    return "failed";
  };

  if (state.pending) {
    const p = state.pending;
    if (p.stage === "publishing") return drop("The last step was interrupted, so it may be on Instagram already: look at the account first.");
    let status;
    try { status = (await graph(`${p.box}?fields=status_code`, account.token)).status_code; } catch (x) { status = x.unsure ? "IN_PROGRESS" : "ERROR"; }
    if (status === "ERROR" || status === "EXPIRED") return drop(`Instagram could not process the video (${status}).`);
    if (status !== "FINISHED") return now - p.since > GIVE_UP * 60e3 ? drop("Instagram took too long to process the video.") : "processing";
    p.stage = "publishing";
    if (!(await save())) return "busy";
    let media;
    try { media = (await graph(`${account.ig_id}/media_publish`, account.token, { creation_id: p.box })).id; }
    catch (x) { return drop(x.unsure ? `${x.message}. It may be on Instagram already: look at the account first.` : x.message); }
    const at = new Date(now).toISOString();
    await env.VAULT.put(`posted/${channel}/${p.id}.json`, JSON.stringify({ id: p.id, media, slot: p.slot, features: p.features, posted: at }));
    state.pending = null; state.first ||= at; await save();
    await env.VAULT.delete([p.key, `clips/${p.id}.mp4`, `clips/${p.id}.json`]);
    let note = "";                                                        // the clip is public and written down, so a comment that fails changes nothing and is not tried again
    if (p.comment && media) { try { await graph(`${media}/comments`, account.token, { message: p.comment }); } catch { note = `\nThe first comment did not work (is instagram_manage_comments allowed?). To paste by hand: ${p.comment}`; } }
    console.log(`${channel}: ${p.id} posted`); await tell(env, `${channel}: a clip is live on Instagram (${p.slot} slot).${note}`);
    return "posted";
  }

  const slot = due(now, env, state);
  if (!slot) return "no slot now";
  const next = (await env.VAULT.list({ prefix: `queue/${channel}/`, limit: 1 })).objects[0];
  if (!next) return "queue empty";
  const got = await env.VAULT.get(next.key); if (!got) return "busy";
  const item = await got.json(), done = await env.VAULT.head(`posted/${channel}/${item.id}.json`), video = await env.VAULT.head(`clips/${item.id}.mp4`);
  if (done || !video || item.channel !== channel) { await env.VAULT.delete(next.key); console.log(`${channel}: ${item.id} left out`); return "left out"; }
  state.day = slot.day; state.used = [...slot.used, slot.slot];
  if (!(await save())) return "busy";                                    // the slot is taken before Instagram is asked, so it can never be used twice
  state.pending = { id: item.id, key: next.key, slot: slot.slot, since: now, stage: "processing", features: item.features || {}, ...(item.comment ? { comment: String(item.comment).slice(0, 300) } : {}) };
  try { state.pending.box = (await graph(`${account.ig_id}/media`, account.token, { media_type: "REELS", video_url: await link(env, item.id, now), caption: item.caption, thumb_offset: String(item.thumb_offset || 0), share_to_feed: "true" })).id; }
  catch (x) {
    if (!x.unsure) return drop(x.message);
    state.pending = null; await save(); await tell(env, `${channel}: ${x.message}. The clip stays in the queue for the next slot.`); return "later";      // nothing is public after this step, so waiting is safe
  }
  await save(); return "started";
}

export default {
  async scheduled(event, env) {
    if (env.PREVIEW_ONLY !== "false") { console.log("preview only: nothing is posted"); return; }      // the big lock (user, 2026-12-31), beside PUBLISH
    if (env.PUBLISH !== "on") { console.log("the publisher is off"); return; }
    if (!env.PUBLIC_URL || !env.LINK_KEY || !env.IG_ACCOUNTS_JSON) { console.log("not set up: PUBLIC_URL, LINK_KEY or IG_ACCOUNTS_JSON is missing"); return; }
    let accounts; try { accounts = JSON.parse(env.IG_ACCOUNTS_JSON); } catch { console.log("IG_ACCOUNTS_JSON is not in the right format"); return; }
    await Promise.all(CHANNELS.filter((c) => accounts[c]?.token && accounts[c]?.ig_id).map(async (c) => {
      try { console.log(`${c}: ${await step(env, c, accounts[c], event.scheduledTime ?? Date.now())}`); } catch (x) { console.log(`${c}: stopped (${x.name})`); }
    }));
  },

  // Only Instagram uses this: one clip, for one hour, with a signed link.
  async fetch(request, env) {
    const url = new URL(request.url), m = url.pathname.match(/^\/v\/([0-9a-f]{16})\.mp4$/), e = Number(url.searchParams.get("e")), no = () => new Response("Not found", { status: 404 });
    if (!m || !env.LINK_KEY || !["GET", "HEAD"].includes(request.method) || !(e > Date.now() / 1000) || !same(await mac(env.LINK_KEY, `${m[1]}|${e}`), url.searchParams.get("s") || "")) return no();
    const key = `clips/${m[1]}.mp4`, head = { "Content-Type": "video/mp4", "Accept-Ranges": "bytes", "Cache-Control": "private, no-store" };
    if (request.method === "HEAD") { const o = await env.VAULT.head(key); return o ? new Response(null, { headers: { ...head, "Content-Length": String(o.size) } }) : no(); }
    const part = request.headers.has("range"), o = await env.VAULT.get(key, part ? { range: request.headers } : {}).catch(() => "range");
    if (o === "range") return new Response(null, { status: 416 });
    if (!o) return no();
    if (!part || !o.range) return new Response(o.body, { headers: { ...head, "Content-Length": String(o.size) } });
    const from = o.range.offset ?? o.size - o.range.suffix, length = o.range.length ?? o.size - from;
    return new Response(o.body, { status: 206, headers: { ...head, "Content-Range": `bytes ${from}-${from + length - 1}/${o.size}`, "Content-Length": String(length) } });
  },
};
