// What the publisher (index.js) and the replies (engage.js) share: Meta, Zernio and the memory in the vault.
const API = "https://graph.facebook.com/v27.0";
const ZERNIO = "https://api.zernio.com/v2";
export const CHANNELS = ["channel_doomroast", "channel_lumacue", "channel_nearr"];
export const TIKTOK = { channel_doomroast: ["ZERNIO_API_KEY", "ZERNIO_TIKTOK_ID_DOOMROAST"], channel_lumacue: ["ZERNIO_API_KEY", "ZERNIO_TIKTOK_ID_LUMACUE"], channel_nearr: ["ZERNIO_API_KEY_NEARR", "ZERNIO_TIKTOK_ID_NEARR"] };

const bytes = (s) => typeof s === "string" ? new TextEncoder().encode(s) : s;
export async function sign(key, text) {
  const k = await crypto.subtle.importKey("raw", bytes(key), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return new Uint8Array(await crypto.subtle.sign("HMAC", k, bytes(text)));
}
export async function mac(key, text) { return [...await sign(key, text)].map((b) => b.toString(16).padStart(2, "0")).join(""); }
export function same(a, b) { let d = a.length ^ b.length; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i % (b.length || 1)); return d === 0; }

export async function graph(path, token, form) {
  let r;
  try { r = await fetch(`${API}/${path}`, { method: form ? "POST" : "GET", headers: { Authorization: `OAuth ${token}` }, body: form ? new URLSearchParams(form) : undefined }); }
  catch { throw Object.assign(new Error("Instagram did not answer"), { unsure: true }); }
  let body = {};
  try { body = await r.json(); } catch { if (r.ok) throw Object.assign(new Error("Instagram's answer could not be read"), { unsure: true }); }
  if (!r.ok) throw Object.assign(new Error(`Instagram said ${r.status}: ${String(body?.error?.error_user_msg || body?.error?.message || "no reason given").slice(0, 200)}`), { unsure: r.status >= 500, login: r.status === 401 || body?.error?.code === 190 });
  return body;
}

/** The memory of one lane. Saved only when nobody else changed it since, so two runs can never post the same clip. */
export async function memory(env, file) {
  const old = await env.VAULT.get(file), state = old ? await old.json() : {}; let tag = old?.etag;
  return { state, save: async () => {
    const put = await env.VAULT.put(file, JSON.stringify(state), { onlyIf: tag ? { etagMatches: tag } : new Headers({ "If-None-Match": "*" }) });
    if (put) tag = put.etag;
    return Boolean(put);
  } };
}

/** One request to Zernio. An error says whether the post may exist all the same (unsure) or the account is the trouble (later). */
export async function zernio(path, key, body, once) {
  let r, got = {};
  try { r = await fetch(`${ZERNIO}/${path}`, { method: body ? "POST" : "GET", headers: { Authorization: `Bearer ${key}`, Accept: "application/json", ...(body ? { "Content-Type": "application/json", "Idempotency-Key": once } : {}) }, body: body ? JSON.stringify(body) : undefined }); }
  catch { throw Object.assign(new Error("Zernio did not answer"), { unsure: true }); }
  try { got = await r.json(); } catch { if (r.ok) throw Object.assign(new Error("Zernio's answer could not be read"), { unsure: true }); }
  if (!r.ok) {
    const code = String(got?.error?.code || "");
    throw Object.assign(new Error(`Zernio said ${r.status} ${code}: ${String(got?.error?.message || "no reason given").replaceAll(key, "***").slice(0, 200)}`),
      { unsure: r.status >= 500 || r.status === 429 || code === "idempotency_conflict", twice: ["duplicate_content", "idempotency_key_reused"].includes(code), login: r.status === 401 || code === "account_reconnect_required", later: [401, 402, 403].includes(r.status) || ["account_restricted", "account_reconnect_required", "account_parked"].includes(code) });
  }
  return got;
}
