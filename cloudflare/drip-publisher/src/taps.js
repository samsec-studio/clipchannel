// The taps in Telegram, answered at once (user, 2027-01-01). Telegram itself calls /telegram on this Worker for every tap and message: nothing waits for GitHub's slow timer.
// Approve reads the finished clip from the vault (clips/<id>.mp4 and .json), never from Telegram, so it makes no difference whether the preview was played or downloaded.
// It writes the records of the three lanes (tiktok/, queue/, youtube/), the same ones as queue() in tools/approvals.py. test/parity.json holds the texts both have to make: change both together.
// What needs Python (teaching the harvester, /learn, older clips in the GitHub release) goes into inbox/, which tools/approvals.py reads. An update that fails here goes there too, so no tap is lost.
// Only the owner's chat and the chats of the owner's helpers (helpers.js) count, and only requests that carry the secret this Worker gave Telegram. Logs hold ids only.
import { CHANNELS, TIKTOK, mac, memory, same } from "./lib.js";
import { ready } from "./guest.js";
import { WELCOME, claim, isHelper, team } from "./helpers.js";
import { drop, films, paste, pasted } from "./drop.js";
import SERIES from "../../../config/series_state.json" with { type: "json" };
import RULES from "../../../config/negative_patterns.json" with { type: "json" };
const SPORT = ["football_aura", "sport_aura", "cinema_landscape_90"], NICHE = { channel_doomroast: "streamer_hype", channel_lumacue: "cinematic_drama", channel_nearr: "couples_meme" };
const DONE = (vid) => ({ inline_keyboard: [[{ text: "✅ Scheduled", callback_data: `done:${vid}` }]] });
const LANES = ["tiktok", "youtube", "queue"];

// The texts, as Python makes them (letters are counted as code points there too).
const cut = (s, n) => [...s].slice(0, Math.max(0, n)).join(""), size = (s) => [...s].length;
export function withSearch(text, search, most) { const line = (search || []).join(", "), t = String(text || "").trim(); return !line || t.includes(line) ? cut(t, most) : `${cut(t, most - size(line) - 2).trimEnd()}\n\n${line}`; }
export function under(text, tag) { const t = String(text || ""); if (!tag || t.includes(tag)) return t; const [first, ...rest] = t.split("\n\n"); return [first, tag, ...rest].filter(Boolean).join("\n\n"); }
export function title(text, tag, most = 91) {
  let t = String(text || "").trim().split(/\s+/).join(" "); if (!tag || t.includes(tag)) return t;
  const room = most - size(tag) - 3;
  if (size(t) > room) { t = cut(t, room + 1); const gap = t.lastIndexOf(" "); t = (gap < 0 ? t : t.slice(0, gap)).replace(/[ ,.;:\-|]+$/, ""); }
  return `${t} | ${tag}`;
}
export function words(hook, caption) { const c = String(caption || ""); return cut((hook ? [hook, ...c.split("\n\n").slice(1)] : [c]).filter(Boolean).join("\n\n"), 2200); }

/** The records of the lanes for one clip: { tiktok, queue, youtube }. */
export function records(clip, tag, at) {
  const base = { id: clip.id, channel: clip.channel }, end = { features: clip.features || {}, approved: at }, cover = Math.trunc(Number(clip.thumb_offset)) || 0, search = clip.search || [];
  const yt = clip.youtube || { title: clip.youtube_title || clip.title || "", description: clip.caption, tags: ["shorts"], niche: SPORT.includes(clip.kind) ? "football_aura" : NICHE[clip.channel] || "mixed" };
  return {
    tiktok: { ...base, caption: withSearch(under(words(clip.tiktok, clip.caption), tag), search, 2200), thumb_offset: cover, ...end },
    youtube: { ...base, title: title(yt.title, tag), description: withSearch(under(yt.description, tag), search, 4800), tags: [...(yt.tags || []), ...search].slice(0, 15), niche: yt.niche || "mixed", comment: clip.comment || null, ...end, search },
    queue: { ...base, caption: cut(under(clip.caption, tag), 2200), thumb_offset: cover, ...end, ...(clip.comment ? { comment: cut(clip.comment, 300) } : {}) },
  };
}

