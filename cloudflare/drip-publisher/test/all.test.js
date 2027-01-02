import { test } from "node:test";
import assert from "node:assert/strict";
import { choose } from "../src/taps.js";

test("approve all: the untouched ones only", async () => {
  const f = new Map(); const put = (k, v) => f.set(k, typeof v === "string" ? v : JSON.stringify(v));
  for (const id of ["a", "b"].map((c) => c.repeat(16))) { put(`clips/${id}.json`, { id, channel: "channel_doomroast", caption: "c" }); put(`clips/${id}.mp4`, "v"); }
  put(`taps/${"b".repeat(16)}.json`, { no: true });
  const obj = (k) => ({ key: k, json: async () => JSON.parse(f.get(k)) });
  const env = { PREVIEW_ONLY: "false", VAULT: { async get(k) { return f.has(k) ? obj(k) : null; }, async head(k) { return f.has(k) ? obj(k) : null; }, async put(k, v) { f.set(k, v); return {}; }, async delete() {}, async list({ prefix }) { return { objects: [...f.keys()].filter((k) => k.startsWith(prefix)).map((key) => ({ key })), truncated: false }; } } };
  const got = await (await choose(new Request("https://x/vault/api/tap", { method: "POST", body: JSON.stringify({ do: "all" }) }), env, async () => "owner", Date.now())).json();
  assert.deepEqual([got.n, got.left], [1, 0]); assert.equal([...f.keys()].filter((k) => k.startsWith("queue/")).length, 1);
});
