// Posts approved clips, one per slot and account: to Instagram through Meta's official API, to TikTok through Zernio (user, 2026-12-31).
// The two are separate lanes with their own queue (queue/, tiktok/) and memory, so one that fails never stops the other. The video is deleted when the last of them is done with it.
// It only takes clips from queue/ and tiktok/, and a clip only gets there after a tap in Telegram (taps.js, at once; tools/approvals.py does the rest).
// /studio is the Telegram Mini App with the numbers (user, 2026-12-31): the page is empty of data, and /studio/api/data answers only the owner, proved by Telegram's own signature.
// One clip, three times (user, 2026-12-31): TikTok in its slot, Instagram two hours after it (after()), YouTube four hours after it (tools/approvals.py youtube_lane, from youtube/).
// Once 14 posts of an account have numbers, its clips wait for its strongest hours (held(); state/slot_plan.json from tools/analytics_loop.py). Replies to viewers: engage.js.
// A clip is never tried twice once Instagram or TikTok may have published it. Logs hold ids and reasons only, never a login or a caption.
import { isHelper, manage, team } from "./helpers.js";
import { kick, quiet } from "./kick.js";
import { PAGE } from "./studio.js";
import { vault } from "./vault.js";
import { CHANNELS, TIKTOK, graph, mac, memory, same, sign, zernio } from "./lib.js";
import { bot, choose, listen, telegram } from "./taps.js";
import { login, until } from "./guest.js";
import { add } from "./add.js";
import { report } from "./drop.js";
import { engage } from "./engage.js";
import WAVES from "../../../config/waves.json" with { type: "json" };
const LATE = 60;          // minutes a slot stays open when the publisher was late
const GIVE_UP = 40;       // minutes Instagram may take to process one video
const LINK_LIFE = 3600;   // seconds a video link works
const TIKTOK_LINK = 6 * 3600;   // Zernio collects the video itself and may take its time
const TIKTOK_SEND = 40;         // minutes the same request is repeated when Zernio does not answer
const DASHBOARD = "analytics/dashboard.json", STUDIO_LIFE = 12 * 3600;      // made by tools/dashboard.py; seconds after which the Mini App has to be opened again
const AFTER_TIKTOK = 120;       // minutes between TikTok and Instagram
const APART = 60;               // least minutes between two Reels of an account
const PLAN_LIFE = 14;           // days the plan of the strongest hours counts
const TIKTOK_WAIT = 120;        // minutes TikTok may take to publish

const minutes = (hhmm) => { const [h, m] = hhmm.trim().split(":").map(Number); return h * 60 + m; };

/** Posts a day for each account on each platform (user, 2027-01-01): the two of WARM_SLOTS in the warm-up; from FULL_FROM on, a date in local time, the account's own list (SLOTS_DOOMROAST) or else SLOTS. Without a date it stays at two. The daily batch, YouTube and the Mini App read the same lines (times in tools/vault.py). */
export const warming = (env, day) => !env.FULL_FROM || day < env.FULL_FROM;
const slotsOf = (env, day, channel) => (warming(env, day) ? env.WARM_SLOTS || "12:30,19:30" : env[`SLOTS_${String(channel).replace("channel_", "").toUpperCase()}`] || env.SLOTS).split(",").map((s) => s.trim());
const most = (env, day, channel) => slotsOf(env, day, channel).length;

/** The next n times of an account on TikTok, as due() will count them: for the Mini App. used: the memory of the lane. */
export function ahead(env, channel, state, n, now) {
  const shift = Number(env.UTC_OFFSET || 0) * 3600e3, out = [];
  for (let d = 0; d < 60 && out.length < n; d++) {
    const day = new Date(now + shift + d * 864e5).toISOString().slice(0, 10), used = state?.day === day ? state.used || [] : [];
    for (const s of slotsOf(env, day, channel)) { const t = Date.parse(`${day}T${s}:00Z`) - shift; if (out.length < n && !used.includes(s) && t + LATE * 60e3 > now) out.push(Math.max(t, now)); }
  }
  return out;
}