/** "Ego Check #07", given once for each clip (tools/series.py), or "" when there is no series or the vault does not answer: no post is lost because of it. */
async function episode(env, vid, channel, sid) {
  const row = (id) => (SERIES[channel] || []).find((q) => q.id === id); if (!row(sid)) return "";
  try {
    for (let i = 0; i < 6; i++) {
      const { state, save } = await memory(env, "state/series.json"), given = state.given || {}; let got = given[vid];
      if (!got) { const n = Math.max(Number(row(sid).episodes) || 0, Number(state.episodes?.[sid]) || 0) + 1; got = [sid, n]; state.episodes = { ...state.episodes, [sid]: n }; state.given = Object.fromEntries([...Object.entries(given), [vid, got]].slice(-3000)); if (!(await save())) continue; }
      return row(got[0]) && got[1] ? `${row(got[0]).name} #${String(got[1]).padStart(2, "0")}` : "";
    }
  } catch (x) { console.log(`no episode number this time (${x.name})`); }
  return "";
}

async function keys(env, prefix) {
  const out = []; let cursor;
  do { const got = await env.VAULT.list({ prefix, limit: 1000, ...(cursor ? { cursor } : {}) }); out.push(...got.objects); cursor = got.truncated ? got.cursor : null; } while (cursor);
  return out;
}
const has = (L, vid) => L.find((o) => o.key.endsWith(`_${vid}.json`));

/** Puts one clip into the lanes. { said: "queued" | "already" | "gone" | "foreign", channel, tiktok, youtube }. Tapping twice, even at the same moment, writes the same records: the stamp of the first tap counts (taps/<id>.json). */
export async function approve(env, vid, now) {
  const at = new Date(now).toISOString().slice(0, 19), file = `taps/${vid}.json`;
  const [got, video, tap] = await Promise.all([env.VAULT.get(`clips/${vid}.json`), env.VAULT.head(`clips/${vid}.mp4`), env.VAULT.get(file)]);
  let claim = tap ? await tap.json() : null; if (claim?.done) return { said: "already" };
  if (!got || !video) return { said: "gone" };
  const clip = await got.json(), c = clip.channel; if (!CHANNELS.includes(c)) return { said: "foreign" };
  let google = {}; try { google = JSON.parse(env.YT_ACCOUNTS_JSON || "{}"); } catch { console.log("YT_ACCOUNTS_JSON is not in the right format"); }
  const out = { said: "queued", channel: c, tiktok: Boolean(env[TIKTOK[c][0]] && env[TIKTOK[c][1]]), youtube: Boolean(google[c]?.refresh_token) };
  const [posted, waiting, onTiktok] = await Promise.all([env.VAULT.head(`posted/${c}/${vid}.json`), env.VAULT.list({ prefix: `queue/${c}/`, limit: 1000 }), env.VAULT.head(`published/tiktok/${c}/${vid}.json`)]);
  if (posted || has(waiting.objects, vid)) return { ...out, said: "already" };
  if (!claim?.at || claim.no) { claim = { at }; if (!(await env.VAULT.put(file, JSON.stringify(claim), tap ? {} : { onlyIf: new Headers({ "If-None-Match": "*" }) }))) claim = await (await env.VAULT.get(file)).json(); }
  const stamp = (clip.trend ? "2000" + claim.at.slice(4) : claim.at).replace(/[-:]/g, ""),      // a trend does not wait behind the others: the lanes go by name
     R = records({ ...clip, id: vid }, await episode(env, vid, c, clip.series), `${claim.at}Z`);
  const put = (lane) => env.VAULT.put(`${lane}/${c}/${stamp}_${vid}.json`, JSON.stringify(R[lane]), { httpMetadata: { contentType: "application/json" } });
  if (out.tiktok && !onTiktok) await put("tiktok");              // TikTok first: YouTube and Instagram look for it there and wait for it
  if (out.youtube) await put("youtube");
  await put("queue"); await env.VAULT.put(file, JSON.stringify({ ...claim, done: true }));
  return out;
}

