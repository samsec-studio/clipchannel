import { test } from "node:test";
import assert from "node:assert/strict";
import { kick, quiet } from "../src/kick.js";

const env = () => { const f = new Map(); return { GITHUB_DISPATCH_TOKEN: "github_pat_x", VAULT: { async get(k) { return f.has(k) ? { json: async () => JSON.parse(f.get(k)) } : null; }, async put(k, v) { f.set(k, v); } } }; };
const net = (runs, calls = []) => { globalThis.fetch = async (u, o = {}) => { calls.push(o.method || "GET"); return new Response(o.method === "POST" ? null : JSON.stringify({ workflow_runs: runs }), { status: o.method === "POST" ? 204 : 200 }); }; return calls; };
const at = (t) => Date.parse(`2027-01-05T${t}:00Z`);

test("starts a batch that is late, once, and leaves one that ran", async () => {
  let calls = net([]), e = env();
  assert.equal(await kick(e, at("09:00")), "not now"); assert.equal(await kick(e, at("09:30")), "started"); assert.equal(await kick(e, at("09:35")), "done today"); assert.deepEqual(calls, ["GET", "POST"]);
  calls = net([{ created_at: "2027-01-05T08:40:00Z", conclusion: null }]); assert.equal(await kick(env(), at("09:30")), "it runs"); assert.deepEqual(calls, ["GET"]);
  calls = net([{ created_at: "2027-01-05T00:10:00Z", conclusion: "success" }, { created_at: "2027-01-05T08:30:00Z", conclusion: "failure" }]); assert.equal(await kick(env(), at("10:00")), "started");
});

test("says once that a day brought no clip, and nothing when it did", async () => {
  const vault = (objects) => { const f = new Map(); return { VAULT: { async get(k) { return f.has(k) ? { json: async () => JSON.parse(f.get(k)) } : null; }, async put(k, v) { f.set(k, v); }, async list({ prefix }) { return { objects: objects.filter((o) => o.key.startsWith(prefix)), truncated: false }; } } }; };
  const said = [], tell = async (t) => { said.push(t); return true; };
  const e = vault([{ key: "clips/a.json", uploaded: new Date(at("09:00") - 864e5) }]);
  assert.equal(await quiet(e, at("12:55"), tell), "not now"); assert.equal(await quiet(e, at("13:00"), tell), "told"); assert.equal(await quiet(e, at("13:05"), tell), "done today"); assert.equal(said.length, 1);
  for (const key of ["clips/b.json", "taps/b.json"]) assert.equal(await quiet(vault([{ key, uploaded: new Date(at("09:00")) }]), at("13:00"), tell), "clips came"); assert.equal(said.length, 1);
});