/** The slot that is due now and not used yet: { day, slot } or null. */
export function due(now, env, state, channel) {
  const local = new Date(now + Number(env.UTC_OFFSET || 0) * 3600e3), day = local.toISOString().slice(0, 10), at = local.getUTCHours() * 60 + local.getUTCMinutes();
  const slots = slotsOf(env, day, channel), used = state.day === day ? state.used : []; if (used.length >= slots.length) return null;
  const slot = slots.find((s) => at >= minutes(s) && at < minutes(s) + LATE && !used.includes(s));
  return slot ? { day, slot, used } : null;
}

/** When a clip may go to Instagram: a time (two hours after TikTok took it), null while TikTok still has it before it, or "slot" when TikTok will not have it: then Instagram keeps the slots itself. */
async function after(env, channel, id, now) {
  const got = await env.VAULT.get(`published/tiktok/${channel}/${id}.json`);
  if (got) { const r = await got.json(); return { at: Date.parse(r.posted) + AFTER_TIKTOK * 60e3, launch: r.slot }; }
  const kept = await env.VAULT.get(`state/tiktok_${channel}.json`), lane = kept ? await kept.json() : {};
  if (!env[TIKTOK[channel]?.[0]] || !env[TIKTOK[channel]?.[1]] || lane.blocked && now - lane.blocked < 864e5) return "slot";      // no login, or it was refused today
  return lane.pending?.id === id || (await env.VAULT.list({ prefix: `tiktok/${channel}/`, limit: 1000 })).objects.some((o) => o.key.endsWith(`_${id}.json`)) ? null : "slot";
}

/** The strongest hours first, or null while an account has too little data (tools/analytics_loop.py writes the plan only from 14 posts on). */
async function planned(env, channel, now) {
  const got = await env.VAULT.get("state/slot_plan.json"); if (!got) return null;
  const plan = await got.json().catch(() => null), order = plan?.channels?.[channel]?.order;
  return Array.isArray(order) && now - Date.parse(plan.updated) < PLAN_LIFE * 864e5 ? order : null;
}

/** Whether a clip should wait: as many stronger slots as clips are still to come today. One day in five every slot is used, so that the other hours keep getting numbers. The warm-up stays as it is. */
export function held(now, env, state, order, waiting, slot, channel) {
  if (!order || warming(env, slot.day) || Math.floor(Date.parse(slot.day) / 864e5) % 5 === 0) return false;
  const rank = (s) => { const i = order.indexOf(s); return i < 0 ? order.length : i; };
  return slotsOf(env, slot.day, channel).filter((s) => minutes(s) > minutes(slot.slot) && !slot.used.includes(s) && rank(s) < rank(slot.slot)).length >= waiting;
}

/** Who opened the Mini App: "owner", "stranger" (a real Telegram user, but not you) or "" (not signed by Telegram for this bot, or too old). core.telegram.org/bots/webapps */
export async function visitor(env, raw, now) {
  if (!env.TELEGRAM_BOT_TOKEN || !raw || raw.length > 4096) return "";
  const L = [...new URLSearchParams(raw)], said = L.filter(([k]) => k === "hash"), rest = L.filter(([k]) => k !== "hash");
  if (said.length !== 1 || new Set(rest.map(([k]) => k)).size !== rest.length) return "";
  const text = rest.map(([k, v]) => `${k}=${v}`).sort().join("\n");
  if (!same(await mac(await sign("WebAppData", env.TELEGRAM_BOT_TOKEN), text), said[0][1])) return "";
  const q = Object.fromEntries(rest), at = Number(q.auth_date) * 1000;
  if (!(at > now - STUDIO_LIFE * 1000) || at > now + 300e3) return "";
  let user; try { user = JSON.parse(q.user); } catch { return ""; }
  return env.TELEGRAM_CHAT_ID && String(user?.id) === String(env.TELEGRAM_CHAT_ID) ? "owner" : "stranger";      // in a private chat the number of the chat is the number of the person
}

/** Who may use the app: the owner, or another account that the owner opened with the password (guest.js). */
const enter = async (env, raw, now) => { const who = await visitor(env, raw, now); return who === "stranger" && (await helper(env, raw) || await until(env, raw, now)) ? "owner" : who; };
/** Only asked after visitor() has proved the signature. */
const helper = (env, raw) => { let id; try { id = JSON.parse(new URLSearchParams(raw).get("user")).id; } catch { return false; } return isHelper(env, id); };