/** Takes a clip out of every lane again and notes the no. Returns whether it is public somewhere already. */
async function stop(env, vid, now) {
  const L = (await Promise.all(LANES.map((l) => keys(env, `${l}/`)))).flat().filter((o) => o.key.endsWith(`_${vid}.json`)).map((o) => o.key);
  if (L.length) await env.VAULT.delete(L);
  await env.VAULT.put(`taps/${vid}.json`, JSON.stringify({ at: new Date(now).toISOString().slice(0, 19), no: true }));
  const live = (await Promise.all(CHANNELS.flatMap((c) => [`posted/${c}/${vid}.json`, `published/tiktok/${c}/${vid}.json`]).map((k) => env.VAULT.head(k)))).some(Boolean);
  return { out: L.length > 0, live };
}

/** One call to the bot. Its answer, or null: an edit that fails (the message is gone) changes nothing about the queue. */
export async function bot(env, method, body) {
  try { const r = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${method}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }); if (r.ok) return (await r.json()).result ?? null; console.log(`Telegram: ${method} said ${r.status}`); }
  catch { console.log(`Telegram: ${method} did not answer`); }
  return null;
}
const short = (s, n) => s.slice(0, n).replace(/[\uD800-\uDBFF]$/, "");
/** The caption without what an earlier tap wrote on top, as plain() in tools/approvals.py. */
const plain = (m) => String(m.caption || "").replace(/^(?:[✅❌⏳][^\n]*\n)+\n/u, "");
/** The other people's copies of the same preview (tools/notify.py notes them), so that nobody sees stale buttons. */
async function others(env, vid, chat, how) {
  if (!vid) return;
  try { const o = await env.VAULT.get(`state/sent/${vid}.json`), L = o ? (await o.json()).copies || [] : [], now = new Set(await team(env));
    await Promise.all(L.filter(([c]) => String(c) !== String(chat) && now.has(String(c))).map(([chat_id, message_id]) => how({ chat_id, message_id })));
  } catch (x) { console.log(`the other copies keep their buttons (${x.name})`); }
}
const edit = async (env, m, head, markup, text = plain(m), vid = "") => {
  const caption = short(`${head}\n\n${text}`, 1024), put = (at) => bot(env, "editMessageCaption", { ...at, caption, reply_markup: markup });
  await put({ chat_id: m.chat.id, message_id: m.message_id }); await others(env, vid, m.chat.id, put);
};
const hand = (env, u, what) => env.VAULT.put(`inbox/${String(u.update_id).padStart(12, "0")}.json`, JSON.stringify(what));      // the same update twice is the same file
const secret = (env) => mac(env.TELEGRAM_BOT_TOKEN, "clip-drip taps");