async function studio(request, env, path, now) {
  if (request.method !== "GET") return new Response("Not found", { status: 404 });
  const safe = { "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store" };
  if (path === "/studio") {
    const nonce = crypto.randomUUID().replaceAll("-", "");
    return new Response(PAGE.replaceAll("__NONCE__", nonce), { headers: { ...safe, "Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": `default-src 'none'; script-src 'nonce-${nonce}'; style-src 'nonce-${nonce}'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors https://web.telegram.org https://*.telegram.org` } });
  }
  const say = (status, body) => new Response(JSON.stringify(body), { status, headers: { ...safe, "Content-Type": "application/json; charset=utf-8" } });
  const raw = (request.headers.get("Authorization") || "").match(/^tma (.+)$/)?.[1], who = await enter(env, raw, now);
  if (who !== "owner") return who ? say(403, { error: "not yours" }) : say(401, { error: "open it from the bot" });
  const got = await env.VAULT.get(DASHBOARD); if (!got) return say(404, { error: "no dashboard yet" });
  return say(200, { ...(await got.json()), live: { preview_only: env.PREVIEW_ONLY !== "false", publish: env.PUBLISH === "on" }, guest: await visitor(env, raw, now) === "stranger" && !(await helper(env, raw)), owner: await visitor(env, raw, now) === "owner" });
}

/** A link to one clip that stops working after an hour (life: seconds). */
export async function link(env, id, now, life = LINK_LIFE) {
  const e = Math.floor(now / 1000) + life;
  return `${env.PUBLIC_URL.replace(/\/+$/, "")}/v/${id}.mp4?e=${e}&s=${await mac(env.LINK_KEY, `${id}|${e}`)}`;
}