async function all(env, u, m, now) {
  if (!m.date) return bot(env, "sendMessage", { chat_id: m.chat.id, text: "This card is too old. Tap Approve under the clips themselves." });
  const [clips, tapped, ...lanes] = await Promise.all(["clips/", "taps/", "queue/", "posted/"].map((p) => keys(env, p))), gone = new Set([...tapped, ...lanes.flat()].map((o) => o.key.match(/([0-9a-f]{16})\.json$/)?.[1]));
  const seen = (o) => !o.uploaded || Number(new Date(o.uploaded)) <= m.date * 1000 + 60e3;                      // only what was there when the card was sent
  const wait = clips.filter((o) => /^clips\/[0-9a-f]{16}\.json$/.test(o.key) && !gone.has(o.key.slice(6, -5)) && seen(o)).sort((a, b) => Number(new Date(b.uploaded || 0)) - Number(new Date(a.uploaded || 0)));
  const count = {}, titles = new Set(); let bad = 0, n = 0, twins = 0;
  for (const o of wait) {
    const vid = o.key.slice(6, -5);
    try {
      const clip = await (await env.VAULT.get(o.key)).json(), name = `${clip.channel}|${String(clip.title || "").trim().toLowerCase()}`; if (clip.unseen) continue;      // its preview never reached you
      if (clip.title && titles.has(name)) { twins++; continue; }                                              // a second version of the same video: the newest goes out, the other one keeps its own button
      titles.add(name);
      const r = await approve(env, vid, now + n * 1000); if (r.said === "queued") { n++; count[r.channel] = (count[r.channel] || 0) + 1; await hand(env, { update_id: `${u.update_id}_${vid}` }, { note: "like", vid }); }
    } catch (x) { bad++; console.log(`${vid}: not scheduled (${x.name})`); }
  }
  await hand(env, u, { all: true, message: { chat: { id: m.chat.id }, message_id: m.message_id } });             // older clips in the GitHub release, if there are any
  const list = CHANNELS.filter((c) => count[c]).map((c) => `• ${c.replace("channel_", "")}: ${count[c]}`).join("\n");
  const text = (n ? `✅ Scheduled ${n} clip${n > 1 ? "s" : ""}, one per slot:\n${list}\nTikTok in its slot, Instagram 2 hours later, YouTube 4 hours after TikTok.` : "Nothing was waiting: every clip is scheduled, rejected or posted already.") + (bad ? `\n${bad} could not be scheduled: tap Approve under ${bad > 1 ? "those clips" : "that clip"}.` : "") + (twins ? `\n${twins} left out: an older version of a video that is scheduled now. To post it too, tap Approve under it.` : "");
  await bot(env, "editMessageText", { chat_id: m.chat.id, message_id: m.message_id, text, ...(n ? { reply_markup: DONE("all") } : {}) }); console.log(`batch: ${n} scheduled, ${bad} not`);
}

async function tapped(env, u, q, now) {
  const m = q.message, hit = String(q.data || "").match(/^(?:(approve|drip|skip|one|like|reject|why):([0-9a-f]{16})(?::([a-z]{1,12}))?|(approve_all):\w{1,32})$/); if (!hit) return;
  const [, what, vid, reason, batch] = hit, preview = env.PREVIEW_ONLY !== "false";
  if (batch) return preview ? bot(env, "sendMessage", { chat_id: m.chat.id, text: "Preview mode: nothing is posted." }) : all(env, u, m, now);
  if (["reject", "skip", "why"].includes(what)) {
    const R = RULES.reasons, why = what === "why" && R[reason] ? reason : null, r = await stop(env, vid, now), B = Object.entries(R).filter(([k]) => k !== "unsaid").map(([k, v]) => ({ text: v.label, callback_data: `why:${vid}:${k}` }));
    await hand(env, u, { note: "reject", vid, reason: why });
    const tail = r.live ? " It is public already on at least one platform: delete it there by hand." : r.out ? " It is out of the queue." : "", rows = []; for (let i = 0; i < B.length; i += 2) rows.push(B.slice(i, i + 2));
    return edit(env, m, why ? `❌ Rejected: ${R[why].label}.${tail}` : `❌ Rejected.${tail} Tap the reason below.`, { inline_keyboard: why ? [] : rows }, plain(m), vid);
  }
  if (what === "like" || preview) {
    await hand(env, u, { note: "like", vid });
    return edit(env, m, `✅ Approved. ${preview ? "Preview mode: nothing is posted." : "This kind of clip is never posted by the engine."} I look for more like it.`, { inline_keyboard: [[{ text: "❌ Reject after all", callback_data: `reject:${vid}` }]] }, plain(m), vid);
  }
  const r = await approve(env, vid, now); console.log(`${vid}: ${r.said}`);
  if (r.said === "gone" && what !== "drip") { await hand(env, u, { update: u }); return edit(env, m, "⏳ Approved. This is an older clip: GitHub schedules it at its next look, within about an hour.", { inline_keyboard: [] }); }
  if (r.said === "gone") return edit(env, m, "⏳ Not in the vault any more: it was posted already, or it is older than 14 days.", { inline_keyboard: [] });
  if (r.said === "foreign") return edit(env, m, "⏳ This clip belongs to no app channel, so it is never posted.", { inline_keyboard: [] });
  if (r.said === "already") return edit(env, m, "✅ Scheduled already.", DONE(vid), plain(m), vid);
  await hand(env, u, { note: "like", vid });
  return edit(env, m, `✅ Scheduled: ${r.tiktok ? "TikTok in the next free slot, Instagram 2 hours later" : "Instagram in the next free slot"}${r.youtube ? `, YouTube ${r.tiktok ? "4 hours after TikTok" : "2 hours after Instagram"}` : ""}.`, DONE(vid), plain(m).replace("FOR REVIEW, not posted", "approved"), vid);
}

/** "Approve all" in the Mini App (user, 2027-01-02): every clip nobody has said yes or no to. A few at a time, as one request may only ask Telegram so often: "left" says how many wait, and the app asks again. */
async function every(env, now) {
  if (env.PREVIEW_ONLY !== "false") return { said: "preview", n: 0, left: 0 };
  const [clips, tapped] = await Promise.all(["clips/", "taps/"].map((p) => keys(env, p))), gone = new Set(tapped.map((o) => o.key.slice(5, -5)));
  const wait = clips.map((o) => o.key.match(/^clips\/([0-9a-f]{16})\.json$/)?.[1]).filter((v) => v && !gone.has(v)); let n = 0, done = 0;
  for (const vid of wait.slice(0, 10)) {
    try {
      const r = await approve(env, vid, now + n * 1000); done++; if (r.said !== "queued" && r.said !== "already") continue;
      if (r.said === "queued") { n++; await hand(env, { update_id: `all_${now}_${vid}` }, { note: "like", vid }); }
      await others(env, vid, "", (at) => bot(env, "editMessageReplyMarkup", { ...at, reply_markup: DONE(vid) }));
    } catch (x) { console.log(`${vid}: not scheduled (${x.name})`); }
  }
  console.log(`approve all in the app: ${n}`); return { said: "all", n, left: done === Math.min(10, wait.length) ? wait.length - done : 0, skipped: Math.min(10, wait.length) - n };
}