/** Only a refused login may ring in Telegram (user, 2026-12-31). All other news stands in the log, in posted/ or failed/, and in the Mini App. */
async function tell(env, text, login = false) {
  if (!login) return;
  if (!env.TELEGRAM_BOT_TOKEN || !env.TELEGRAM_CHAT_ID) return;
  for (const chat_id of await team(env)) try { await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/sendMessage`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ chat_id, text }) }); }
  catch { console.log("Telegram did not answer"); }
}

/** Takes the finished clip out of its queue, and the video out of the vault unless another lane still needs it. */
async function finish(env, key, others, channel, id) {
  await env.VAULT.delete(key);
  let waiting = false; for (const other of others) waiting ||= (await env.VAULT.list({ prefix: `${other}/${channel}/`, limit: 1000 })).objects.some((o) => o.key.endsWith(`_${id}.json`));
  if (!waiting) await env.VAULT.delete([`clips/${id}.mp4`, `clips/${id}.json`]);
}

/** The text as it may be posted at that moment: a New Year line leaves when its days are over. The same as settle in tools/occasion.py. */
export function settle(text, now) {
  const day = new Date(now + 3600e3).toISOString().slice(0, 10), parts = String(text || "").split("\n\n");
  const old = new Set(WAVES.waves.filter((w) => day < w.from || day > w.to).flatMap((w) => [w.description, w.comment].flatMap((p) => Object.values(p).flat())));
  return parts.filter((p) => !old.has(p.trim())).join("\n\n");
}

/** The same request as post_body in tiktok_publisher.py. A clip only comes here after the owner saw it and tapped Approve: that is the preview and the consent TikTok asks for. */
export function tiktokBody(id, item, url) {
  const text = String(item.caption || "").slice(0, 2200);
  return { content: text, mediaItems: [{ type: "video", url }], publishNow: true, platforms: [{ platform: "tiktok", accountId: id, platformOptions: {
    privacyLevel: "PUBLIC_TO_EVERYONE", allowComment: true, allowDuet: true, allowStitch: true, videoCoverTimestampMs: Number(item.thumb_offset) || 1000, contentPreviewConfirmed: true, expressConsentGiven: true,
    ...(/#ad\b/i.test(text) ? { commercialContentType: "brand_organic" } : {}) } }] };
}

/** TikTok: one account, one step. account: { key, id }. */
export async function tiktokStep(env, channel, account, now) {
  const { state, save } = await memory(env, `state/tiktok_${channel}.json`);
  const drop = async (why) => {
    const p = state.pending; state.pending = null;
    if (!(await save())) return "busy";
    await env.VAULT.put(`failed/tiktok/${channel}/${p.id}.json`, JSON.stringify({ ...p, why, at: new Date(now).toISOString() })); await env.VAULT.delete(p.key);
    console.log(`${channel}: ${p.id} failed on TikTok: ${why}`); await tell(env, `${channel}: a clip was not posted on TikTok.\n${why}\nIt will not be tried again by itself.`);
    return "failed";
  };
  // Repeated with the same key and the very same body until Zernio answers: Zernio then gives back the first post and makes no second one.
  const send = async () => {
    const p = state.pending, got = await env.VAULT.get(p.key), again = p.tries > 0;
    if (!got) return drop("The clip left the queue while it was being sent: look at the account first.");
    const item = await got.json(); item.caption = settle(item.caption, p.since);      // since and not now: a repeat has to be the very same request
    p.tries = (p.tries || 0) + 1; if (!(await save())) return "busy";
    try {
      const post = await zernio("posts", account.key, tiktokBody(account.id, item, await link(env, p.id, p.since, TIKTOK_LINK)), `clip-${p.id}-${p.since}`);
      if (!post.id) return drop("Zernio took the clip but gave no number for it: look at the account first.");
      p.post = String(post.id);
    } catch (x) {
      if (x.unsure) return now - p.since > TIKTOK_SEND * 60e3 ? drop(`${x.message}. It may be on TikTok already: look at the account first.`) : "sending";
      if (x.twice || again) return drop(`${x.message}. It may be on TikTok already: look at the account first.`);
      if (!x.later) return drop(x.message);
      state.pending = null; state.blocked = now; await save(); console.log(`${channel}: ${x.message}`); await tell(env, `${channel}: ${x.message}. The clip stays in the queue for the next TikTok slot.`, x.login); return "later";      // refused before anything was made, so waiting is safe
    }
    return (await save()) ? "sent" : "busy";
  };

  if (state.pending) {
    const p = state.pending;
    if (!p.post) return send();
    let post; try { post = await zernio(`posts/${encodeURIComponent(p.post)}`, account.key); } catch (x) { if (!x.unsure && !x.later) return drop(`${x.message}. It may be on TikTok already: look at the account first.`); }
    const leg = post?.platforms?.find((q) => q.platform === "tiktok");
    if (leg?.status === "failed" || leg?.status === "cancelled") return drop(`TikTok did not take it: ${String(leg.error?.message || leg.error || leg.status).slice(0, 200)}`);
    if (leg?.status !== "published") return now - p.since > TIKTOK_WAIT * 60e3 ? drop("TikTok took too long. Zernio may still publish it: look there and at the account first.") : "processing";
    const at = new Date(now).toISOString();
    await env.VAULT.put(`published/tiktok/${channel}/${p.id}.json`, JSON.stringify({ id: p.id, post: p.post, video: leg.platformPostId || null, url: leg.platformPostUrl || null, slot: p.slot, features: p.features, posted: at }));
    state.pending = null; state.blocked = null; state.first ||= at; state.last = { id: p.post, at, hook: String(p.features?.hook || "").slice(0, 120) }; await save(); await finish(env, p.key, ["queue", "youtube"], channel, p.id);
    console.log(`${channel}: ${p.id} posted on TikTok`); await tell(env, `${channel}: a clip is live on TikTok (${p.slot} slot).${leg.publicPostUnconfirmed ? "\nTikTok did not confirm that it is public: look at the account." : ""}`);
    return "posted";
  }

  const slot = due(now, env, state, channel);
  if (!slot) return "no slot now";
  const waiting = (await env.VAULT.list({ prefix: `tiktok/${channel}/`, limit: 10 })).objects, next = waiting[0];
  if (!next) return "queue empty";
  if (held(now, env, state, await planned(env, channel, now), waiting.length, slot, channel)) return "waits for a stronger hour today";
  const got = await env.VAULT.get(next.key); if (!got) return "busy";
  const item = await got.json();
  if (await env.VAULT.head(`published/tiktok/${channel}/${item.id}.json`) || !(await env.VAULT.head(`clips/${item.id}.mp4`)) || item.channel !== channel) { await env.VAULT.delete(next.key); console.log(`${channel}: ${item.id} left out on TikTok`); return "left out"; }
  state.day = slot.day; state.used = [...slot.used, slot.slot]; state.pending = { id: item.id, key: next.key, slot: slot.slot, since: now, tries: 0, features: item.features || {} };
  return (await save()) ? send() : "busy";                                // slot and clip are written down before Zernio is asked
}

/** Instagram: one account, one step. Returns what happened, in a word or two. */
export async function step(env, channel, account, now) {
  const { state, save } = await memory(env, `state/drip_${channel}.json`);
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
    if (!(await env.VAULT.head(p.key))) return drop("It was rejected while Instagram was preparing it.");      // nothing is public before media_publish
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
    await env.VAULT.put(`posted/${channel}/${p.id}.json`, JSON.stringify({ id: p.id, media, slot: p.slot, ...(p.launch ? { launch: p.launch } : {}), features: p.features, posted: at }));
    state.pending = null; state.first ||= at; state.last = { id: media, at, hook: String(p.features?.hook || "").slice(0, 120) }; await save();
    await finish(env, p.key, ["tiktok", "youtube"], channel, p.id);
    let note = "";                                                        // the clip is public and written down, so a comment that fails changes nothing and is not tried again
    if (p.comment && media) { try { await graph(`${media}/comments`, account.token, { message: p.comment }); } catch { note = `\nThe first comment did not work (is instagram_manage_comments allowed?). To paste by hand: ${p.comment}`; } }
    console.log(`${channel}: ${p.id} posted`); await tell(env, `${channel}: a clip is live on Instagram (${p.slot} slot).${note}`);
    return "posted";
  }

  const waiting = (await env.VAULT.list({ prefix: `queue/${channel}/`, limit: 10 })).objects, next = waiting[0];
  if (!next) return "queue empty";
  const when = await after(env, channel, next.key.match(/_([0-9a-f]{16})\.json$/)?.[1], now); let slot;
  if (!when) return "waits for TikTok";
  if (when === "slot") {
    slot = due(now, env, state, channel); if (!slot) return "no slot now";
    if (held(now, env, state, await planned(env, channel, now), waiting.length, slot, channel)) return "waits for a stronger hour today";
  } else {
    const clock = (t) => new Date(t + Number(env.UTC_OFFSET || 0) * 3600e3).toISOString(), day = clock(now).slice(0, 10), used = state.day === day ? state.used : [];
    if (now < when.at) return "two hours after TikTok";
    if (state.last && now - Date.parse(state.last.at) < APART * 60e3) return "an hour between two Reels";
    if (used.length >= most(env, day, channel)) return `${most(env, day, channel)} a day: enough for today`;
    slot = { day, used, slot: clock(when.at).slice(11, 16), launch: when.launch };
  }
  const got = await env.VAULT.get(next.key); if (!got) return "busy";
  const item = await got.json(), done = await env.VAULT.head(`posted/${channel}/${item.id}.json`), video = await env.VAULT.head(`clips/${item.id}.mp4`);
  if (done || !video || item.channel !== channel) { await env.VAULT.delete(next.key); console.log(`${channel}: ${item.id} left out`); return "left out"; }
  state.day = slot.day; state.used = [...slot.used, slot.slot];
  if (!(await save())) return "busy";                                    // the slot is taken before Instagram is asked, so it can never be used twice
  state.pending = { id: item.id, key: next.key, slot: slot.slot, since: now, stage: "processing", ...(slot.launch ? { launch: slot.launch } : {}), features: item.features || {}, ...(item.comment ? { comment: settle(item.comment, now).slice(0, 300) } : {}) };
  try { state.pending.box = (await graph(`${account.ig_id}/media`, account.token, { media_type: "REELS", video_url: await link(env, item.id, now), caption: settle(item.caption, now), thumb_offset: String(item.thumb_offset || 0), share_to_feed: "true" })).id; }
  catch (x) {
    if (x.login) await tell(env, `${channel}: ${x.message}. The Instagram login has to be renewed.`, true);
    if (!x.unsure) return drop(x.message);
    state.pending = null; await save(); await tell(env, `${channel}: ${x.message}. The clip stays in the queue for the next slot.`); return "later";      // nothing is public after this step, so waiting is safe
  }
  await save(); return "started";
}

export default {
  async scheduled(event, env) {
    try { await listen(env, Date.now()); } catch (x) { console.log(`taps: ${x.name}`); }                      // first, and in preview too: a tap always gets its answer
    try { await report(env, Date.now(), async (text, reply, from) => {      // to everyone; under the link itself only in the chat it came from
      const home = String(from || env.TELEGRAM_CHAT_ID); let ok = false;
      for (const chat_id of await team(env)) { const done = await bot(env, "sendMessage", { chat_id, text, ...(reply && chat_id === home ? { reply_parameters: { message_id: reply, allow_sending_without_reply: true } } : {}) }); ok ||= Boolean(done); }
      return ok;
    }); } catch (x) { console.log(`links: ${x.name}`); }
    try { const said = await kick(env, Date.now()); if (said !== "not now" && said !== "done today") console.log(`daily batch: ${said}`); } catch (x) { console.log(`daily batch: ${x.name}`); }
    try { const said = await quiet(env, Date.now(), async (text) => { let ok = false; for (const chat_id of await team(env)) ok = Boolean(await bot(env, "sendMessage", { chat_id, text })) || ok; return ok; }); if (said === "told") console.log("no clip today: told"); } catch (x) { console.log(`quiet day: ${x.name}`); }
    if (env.PREVIEW_ONLY !== "false") { console.log("preview only: nothing is posted"); return; }      // the big lock (user, 2026-12-31), beside PUBLISH
    let accounts = {}; try { accounts = JSON.parse(env.IG_ACCOUNTS_JSON || "{}"); } catch { console.log("IG_ACCOUNTS_JSON is not in the right format"); }
    const now = event.scheduledTime ?? Date.now();
    const ready = env.PUBLISH === "on" && env.PUBLIC_URL && env.LINK_KEY; if (!ready) console.log(env.PUBLISH === "on" ? "not set up: PUBLIC_URL or LINK_KEY is missing" : "the publisher is off");
    if (ready) await Promise.all(CHANNELS.map(async (c) => {                          // Instagram first, then TikTok: one after the other, so that the last one sees that the video is free
      const key = env[TIKTOK[c][0]], id = env[TIKTOK[c][1]];
      if (accounts[c]?.token && accounts[c]?.ig_id) try { console.log(`${c}: Instagram: ${await step(env, c, accounts[c], now)}`); } catch (x) { console.log(`${c}: Instagram stopped (${x.name})`); }
      if (key && id) try { console.log(`${c}: TikTok: ${await tiktokStep(env, c, { key, id }, now)}`); } catch (x) { console.log(`${c}: TikTok stopped (${x.name})`); }
    }));
    let google = {}; try { google = JSON.parse(env.YT_ACCOUNTS_JSON || "{}"); } catch { console.log("YT_ACCOUNTS_JSON is not in the right format"); }
    await Promise.all(CHANNELS.map((c) => engage(env, c, { instagram: accounts[c]?.token && accounts[c]?.ig_id ? accounts[c] : null, tiktok: env[TIKTOK[c][0]] && env[TIKTOK[c][1]] ? { key: env[TIKTOK[c][0]], id: env[TIKTOK[c][1]] } : null, youtube: google[c]?.refresh_token ? google[c] : null }, now)));
  },

  // /studio is for the owner. The rest is only for Instagram and Zernio: one clip, for a few hours at most, with a signed link.
  async fetch(request, env) {
    const path = new URL(request.url).pathname; if (path === "/studio" || path === "/studio/api/data") return studio(request, env, path, Date.now());
    if (path === "/vault/api/tap") return choose(request, env, enter, Date.now());
    if (path === "/vault" || path.startsWith("/vault/")) {
      const now = Date.now(), raw = path.startsWith("/vault/api/") && (request.headers.get("Authorization") || "").match(/^tma (.+)$/)?.[1], t = raw && await visitor(env, raw, now) === "stranger" ? await until(env, raw, now) : 0;
      return vault(request, t ? Object.assign(Object.create(env), { LINKS_UNTIL: Math.floor(t / 1000) }) : env, { visitor: enter, ahead }, now);
    }
    if (path === "/add" || path === "/add/api") return add(request, env, enter, Date.now());
    if (path === "/login" || path === "/login/api") return login(request, env, { visitor, ring: (text) => bot(env, "sendMessage", { chat_id: env.TELEGRAM_CHAT_ID, text }) }, Date.now());
    if (path === "/helpers" || path === "/helpers/api") return manage(request, env, { visitor, tell: async (chat_id, text) => Boolean(await bot(env, "sendMessage", { chat_id, text })) }, Date.now());
    if (path === "/telegram") return telegram(request, env, Date.now());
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