/** The same two buttons on a clip's page in the Mini App (user, 2027-01-02): POST { clip, do: "approve" | "reject", reason? }. Only the owner, proved by Telegram's signature in a header. It does what a tap in the chat does, and nothing is ever deleted from the vault's videos. */
export async function choose(request, env, visitor, now) {
  const say = (status, body) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" } });
  if (request.method !== "POST") return say(404, { error: "not there" });
  const who = await visitor(env, (request.headers.get("Authorization") || "").match(/^tma (.+)$/)?.[1], now); if (who !== "owner") return who ? say(403, { error: "not yours" }) : say(401, { error: "open it from the bot" });
  let q; try { q = await request.json(); } catch { q = null; }
  if (q?.do === "all") { try { return say(200, await every(env, now)); } catch (x) { console.log(`approve all in the app failed (${x.name})`); return say(503, { error: "the vault did not answer" }); } }
  const vid = String(q?.clip || ""), what = q?.do, R = RULES.reasons; if (!/^[0-9a-f]{16}$/.test(vid) || !["approve", "reject"].includes(what)) return say(400, { error: "not understood" });
  const teach = (note) => hand(env, { update_id: `app_${now}_${vid}` }, note);
  try {
    if (what === "reject") {
      if (!(await env.VAULT.head(`clips/${vid}.json`))) return say(200, { said: "gone" });
      const reason = typeof q.reason === "string" && Object.hasOwn(R, q.reason) ? q.reason : null, r = await stop(env, vid, now); await teach({ note: "reject", vid, reason }); console.log(`${vid}: rejected in the app`); await others(env, vid, "", (at) => bot(env, "editMessageReplyMarkup", { ...at, reply_markup: { inline_keyboard: [[{ text: "❌ Rejected", callback_data: `reject:${vid}` }]] } }));
      return say(200, { said: "rejected", live: r.live, reasons: reason ? [] : Object.entries(R).filter(([k]) => k !== "unsaid").map(([id, v]) => ({ id, label: v.label })) });
    }
    if (env.PREVIEW_ONLY !== "false") { await teach({ note: "like", vid }); return say(200, { said: "preview" }); }
    const r = await approve(env, vid, now); console.log(`${vid}: ${r.said} in the app`); if (["queued", "already"].includes(r.said)) await others(env, vid, "", (at) => bot(env, "editMessageReplyMarkup", { ...at, reply_markup: DONE(vid) })); if (r.said === "queued") await teach({ note: "like", vid }).catch(() => console.log("the lesson was not kept"));
    return say(200, { said: r.said });
  } catch (x) { console.log(`a choice in the app failed (${x.name})`); return say(503, { error: "the vault did not answer" }); }
}

/** Another Telegram account, perhaps the owner's on a borrowed phone: it is sent to the password page, once one is set. Whatever is typed here is taken out of the chat unread: it could be the password. */
async function stranger(env, m) {
  if (m?.chat?.type !== "private" || !m.text || !env.PUBLIC_URL || !(await ready(env))) return;
  if (!m.text.startsWith("/")) await bot(env, "deleteMessage", { chat_id: m.chat.id, message_id: m.message_id });
  await bot(env, "sendMessage", { chat_id: m.chat.id, text: "🔒 This bot is private. Tap the button and type your password there, not in this chat.", reply_markup: { inline_keyboard: [[{ text: "Enter password", web_app: { url: `${env.PUBLIC_URL.replace(/\/+$/, "")}/login` } }]] } });
}

/** What Telegram sends. Answers 200 as soon as it is done or safely put aside; only when even that fails does Telegram send it again. */
export async function telegram(request, env, now) {
  const no = () => new Response("Not found", { status: 404 });
  if (request.method !== "POST" || !env.TELEGRAM_BOT_TOKEN || !env.TELEGRAM_CHAT_ID || !same(await secret(env), request.headers.get("X-Telegram-Bot-Api-Secret-Token") || "")) return no();
  let u; try { u = await request.json(); } catch { return new Response("ok"); }
  const q = u?.callback_query, m = q ? q.message : u?.message, ok = () => new Response("ok");
  if (!Number.isInteger(u?.update_id) || !m?.chat) return ok();
  const mine = String(m.chat.id) === String(env.TELEGRAM_CHAT_ID), own = !q && m.chat.type === "private";
  const helping = !mine && (q || own) && await isHelper(env, m.chat.id);
  if (!mine && !helping) {
    if (q) return ok();      // only you and your helpers can approve
    try { if (own && await claim(env, m.from)) await bot(env, "sendMessage", { chat_id: m.chat.id, text: WELCOME }); else await stranger(env, m); } catch (x) { console.log(`a stranger got no answer (${x.name})`); }
    return ok();
  }
  const from = mine ? undefined : m.chat.id;
  const hi = q ? bot(env, "answerCallbackQuery", { callback_query_id: q.id, text: String(q.data).startsWith("done:") ? "Already scheduled ✅" : "Got it ✅" }) : null;      // the button stops spinning at once, whatever follows
  try {
    if (q) await tapped(env, u, q, now);
    else if (!mine && /^\/start(?:@\w+)?(?:\s|$)/i.test(m.text || "")) await bot(env, "sendMessage", { chat_id: m.chat.id, text: WELCOME });
    else if (/^\/studio(?:@\w+)?\s*$/i.test(m.text || "") && env.PUBLIC_URL) await bot(env, "sendMessage", { chat_id: m.chat.id, text: "📊 ClipChannel Studio: views, footage and the queue of all nine accounts.", reply_to_message_id: m.message_id, reply_markup: { inline_keyboard: [[{ text: "Open Studio", web_app: { url: `${env.PUBLIC_URL.replace(/\/+$/, "")}/studio` } }]] } });
    else if (/^\/vault(?:@\w+)?\s*$/i.test(m.text || "") && env.PUBLIC_URL) await bot(env, "sendMessage", { chat_id: m.chat.id, text: "🎬 Your vault: finished clips, raw footage, scene packs and songs. Watch, approve or reject. Nothing can be deleted there.", reply_to_message_id: m.message_id, reply_markup: { inline_keyboard: [[{ text: "Open my vault", web_app: { url: `${env.PUBLIC_URL.replace(/\/+$/, "")}/vault` } }]] } });
    else if (/^\/drop(?:@\w+)?(?:\s|$)/i.test(m.text || "")) await bot(env, "sendMessage", { chat_id: m.chat.id, text: await drop(env, m.text, now, m.message_id, from), reply_to_message_id: m.message_id, disable_web_page_preview: true });
    else {
      const f = films(m.text), p = f || pasted(m.text), plain = p && !m.text.trim().startsWith("/"), learn = plain ? await env.VAULT.get("state/learn.json") : null;      // within half an hour after /learn a link is a lesson (tools/approvals.py)
      if (p && !(learn && m.date <= ((await learn.json()).until || 0))) await bot(env, "sendMessage", { chat_id: m.chat.id, text: f ? await drop(env, f, now, m.message_id, from) : await paste(env, p, now, m.message_id, from), reply_to_message_id: m.message_id, disable_web_page_preview: true }); else await hand(env, u, { update: u });
    }
  } catch (x) {
    if (!q && (/^\/drop/i.test(m.text || "") || films(m.text) || pasted(m.text))) { console.log(`a dropped link was not kept (${x.name})`); await bot(env, "sendMessage", { chat_id: m.chat.id, text: "The vault did not answer, so this link was NOT saved. Please send it again in a minute." }); return ok(); }
    console.log(`a tap was put aside (${x.name})`);
    try { await hand(env, u, { update: u }); if (q) await edit(env, m, "⏳ Got it. The vault is slow right now, so this is done at the next look.", m.reply_markup); } catch { await hi; return new Response("again", { status: 500 }); }
  }
  await hi; return ok();
}

/** Keeps Telegram calling this Worker (looked at every 5 minutes, so it heals itself). TAPS = "off" gives the taps back to tools/approvals.py. */
export async function listen(env, now) {
  if (!env.TELEGRAM_BOT_TOKEN || !env.TELEGRAM_CHAT_ID || !env.PUBLIC_URL) return;
  const info = await bot(env, "getWebhookInfo", {}), want = env.TAPS === "off" ? "" : `${env.PUBLIC_URL.replace(/\/+$/, "")}/telegram`; if (!info) return;
  if (info.url !== want) { const done = await bot(env, want ? "setWebhook" : "deleteWebhook", want ? { url: want, secret_token: await secret(env), allowed_updates: ["callback_query", "message"], max_connections: 10 } : {}); console.log(`taps: ${want ? "on" : "off"} ${done ? "" : "did not work"}`); }
  else if (want && now / 1000 - (info.last_error_date || 0) < 600) console.log(`taps: ${info.pending_update_count} waiting, last trouble: ${String(info.last_error_message || "").slice(0, 120)}`);
}
